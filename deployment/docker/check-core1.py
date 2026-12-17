"""Preflight only, before enabling cyclic monitoring."""
import argparse
from ipaddress import IPv4Address
from time import sleep
from pymodbus.client import ModbusTcpClient


def check(client, unit):
    if not 3 <= unit <= 123:
        raise ValueError("Unit ID 3..123")

    def read(address, count):
        r = client.read_holding_registers(address, count=count, device_id=unit)
        if r.isError() or len(r.registers) != count:
            raise RuntimeError(f"FC03 {address} risposta non valida")
        return b"".join(w.to_bytes(2, "big") for w in r.registers)

    model = int.from_bytes(read(30053, 2), "big")
    if model != 9338:
        raise ValueError(f"30053 = {model}, atteso 9338. Fermarsi.")
    print("9338 compatibile. Controllare targa, FW e anno set Paese sulla UI SMA.", flush=True)
    sleep(10)
    data = read(30775, 8)
    for i, label in enumerate(("Totale", "L1", "L2", "L3")):
        w = int.from_bytes(data[i*4:i*4+4], "big", signed=True)
        if i == 0 and w == -2147483648:
            raise ValueError("Potenza non disponibile. Riprovare in produzione.")
        print(label, "N/D" if w == -2147483648 else f"{w/1000:.3f} kW")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("ip", type=IPv4Address)
    parser.add_argument("unit", type=int, nargs="?", default=3)
    args = parser.parse_args()
    client = ModbusTcpClient(str(args.ip), port=502, timeout=5, retries=0)
    try:
        check(client, args.unit)
    except Exception as error:
        raise SystemExit(str(error))
    finally:
        client.close()
