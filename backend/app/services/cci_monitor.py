import hashlib
import json
import logging
from datetime import datetime, timezone
from threading import Event, RLock, Thread
from time import monotonic

from app.database import get_connection
from app.services.cci_profile import Config, INPUTS, acquire
from app.services.power_history_service import power_history_service

log = logging.getLogger(__name__)


def stamp():
    return datetime.now(timezone.utc).isoformat()


def read(config, cancelled=None):
    start = monotonic()
    for attempt in range(config.attempts):
        try:
            values = acquire(config)
            error = None
            break
        except Exception as exc:
            values, error = None, str(exc) or type(exc).__name__
            if cancelled and cancelled.is_set():
                break
    return dict(values=values, error=error, attempts=attempt + 1,
                latency_ms=round((monotonic() - start) * 1000, 1))


class Monitor:
    def __init__(self):
        self.lock = RLock()
        self.wake = Event()
        self.thread = None
        self.reset(Config())

    def reset(self, config):
        self.config = config
        source = (str(config.ip), config.port, config.unit, config.profile, config.order, config.discrete_start)
        self.source = hashlib.sha256(repr(source).encode()).hexdigest()[:16]
        self.last_good = self.valid_at = self.failed_since = None
        self.last_save = self.signature = None
        self.values = {}
        self.alarms = {}
        self.errors = 0
        self.error = self.latency = self.storage_error = None

    def start(self):
        if self.thread and self.thread.is_alive():
            return
        try:
            with get_connection() as db:
                db.execute("CREATE TABLE IF NOT EXISTS cci_config(id INTEGER PRIMARY KEY, payload TEXT)")
                row = db.execute("SELECT payload FROM cci_config WHERE id=1").fetchone()
            self.reset(Config.model_validate_json(row[0]) if row else Config())
            if self.config.enabled:
                # Restore unresolved conditions as stale until a successful read.
                rows = power_history_service.cci_history(1)
                if rows:
                    sample = json.loads(rows[0]["payload"])
                    if sample["device_id"] == self.source and sample["valid_at"]:
                        self.values = sample["values"]
                        self.valid_at = sample["valid_at"]
                        self.alarms = {a["id"].split(".")[-1]: a for a in sample["alarms"]}
        except Exception as exc:
            self.storage_error = str(exc)
        self.stopping = False
        self.thread = Thread(target=self.run, name="cci-monitor", daemon=True)
        self.thread.start()

    def stop(self):
        with self.lock:
            self.stopping = True
            self.wake.set()
        if self.thread:
            self.thread.join(timeout=1)

    def save(self, config):
        with self.lock:
            with get_connection() as db:
                db.execute("INSERT OR REPLACE INTO cci_config VALUES(1,?)", (config.model_dump_json(),))
            if config != self.config:
                self.reset(config)
                self.wake.set()
        return config

    def snapshot(self):
        with self.lock:
            cfg = self.config
            now = monotonic()
            if not cfg.ip:
                state = "unconfigured"
            elif not cfg.enabled:
                state = "disabled"
            elif self.failed_since is not None and now - self.failed_since >= cfg.tolerance:
                state = "offline"
            elif self.error or (self.last_good is not None and now - self.last_good > cfg.interval * 2):
                state = "stale"
            elif self.last_good is None:
                state = "stale" if self.values else "pending"
            else:
                state = "online"
            quality = ("missing" if not self.values else "stale" if state != "online"
                       else "partial" if None in self.values.values() else "good")
            return dict(device_id=self.source, profile=cfg.profile, name=cfg.name, enabled=cfg.enabled, state=state,
                        running=bool(self.thread and self.thread.is_alive()), quality=quality,
                        valid_at=self.valid_at, latency_ms=self.latency, errors=self.errors,
                        error=self.error, storage_error=self.storage_error, values=self.values,
                        alarms=[dict(item, quality=quality) for item in self.alarms.values()])

    def update(self, result):
        now = monotonic()
        self.error, self.latency = result["error"], result["latency_ms"]
        if self.error:
            self.errors += 1
            if self.failed_since is None:
                self.failed_since = now
        else:
            self.last_good, self.valid_at = now, stamp()
            self.failed_since = None
            self.values = result["values"]
            for i in range(2, 7):
                key = f"d{i}"
                active = not self.values[key]
                previous = self.alarms.get(key)
                if active and not (previous and previous["active"]):
                    self.alarms[key] = dict(id=f"{self.source}.{key}", source="FC02", active=True,
                                            description=INPUTS[i], since=self.valid_at, cleared=None)
                elif not active and previous and previous["active"]:
                    previous.update(active=False, cleared=self.valid_at)

    def run(self):
        while True:
            with self.lock:
                if self.stopping:
                    return
                cfg = self.config
                self.wake.clear()
            if not cfg.enabled:
                self.wake.wait()
                continue
            result = read(cfg, self.wake)
            with self.lock:
                if cfg is not self.config or self.stopping:
                    continue
                self.update(result)
                data = self.snapshot()
            signature = (data["state"], data["quality"], *(data["values"].get(f"d{i}") for i in INPUTS))
            if signature != self.signature or self.last_save is None or monotonic() - self.last_save >= 60:
                try:
                    power_history_service.append_cci(stamp(), json.dumps(data))
                    with self.lock:
                        if cfg is self.config:
                            self.signature, self.last_save = signature, monotonic()
                            self.storage_error = None
                except Exception as exc:
                    self.storage_error = str(exc)
                    log.warning("CCI history: %s", exc)
            self.wake.wait(cfg.interval)


monitor = Monitor()
