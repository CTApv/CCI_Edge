"""CSI and Nidec profiles. All addresses below are zero-based Modbus PDUs."""
from dataclasses import replace

from app.models.inverter_model import InverterModel, InverterPoint


def point(address, key, label, unit="", scale=1, dtype="uint16", *, table="input"):
    metric = {"active_power_kw": "power_kw", "total_energy_kwh": "total_energy_kwh",
              "temperature_c": "temperature_c"}.get(key)
    return InverterPoint(key, label, "telemetry", table, address,
                         2 if "32" in dtype else 1, dtype, scale, unit,
                         protocol_meta={"summary_metric": metric} if metric else {})


def holding(*args):
    return point(*args, table="holding")


def with_limit(model, write_address, echo_address, full_scale, *, remote=False):
    scale = 100 / full_scale
    meta = {"min_value": 0, "max_value": 100, "step": scale, "modbus_write_function": "0x06",
            "addressed_percent": True, "section": "Controllo potenza"}
    echo = holding(echo_address, "active_power_limit_pct", "Limite potenza attiva", "%", scale)
    echo.protocol_meta.update(essential_feedback=True, readback_tolerance_pct=scale / 2 + 1e-8)
    points = [*model.telemetry_points, echo]
    if remote:
        mode = holding(0x0602, "power_mode", "Regolazione potenza")
        mode.protocol_meta["essential_feedback"] = True
        mode.protocol_meta["enum_map"] = {0: "Disattivata", 1: "Remota", 2: "Locale", 3: "In potenza"}
        points.append(mode)
        meta["require_remote_mode"] = True
        echo.protocol_meta["readback_enabled_key"] = mode.key
    command = InverterPoint("active_power_limit", "Setpoint potenza attiva", "command", "holding",
                            write_address, 1, "uint16", scale, "%", writable=True, protocol_meta=meta)
    defaults = model.defaults or {}
    if not model.telemetry_points:
        defaults = {**defaults, "test_register": echo_address, "test_count": 1, "test_function": "holding"}
    return replace(model, defaults=defaults, telemetry_points=points, command_points=[command])


def profile(brand, model, series, source, version, points, notes, *, tcp=False, baud=9600, stop=1):
    link = ({"host": "192.168.10.16", "port": 502, "unit_id": 255} if tcp else
            {"port": "COM1", "slave_id": 1, "baud_rate": baud, "parity": "N",
             "stop_bits": stop, "byte_size": 8})
    for item in points:
        if item.key == "system_state":
            labels = (["Attesa", "In servizio", "Guasto", "Riservato", "Aggiornamento", "Verifica"]
                      if item.address == 3090 else
                      ["Avvio", "Verifica", "In servizio", "Guasto", "Arresto", "Bootloader"])
            item.protocol_meta["enum_map"] = dict(enumerate(labels))
        elif item.key.startswith(("fault_mask", "alarm_mask", "hw_trip", "sw_trip", "warnings")):
            item.protocol_meta["nonzero_label"] = "Segnalazione attiva"
    probe = points[0] if points else None
    return InverterModel(
        brand, model, "modbus_tcp" if tcp else "modbus_rtu", "tcp" if tcp else "serial",
        defaults={**link, "timeout_seconds": 2, "retries": 1, "poll_interval_seconds": 15,
                  **({"test_register": probe.address, "test_count": probe.length,
                      "test_function": probe.register_type} if probe else {})},
        telemetry_points=points,
        catalog_meta={"series": series, "source_document": source, "source_version": version,
                      "last_reviewed_at": "2026-12-16", "field_tested": False,
                      "verification_status": "documented_not_field_tested", "notes": notes},
    )


def single_phase():
    points = [
        point(3077, "active_power_kw", "Potenza attiva", "kW", .001, "uint32"),
        point(3041, "rated_power_w", "Potenza nominale", "W"),
        point(3045, "daily_energy_kwh", "Energia giornaliera", "kWh", .1, "uint32"),
        point(3047, "total_energy_kwh", "Energia totale", "kWh", .1, "uint32"),
        point(3065, "dc_power_kw", "Potenza DC", "kW", .001, "uint32"),
        point(3067, "ac_voltage_v", "Tensione AC", "V", .1),
        point(3070, "ac_current_a", "Corrente AC", "A", .01),
        point(3083, "power_factor", "Fattore di potenza", "", .001, "int16"),
        point(3084, "frequency_hz", "Frequenza", "Hz", .01),
        point(3087, "temperature_c", "Temperatura inverter", "°C", .1, "int16"),
        point(3088, "insulation_kohm", "Isolamento", "kΩ"),
        point(3090, "system_state", "Stato di sistema"),
        point(3097, "fault_mask", "Guasti", "", 1, "uint32"),
        point(3099, "alarm_mask", "Allarmi", "", 1, "uint32"),
    ]
    for n, base in enumerate((3052, 3055), 1):
        points.extend([
            point(base, f"pv{n}_v", f"Tensione PV{n}", "V", .1),
            point(base + 1, f"pv{n}_a", f"Corrente PV{n}", "A", .01),
            point(base + 2, f"pv{n}_w", f"Potenza PV{n}", "W"),
        ])
    return profile("Canadian Solar", "CSI-1PH", "CSI · Monofase",
                   "RS485_MODBUS.CSI-1PH.EN.2021.4.02.pdf", "2021.04.02", points,
                   "FC04. La bobina di avvio e arresto non regola la potenza in percentuale.")


