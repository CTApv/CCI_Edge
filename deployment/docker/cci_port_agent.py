"""Linux host service for a single Compose installation. Never pass Docker's socket to the app."""
import contextlib
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import socket
import struct
import subprocess
import tempfile
import time
import threading
import urllib.request

from cci_endpoint import verify

ENV = Path("/etc/pv-edge-manager/compose.env")
BASE = Path("/opt/pv-edge-manager-docker")
RUNTIME = Path("/run/pv-guardian-cci")
STATE = ENV.with_name("cci-port-state.json")
TOKEN = ENV.with_name("cci-port.token")
PREFIX = "PV_EDGE_MANAGER_MODBUS_TCP_SLAVE_"
LOCK = BASE / ".deploy.lock"


def atomic(path, content):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(content)
        tmp.flush()
        os.fsync(tmp.fileno())
    try:
        if path.exists():
            st = path.stat()
            os.chmod(tmp.name, st.st_mode & 0o777)
            if hasattr(os, "chown"):
                os.chown(tmp.name, st.st_uid, st.st_gid)
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def state(stage, port, message):
    atomic(STATE, json.dumps(dict(stage=stage, port=port, message=message, at=time.time())).encode())


def updated(content, bind, port):
    if type(port) is not int or (port != 502 and not 1024 <= port <= 65535) or port == 8000:
        raise ValueError("Porta non consentita")
    ip, sep, old = bind.rpartition(":")
    if ip:
        ipaddress.ip_address(ip.strip("[]"))
    if not old.isdecimal():
        raise ValueError("Bind non valido")
    values = {"PORT": str(port), "BIND": ip + sep + str(port), "EXPLICIT": "1"}
    lines = content.decode().splitlines()
    for key, value in values.items():
        name = PREFIX + key
        lines = [line for line in lines if not re.match(r"^\s*(?:export\s+)?" + name + r"\s*=", line)]
        lines.append(name + "=" + value)
    return ("\n".join(lines) + "\n").encode()


def run(*args):
    return subprocess.run(args, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          timeout=100, text=True).stdout.strip()


def compose(*args):
    return run("docker", "compose", "--env-file", str(ENV), "-f",
               str(BASE / "current" / "docker-compose.yml"), *args)


def published():
    cid = compose("ps", "-q", "backend")
    return json.loads(run("docker", "inspect", "-f", "{{json .NetworkSettings.Ports}}", cid))


def target(bind):
    ip, _, port = bind.rpartition(":")
    host = ip.strip("[]")
    return {"": "127.0.0.1", "0.0.0.0": "127.0.0.1", "::": "::1"}.get(host, host), int(port)


def check_modbus(bind, unit):
    # FC04, plant power. No writes or reads of the CCI command registers.
    with socket.create_connection(target(bind), timeout=3) as client:
        client.sendall(struct.pack(">HHHBBHH", 1, 0, 6, unit, 4, 0, 1))
        with client.makefile("rb") as stream:
            reply = stream.read(11)
        if len(reply) != 11 or reply[:9] != struct.pack(">HHHBBB", 1, 0, 5, unit, 4, 2):
            raise ValueError("Risposta FC04 non valida")


def config():
    result = json.loads(compose("config", "--format", "json"))["services"]
    api = next(p for p in result["backend"]["ports"] if p["target"] == 8000)
    host = api.get("host_ip") or "127.0.0.1"
    if host in ("0.0.0.0", "::"):
        host = "127.0.0.1" if host == "0.0.0.0" else "::1"
    if ":" in host:
        host = "[" + host + "]"
    return "http://" + host + ":" + str(api["published"]) + "/api/fleet-control/status"


def inspect_slave(url):
    with urllib.request.urlopen(url, timeout=5) as response:
        return json.load(response)["modbus_tcp_slave"]


def recreate(url, port, bind):
    compose("up", "-d", "--no-build", "--pull", "never", "--no-deps", "--force-recreate", "backend")
    ports = published()
    for _ in range(40):
        try:
            slave = inspect_slave(url)
            verify(slave, ports)
            if slave["port"] != port or slave["docker_bind"] != bind:
                raise ValueError("Endpoint inatteso")
            if slave["enabled"]:
                check_modbus(bind, slave["unit_id"])
            return slave["enabled"]
        except (OSError, ValueError, KeyError):
            time.sleep(2)
    raise RuntimeError("Verifica CCI fallita")


def change(port, expected):
    original = ENV.read_bytes()
    url = config()
    slave = inspect_slave(url)
    old = slave["docker_bind"]
    if old != expected:
        raise ValueError("Configurazione modificata, aggiornare la pagina")
    verify(slave, published())
    new = updated(original, old, port)
    host, current = target(old)
    if current == port:
        raise ValueError("Porta invariata")
    ip, sep, _ = old.rpartition(":")
    bind = ip + sep + str(port)
    address = ip.strip("[]") or "0.0.0.0"
    with socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET) as probe:
        probe.bind((address, port))
    backup = ENV.with_name("compose.env.cci-backup")
    atomic(backup, original)
    state("applying", port, "Ricreazione backend e verifica Docker in corso")
    try:
        atomic(ENV, new)
        compose("config", "--quiet")
        enabled = recreate(url, port, bind)
    except Exception:
        atomic(ENV, original)
        try:
            recreate(url, slave["port"], old)
            state("rollback", port, "Cambio fallito. Ripristinata e verificata la porta precedente.")
        except Exception:
            state("error", port, "Configurazione ripristinata. Verificare il backend sul gateway.")
        return
    state("done", port, "Porta pubblicata e risposta Modbus FC04 verificata." if enabled else
          "Porta pubblicata. Slave disabilitato, verifica Modbus sospesa.")


def send(client, data):
    client.sendall(json.dumps(data).encode()+b"\n")


def handle(client):
    client.settimeout(3)
    with client.makefile("rb") as stream:
        request = json.loads(stream.readline(2048))
    if request == {"op": "status"}:
        send(client, json.loads(STATE.read_bytes()) if STATE.exists() else {"stage": "idle"})
        return
    if not isinstance(request, dict) or request.get("op") != "change":
        return
    key = TOKEN.read_bytes().strip()
    if len(key) < 32 or not secrets.compare_digest(str(request.get("key", "")).encode(), key):
        send(client, {"error": "Codice tecnico non valido"})
        return
    port = request.get("port")
    if type(port) is not int or not 1 <= port <= 65535:
        return
    import fcntl
    with LOCK.open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            send(client, {"error": "Aggiornamento in corso"})
            return
        send(client, {"stage": "applying", "port": port})
        state("applying", port, "Verifica porta richiesta")
        time.sleep(2)
        try:
            change(port, request.get("expected"))
        except OSError:
            state("error", port, "Porta occupata o servizio host non raggiungibile. Verificare il gateway.")
        except Exception:
            state("error", port, "Verifica configurazione fallita. Controllare Docker e Compose.")


def process(client):
    with client, contextlib.suppress(OSError, ValueError):
        handle(client)


def serve():
    os.umask(0o077)
    RUNTIME.mkdir(mode=0o700, exist_ok=True)
    if not TOKEN.exists():
        atomic(TOKEN, secrets.token_hex(24).encode()+b"\n")
    if STATE.is_file():
        last = json.loads(STATE.read_bytes())
        if last.get("stage") == "applying":
            state("error", last["port"], "Operazione interrotta. Verificare porta e backup sul gateway.")
    path = RUNTIME / "control.sock"
    path.unlink(missing_ok=True)
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(str(path))
        server.listen(4)
        while True:
            client, _ = server.accept()
            threading.Thread(target=process, args=(client,), daemon=True).start()


if __name__ == "__main__":
    serve()
