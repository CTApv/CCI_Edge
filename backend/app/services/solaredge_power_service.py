"""Addressed SolarEdge dynamic control, with no automatic commissioning changes."""
from dataclasses import dataclass
import math
from app.catalog.solaredge_catalog import POWER_DRIVER, POWER_MODEL
from app.services.connection_manager import connection_manager
from app.core.connection_settings import get_write_timeout_seconds

@dataclass(frozen=True)
class SolarEdgeResult:
    success: bool
    diagnostics: dict
    error: str | None = None

class SolarEdgePowerService:
    def write(self, device, point, value):
        diag = dict(stub_mode=False, driver=POWER_DRIVER, write_attempted=False,
                    write_accepted=False, readback_confirmed=False, physical_execution_confirmed=False)
        def fail(exc):
            diag['stage'] = 'uncertain' if diag['write_attempted'] else 'blocked'
            return SolarEdgeResult(False, diag, str(exc))
        try:
            if (device.brand != 'SolarEdge' or device.model != POWER_MODEL
                    or device.protocol != 'modbus_tcp' or device.transport != 'tcp'
                    or point.key != 'active_power_limit' or point.protocol_meta.get('driver') != POWER_DRIVER
                    or (point.address, point.length, point.datatype, point.scale, point.unit, point.register_type)
                       != (0xF001, 1, 'uint16', 1, '%', 'holding')):
                raise ValueError('Profilo SolarEdge di controllo potenza non valido.')
            if isinstance(value, bool) or not math.isfinite(value) or not 0 <= value <= 100 or value != int(value):
                raise ValueError('SolarEdge richiede una percentuale intera 0..100.')
            settings = device.connection_settings
            unit = int(settings.get('unit_id', 1))
            if not 1 <= unit <= 247:
                raise ValueError('Broadcast SolarEdge non supportato.')
            def operation(client):
                # Catch inside callback: connection recovery must never replay a write.
                try:
                    def read(address, count):
                        r = client.read_holding_registers(address, count=count, device_id=unit)
                        if r.isError() or len(r.registers) != count:
                            raise RuntimeError(f'Lettura SolarEdge rifiutata a {address:#x}.')
                        return list(r.registers)
                    identity = read(40004, 32)
                    text = b''.join(v.to_bytes(2, 'big') for v in identity).decode('ascii', errors='replace')
                    if 'SolarEdge' not in text[:32] or 'SE100K' not in text[32:]:
                        raise ValueError('Identita SolarEdge SE100K non confermata.')
                    if read(0xF142, 2) != [1, 0] or read(0xF104, 2) != [4, 0]:
                        raise ValueError('Commissioning richiesto: AdvancedPwrControlEn=1, ReactivePwrConfig=4 e commit.')
                    diag.update(requested_percent=value, register_start=0xF001, unit_id=unit)
                    diag['write_attempted'] = True
                    r = client.write_register(0xF001, int(value), device_id=unit)
                    if r.isError() or r.address != 0xF001 or r.registers != [int(value)]:
                        raise RuntimeError('Scrittura SolarEdge non confermata; verificare prima di ripetere.')
                    diag['write_accepted'] = True
                    observed = read(0xF001, 1)[0]
                    diag['observed_reference_pct'] = observed
                    if observed != int(value):
                        raise RuntimeError('Rilettura SolarEdge diversa dal setpoint richiesto.')
                    diag.update(readback_confirmed=True, stage='reference_confirmed')
                    return SolarEdgeResult(True, diag)
                except Exception as exc:
                    return fail(exc)
            return connection_manager.execute_modbus_tcp(str(settings['host']), int(settings.get('port', 502)),
                timeout=get_write_timeout_seconds(settings), retries=0, operation_kind='command', operation=operation)
        except Exception as exc:
            return fail(exc)

solaredge_power_service = SolarEdgePowerService()
