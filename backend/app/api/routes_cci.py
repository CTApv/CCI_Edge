import json
from threading import Lock

from fastapi import APIRouter, HTTPException, Query

from app.config import settings
from app.services.cci_monitor import monitor, read
from app.services.cci_profile import Config, INPUTS, REGISTERS
from app.services.power_history_service import power_history_service

router = APIRouter(prefix=f"{settings.api_prefix}/cci", tags=["CCI"])
test_lock = Lock()


@router.get("/config")
def config() -> Config:
    return monitor.config


@router.put("/config")
def save(payload: Config) -> Config:
    return monitor.save(payload)


@router.post("/test")
def probe(payload: Config):
    if not payload.ip:
        raise HTTPException(422, "IP obbligatorio")
    if not test_lock.acquire(blocking=False):
        raise HTTPException(409, "Test già in corso")
    try:
        return read(payload)
    finally:
        test_lock.release()


@router.get("/status")
def status():
    return dict(monitor.snapshot(), registers=REGISTERS, inputs=INPUTS)


@router.get("/history")
def history(limit: int = Query(180, ge=1, le=1440)):
    return [dict(json.loads(row["payload"]), at=row["at"])
            for row in power_history_service.cci_history(limit)]
