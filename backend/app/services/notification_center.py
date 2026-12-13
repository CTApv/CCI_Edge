"""Autonomous Edge notifications. No network activity except explicitly configured SMTP."""
import logging
import smtplib
import ssl
from datetime import datetime, UTC
from email.message import EmailMessage
from threading import Event, Lock, Thread
from time import monotonic

from app.database import get_connection
from app.services.notification_rules import observe, ROME
from app.services.notification_store import (
    Journal, cipher, initialize, preferences, recipient_key,
)
from app.services.system_identity_service import system_identity_service

logger = logging.getLogger(__name__)
LABELS = {"activated": "Attivazione", "cleared": "Rientro", "test": "Prova", "report": "Report"}


def send_message(cfg, encrypted, recipient, rows, plant):
    message = EmailMessage()
    message["From"] = cfg.sender
    message["To"] = recipient
    title = rows[0]["label"] if len(rows) == 1 else f"{len(rows)} segnalazioni"
    message["Subject"] = f"PV Guardian · {plant} · {title}".replace("\n", " ").replace("\r", " ")
    message["Message-ID"] = f"<{rows[0]['decision']}@pv-guardian.local>"
    lines = [plant, ""]
    for row in rows:
        at = datetime.fromisoformat(row["occurred_at"]).astimezone(ROME)
        lines.append(f"{at:%d/%m/%Y %H:%M:%S %Z} · {LABELS[row['transition']]} · {row['label']}")
        lines.extend([row["content"], ""])
    message.set_content("\n".join(lines))
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    if cfg.tls == "implicit":
        client = smtplib.SMTP_SSL(cfg.host, cfg.port, timeout=10, context=context)
    else:
        client = smtplib.SMTP(cfg.host, cfg.port, timeout=10)
    try:
        if cfg.tls == "starttls":
            client.starttls(context=context)
        if cfg.username:
            client.login(cfg.username, cipher().decrypt(encrypted).decode())
        try:
            client.send_message(message)
        except (smtplib.SMTPResponseException, smtplib.SMTPRecipientsRefused):
            raise
        except (OSError, smtplib.SMTPException):
            # A disconnect after DATA does not prove that the relay rejected it.
            return "uncertain", "acceptance_unknown"
        return "sent", None
    finally:
        client.close()


class NotificationCenter:
    def __init__(self):
        self.stopped = Event()
        self.lock = Lock()
        self.threads = []
        self.ready = False
        self.error = None
        self.last_test = None

    def start(self):
        try:
            initialize()
            identity = system_identity_service.get_snapshot()
            self.journal = Journal(identity["edge_id"])
            self.stopped.clear()
            self.ready = True
            self.threads = [Thread(target=self.loop, args=(self.scan, 5), name="notification-monitor", daemon=True),
                            Thread(target=self.loop, args=(self.deliver, 3), name="notification-smtp", daemon=True)]
            for thread in self.threads:
                thread.start()
        except Exception:
            self.ready = False
            self.stopped.set()
            logger.error("Notification Center unavailable during startup")

    def stop(self):
        self.ready = False
        self.stopped.set()
        for thread in self.threads:
            if thread.is_alive():
                thread.join(timeout=1)

    def loop(self, task, interval):
        while not self.stopped.is_set():
            try:
                task()
                if self.error == task.__name__:
                    self.error = None
            except Exception:
                if self.error != task.__name__:
                    logger.error("Notification Center failed in %s", task.__name__)
                self.error = task.__name__
            self.stopped.wait(interval)

    def scan(self):
        with get_connection() as db:
            row, cfg = preferences(db)
        if not cfg.enabled:
            return
        now = datetime.now(UTC)
        observations = list(observe(cfg, now))
        with self.lock, get_connection() as db:
            if preferences(db)[0]["revision"] != row["revision"]:
                return
            self.journal.evaluate(db, row, cfg, observations, now)

    def test(self, revision):
        with self.lock, get_connection() as db:
            row, cfg = preferences(db)
            if revision != row["revision"]:
                raise ValueError("Configurazione superata. Riaprire il pannello.")
            if not cfg.ready() or (cfg.username and not row["secret"]):
                raise ValueError("Salvare prima una configurazione SMTP completa.")
            if self.last_test is not None and monotonic() - self.last_test < 60:
                raise ValueError("Attendere un minuto fra due prove.")
            self.journal.append(db, row, cfg, datetime.now(UTC), "test", "edge", "Test SMTP",
                                "test", "Messaggio di prova richiesto dal centro notifiche.")
            self.last_test = monotonic()

    def claim(self, now):
        with self.lock, get_connection() as db:
            # One SMTP envelope per recipient, never disclose the address list.
            head = db.execute("""SELECT d.recipient, e.transition, d.event_id FROM nc_delivery d
                            JOIN nc_events e USING(event_id) WHERE d.state='pending' AND d.due<=?
                            ORDER BY d.due LIMIT 1""", (now.timestamp(),)).fetchone()
            if not head:
                return None
            row, cfg = preferences(db)
            recipient = next((r for r in cfg.recipients if recipient_key(r) == head["recipient"]), None)
            batch = head["transition"] in ("activated", "cleared")
            items = db.execute("""SELECT d.decision,d.attempts,e.* FROM nc_delivery d
                    JOIN nc_events e USING(event_id) WHERE d.state='pending' AND recipient=?
                    AND ((? AND e.transition IN ('activated','cleared') AND d.due<=? AND (d.attempts=0 OR d.due<=?))
                    OR d.event_id=?) ORDER BY e.sequence LIMIT 100""",
                    (head["recipient"], batch, now.timestamp() + 30, now.timestamp(), head["event_id"])).fetchall()
            valid = recipient and (head["transition"] == "test" or (cfg.enabled and cfg.mail_enabled))
            db.executemany("UPDATE nc_delivery SET state=?,attempts=attempts+1,updated=? WHERE decision=?",
                           [("sending" if valid else "cancelled", now.isoformat(), i["decision"]) for i in items])
            if valid:
                return cfg, row["secret"], recipient, items

    def deliver(self):
        now = datetime.now(UTC)
        batch = self.claim(now)
        if not batch:
            return
        cfg, secret, recipient, items = batch
        try:
            identity = system_identity_service.get_snapshot()
            plant = identity.get("plant_name") or identity["edge_id"]
            state, error = send_message(cfg, secret, recipient, items, plant)
        except smtplib.SMTPAuthenticationError:
            state, error = "failed", "authentication"
        except (ssl.SSLError, smtplib.SMTPNotSupportedError):
            state, error = "failed", "tls"
        except smtplib.SMTPRecipientsRefused:
            state, error = "failed", "recipient"
        except smtplib.SMTPResponseException as exc:
            state, error = ("pending" if 400 <= exc.smtp_code < 500 else "failed"), "smtp_rejected"
        except OSError:
            state, error = "pending", "connection"
        except Exception:
            state, error = "failed", "configuration"
        finished = datetime.now(UTC)
        with self.lock, get_connection() as db:
            revision = preferences(db)[0]["revision"]
            for item in items:
                outcome = state
                due = finished.timestamp()
                if state == "pending":
                    if revision != item["revision"]:
                        outcome = "cancelled"
                    elif item["attempts"] >= 2:
                        outcome = "failed"
                    else:
                        due += (60, 300)[item["attempts"]]
                db.execute("UPDATE nc_delivery SET state=?,error=?,due=?,updated=? WHERE decision=?",
                           (outcome, error, due, finished.isoformat(), item["decision"]))


center = NotificationCenter()
