"""Read-only SE100K profile, verified against SunSpec common 1/65 and inverter 103/50."""
from dataclasses import replace

from app.models.inverter_model import InverterModel, InverterPoint

POWER_DRIVER = "solaredge_dynamic_power"
POWER_MODEL = "SE100K Synergy (SunSpec, controllo potenza)"

MODEL = "SE100K Synergy (SunSpec, lettura)"


def build_solaredge_models():
    points = []

    def add(key, address, datatype="int16", length=1, *, sf=None, unit="", scale=1, summary=None, visible=True):
        meta = {"section": "SolarEdge SunSpec"}
        if summary:
            meta["summary_metric"] = summary
        if key == "status":
            meta["enum_map"] = {1: "Off", 2: "Standby", 3: "Avvio", 4: "MPPT", 5: "Limitazione", 6: "Arresto", 7: "Standby", 8: "Fault"}
        if datatype in {"int16", "uint16", "uint32"}:
            meta["raw_invalid_values"] = [-32768] if datatype == "int16" else [65535] if datatype == "uint16" else [4294967295]
        points.append(InverterPoint(key=key, label=key.replace("_", " "), kind="telemetry", register_type="holding",
            address=address, length=length, datatype=datatype, scale=scale, unit=unit, visible=visible,
            scale_factor_key=sf, protocol_meta=meta))

    for key, address, length in [("manufacturer", 40004, 16), ("detected_model", 40020, 16), ("serial_number", 40052, 16)]:
        add(key, address, "ascii_string", length, visible=False)
    for key, address in [("power_sf", 40084), ("energy_sf", 40095), ("frequency_sf", 40086), ("temperature_sf", 40106)]:
        add(key, address, visible=False)
    add("active_power_kw", 40083, sf="power_sf", scale=.001, unit="kW", summary="power_kw")
    add("total_energy_kwh", 40093, "uint32", 2, sf="energy_sf", scale=.001, unit="kWh", summary="total_energy_kwh")
    add("frequency_hz", 40085, "uint16", sf="frequency_sf", unit="Hz")
    add("temperature_c", 40103, sf="temperature_sf", unit="C", summary="temperature_c")
    add("status", 40107, "uint16", summary="status")
    legacy = InverterModel(brand="SolarEdge", model=MODEL, protocol="modbus_tcp", transport="tcp",
        defaults={"port": 1502, "unit_id": 1, "timeout_seconds": 3, "retries": 0,
            "poll_interval_seconds": 15, "heartbeat_interval_seconds": 5,
            "max_registers_per_request": 60, "test_register": 40000, "test_count": 2, "test_function": "holding"},
        features=["SunSpec Modbus TCP", "Telemetria in sola lettura", "Un endpoint per Synergy Manager"],
        telemetry_points=points, command_points=[],
        catalog_meta={"series": "SE100K Synergy", "field_tested": True,
            "verification_status": "telemetry_field_verified", "last_reviewed_at": "2026-12-04",
            "source_document": "SolarEdge Inverters - SunSpec Logging", "source_version": "3.3",
            "notes": "Identita e telemetria verificate su due SE100K-RW00IBNC4. Nessun comando di potenza supportato o collaudato."})
    features = ["SunSpec Modbus TCP", "Limite potenza attiva 0..100% con rilettura"]
    telemetry = legacy.telemetry_points + [
        InverterPoint(key="active_power_limit", label="Limite potenza attiva", kind="telemetry", register_type="holding", address=0xF001, length=1, datatype="uint16", unit="%", protocol_meta={"readback_required_values": {"advanced_power_control": 1, "reactive_power_mode": 4}, "raw_invalid_values": [65535]}),
        InverterPoint(key="advanced_power_control", label="Controllo avanzato", kind="telemetry", register_type="holding", address=0xF142, length=2, datatype="uint32_swapped", visible=False),
        InverterPoint(key="reactive_power_mode", label="Modalita controllo", kind="telemetry", register_type="holding", address=0xF104, length=2, datatype="uint32_swapped", visible=False),
    ]
    commands = [InverterPoint(key="active_power_limit", label="Limite potenza attiva", kind="command", register_type="holding", address=0xF001, length=1, datatype="uint16", unit="%", writable=True, protocol_meta={"driver": POWER_DRIVER, "min_value": 0, "max_value": 100, "step": 1, "broadcast_supported": False})]
    metadata = {**legacy.catalog_meta, "verification_status": "register_readback_verified", "last_reviewed_at": "2026-12-06", "source_document": "SolarEdge Power Control Open Protocol v1.3, pages 3-4", "notes": "Richiede commissioning AdvancedPwrControlEn=1 e ReactivePwrConfig=4. Scrittura indirizzata senza retry e conferma F001; la rilettura non prova la potenza fisica."}
    return [legacy, replace(legacy, model=POWER_MODEL, features=features, telemetry_points=telemetry, command_points=commands, catalog_meta=metadata)]

