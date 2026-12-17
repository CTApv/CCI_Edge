"""On-demand CELLULINK WBM client. No redirects, no persisted sessions."""
import base64
import hashlib
import hmac
import http.client
import json
import os
import re
import secrets
import stat
import ssl
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

CLIENT = "PLCnext_WBM_rXePpC0YRYHRmL23"
CALLBACK = "/wbm/oauth_callback"


# GPSBridge serializes acquisitions. Never retry a rejected login in a loop.
_auth_retry_after = 0.0


class RouterError(Exception):
    """Only operator-safe messages, never include a response or credentials."""


def fetch(host, username, password, fingerprint, deadline):
    global _auth_retry_after
    if time.monotonic() < _auth_retry_after:
        raise RouterError("Accesso CELLULINK sospeso per 5 minuti dopo un errore di login")
    conn = http.client.HTTPSConnection(host, 443, context=ssl._create_unverified_context())

    def budget():
        left = deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError
        return left

    def request(path, form=None, token=None):
        if conn.sock is None:
            conn.timeout = budget()
            conn.connect()
            actual = hashlib.sha256(conn.sock.getpeercert(binary_form=True)).hexdigest()
            if not hmac.compare_digest(actual, fingerprint):
                raise RouterError("Certificato CELLULINK diverso da quello configurato")
        conn.sock.settimeout(budget())
        headers = {}
        if token:
            headers["Authorization"] = "Bearer " + token
        if form:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        conn.request("POST" if form else "GET", path, urlencode(form) if form else None, headers)
        res = conn.getresponse()
        data = res.read(65537)
        if len(data) > 65536:
            raise RouterError("Risposta CELLULINK troppo lunga")
        if res.status in (302, 303):
            url = urlsplit(res.getheader("Location", ""))
            return url.path, parse_qs(url.query)
        if res.status != 200:
            raise RouterError("CELLULINK HTTP " + str(res.status))
        return json.loads(data)

    try:
        state = secrets.token_urlsafe(24)
        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        path, params = request("/_auth_api/authorize?" + urlencode(dict(response_type="code",
            state=state, client_id=CLIENT, redirect_uri=CALLBACK, code_challenge_method="S256",
            code_challenge=challenge)))
        if path != "/pxc_auth/" or not params.get("state"):
            raise RouterError("Autorizzazione CELLULINK non disponibile")
        _auth_retry_after = time.monotonic() + 300
        path, params = request("/_auth_api/login", dict(username=username, password=password,
                                                       state=params["state"][0]))
        if path != CALLBACK or params.get("state") != [state] or not params.get("code"):
            raise RouterError("Accesso CELLULINK non riuscito")
        _auth_retry_after = 0.0
        session = request("/_auth_api/token", dict(grant_type="authorization_code",
            code=params["code"][0], client_id=CLIENT, redirect_uri=CALLBACK, code_verifier=verifier))
        result = request("/api/v1/gnss", token=session["access_token"])
        budget()
        return result
    finally:
        conn.close()

SECRET = Path("/var/lib/pv-edge-manager/cellulink-gnss.json")


def credentials(host):
    try:
        if SECRET.is_symlink():
            raise ValueError
        with SECRET.open(encoding="utf-8") as file:
            info = os.fstat(file.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077 or info.st_uid != 0:
                raise ValueError
            config = json.loads(file.read(8192))
        if config["ip"] != host or not re.fullmatch("[0-9a-f]{64}", config["sha256"]):
            raise ValueError
        if not all(isinstance(config[k], str) and config[k] for k in ("username", "password")):
            raise ValueError
        return config["username"], config["password"], config["sha256"]
    except (OSError, ValueError, KeyError, TypeError):
        raise RouterError("Verificare il file locale CELLULINK, i permessi e l'indirizzo IP") from None


def coordinates(data, max_age, now=None):
    if data["gnssStatus"] is not True or data["gnssMode"] not in ("2D", "3D"):
        raise RouterError("CELLULINK senza fix GNSS valido")
    stamp = datetime.fromisoformat(data["gnssDate"] + "T" + data["gnssTime"])
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    if abs(((now or datetime.now(timezone.utc)) - stamp).total_seconds()) > max_age:
        raise RouterError("Fix CELLULINK non recente. Verificare segnale e orologio.")
    values = []
    for key, limit, directions in (("gnssLatitude", 90, "NS"), ("gnssLongitude", 180, "EW")):
        field = data[key]
        degrees = field["decimalDegrees"]
        if type(degrees) not in (int, float) or not -limit <= degrees <= limit:
            raise RouterError("Coordinate CELLULINK non valide")
        direction = field["hemisphere"]
        if direction not in tuple(directions) or (degrees < 0 and direction == directions[0]):
            raise RouterError("Emisfero CELLULINK non valido")
        values.append(-abs(degrees) if direction == directions[1] else degrees)
    return f"{values[0]}, {values[1]}"


def read_position(host, deadline, max_age):
    try:
        data = fetch(host, *credentials(host), deadline)
        return 200, coordinates(data, max_age)
    except RouterError as exc:
        return 504, str(exc)
    except TimeoutError:
        return 504, "Tempo di attesa CELLULINK scaduto"
    except (OSError, http.client.HTTPException):
        return 504, "Connessione HTTPS al CELLULINK non riuscita"
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
        return 504, "Risposta GNSS o autenticazione CELLULINK non valida"
