"""Transactional local journal. Only event transitions and delivery attempts write data."""
import hashlib
import json
import os
from datetime import datetime, timedelta, UTC
from uuid import uuid4

from cryptography.fernet import Fernet

from app.config import settings
from app.database import get_connection
from app.services.notification_rules import Preferences, ROME, RULES

MAX_PENDING = 2000
PERIODS = {"daily": "giornaliero", "weekly": "settimanale", "monthly": "mensile"}


def initialize():
    with get_connection() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS nc_settings (
                id INTEGER PRIMARY KEY CHECK(id=1), revision INTEGER NOT NULL,
                config TEXT NOT NULL, secret BLOB, generation TEXT NOT NULL,
                owner TEXT, changed_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS nc_open (
                rule TEXT NOT NULL, device TEXT NOT NULL, label TEXT NOT NULL,
                episode TEXT NOT NULL UNIQUE, started TEXT NOT NULL,
                PRIMARY KEY(rule,device)
            );
            CREATE TABLE IF NOT EXISTS nc_events (
                sequence INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT UNIQUE,
                episode TEXT, rule TEXT, device TEXT, label TEXT, transition TEXT,
                occurred_at TEXT, recorded_at TEXT, quality TEXT, revision INTEGER,
                generation TEXT, edge_id TEXT, content TEXT, schema_version INTEGER DEFAULT 1
            );
            CREATE INDEX IF NOT EXISTS nc_time ON nc_events(occurred_at);
            CREATE TABLE IF NOT EXISTS nc_delivery (
                decision TEXT PRIMARY KEY, event_id TEXT, recipient TEXT, due REAL,
                state TEXT, attempts INTEGER DEFAULT 0, error TEXT, updated TEXT,
                UNIQUE(event_id,recipient)
            );
            CREATE INDEX IF NOT EXISTS nc_due ON nc_delivery(state,due);
            CREATE TABLE IF NOT EXISTS nc_periods (
                kind TEXT PRIMARY KEY, last_end TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS nc_daily (
                day TEXT, rule TEXT, transition TEXT, total INTEGER,
                PRIMARY KEY(day,rule,transition)
            );
        """)
        if not db.execute("SELECT id FROM nc_settings").fetchone():
            db.execute("INSERT OR IGNORE INTO nc_settings VALUES(1,0,?,NULL,?,NULL,?)",
                       (Preferences().model_dump_json(), str(uuid4()), datetime.now(UTC).isoformat()))
        # After a crash the SMTP server may already have accepted the message.
        db.execute("UPDATE nc_delivery SET state='uncertain', error='interrupted' WHERE state='sending'")


def cipher(create=False):
    key_path = settings.database_path.with_suffix(".notification-key")
    if create and not key_path.exists():
        with os.fdopen(os.open(key_path, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600), "wb") as file:
            file.write(Fernet.generate_key())
            file.flush()
            os.fsync(file.fileno())
    return Fernet(key_path.read_bytes())


def preferences(db):
    row = db.execute("SELECT * FROM nc_settings WHERE id=1").fetchone()
    return row, Preferences.model_validate_json(row["config"])


def recipient_key(address):
    return hashlib.sha256(address.lower().encode()).hexdigest()


def period_bounds(kind, now, hour):
    local = now.astimezone(ROME)
    day = local.date()
    if local.hour < hour:
        day -= timedelta(days=1)
    if kind == "weekly":
        day -= timedelta(days=day.weekday())
        start = day - timedelta(days=7)
    elif kind == "monthly":
        day = day.replace(day=1)
        start = (day - timedelta(days=1)).replace(day=1)
    else:
        start = day - timedelta(days=1)
    return start, day


def save(cfg, revision, password, clear, now):
    with get_connection() as db:
        db.execute("BEGIN IMMEDIATE")
        row, old = preferences(db)
        if row["revision"] != revision:
            raise ValueError("Configurazione modificata. Riaprire il centro notifiche.")
        secret = row["secret"]
        if (cfg.host, cfg.port, cfg.tls, cfg.username) != (old.host, old.port, old.tls, old.username) or clear:
            secret = None
        if password:
            if not cfg.username or not cfg.host:
                raise ValueError("Indicare server e utente SMTP.")
            secret = cipher(create=True).encrypt(password.encode())
        if cfg.mail_enabled and cfg.username and not secret:
            raise ValueError("Reinserire la password SMTP per questo server.")
        if cfg == old and secret == row["secret"]:
            return
        db.execute("UPDATE nc_settings SET config=?,secret=?,revision=revision+1,changed_at=? WHERE id=1",
                   (cfg.model_dump_json(), secret, now.isoformat()))
        # Never route an old notification to new recipients or through a new relay.
        db.execute("""UPDATE nc_delivery SET state='cancelled',error='config_changed',updated=?
                      WHERE state='pending'""", (now.isoformat(),))
        for kind in set(cfg.reports):
            if cfg.enabled and (not old.enabled or kind not in old.reports):
                _, end = period_bounds(kind, now, cfg.report_hour)
                db.execute("INSERT OR REPLACE INTO nc_periods VALUES(?,?)", (kind, end.isoformat()))


class Journal:
    def __init__(self, edge_id):
        self.edge_id = edge_id
        self.pending_since = {}
        self.sleeping = []
        self.unknown = set()
        self.revision = None

    def append(self, db, row, cfg, now, rule, device, label, transition, text,
               episode=None, notify=True, quality="good"):
        event = str(uuid4())
        at = now.isoformat()
        db.execute("""INSERT INTO nc_events(event_id,episode,rule,device,label,transition,
                   occurred_at,recorded_at,quality,revision,generation,edge_id,content)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                   (event, episode, rule, device, label, transition, at, datetime.now(UTC).isoformat(),
                    quality, row["revision"], row["generation"], self.edge_id, text))
        if transition in ("activated", "cleared"):
            db.execute("""INSERT INTO nc_daily VALUES(?,?,?,1)
                       ON CONFLICT(day,rule,transition) DO UPDATE SET total=total+1""",
                       (now.astimezone(ROME).date().isoformat(), rule, transition))
        if notify and (cfg.mail_enabled or transition == "test"):
            space = MAX_PENDING - db.execute(
                "SELECT COUNT(*) FROM nc_delivery WHERE state='pending'").fetchone()[0]
            for address in cfg.recipients:
                state, error = ("pending", None) if space > 0 else ("failed", "queue_full")
                due = now.timestamp() + (0 if transition in ("test", "report") else 30)
                db.execute("""INSERT INTO nc_delivery(decision,event_id,recipient,due,state,error,updated)
                           VALUES(?,?,?,?,?,?,?)""",
                           (str(uuid4()), event, recipient_key(address), due, state, error, at))
                space -= 1
        db.execute("""DELETE FROM nc_delivery WHERE state NOT IN ('pending','sending')
                   AND rowid <= (SELECT rowid FROM nc_delivery ORDER BY rowid DESC LIMIT 1 OFFSET 5000)""")
        db.execute("""DELETE FROM nc_events WHERE sequence <= (SELECT MAX(sequence)-5000 FROM nc_events)
                   AND event_id NOT IN (SELECT event_id FROM nc_delivery)""")
        db.execute("DELETE FROM nc_daily WHERE day < ?", ((now.date() - timedelta(days=400)).isoformat(),))

    def evaluate(self, db, row, cfg, observations, now):
        if row["revision"] != self.revision:
            self.pending_since.clear()
            self.revision = row["revision"]
        opened = {(r["rule"], r["device"]): r for r in db.execute("SELECT * FROM nc_open")}
        current = {(o.rule, o.device): o for o in observations if o.rule in cfg.rules}
        self.sleeping = [o.label for o in current.values() if o.suppressed]
        self.unknown = {key for key, o in current.items() if o.active is None}
        # Disabling a rule or replacing an endpoint is not a technical recovery.
        for key in opened.keys() - current.keys():
            prior = opened[key]
            self.append(db, row, cfg, now, *key, prior["label"], "interrupted",
                        RULES.get(key[0], key[0]), prior["episode"], False, "missing")
            db.execute("DELETE FROM nc_open WHERE rule=? AND device=?", key)
        for key in list(self.pending_since):
            if key not in current or current[key].active is not True:
                del self.pending_since[key]
        for key, item in current.items():
            previous = opened.get(key)
            if item.active is None or item.active == bool(previous):
                continue
            if item.active:
                start = self.pending_since.setdefault(key, now)
                if (now - start).total_seconds() < cfg.delay_s:
                    continue
                episode = str(uuid4())
                db.execute("INSERT INTO nc_open VALUES(?,?,?,?,?)",
                           (*key, item.label, episode, now.isoformat()))
                transition, notify = "activated", cfg.activation
            else:
                episode = previous["episode"]
                db.execute("DELETE FROM nc_open WHERE rule=? AND device=?", key)
                transition, notify = "cleared", cfg.recovery
            quality = "missing" if item.active and item.rule.endswith(".offline") else "good"
            self.append(db, row, cfg, now, *key, item.label, transition, RULES[item.rule],
                        episode, notify, quality)
        self.reports(db, row, cfg, now)

    def reports(self, db, row, cfg, now):
        for kind in set(cfg.reports):
            start, end = period_bounds(kind, now, cfg.report_hour)
            saved = db.execute("SELECT last_end FROM nc_periods WHERE kind=?", (kind,)).fetchone()
            if saved and saved[0] >= end.isoformat():
                continue
            title = "Report " + PERIODS[kind]
            lines = [f"{title} · {start:%d/%m/%Y} – {end - timedelta(days=1):%d/%m/%Y}",
                     "Eventi registrati sull’Edge (Europe/Rome)"]
            totals = db.execute("""SELECT rule,transition,SUM(total) AS n FROM nc_daily
                        WHERE day>=? AND day<? GROUP BY rule,transition ORDER BY rule""",
                        (start.isoformat(), end.isoformat())).fetchall()
            for item in totals:
                label = "attivazioni" if item["transition"] == "activated" else "rientri"
                lines.append(f"{RULES.get(item['rule'], item['rule'])} · {label} {item['n']}")
            if not totals:
                lines.append("Nessuna transizione registrata nel periodo.")
            lines.append("Episodi aperti alla generazione del report: " +
                         str(db.execute("SELECT COUNT(*) FROM nc_open").fetchone()[0]))
            lines.append("Eventuali periodi senza monitoraggio non sono ricostruiti.")
            self.append(db, row, cfg, now, kind, "edge", title, "report", "\n".join(lines))
            db.execute("INSERT OR REPLACE INTO nc_periods VALUES(?,?)", (kind, end.isoformat()))
