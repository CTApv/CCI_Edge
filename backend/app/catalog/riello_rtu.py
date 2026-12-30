from app.catalog.riello_catalog import BRAND, MODEL
from app.models.inverter_model import InverterModel, InverterPoint

DRIVER = "riello_sirio_es_rtu"
LIMIT = 0x3005


def build_riello_rtu():
    fields = [
        ("serial_number", "Matricola", 0x1A10, "string", 8, "", 1),
        ("active_power_kw", "Potenza attiva", 0x1037, "int32", 2, "kW", .0001),
        ("daily_energy_kwh", "Energia oggi", 0x1027, "uint32", 2, "kWh", .001),
        ("total_energy_kwh", "Energia totale", 0x1021, "uint32", 2, "kWh", 1),
        ("temperature", "Temperatura", 0x101C, "int16", 1, "°C", 1),
        ("operating_state", "Stato", 0x101D, "uint16", 1, "", 1),
        ("ac_frequency", "Frequenza", 0x1005, "uint16", 1, "Hz", .01),
        ("active_power_limit", "Limite attivo", LIMIT, "uint16", 1, "%", 1),
    ]
    for i in range(3):
        fields.extend([
            (f"ac_voltage_l{i+1}", f"Tensione L{i+1}", 0x1001+5*i, "uint16", 1, "V", .1),
            (f"ac_current_l{i+1}", f"Corrente L{i+1}", 0x1002+5*i, "uint16", 1, "A", .01),
            (f"error_code_{i+1}", f"Codice errore {i+1}", 0x101E+i, "uint16", 1, "", 1),
        ])
    return InverterModel(
        brand=BRAND, model=MODEL, protocol="modbus_rtu", transport="serial",
        defaults=dict(baud_rate=9600, byte_size=8, parity="N", stop_bits=1, slave_id=1,
                      retries=0, timeout_seconds=1, poll_interval_seconds=15,
                      heartbeat_interval_seconds=15, test_function="holding", test_register=0x1A10, test_count=8),
        features=["RS485 diretto", "Limite di potenza individuale con rilettura"],
        telemetry_points=[InverterPoint(k, label, "telemetry", "holding", address, size, dtype,
                                        scale=scale, unit=unit, protocol_meta={"driver": DRIVER})
                          for k, label, address, dtype, size, unit, scale in fields],
        command_points=[InverterPoint("active_power_limit", "Limite potenza attiva", "command",
            "holding", LIMIT, 1, "uint16", unit="%", writable=True,
            protocol_meta=dict(driver=DRIVER, min_value=0, max_value=100, step=1,
                               addressed_percent=True, broadcast_supported=False))],
        catalog_meta=dict(series="SIRIO ES", field_tested=True, source_document="Riello Solartech 385/2025 p.3",
                          notes="FC06 indirizzata con rilettura. Test reale 10% e ripristino 100% su un inverter."))
