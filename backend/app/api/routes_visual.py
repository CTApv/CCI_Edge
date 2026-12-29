"""Read-only engineering and SCADA views. No calls to field drivers."""
from datetime import datetime, timezone
from pathlib import Path
import logging
import os
import secrets
import shutil
import time

from fastapi import APIRouter, Depends, Header, HTTPException, Query

from app.api.routes_dashboard import get_dashboard_summary, get_dashboard_power_history
from app.api.routes_device_overview import cached_overviews
from app.services.device_service import device_service
from app.services.modbus_tcp_slave_service import modbus_tcp_slave_service
from app.api.routes_fleet_control import get_fleet_control_status
from app.services.inverter_profile_resolver import inverter_profile_resolver

log = logging.getLogger("pv_edge_manager.visual")


def authorize(scope: str, authorization: str | None):
    token = os.environ.get("PV_" + scope + "_TOKEN", "").strip()
    if len(token) < 32:
        raise HTTPException(503, f"Configurare PV_{scope}_TOKEN sul gateway (minimo 32 caratteri).")
    if not secrets.compare_digest((authorization or "").encode(), ("Bearer " + token).encode()):
        raise HTTPException(401, "Credenziale non valida.")


def visual_access(authorization: str | None = Header(None)):
    authorize("VISUAL", authorization)


def scada_access(authorization: str | None = Header(None)):
    authorize("SCADA", authorization)


visual = APIRouter(prefix="/api/visual", dependencies=[Depends(visual_access)])
scada = APIRouter(prefix="/api/v1/scada", dependencies=[Depends(scada_access)])


@visual.get("/session")
def session():
    log.info("Pro Visual: accesso tecnico in lettura")
    return {"read_only": True, "scada": len(os.getenv("PV_SCADA_TOKEN", "").strip()) >= 32}


@visual.get("/points/{device_id}")
def points(device_id: str):
    device = device_service.get_device(device_id)
    if not device:
        raise HTTPException(404, "Dispositivo assente")
    model = inverter_profile_resolver.resolve_for_device(device)
    return {p.key: {"address": p.address, "scale": p.scale, "type": p.datatype,
                    "register": p.register_type, "length": p.length}
            for p in model.telemetry_points} if model else {}


@visual.get("/cci")
def registers():
    return modbus_tcp_slave_service.visual_snapshot()


@visual.get("/resources")
def resources():
    disk = shutil.disk_usage("/var/lib/pv-edge-manager" if Path("/var/lib/pv-edge-manager").is_dir() else ".")
    result = {"disk_free": disk.free, "disk_total": disk.total,
              "cpu_time": time.process_time(), "clock": time.monotonic(),
              "container": Path("/.dockerenv").exists()}
    try:
        mem = {p[0]: int(p[1]) for line in Path("/proc/meminfo").read_text().splitlines()
               if (p := line.split()) and len(p) > 1}
        result.update(ram_total=mem["MemTotal:"] * 1024, ram_free=mem["MemAvailable:"] * 1024)
    except (OSError, KeyError, ValueError):
        pass
    return result


@scada.get("/plant")
def plant():
    return get_dashboard_summary()


@scada.get("/devices")
def inventory():
    return [d.model_dump(include={"device_id", "name", "brand", "model", "status"})
            for d in device_service.list_devices()]


def readings(device_id=None):
    rows = cached_overviews()
    if device_id is not None and device_id not in rows:
        raise HTTPException(404, "Dispositivo assente")
    return {"generated_at": datetime.now(timezone.utc), "devices": [
        {"id": key, "name": o.device.name, "state": o.diagnostics.communication_state,
         "freshness": o.diagnostics.data_freshness, "sample_at": o.diagnostics.last_valid_data_at,
         "tags": {p.key: {"value": p.value if p.quality == "valid" and
                          o.diagnostics.data_freshness == "fresh" and
                          o.diagnostics.communication_state == "online" else None,
                          "unit": p.unit, "quality": p.quality if o.diagnostics.data_freshness == "fresh"
                          and o.diagnostics.communication_state == "online" else "unavailable"}
                  for p in o.telemetry}}
        for key, o in rows.items() if device_id is None or key == device_id]}


@scada.get("/live")
def live():
    return readings()


@scada.get("/devices/{device_id}/live")
def single(device_id: str):
    return readings(device_id)


@scada.get("/tags")
def tags():
    return {key: [{"key": p.key, "label": p.label, "unit": p.unit} for p in o.telemetry]
            for key, o in cached_overviews().items()}


@scada.get("/history")
def history(start: datetime | None = None, end: datetime | None = None,
            max_points: int = Query(240, ge=32, le=900)):
    return get_dashboard_power_history(False, start.isoformat() if start else None,
                                       end.isoformat() if end else None, max_points)


@scada.get("/control")
def control():
    return get_fleet_control_status().model_dump(include={
        "active_power_limit_percent", "updated_at", "updated_source", "device_summary"})


@scada.get("/alarms")
def alarms():
    return {"active_alarms": get_dashboard_summary().active_alarms,
            "communication_issues": [d.device_id for d in device_service.list_devices()
                                     if d.status != "online"]}
