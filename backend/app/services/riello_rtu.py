from math import isfinite
from time import sleep

from app.catalog.riello_rtu import BRAND, MODEL, DRIVER, LIMIT, build_riello_rtu
from app.services.connection_manager import connection_manager

POINTS = build_riello_rtu().telemetry_points


def matches(device):
    return (getattr(device, "brand", None) == BRAND and device.model == MODEL
            and device.protocol == "modbus_rtu" and device.transport == "serial")


def registers(client, unit, address, count):
    sleep(.065)  # Allow the RS485 line to settle between requests and unit changes.
    r = client.read_holding_registers(address, count=count, device_id=unit)
    if r.isError() or r.dev_id != unit or len(r.registers) != count:
        raise IOError(f"Riello ID {unit} lettura non valida a {address:#x}")
    return b"".join(v.to_bytes(2, "big") for v in r.registers)


def execute(device, command=None):
    settings = device.connection_settings
    unit = int(settings["slave_id"])
    if not matches(device) or not 1 <= unit <= 247:
        raise ValueError("Indirizzo Riello non valido")
    if (settings["baud_rate"], settings["byte_size"], settings["parity"], settings["stop_bits"]) != (9600, 8, "N", 1):
        raise ValueError("Riello richiede 9600 8N1")

    def operation(client):
        def read(address, count):
            return registers(client, unit, address, count)
        serial = read(0x1A10, 8).rstrip(b"\x00 ").decode("ascii")
        if not serial or serial != settings.get("riello_serial", serial):
            raise ValueError("Matricola Riello diversa da quella configurata")
        if command:
            point, value, diag = command
            if (point.key != "active_power_limit" or point.address != LIMIT
                    or point.protocol_meta.get("driver") != DRIVER or not point.writable
                    or not isfinite(value) or not 0 <= value <= 100):
                raise ValueError("Comando Riello non valido")
            if read(0x1A00, 8).rstrip(b"\x00 ") != b"SIRIO-ES 100":
                raise ValueError("Modello Riello non confermato")
            target = int(value + .5)
            if diag["write_attempted"]:
                raise IOError("Esito scrittura incerto")
            sleep(.065)
            diag["write_attempted"] = True
            response = client.write_register(LIMIT, target, device_id=unit)
            if (response.isError() or response.dev_id != unit or response.function_code != 6
                    or response.address != LIMIT or response.registers != [target]):
                raise IOError("Eco FC06 Riello non valido")
            diag["write_accepted"] = True
            sleep(.12)
            actual = int.from_bytes(read(LIMIT, 1), "big")
            diag["observed_reference_pct"] = actual
            if actual != target:
                raise IOError("Limite Riello non confermato")
            diag["readback_confirmed"] = True
            return
        data = {"serial_number": serial}
        for base, size in [(0x1001, 15), (0x101C, 13), (0x1037, 2), (LIMIT, 1)]:
            block = read(base, size)
            for p in POINTS:
                if base <= p.address < base + size:
                    start = 2 * (p.address - base)
                    raw = block[start:start + 2*p.length]
                    data[p.key] = int.from_bytes(raw, "big", signed=p.datatype.startswith("int")) * p.scale
        return data

    return connection_manager.execute_modbus_rtu(
        port=settings["port"], baudrate=9600, bytesize=8, parity="N", stopbits=1,
        timeout=float(settings["timeout_seconds"]), retries=0,
        operation_kind="command" if command else "poll", operation=operation)
