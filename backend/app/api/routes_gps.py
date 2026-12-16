"""Local operator settings and explicit, uncached GNSS diagnostics."""
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app.services.gps_bridge import GPSConfig, gps_bridge


def local_ui(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    if request.headers.get("sec-fetch-site") in ("cross-site", "same-site"):
        raise HTTPException(403, "Richiesta da un’altra origine")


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


@router.post("/test")
def gps_test():
    try:
        status, text = gps_bridge.test()
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from None
    if status != 200:
        raise HTTPException(504, text, headers={"Cache-Control": "no-store"})
    lat, lon = text.split(", ")
    return {"latitude": lat, "longitude": lon}
