"""Operational SINVERT setpoints on an explicitly activated native channel."""
import math

from app.catalog.sinvert_s7_catalog import OPERATIONAL_MODEL
from app.services.sinvert_native_service import NativeBusyError, sinvert_native_service
from app.services.sinvert_s7_command_service import SinvertCommandResult


def write_operational_reference(device, point, value, *, dry_run=False):
    diagnostics = {
        "stub_mode": False, "reference_transport": "iso_on_tcp",
        "write_attempted": False, "write_accepted": False,
        "physical_execution_confirmed": False, "stage": "blocked",
    }
    try:
        if device.model != OPERATIONAL_MODEL or point.protocol_meta.get("driver") != "sinvert_s7_operational":
            raise ValueError("Profilo operativo SINVERT non valido.")
        if isinstance(value, bool) or not math.isfinite(value) or value < 0:
            raise ValueError("Setpoint non valido.")
        if point.key == "active_power_limit":
            if value > 100:
                raise ValueError("Il limite percentuale deve essere tra 0 e 100.")
            nominal = device.connection_settings.get("sinvert_nominal_power_kw", 0)
            if isinstance(nominal, bool) or not math.isfinite(float(nominal)) or float(nominal) <= 0:
                raise ValueError("Configurare la potenza nominale del container in kW.")
            reference_kw = value * float(nominal) / 100
        elif point.key == "active_power_limit_kw":
            reference_kw = value
        else:
            raise ValueError("Comando operativo SINVERT non valido.")
        diagnostics.update(requested_value=value, reference_kw=reference_kw)
        if not sinvert_native_service.status(device)["active"]:
            raise ValueError("Avviare la regolazione con il riferimento iniziale. Il riavvio del gateway richiede una nuova attivazione.")
        sinvert_native_service.submit_reference(device, reference_kw, dry_run=True)
        if dry_run:
            diagnostics["stage"] = "preflight_passed"
            return SinvertCommandResult(True, diagnostics)
        diagnostics["write_attempted"] = True
        status = sinvert_native_service.submit_reference(device, reference_kw)
        diagnostics.update(status.get("feedback", {}))
        diagnostics.update(write_accepted=True, stage="native_reference_confirmed",
                           continuous=True, raw_value=reference_kw)
        return SinvertCommandResult(True, diagnostics)
    except Exception as exc:
        if isinstance(exc, NativeBusyError):
            diagnostics["write_attempted"] = False
        diagnostics["stage"] = "uncertain" if diagnostics["write_attempted"] else "blocked"
        return SinvertCommandResult(False, diagnostics, str(exc))
