"""PV Guardian on-demand GPSD bridge. Runs inside the backend process."""
import ipaddress
import json
import socket
import logging
import threading
import time

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.database import get_connection

ANTENNA = ("10.56.69.2", 2947)
logger = logging.getLogger(__name__)
WATCH = b'?WATCH={"enable":true,"json":true}\n'
# Leave 100 ms of the five-second budget for returning the HTTP response.
BUDGET = 4.9
MAX_LINE = 65536


def remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise TimeoutError
    return seconds


def coordinates(line):
    try:
        obj = json.loads(line.decode("utf-8"))
    except (ValueError, RecursionError):
        return None
    if not isinstance(obj, dict) or obj.get("class") != "TPV":
        return None
    if "mode" in obj and obj["mode"] not in (2, 3):
        return None
    lat, lon = obj.get("lat"), obj.get("lon")
    for value, limit in ((lat, 90), (lon, 180)):
        if type(value) not in (int, float) or not -limit <= value <= limit:
            return None
    return "%s, %s" % (lat, lon)


def read_fix(address, deadline):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as gps:
        gps.settimeout(min(3.0, remaining(deadline)))
        gps.connect(address)
        gps.settimeout(min(2.0, remaining(deadline)))
        gps.sendall(WATCH)
        pending = bytearray()
        while True:
            gps.settimeout(min(2.0, remaining(deadline)))
            chunk = gps.recv(4096)
            if not chunk:
                raise EOFError
            pending.extend(chunk)
            while b"\n" in pending:
                remaining(deadline)
                line, _, pending = pending.partition(b"\n")
                if len(line) > MAX_LINE:
                    raise ValueError
                fix = coordinates(line)
                if fix is not None:
                    return fix
            if len(pending) > MAX_LINE:
                raise ValueError


def position(address, lock):
    deadline = time.monotonic() + BUDGET
    if not lock.acquire(timeout=BUDGET):
        return 504, "Antenna occupata, nessun fix entro 5 secondi"
    try:
        return 200, read_fix(address, deadline)
    except (TimeoutError, socket.timeout):
        return 504, "Tempo di attesa GPS scaduto senza fix valido"
    except EOFError:
        return 504, "Connessione GPS chiusa senza fix valido"
    except ValueError:
        return 504, "Messaggio GPS troppo lungo"
    except OSError:
        return 504, "Antenna GPS non raggiungibile o collegamento interrotto"
    finally:
        lock.release()


class GPSConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    enabled: bool = True
    ip: str = ANTENNA[0]
    port: int = Field(default=ANTENNA[1], ge=1, le=65535, strict=True)

    @field_validator("ip")
    @classmethod
    def lan_only(cls, value):
        address = ipaddress.IPv4Address(value)
        if not any(address in ipaddress.IPv4Network(net) for net in
                   ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
            raise ValueError("Indicare un indirizzo IPv4 della rete privata")
        return str(address)


class GPSBridge:
    """One antenna lock shared by Control Room and local tests."""

    def __init__(self):
        self.lock = threading.RLock()
        self.gps_lock = threading.Lock()
        self.config = None

    def initialize(self):
        try:
            with get_connection() as db:
                db.execute("CREATE TABLE IF NOT EXISTS gps_config(id INTEGER PRIMARY KEY CHECK(id=1), payload TEXT NOT NULL)")
                row = db.execute("SELECT payload FROM gps_config WHERE id=1").fetchone()
            data = json.loads(row[0]) if row else {}
            # v1.8.0 stored a dedicated listener ACL, now retired.
            data.pop("control_room", None)
            self.config = GPSConfig.model_validate(data)
        except Exception:
            logger.exception("GPS configuration unavailable")

    def snapshot(self):
        with self.lock:
            if self.config is None:
                raise RuntimeError("Configurazione GPS non disponibile")
            return {"config": self.config.model_dump()}

    def update(self, config):
        with self.lock:
            with get_connection() as db:
                db.execute("INSERT OR REPLACE INTO gps_config VALUES(1,?)", (config.model_dump_json(),))
            self.config = config
            return self.snapshot()

    def acquire(self):
        with self.lock:
            config = self.config
        if config is None:
            return 503, "Configurazione GPS non disponibile"
        if not config.enabled:
            return 409, "GPS disabilitato"
        result = position((config.ip, config.port), self.gps_lock)
        with self.lock:
            if self.config != config:
                return 409, "Configurazione GPS modificata durante la lettura"
        return result


gps_bridge = GPSBridge()
