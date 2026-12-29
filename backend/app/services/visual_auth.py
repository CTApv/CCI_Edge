"""Local Pro Visual account, independent of OS users and SCADA credentials."""
from collections import deque
import hashlib
import json
import os
import secrets
import tempfile
import threading
import time

from fastapi import APIRouter, Header, HTTPException, Response
from pydantic import BaseModel, SecretStr

from app.config import settings

router = APIRouter(prefix="/api/visual/auth", tags=["visual-auth"])
IDLE = 30 * 60
ITERATIONS = 600_000
_sessions: dict[str, float] = {}
_attempts: deque[float] = deque()
_lock = threading.RLock()


def password_path():
    return settings.database_path.with_name("visual-auth.json")


def derive(password: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS).hex()


def save_password(password: str):
    salt = secrets.token_bytes(16)
    path = password_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"salt": salt.hex(), "digest": derive(password, salt)}
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as out:
        json.dump(data, out)
        out.flush()
        os.fsync(out.fileno())
    os.replace(out.name, path)
    _sessions.clear()


def verify(username: str, password: str):
    now = time.monotonic()
    while _attempts and now - _attempts[0] >= 60:
        _attempts.popleft()
    if len(_attempts) >= 5:
        raise HTTPException(429, "Troppi tentativi. Attendi un minuto.")
    try:
        data = json.loads(password_path().read_bytes())
        salt = bytes.fromhex(data["salt"])
        digest = bytes.fromhex(data["digest"])
    except (OSError, KeyError, TypeError, ValueError):
        raise HTTPException(503, "Configurare la password Pro Visual sul gateway.") from None
    if len(password) > 256 or not secrets.compare_digest(
        bytes.fromhex(derive(password, salt)), digest
    ) or username != "root":
        _attempts.append(now)
        raise HTTPException(401, "Utente o password non validi.")
    _attempts.clear()


def visual_access(authorization: str | None = Header(None)):
    key = (authorization or "").removeprefix("Bearer ")
    with _lock:
        if not authorization or not authorization.startswith("Bearer ") or (
            time.monotonic() - _sessions.get(key, float("-inf")) >= IDLE
        ):
            _sessions.pop(key, None)
            raise HTTPException(401, "Accesso richiesto o sessione scaduta.")
    return key


class Credentials(BaseModel):
    username: str
    password: SecretStr
    new_password: SecretStr | None = None


@router.post("/login")
def login(payload: Credentials, response: Response):
    response.headers["Cache-Control"] = "no-store"
    with _lock:
        password = payload.password.get_secret_value()
        verify(payload.username, password)
        if payload.new_password is not None:
            new = payload.new_password.get_secret_value()
            if new == password or not 10 <= len(new) <= 256 or not new.strip():
                raise HTTPException(400, "Usa una nuova password da 10 a 256 caratteri.")
            save_password(new)
        now = time.monotonic()
        for key in list(_sessions):
            if now - _sessions[key] >= IDLE:
                del _sessions[key]
        if len(_sessions) >= 32:
            del _sessions[min(_sessions, key=_sessions.get)]
        key = secrets.token_urlsafe(32)
        _sessions[key] = now
        return {"token": key, "scada": len(os.getenv("PV_SCADA_TOKEN", "").strip()) >= 32}


@router.post("/activity")
def activity(authorization: str | None = Header(None)):
    with _lock:
        _sessions[visual_access(authorization)] = time.monotonic()
    return {"ok": True}


@router.post("/logout")
def logout(authorization: str | None = Header(None)):
    with _lock:
        _sessions.pop(visual_access(authorization), None)
    return {"ok": True}


if __name__ == "__main__":
    from getpass import getpass
    new = getpass("Password Pro Visual per root: ")
    if not 10 <= len(new) <= 256 or not new.strip() or new != getpass("Conferma password: "):
        raise SystemExit("Password non valida o conferma diversa (10-256 caratteri).")
    save_password(new)
    print("Password salvata. Riavviare il backend per chiudere eventuali sessioni esistenti.")
