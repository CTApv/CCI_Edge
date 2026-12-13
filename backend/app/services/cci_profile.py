"""Mappatura CCI Modbus.xlsx, Sheet1. Column F resolves C19:C21 inconsistencies."""
import math
import struct
from ipaddress import IPv4Address
from typing import Literal

from pydantic import BaseModel, Field, model_validator
from pymodbus.client import ModbusTcpClient


class Config(BaseModel, extra="forbid"):
    enabled: bool = False
    name: str = Field(default="CCI", min_length=1, max_length=64, pattern=r"\S")
    ip: IPv4Address | None = None
    port: int = Field(default=502, ge=1, le=65535)
    unit: int = Field(default=1, ge=0, le=255)
    profile: Literal["CCI-1"] = "CCI-1"
    order: Literal["ABCD", "CDAB", "BADC", "DCBA"] = "CDAB"
    discrete_start: Literal[0, 1] = 1
    interval: int = Field(default=10, ge=2, le=3600)
    timeout: float = Field(default=2, ge=0.2, le=10)
    attempts: int = Field(default=1, ge=1, le=3)
    tolerance: int = Field(default=30, ge=1, le=86400)

    @model_validator(mode="after")
    def check_ip(self):
        if self.enabled and not self.ip:
            raise ValueError("IP obbligatorio")
        if self.ip and (self.ip.is_multicast or self.ip.is_unspecified or self.ip.is_reserved):
            raise ValueError("IP non valido")
        return self


# Address, description, engineering unit. No scale factor specified.
REGISTERS = (
    (0, 'Watchdog CCI 0-100', '-'),
    (1, 'Energy meter punto di connessione - Potenza attiva totale', 'kW'),
    (3, 'Energy meter punto di connessione - Potenza reattiva totale', 'kVAr'),
    (5, 'Energy meter punto di connessione - Potenza apparente totale', 'kVA'),
    (7, 'Energy meter punto di connessione - Fattore di Potenza', '-'),
    (9, 'Energy meter punto di connessione - Tensione U12', 'kV'),
    (11, 'Energy meter punto di connessione - Tensione U23', 'kV'),
    (13, 'Energy meter punto di connessione - Tensione U31', 'kV'),
    (15, 'Energy meter punto di connessione - Tensione V1', 'kV'),
    (17, 'Energy meter punto di connessione - Tensione V2', 'kV'),
    (19, 'Energy meter punto di connessione - Tensione V3', 'kV'),
    (21, 'Energy meter punto di connessione - Corrente I1', 'A'),
    (23, 'Energy meter punto di connessione - Corrente I2', 'A'),
    (25, 'Energy meter punto di connessione - Corrente I3', 'A'),
    (27, 'Energy meter punto di connessione - Frequenza', 'Hz'),
    (29, 'Energy meter punto di connessione - Energia attiva prelievo', 'MWh'),
    (31, 'Energy meter punto di connessione - Energia attiva immissione', 'MWh'),
    (33, 'PF2-PF3 - Setpoint attuale P REL', '%'),
    (35, 'PF2-PF3 - Setpoint attuale P ABS', 'kW'),
    (37, 'PF2-PF3 - Setpoint attuale Q REL', '%'),
    (39, 'PF2-PF3 - Setpoint attuale Q ABS', 'kVAr'),
)

INPUTS = {
    1: 'Comunicazione IEC61850 ATTIVA',
    2: 'DSO - Stato comunicazione OK',
    3: 'Sincronizzazione oraria OK',
    4: 'Acquisizione misure al PDC OK',
    5: 'Acquisizione segnali al PDC OK',
    6: 'Comunicazione con impianto OK',
    7: 'Stato DG',
    10: 'PF2-PF3 - Regolazione P OPERATIVA',
    11: 'PF2-PF3 - Regolazione Q OPERATIVA',
    12: 'PF2 - WlimDWMX1 - Limitazione P - ATTIVA',
    13: 'PF2 - WSdDAGC1 - Modulazione P - ATTIVA',
    14: 'PF2 - VArSdDVAR1 - Modulazione Q - ATTIVA',
    15: 'PF2 - PFSPDFPF1 - Modulazione PF - ATTIVA',
    16: 'PF2 - VArVDVVR1- funzione Q = f(V) - ATTIVA',
    17: 'PF2 - PFWDPFW1- funzione PF = f(P) - ATTIVA',
    18: 'PF3 - WSaDAGC1 - Modulazione P - ATTIVA',
    19: 'PF3 - VArSaDVAR1 - Modulazione Q - ATTIVA',
}


def decode(words, bits, order):
    if len(words) != 41 or len(bits) < 19 or not 0 <= words[0] <= 100:
        raise ValueError("Lunghezza risposta o watchdog incompatibile")
    values = {"r0": words[0]}
    for address, _, _ in REGISTERS[1:]:
        raw = struct.pack(">HH", *words[address:address + 2])
        value, = struct.unpack(">f", bytes(raw[order.index(c)] for c in "ABCD"))
        values[f"r{address}"] = value if math.isfinite(value) else None
    values.update({f"d{i}": bits[i - 1] for i in INPUTS})
    return values


def acquire(config):
    client = ModbusTcpClient(str(config.ip), port=config.port, retries=0, timeout=config.timeout)
    try:
        if not client.connect():
            raise ConnectionError("Connessione TCP non riuscita")
        words = client.read_input_registers(0, count=41, device_id=config.unit)
        if words.isError():
            raise ValueError(f"FC04: {words}")
        bits = client.read_discrete_inputs(config.discrete_start, count=19, device_id=config.unit)
        if bits.isError():
            raise ValueError(f"FC02: {bits}")
        return decode(words.registers, bits.bits, config.order)
    finally:
        client.close()
