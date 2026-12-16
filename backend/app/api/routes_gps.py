"""On-demand GNSS API and local operator settings."""
import sqlite3
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app.services.gps_bridge import GPSConfig, gps_bridge


def local_ui(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    if request.headers.get("sec-fetch-site") in ("cross-site", "same-site"):
        raise HTTPException(403, "Richiesta da unâ€™altra origine")


router = APIRouter(prefix="/api/gps", dependencies=[Depends(local_ui)])


@router.get("/config")
def gps_config():
    try:
        return gps_bridge.snapshot()
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from None


@router.put("/config")
def save_config(config: GPSConfig):
    try:
        return gps_bridge.update(config)
    except sqlite3.Error:
        raise HTTPException(503, "Salvataggio GPS non riuscito") from None


def read_coordinates():
    status, text = gps_bridge.acquire()
    if status != 200:
        raise HTTPException(status, text, headers={"Cache-Control": "no-store"})
    return text.split(", ")


@router.post("/test")
def gps_test():
    lat, lon = read_coordinates()
    return {"latitude": lat, "longitude": lon}


@router.get("/position")
def gps_position():
    lat, lon = read_coordinates()
    return {
        "latitude": float(lat),
        "longitude": float(lon),
        "status": "ok",
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }
