"""PV Guardian on-demand GPSD bridge. Runs inside the backend process."""
import ipaddress
import json
import os
import socket
import logging
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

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
            status, body = position(self.server.antenna, self.server.gps_lock)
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


class GPSBridge:
    """One listener per Edge backend. Docker publishes only on the host tailnet IP."""

    def __init__(self):
        self.server = None
        self.thread = None

    def start(self):
        ip = os.getenv("PV_EDGE_MANAGER_GPS_IP")
        if not ip or self.server is not None:
            return
        try:
            tailnet_ip(ip)
            peer = tailnet_ip(os.getenv("PV_EDGE_MANAGER_GPS_CONTROL_ROOM_IP", "100.120.132.11"))
            if peer == ip:
                raise ValueError("Control Room and Edge must use different addresses")
            server = Bridge(("0.0.0.0", 5000), peer)
            thread = threading.Thread(target=server.serve_forever, name="gps-bridge", daemon=True)
            try:
                thread.start()
            except RuntimeError:
                server.server_close()
                raise
            self.server, self.thread = server, thread
        except (ValueError, OSError, RuntimeError):
            logger.exception("GPS bridge unavailable. Check Tailscale addresses and port 5000.")

    def stop(self):
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.thread.join()
            self.server = self.thread = None


gps_bridge = GPSBridge()
