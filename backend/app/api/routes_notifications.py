"""Notification settings share the Edge access boundary."""
from datetime import datetime, UTC

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app.database import get_connection
from app.services.notification_center import center
from app.services.notification_rules import Preferences, RULES, VERIFICATION, monitor, device_service
from app.services.notification_store import preferences, save


def check(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Origine non consentita.")
    if not center.ready:
        raise HTTPException(503, "Centro notifiche non disponibile.")


router = APIRouter(prefix="/api/notifications", dependencies=[Depends(check)])


@router.get("/config")
def configuration():
    with get_connection() as db:
        row, cfg = preferences(db)
    snapshot = monitor.snapshot()
    source = snapshot["device_id"] if snapshot["enabled"] else None
    return dict(config=cfg.model_dump(), revision=row["revision"], has_password=bool(row["secret"]),
                rules=RULES, verification=sorted(VERIFICATION), source=source,
                devices=[dict(id=d.device_id, name=d.name) for d in device_service.list_devices()])


@router.put("/config")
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


@router.post("/test")
def test_mail(payload: dict):
    try:
        center.test(payload.get("revision"))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    return {"queued": True}


@router.get("/status")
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
