"""Documented read-only profiles. All addresses below are zero-based Modbus PDUs."""
from app.models.inverter_model import InverterModel, InverterPoint


def point(address, key, label, unit="", scale=1, dtype="uint16", *, table="input"):
    metric = {"active_power_kw": "power_kw", "total_energy_kwh": "total_energy_kwh",
              "temperature_c": "temperature_c"}.get(key)
    return InverterPoint(key, label, "telemetry", table, address,
                         2 if "32" in dtype else 1, dtype, scale, unit,
                         protocol_meta={"summary_metric": metric} if metric else {})


def holding(*args):
    return point(*args, table="holding")


def profile(brand, model, series, source, version, points, notes, *, tcp=False, baud=9600, stop=1):
    link = ({"host": "192.168.10.16", "port": 502, "unit_id": 255} if tcp else
            {"port": "COM1", "slave_id": 1, "baud_rate": baud, "parity": "N",
             "stop_bits": stop, "byte_size": 8})
    probe = points[0]
    return InverterModel(
        brand, model, "modbus_tcp" if tcp else "modbus_rtu", "tcp" if tcp else "serial",
        defaults={**link, "timeout_seconds": 2, "retries": 1, "poll_interval_seconds": 15,
                  "test_register": probe.address, "test_count": probe.length,
                  "test_function": probe.register_type},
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
        point(3097, "fault_mask", "Guasti (maschera)", "", 1, "uint32"),
        point(3099, "alarm_mask", "Allarmi (maschera)", "", 1, "uint32"),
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
    points.extend(point(0x8400+i, f"fault_mask_{i}", f"Guasti 0x{0x8400+i:X} (maschera)")
                  for i in range(10))
    return profile("Canadian Solar", f"CSI-3PH {variant}", "CSI · Trifase",
                   "RS485_MODBUS.CSI-3PH.1A_B.EN.2023.6.25.pdf", "2023.06.25", points,
                   "FC04. Verificare modalità 0x0602 e significato del derating 0x050E prima del controllo.")


def solargate():
    points = [
        holding(314, "active_power_kw", "Potenza AC", "kW", .1),
        holding(307, "status_mask", "Stato (maschera)"),
        holding(311, "temperature_c", "Temperatura", "°C", .1, "int16"),
        holding(312, "ac_current_a", "Corrente AC", "A"),
        holding(313, "ac_voltage_v", "Tensione AC", "V", .1),
        holding(317, "daily_energy_kwh", "Energia giornaliera", "kWh", .1, "uint32_swapped"),
        holding(325, "total_energy_kwh", "Energia totale", "kWh", 1, "uint32_swapped"),
        holding(328, "hw_trip", "Protezioni hardware"),
        holding(329, "sw_trip_1", "Protezioni software 1"),
        holding(330, "warnings", "Avvisi"),
        holding(336, "status_word", "Stato inverter"),
        holding(337, "sw_trip_2", "Protezioni software 2"),
        holding(411, "limit_echo_pct", "Limite attivo (eco 40412)", "%", 100/26214),
    ]
    return profile("Nidec ASI", "Solargate SCADA Plus (SUPRB Mod)", "Solargate",
                   "NA058RDV_r00_ita-Solargate-Controllo_Potenza_Attiva_con_Modbus_.pdf",
                   "r00", points, "RS485 8N2. L'eco 40412 del riferimento 40012 non comprova la modulazione.",
                   stop=2)


def unidrive(version, controller, menu):
    # CT menu.parameter -> menu * 100 + parameter - 1 (FC03, 16-bit view).
    points = []
    if menu != 160:
        address, scale, param = (1926, .1, "19.27") if menu == 70 else (1819, 1, "18.20")
        points.append(holding(address, "limit_pct", f"Limite {param}", "%", scale))
    if menu != 18:
        for index, key, label in [
            (11, "vac", "Tensione AC"), (8 if menu == 70 else 9, "iac", "Corrente AC"),
            (19, "vdc", "Tensione DC"), (38 if menu == 70 else 22, "idc", "Corrente DC"),
            (13, "pac", "Potenza AC"), (17, "energy", "Energia totale"),
            (18, "partial", "Energia dall'avvio"),
        ]:
            points.append(holding(menu*100 + index-1, f"raw_{key}",
                                  f"{menu}.{index:02} · {label} (grezzo 16 bit)", "", 1, "int16"))
    return profile("Nidec Control Techniques", f"Unidrive SP {version} · {controller}",
                   f"Unidrive SP {version}", "NT ADEGUAMENTO ARERA 385-2025  INVERTER CT SPV1-SPV2_Rev.00.pdf",
                   "Rev.00", points, "Solo lettura del limite." if menu == 18 else
                   "Misure grezze. Verificare scala e ampiezza sul controller prima di aggregare.",
                   tcp=menu != 18, baud=19200)


def build_csi_nidec():
    return [single_phase(), three_phase("1A"), three_phase("1B"), solargate(),
            unidrive("V1", "Misure grezze e limite", 70),
            unidrive("V2", "A130 · Lettura limite", 18),
            unidrive("V2", "A160 · Misure grezze", 160)]
