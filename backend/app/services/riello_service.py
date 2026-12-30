"""Read the RS Datalogger table once per endpoint, without following redirects."""
from datetime import datetime
from http.client import HTTPConnection
from ipaddress import IPv4Address
from math import isfinite
import re
from threading import Lock
from time import monotonic
from zoneinfo import ZoneInfo

_lock = Lock()
_cache = {}


def parse_table(html):
    rows = {}
    for tr in re.findall(r"<tr\b[^>]*>(.*?)</tr>", html, re.I | re.S):
        cells = [re.sub("<[^>]+>", "", cell).strip() for cell in
                 re.findall(r"<td\b[^>]*>(.*?)</td>", tr, re.I | re.S)]
        if not cells or not cells[0].isdigit():
            continue
        if len(cells) != 7 or cells[1] != "SIRIO-ES 100" or cells[6] != "RS485-1":
            raise ValueError("Altri dispositivi presenti sul logger")
        if not cells[2]:
            continue
        address = int(cells[0])
        if address in rows or not cells[2]:
            raise ValueError("Identita Riello ambigua")
        rows[address] = cells
    if not rows:
        raise ValueError("Tabella RS Datalogger assente")
    return rows


def fetch(host):
    ip = IPv4Address(host)
    if not ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_unspecified:
        raise ValueError("Indirizzo LAN Riello non valido")
    conn = HTTPConnection(str(ip), 80, timeout=6)
    try:
        conn.request("GET", "/index_list.php", headers={"Connection": "close"})
        response = conn.getresponse()
        if response.status != 200:
            raise OSError(f"RS Datalogger HTTP {response.status}")
        raw = response.read(262145)
        if len(raw) > 262144 or b"</html>" not in raw.lower():
            raise ValueError("Pagina Riello incompleta")
        return parse_table(raw.decode("utf-8-sig"))
    finally:
        conn.close()


def check_group(host, expected):
    with _lock:
        rows = fetch(host)
        if {address: row[2] for address, row in rows.items()} != expected:
            raise ValueError("Gruppo RS Datalogger diverso dall'inventario")
        _cache[host] = (monotonic() + 15, rows)


def read(settings):
    host = settings["host"]
    with _lock:
        expiry, rows = _cache.get(host, (0, {}))
        if monotonic() >= expiry:
            rows = fetch(host)
            _cache[host] = (monotonic() + 15, rows)
    row = rows.get(int(settings["unit_id"]))
    if not row or row[2] != settings.get("riello_serial", row[2]):
        raise ValueError("Indirizzo o matricola Riello non corrispondente")
    stamp = datetime.strptime(row[5], "%Y-%m-%d %H:%M:%S")
    now = datetime.now(ZoneInfo("Europe/Rome")).replace(tzinfo=None)
    if not -90 <= (now - stamp).total_seconds() <= 180:
        raise ValueError("Campione Riello scaduto o orologio logger errato")
    power, energy = float(row[3]), float(row[4])
    if not isfinite(power) or not isfinite(energy) or energy < 0:
        raise ValueError("Valori Riello non validi")
    return dict(active_power_kw=power / 1000, daily_energy_kwh=energy,
                serial_number=row[2], logger_timestamp=row[5])
