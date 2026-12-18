"""CORE1 SunSpec discovery and native SMA endpoint validation."""
from threading import Lock
from time import perf_counter, sleep

from app.catalog.sma_core1_catalog import MODEL
from app.services.connection_manager import connection_manager

PROFILE = ("SMA", MODEL, "modbus_tcp", "tcp")
_lock = Lock()
_next = {}


def is_core1(device):
    return (device.brand, device.model, device.protocol, device.transport) == PROFILE


def common_matches(words):
    if len(words) != 70 or words[:4] != [0x5375, 0x6E53, 1, 66]:
        return False

    def field(start):
        data = b"".join(w.to_bytes(2, "big") for w in words[start:start+16])
        return data.split(b"\0")[0].decode("ascii", "replace").strip().upper()

    return (field(4) == "SMA" or field(4).startswith("SMA ")) and field(20).replace(" ", "") == "STP50-40"


def mark_discovered(host, port, unit):
    endpoint = (host, port, 3 if unit == 126 else unit)
    with _lock:
        _next[endpoint] = max(perf_counter() + 10, _next.get(endpoint, 0))


def reserve(endpoint):
    # Wait outside the global lock. Other inverters can be read concurrently.
    with _lock:
        now = perf_counter()
        start = max(now, _next.get(endpoint, 0))
        if start - now > 10:
            raise ValueError("SMA CORE1: lettura gia in coda")
        _next[endpoint] = start + 10
    if start > now:
        sleep(start - now)


def normalize_core1(device):
    if not is_core1(device):
        return device
    settings = dict(device.connection_settings)
    unit = int(settings.get("unit_id", 3))
    if 3 <= unit <= 123:
        return device
    if unit != 126:
        raise ValueError("CORE1: usare ID SMA 3..123 o ID SunSpec 126")
    host, port = settings["host"], int(settings["port"])

    def identify(client):
        reserve((host, port, 3))
        reply = client.read_holding_registers(30053, count=2, device_id=3)
        if reply.isError() or list(reply.registers) != [0, 9338]:
            raise ValueError("atteso modello 9338 al registro 30053")

    try:
        connection_manager.execute_modbus_tcp(host=host, port=port, timeout=5,
                                              retries=0, operation=identify)
    except Exception as exc:
        raise ValueError(f"CORE1 {host}: ID 3 non confermato, ID 126 invariato ({exc})") from exc
    settings["unit_id"] = 3
    return device.model_copy(update={"connection_settings": settings})
