"""One FC06 per RS Datalogger, never an addressed fallback to individual units."""
from dataclasses import replace
from math import isfinite

from pymodbus.client import ModbusTcpClient

from app.catalog.riello_catalog import BRAND, MODEL, DRIVER
from app.services import riello_service

REGISTER = 0x3005


def send(host, port, percent, still_current):
    client = ModbusTcpClient(host, port=port, timeout=3, retries=0)
    try:
        if not client.connect():
            raise ConnectionError(f"RS Datalogger {host}:{port} non raggiungibile")
        if not still_current():
            raise ValueError("Setpoint sostituito o revocato")
        reply = client.write_register(REGISTER, percent, device_id=0)
        if (reply.isError() or reply.function_code != 6 or reply.dev_id != 0
                or reply.address != REGISTER or reply.registers != [percent]):
            raise OSError("Eco FC06 Riello non confermato")
    finally:
        client.close()


def dispatch(service, devices, targets, previous, state, current):
    groups = {}
    for d in devices:
        if (getattr(d, "brand", None), getattr(d, "model", None)) == (BRAND, MODEL) and d.protocol == "modbus_tcp":
            groups.setdefault(d.connection_settings.get("host"), []).append(d)
    results = {}
    for host, group in groups.items():
        percent = state.active_power_limit_percent
        stamp = state.updated_at
        last = [previous.get(d.device_id) for d in group]
        backoff = dict(device_id=group[0].device_id, desired_percent=percent, desired_updated_at=stamp)
        waiting = service._remaining_command_retry_backoff(**backoff)
        if all(x and x.desired_updated_at == stamp and x.desired_percent == percent
               and (waiting or x.last_dispatch_outcome == "ok") for x in last):
            for d, control in zip(group, last):
                results[d.device_id] = control, service._build_dispatch_result(control)
            continue
        error = None
        try:
            if not isfinite(percent) or not 0 <= percent <= 100:
                raise ValueError("Limite Riello fuori intervallo")
            value = int(percent + 0.5)
            settings = [d.connection_settings for d in group]
            ports = {int(s["port"]) for s in settings}
            if len(ports) != 1 or any(s.get("riello_group_size") != len(group) for s in settings):
                raise ValueError("Configurazione gruppo RS Datalogger incompleta")
            if any(targets[d.device_id].eligibility != "eligible" or
                   targets[d.device_id].command_point.protocol_meta.get("driver") != DRIVER
                   for d in group):
                raise ValueError("Gruppo Riello non abilitato")
            expected = {int(s["unit_id"]): s["riello_serial"] for s in settings}
            if len(expected) != len(group) or len(set(expected.values())) != len(group):
                raise ValueError("Identita Riello duplicate")
            riello_service.check_group(host, expected)
            def active():
                latest = current()
                return (latest.updated_at == stamp and latest.active_power_limit_percent == percent
                        and latest.updated_source == state.updated_source)
            send(host, ports.pop(), value, active)
            service._clear_command_retry_backoff(group[0].device_id)
        except Exception as exc:
            error = str(exc) or type(exc).__name__
            service._record_command_retry_backoff(**backoff, protocol="modbus_tcp",
                                                  error_message=error, diagnostics={"broadcast": True})
        when = service._utc_now()
        for d in group:
            control = replace(service._build_idle_control_state(d),
                desired_percent=percent, desired_updated_at=stamp, desired_source=state.updated_source,
                desired_source_priority=state.effective_source_priority,
                control_state="error" if error else "aligned",
                last_sent_percent=None if error else value, last_applied_percent=None,
                telemetry_confirmed=False, last_command="active_power_limit",
                last_resolved_value=None if error else value, last_resolved_unit="%",
                last_dispatch_outcome="error" if error else "ok", last_dispatch_at=when,
                last_error=error, note=error or "Eco del logger ricevuto. Potenza fisica non confermata.")
            results[d.device_id] = control, service._build_dispatch_result(
                control, diagnostics={"broadcast": True, "broadcast_candidate_count": len(group),
                                      "physical_execution_confirmed": False, "driver": DRIVER})
    return results