def three_phase(variant):
    points = [
        point(0x8106, "active_power_kw", "Potenza attiva", "kW", .1, "int16"),
        point(0x810A, "reactive_power_kvar", "Potenza reattiva", "kvar", .1, "int16"),
        point(0x810E, "power_factor", "Fattore di potenza", "", .01, "int16"),
        point(0x800B, "frequency_hz", "Frequenza", "Hz", .1, "int16"),
        point(0x8013, "daily_energy_kwh", "Energia giornaliera", "kWh", .1),
        point(0x8015, "total_energy_kwh", "Energia totale", "kWh", 1, "uint32"),
        point(0x8201, "dc_power_kw", "Potenza DC", "kW", .1, "int16"),
        point(0x8300, "system_state", "Stato inverter"),
        point(0x8303, "temperature_c", "Temperatura interna", "°C", .1, "int16"),
    ]
    for i, phase in enumerate("ABC"):
        points.extend([
            point(0x8003+i, f"voltage_{phase}", f"Tensione fase {phase}", "V", .1, "int16"),
            point(0x8100+i, f"current_{phase}", f"Corrente fase {phase}", "A", .1, "int16"),
            point(0x8103+i, f"power_{phase}", f"Potenza fase {phase}", "kW", .1, "int16"),
        ])
    points.extend(point(0x8400+i, f"fault_mask_{i}", f"Guasti 0x{0x8400+i:X}")
                  for i in range(10))
    return profile("Canadian Solar", f"CSI-3PH {variant}", "CSI · Trifase",
                   "RS485_MODBUS.CSI-3PH.1A_B.EN.2023.6.25.pdf", "2023.06.25", points,
                   "FC04. Verificare modalità 0x0602 e significato del derating 0x050E prima del controllo.")


def solargate():
    status = holding(336, "status_word", "Stato inverter")
    status.protocol_meta.update(
        empty_mask_label="Nessuno stato attivo",
        bitmask_labels=dict(enumerate([
            "Protezione", "In marcia", "Taratura", "Funzione speciale", "Precarica",
            "Attesa sincronismo", "Comunicazione attiva", "In isola", "Limite corrente",
            "Controllo locale", "Rampa bloccata per corrente", "Rampa bloccata per tensione",
            "Reset locale", "Riservato", "Caduta bus", "Stato rete",
        ])),
    )
    points = [
        holding(314, "active_power_kw", "Potenza AC", "kW", .1),
        holding(311, "temperature_c", "Temperatura", "°C", .1, "int16"),
        holding(312, "ac_current_a", "Corrente AC", "A"),
        holding(313, "ac_voltage_v", "Tensione AC", "V", .1),
        holding(317, "daily_energy_kwh", "Energia giornaliera", "kWh", .1, "uint32_swapped"),
        holding(325, "total_energy_kwh", "Energia totale", "kWh", 1, "uint32_swapped"),
        holding(328, "hw_trip", "Protezioni hardware"),
        holding(329, "sw_trip_1", "Protezioni software 1"),
        holding(330, "warnings", "Avvisi"),
        status,
        holding(337, "sw_trip_2", "Protezioni software 2"),
    ]
    model = profile("Nidec ASI", "Solargate SCADA Plus (SUPRB Mod)", "Solargate",
                   "NA058RDV_r00_ita-Solargate-Controllo_Potenza_Attiva_con_Modbus_.pdf",
                   "r00", points, "RS485 8N2. L'eco 40412 del riferimento 40012 non comprova la modulazione.",
                   stop=2)
    return with_limit(model, 11, 411, 26214)


def unidrive(v1):
    # SP V2 uses A130 for control. A160 only provides measurements whose
    # scaling and word width are not specified in the installation note.
    address, full_scale = (1926, 1000) if v1 else (1819, 100)
    series = "Unidrive SP V1" if v1 else "Unidrive SP V2"
    model = profile("Nidec Control Techniques", series if v1 else series + " · A130", series,
                    "NT ADEGUAMENTO ARERA 385-2025  INVERTER CT SPV1-SPV2_Rev.00.pdf",
                    "Rev.00", [],
                    "A zero l'inverter si arresta. Alla ripartenza può impiegare fino a un minuto.",
                    tcp=v1, baud=19200)
    return with_limit(model, address, address, full_scale)


def remote_three_phase():
    # Separate protocol edition. Never infer support for 0x0708 from 1A/1B.
    points = [p for p in three_phase("1A").telemetry_points
              if p.key in {"active_power_kw", "reactive_power_kvar", "power_factor", "frequency_hz"}
              or 0x8100 <= p.address <= 0x8105]
    model = profile("Canadian Solar", "CSI-3PH · Remote 0x0708 (231103)", "CSI · Trifase",
                    "CanadianSolar three-phase Inverter RS485 Communication Protocol 231103 §4.11",
                    "231103", points, "Solo firmware con 0x0708 e modalità remota 0x0602 = 1.")
    return with_limit(model, 0x0708, 0x0708, 1000, remote=True)


def build_csi_nidec():
    return [single_phase(), three_phase("1A"), three_phase("1B"), solargate(),
            unidrive(True), unidrive(False), remote_three_phase()]
