"""Local-only notification administration. Session tokens never enter the database."""
import hashlib
import hmac
import os
import secrets
from datetime import datetime, UTC
from threading import Lock
from time import monotonic

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app.database import get_connection
from app.services.notification_center import center
from app.services.notification_rules import Preferences, RULES, VERIFICATION, monitor, device_service
from app.services.notification_store import preferences, save

sessions = {}
guard = Lock()
attempts = []
override = os.getenv("PV_EDGE_MANAGER_NOTIFICATION_ADMIN")


def check(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Origine non consentita.")
    if not center.ready:
        raise HTTPException(503, "Centro notifiche non disponibile.")


def authorized(request: Request):
    token = request.headers.get("authorization", "").removeprefix("Bearer ")
    with guard:
        if sessions.get(token, 0) <= monotonic():
            raise HTTPException(401, "Sessione scaduta. Riaprire il centro notifiche.")
    return token


router = APIRouter(prefix="/api/notifications", dependencies=[Depends(check)])
admin = [Depends(authorized)]


@router.get("/access")
def access():
    with get_connection() as db:
        return {"setup": not (override or preferences(db)[0]["owner"])}


def digest(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 600000).hex()


@router.post("/session")
def login(payload: dict):
    password = payload.get("password")
    if not isinstance(password, str) or not 1 <= len(password) <= 256:
        raise HTTPException(400, "Password non valida.")
    with guard, get_connection() as db:
        now = monotonic()
        attempts[:] = [at for at in attempts if now - at < 60]
        if len(attempts) >= 6:
            raise HTTPException(429, "Troppi tentativi. Attendere un minuto.")
        attempts.append(now)
        owner = preferences(db)[0]["owner"]
        if override:
            valid = hmac.compare_digest(password.encode(), override.encode())
        elif owner:
            salt, expected = owner.split(":")
            valid = hmac.compare_digest(digest(password, salt), expected)
        else:
            if payload.get("setup") is not True or len(password.strip()) < 12:
                raise HTTPException(400, "Creare una password di almeno 12 caratteri.")
            salt = secrets.token_hex(16)
            valid = db.execute("UPDATE nc_settings SET owner=? WHERE owner IS NULL",
                               (salt + ":" + digest(password, salt),)).rowcount == 1
        if not valid:
            raise HTTPException(401, "Accesso negato.")
        attempts.clear()
        for key in list(sessions):
            if sessions[key] <= now:
                del sessions[key]
        token = secrets.token_urlsafe(32)
        sessions[token] = now + 1800
        return {"token": token}


@router.delete("/session")
def logout(token=Depends(authorized)):
    with guard:
        sessions.pop(token, None)
    return {"ok": True}


@router.get("/config", dependencies=admin)
def configuration():
    with get_connection() as db:
        row, cfg = preferences(db)
    snapshot = monitor.snapshot()
    source = snapshot["device_id"] if snapshot["enabled"] else None
    return dict(config=cfg.model_dump(), revision=row["revision"], has_password=bool(row["secret"]),
                rules=RULES, verification=sorted(VERIFICATION), source=source,
                devices=[dict(id=d.device_id, name=d.name) for d in device_service.list_devices()])


@router.put("/config", dependencies=admin)
def update(payload: dict):
    password = payload.get("password", "")
    if not isinstance(password, str) or len(password) > 1024:
        raise HTTPException(400, "Password SMTP non valida.")
    try:
        cfg = Preferences.model_validate(payload.get("config"))
    except ValueError:
        raise HTTPException(422, "Controllare indirizzi, parametri SMTP, regole e orari.")
    snapshot = monitor.snapshot()
    if cfg.validated and (not snapshot["enabled"] or snapshot["device_id"] != cfg.validated_source):
        raise HTTPException(409, "Sorgente CCI cambiata. Riaprire e verificare i segnali.")
    try:
        with center.lock:
            save(cfg, payload.get("revision"), password, payload.get("clear_password") is True, datetime.now(UTC))
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None
    return configuration()


@router.post("/test", dependencies=admin)
def test_mail(payload: dict):
    try:
        center.test(payload.get("revision"))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    return {"queued": True}


@router.get("/status", dependencies=admin)
def status():
    with center.lock, get_connection() as db:
        journal = center.journal
        opened = [dict(r, unknown=(r["rule"], r["device"]) in journal.unknown)
                  for r in db.execute("SELECT * FROM nc_open ORDER BY started DESC")]
        events = []
        for row in db.execute("SELECT * FROM nc_events ORDER BY sequence DESC LIMIT 100"):
            delivery = db.execute("""SELECT state,error,COUNT(*) AS n FROM nc_delivery
                             WHERE event_id=? GROUP BY state,error""", (row["event_id"],))
            events.append(dict(row, delivery=[dict(d) for d in delivery]))
        pending = db.execute("SELECT COUNT(*) FROM nc_delivery WHERE state='pending'").fetchone()[0]
        return dict(open=opened, events=events, sleeping=journal.sleeping, pending=pending, error=center.error)
