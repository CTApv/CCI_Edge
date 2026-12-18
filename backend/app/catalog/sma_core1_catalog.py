"""Direct SMA Modbus, not the STP 60 SunSpec Inverter Manager profile."""
from app.models.inverter_model import InverterModel, InverterPoint

MODEL = "Sunny Tripower CORE1 STP 50-40 (50 kW)"
MAP = "https://files.sma.de/downloads/MODBUS-HTML_STP50-40JP-40_V14.zip"


def build_core1():
    # SMA-Modbus-general-TI-en-10 §3.7. One transfer of four values per cycle.
    points = []
    for index, suffix in enumerate(("", " L1", " L2", " L3")):
        meta = {"raw_invalid_values": [-2147483648], "essential_feedback": True,
                "section": "Potenza AC"}
        if not index:
            meta["summary_metric"] = "power_kw"
        points.append(InverterPoint(
            "active_power_kw" if not index else f"phase_l{index}_kw",
            "Potenza attiva" + suffix, "telemetry", "holding", 30775 + index * 2, 2,
            "int32", .001, "kW", protocol_meta=meta))
    return InverterModel(
        "SMA", MODEL, "modbus_tcp", "tcp",
        defaults={"host": "", "port": 502, "unit_id": 3, "timeout_seconds": 5,
                  "retries": 0, "poll_interval_seconds": 15, "test_register": 30053,
                  "test_count": 2, "test_function": "holding"},
        features=["SMA diretto · SunSpec 126 convertito in ID 3 dopo verifica", "Potenza AC totale e per fase", "Sola lettura"],
        telemetry_points=points,
        catalog_meta={"series": "Sunny Tripower CORE1", "rated_power_kw": 50,
                      "mppt_count": 6, "source_document": MAP, "source_version": "V14",
                      "field_tested": False, "verification_status": "documented_not_field_tested",
                      "last_reviewed_at": "2026-12-18",
                      "notes": "Solo STP 50-40 (30053 = 9338), da FW 3.11.02.R e set Paese "
                               "con anno precedente al 2018. Verificare prima di aggiungere. "
                               "Monitoraggio potenza AC senza comandi CCI."})
