"""Only request a port change. The backend never gets access to the Docker socket."""
import json
from pathlib import Path
import socket

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from app.config import settings

router = APIRouter(prefix="/api/fleet-control", tags=["fleet-control"])
CONTROL = Path("/run/pv-guardian-cci/control.sock")


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid")
    port: int = Field(strict=True, ge=502, le=65535)
    expected: str = Field(max_length=80)
    key: SecretStr = Field(min_length=1, max_length=128)


def exchange(request):
    if not settings.slave_docker_managed or not CONTROL.is_socket():
        raise HTTPException(503, "Gestore porta non disponibile sul gateway.")
    try:
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(4)
            client.connect(str(CONTROL))
            client.sendall(json.dumps(request).encode() + b"\n")
            with client.makefile("rb") as stream:
                result = json.loads(stream.readline(2048))
    except (OSError, ValueError):
        raise HTTPException(503, "Gestore porta occupato o non disponibile.") from None
    if "error" in result:
        raise HTTPException(409, result["error"])
    return result


@router.get("/docker-cci-port")
def port_status():
    if not settings.slave_docker_managed or not CONTROL.is_socket():
        return {"stage": "unavailable"}
    return exchange({"op": "status"})


@router.post("/docker-cci-port", status_code=202)
def change_port(payload: Change):
    if payload.port != 502 and (payload.port < 1024 or payload.port == 8000):
        raise HTTPException(422, "Usare 502 o una porta da 1024 a 65535 diversa da 8000.")
    if not settings.slave_docker_bind or payload.expected != settings.slave_docker_bind:
        raise HTTPException(409, "Configurazione Docker cambiata. Aggiornare la pagina.")
    return exchange({"op": "change", "port": payload.port, "expected": payload.expected,
                     "key": payload.key.get_secret_value()})
