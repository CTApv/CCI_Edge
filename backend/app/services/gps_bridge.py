"""PV Guardian on-demand GPSD bridge. Runs inside the backend process."""
import errno
from datetime import datetime, timezone
import re
import ipaddress
import json
import socket
import logging
import threading
import time

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.database import get_connection
from app.services import cellulink_gnss

ANTENNA = ("10.56.69.2", 2947)
logger = logging.getLogger(__name__)
WATCH = b'?WATCH={"enable":true,"json":true,"nmea":true};\n'
# Leave 100 ms of the five-second budget for returning the HTTP response.
BUDGET = 4.9
MAX_LINE = 65536
MAX_AGE = 120


class GPSConnectTimeout(TimeoutError):
    pass


def remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise TimeoutError
    return seconds


def nmea_degrees(field, hemisphere, latitude):
    digits, directions = (2, "NS") if latitude else (3, "EW")
    if len(hemisphere) != 1 or hemisphere not in directions:
        raise ValueError
    if not re.fullmatch(r"[0-9]{%d}(?:[.][0-9]+)?" % (digits + 2), field):
        raise ValueError
    minutes = float(field[digits:])
    value = int(field[:digits]) + minutes / 60
    if minutes >= 60 or value > (90 if latitude else 180):
        raise ValueError
    return round(-value if hemisphere == directions[1] else value, 8)


def nmea_coordinates(line, now):
    if len(line) > 256:
        return None
    body, sep, checksum = line[1:].partition(b"*")
    if not sep or not re.fullmatch(b"[0-9a-fA-F]{2}", checksum):
        return None
    xor = 0
    for byte in body:
        xor ^= byte
    if xor != int(checksum, 16):
        return None
    try:
        fields = body.decode("ascii").split(",")
        if not re.fullmatch(r"G[NPALB](RMC|GGA)", fields[0]):
            return None
        if not re.fullmatch(r"[0-9]{6}(?:[.][0-9]+)?", fields[1]):
            return None
        clock = fields[1][:6]
        if fields[0].endswith("RMC"):
            if fields[2] != "A" or (len(fields) > 12 and fields[12] not in ("", "A", "D", "F", "R", "P")):
                return None
            if not re.fullmatch("[0-9]{6}", fields[9]):
                return None
            stamp = datetime.strptime(fields[9] + clock, "%d%m%y%H%M%S").replace(tzinfo=timezone.utc)
            age = abs((now - stamp).total_seconds())
            start = 3
        else:
            if fields[6] not in ("1", "2", "3", "4", "5") or int(fields[7]) < 3:
                return None
            # GGA carries UTC time only. Pick the closest day at midnight.
            stamp = datetime.strptime(clock, "%H%M%S").time()
            delta = abs((now - datetime.combine(now.date(), stamp, timezone.utc)).total_seconds())
            age = min(delta, 86400 - delta)
            start = 2
        if age > MAX_AGE:
            return None
        lat = nmea_degrees(fields[start], fields[start+1], True)
        lon = nmea_degrees(fields[start+2], fields[start+3], False)
        return f"{lat}, {lon}"
    except (ValueError, IndexError):
        return None


def coordinates(line, *, now=None):
    line = line.rstrip(b"\r\n")
    now = now or datetime.now(timezone.utc)
    if line.startswith(b"$"):
        return nmea_coordinates(line, now)
    try:
        obj = json.loads(line.decode("utf-8"))
    except (ValueError, RecursionError):
        return None
    if not isinstance(obj, dict) or obj.get("class") != "TPV":
        return None
    if "time" in obj:
        try:
            stamp = datetime.fromisoformat(obj["time"].replace("Z", "+00:00"))
            if stamp.tzinfo is None or abs((now - stamp).total_seconds()) > MAX_AGE:
                return None
        except (ValueError, TypeError, AttributeError, OverflowError):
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
        try:
            gps.connect(address)
        except TimeoutError:
            raise GPSConnectTimeout from None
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


def position(address, lock, *, source="gpsd"):
    deadline = time.monotonic() + BUDGET
    if not lock.acquire(timeout=BUDGET):
        return 504, "Antenna occupata, nessun fix entro 5 secondi"
    try:
        if source == "cellulink":
            return cellulink_gnss.read_position(address[0], deadline, MAX_AGE)
        return 200, read_fix(address, deadline)
    except GPSConnectTimeout:
        return 504, "Connessione GPS scaduta. Verificare IP, porta e rete."
    except TimeoutError:
        return 504, "Nessun fix GPS recente e valido entro il tempo disponibile"
    except EOFError:
        return 504, "Connessione GPS chiusa senza fix valido"
    except ValueError:
        return 504, "Messaggio GPS troppo lungo"
    except ConnectionRefusedError:
        return 504, "Connessione GPS rifiutata. Verificare porta e abilitazione del servizio GNSS TCP."
    except OSError as exc:
        if exc.errno in (errno.ENETUNREACH, errno.EHOSTUNREACH):
            return 504, "Antenna GPS irraggiungibile. Verificare indirizzo e rete locale."
        return 504, "Collegamento GPS interrotto"
    finally:
        lock.release()


class GPSConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    enabled: bool = True
    source: Literal["gpsd", "cellulink"] = "gpsd"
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
        result = position((config.ip, config.port), self.gps_lock, source=config.source)
        with self.lock:
            if self.config != config:
                return 409, "Configurazione GPS modificata durante la lettura"
        return result


gps_bridge = GPSBridge()
