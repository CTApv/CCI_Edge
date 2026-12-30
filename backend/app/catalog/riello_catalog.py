from app.models.inverter_model import InverterModel, InverterPoint

BRAND = "Riello Solar"
MODEL = "SIRIO ES 100"
DRIVER = "riello_rs_datalogger"


def build_riello():
    return InverterModel(
        brand=BRAND, model=MODEL, protocol="modbus_tcp", transport="tcp",
        defaults={"port": 502, "unit_id": 1, "timeout_seconds": 6, "retries": 0,
                  "poll_interval_seconds": 30, "heartbeat_interval_seconds": 30},
        features=["RS Datalogger HTTP :80", "Comando di gruppo Modbus TCP FC06", "RS485-1"],
        command_points=[InverterPoint(
            key="active_power_limit", label="Limite intero gruppo Riello", kind="command",
            register_type="holding", address=0x3005, length=1, datatype="uint16", unit="%",
            writable=True, protocol_meta={"driver": DRIVER, "min_value": 0, "max_value": 100,
                                          "step": 1, "broadcast_supported": False})],
        telemetry_points=[
            InverterPoint(key=key, label=label, kind="telemetry", register_type="http",
                          address=column, length=1, datatype=datatype, unit=unit,
                          protocol_meta={"driver": DRIVER, "section": "RS Datalogger"})
            for key, label, column, datatype, unit in [
                ("active_power_kw", "Potenza attiva", 3, "float32", "kW"),
                ("daily_energy_kwh", "Energia oggi", 4, "float32", "kWh"),
                ("serial_number", "Matricola", 2, "string", ""),
                ("logger_timestamp", "Ora logger", 5, "string", ""),
            ]
        ],
        catalog_meta={"series": "SIRIO ES", "source_document": "RS Datalogger index_list.php",
                      "notes": "Lettura HTTP su LAN. ID del logger su RS485-1. Comando unico al logger ID 0. Richiede servizio Modbus TCP attivo."},
    )
