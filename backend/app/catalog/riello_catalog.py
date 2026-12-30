from app.models.inverter_model import InverterModel, InverterPoint

BRAND = "Riello Solar"
MODEL = "SIRIO ES 100"
DRIVER = "riello_rs_datalogger"


def build_riello():
    return InverterModel(
        brand=BRAND, model=MODEL, protocol="modbus_tcp", transport="tcp",
        defaults={"port": 502, "unit_id": 1, "timeout_seconds": 6, "retries": 0,
                  "poll_interval_seconds": 30, "heartbeat_interval_seconds": 30},
        features=["RS Datalogger HTTP :80", "Solo lettura", "RS485-1"],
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
                      "notes": "Lettura HTTP su LAN. ID del logger su RS485-1. Modbus di controllo non attivo."},
    )
