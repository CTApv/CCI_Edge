"""PV Guardian on-demand GPSD bridge. Runs inside the backend process."""
import ipaddress
import json
import os
import socket
import logging
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.database import get_connection

ANTENNA = ("10.56.69.2", 2947)
logger = logging.getLogger(__name__)
TAILNET = ipaddress.IPv4Network("100.64.0.0/10")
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


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        # No request paths, coordinates or IP addresses in the journal.
        pass

    def do_GET(self):
        if self.path != "/posizione":
            status, body = 404, "Percorso non disponibile"
        else:
            if not self.server.verify_request(self.connection, self.client_address):
                return
            status, body = position(self.server.antenna, self.server.gps_lock)
            if not self.server.verify_request(self.connection, self.client_address):
                return
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)


class Bridge(ThreadingHTTPServer):
    def __init__(self, address, control_room, antenna=ANTENNA):
        self.control_room = control_room
        self.antenna = antenna
        self.gps_lock = threading.Lock()
        super().__init__(address, Handler)

    def verify_request(self, request, client_address):
        request.settimeout(5)
        return client_address[0] == self.control_room


def tailnet_ip(value):
    address = ipaddress.IPv4Address(value)
    if address not in TAILNET:
        raise ValueError("Indirizzo IPv4 Tailscale richiesto")
    return str(address)


class GPSConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    enabled: bool = True
    ip: str = ANTENNA[0]
    port: int = Field(default=ANTENNA[1], ge=1, le=65535, strict=True)
    control_room: str = "100.120.132.11"

    @field_validator("ip")
    @classmethod
    def lan_only(cls, value):
        address = ipaddress.IPv4Address(value)
        if not any(address in ipaddress.IPv4Network(net) for net in
                   ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
            raise ValueError("Indicare un indirizzo IPv4 della rete privata")
        return str(address)

    @field_validator("control_room")
    @classmethod
    def check_peer(cls, value):
        if value == os.getenv("PV_EDGE_MANAGER_GPS_IP"):
            raise ValueError("Indicare l’IP della Control Room, diverso da quello Edge")
        return tailnet_ip(value)


class GPSBridge:
    """One listener and one antenna lock shared by Control Room and local tests."""

    def __init__(self):
        self.server = None
        self.thread = None
        self.lock = threading.RLock()
        self.gps_lock = threading.Lock()
        self.config = None
        self.error = None

    def initialize(self):
        try:
            with get_connection() as db:
                db.execute("CREATE TABLE IF NOT EXISTS gps_config(id INTEGER PRIMARY KEY CHECK(id=1), payload TEXT NOT NULL)")
                row = db.execute("SELECT payload FROM gps_config WHERE id=1").fetchone()
            self.config = GPSConfig.model_validate_json(row[0]) if row else GPSConfig(
                control_room=os.getenv("PV_EDGE_MANAGER_GPS_CONTROL_ROOM_IP", "100.120.132.11"))
            self.start()
        except Exception:
            logger.exception("GPS configuration unavailable")

    def snapshot(self):
        with self.lock:
            if self.config is None:
                raise RuntimeError("Configurazione GPS non disponibile")
            return dict(config=self.config.model_dump(), edge_ip=os.getenv("PV_EDGE_MANAGER_GPS_IP") or None,
                        running=bool(self.thread and self.thread.is_alive()), error=self.error)

    def update(self, config):
        with self.lock:
            with get_connection() as db:
                db.execute("INSERT OR REPLACE INTO gps_config VALUES(1,?)", (config.model_dump_json(),))
            self.stop()
            self.config = config
            self.start()
            return self.snapshot()

    def test(self):
        with self.lock:
            config = self.config
            if config is None or not config.enabled:
                raise RuntimeError("Abilitare il GPS prima della prova")
        return position((config.ip, config.port), self.gps_lock)

    def start(self):
        ip = os.getenv("PV_EDGE_MANAGER_GPS_IP")
        self.error = None
        if not ip or self.server is not None or not self.config or not self.config.enabled:
            return
        try:
            tailnet_ip(ip)
            server = Bridge(("0.0.0.0", 5000), self.config.control_room)
            server.antenna = (self.config.ip, self.config.port)
            server.gps_lock = self.gps_lock
            thread = threading.Thread(target=server.serve_forever, name="gps-bridge", daemon=True)
            try:
                thread.start()
            except RuntimeError:
                server.server_close()
                raise
            self.server, self.thread = server, thread
        except (ValueError, OSError, RuntimeError):
            self.error = "Verificare IP Tailscale e disponibilità della porta 5000."
            logger.exception("GPS listener unavailable")

    def stop(self):
        with self.lock:
            if self.server is not None:
                self.server.control_room = None
                self.server.shutdown()
                self.server.server_close()
                self.thread.join()
                self.server = self.thread = None


gps_bridge = GPSBridge()
