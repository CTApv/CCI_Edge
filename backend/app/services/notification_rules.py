"""Passive alarm evaluation. None means unknown and must never clear an episode."""
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.services.cci_monitor import monitor
from app.services.device_service import device_service
from app.services.fleet_setpoint_service import fleet_setpoint_service
from app.services.live_cache import live_cache
from app.services.modbus_tcp_slave_service import modbus_tcp_slave_service
from app.services.polling_engine import polling_engine

ROME = ZoneInfo("Europe/Rome")
RULES = {
    "cci.offline": "CCI non raggiungibile",
    "cci.partial": "Misure CCI incomplete",
    "cci.d2": "Comunicazione DSO assente",
    "cci.d3": "Sincronizzazione oraria CCI assente",
    "cci.d4": "Acquisizione misure al PdC assente",
    "cci.d5": "Acquisizione segnali al PdC assente",
    "cci.d6": "Comunicazione CCI con impianto assente",
    "inverter.offline": "Inverter non raggiungibile",
    "inverter.fault": "Guasto inverter",
    "inverter.degraded": "Telemetria inverter degradata",
    "plant.offline": "Tutti gli inverter non raggiungibili",
    "plant.dispatch": "Errore di distribuzione del setpoint",
    "plant.mismatch": "Setpoint CCI e Guardian non allineati",
    "system.polling": "Errori consecutivi del polling",
    "system.storage": "Errore di archiviazione CCI",
    "system.slave": "Errore di avvio del server Modbus",
}
VERIFICATION = {k for k in RULES if k.startswith("cci.d")} | {"plant.mismatch"}
Period = Literal["daily", "weekly", "monthly"]


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    enabled: bool = False
    mail_enabled: bool = False
    host: str = Field("", max_length=253, pattern=r"^[a-zA-Z0-9._-]*$")
    port: int = Field(587, ge=1, le=65535)
    tls: Literal["starttls", "implicit"] = "starttls"
    username: str = Field("", max_length=254, pattern=r"^[^\r\n\x00]*$")
    sender: EmailStr | None = None
    recipients: list[EmailStr] = Field(default_factory=list, max_length=20)
    rules: list[str] = Field(default_factory=lambda: [
        "cci.offline", "inverter.offline", "inverter.fault", "plant.offline",
        "plant.dispatch", "system.polling", "system.storage", "system.slave",
    ])
    activation: bool = True
    recovery: bool = True
    validated_source: str | None = Field(None, max_length=64)
    validated: list[str] = Field(default_factory=list)
    delay_s: int = Field(60, ge=0, le=3600)
    mismatch_percent: float = Field(5, ge=0.1, le=100)
    sleep_devices: list[str] = Field(default_factory=list, max_length=500)
    night_from: int = Field(20, ge=0, le=23)
    night_to: int = Field(7, ge=0, le=23)
    reports: list[Period] = Field(default_factory=list)
    report_hour: int = Field(8, ge=0, le=23)

    @field_validator("sender", "recipients")
    @classmethod
    def ascii_addresses(cls, value):
        addresses = value if isinstance(value, list) else [value]
        if any(v and not v.isascii() for v in addresses):
            raise ValueError("Usare indirizzi SMTP ASCII")
        return value

    @model_validator(mode="after")
    def check(self):
        if set(self.rules) - RULES.keys() or set(self.validated) - VERIFICATION:
            raise ValueError("Regola sconosciuta")
        if (set(self.rules) & VERIFICATION) - set(self.validated):
            raise ValueError("Confermare la semantica dei segnali")
        if self.validated and not self.validated_source:
            raise ValueError("Sorgente CCI mancante")
        if self.sleep_devices and self.night_from == self.night_to:
            raise ValueError("Indicare due ore differenti")
        if self.mail_enabled and not self.ready():
            raise ValueError("Configurazione SMTP incompleta")
        if len(set(r.lower() for r in self.recipients)) != len(self.recipients):
            raise ValueError("Destinatari duplicati")
        return self

    def ready(self):
        return bool(self.host and self.sender and self.recipients)


@dataclass(frozen=True)
class Condition:
    rule: str
    device: str
    label: str
    active: bool | None
    suppressed: bool = False


def in_night(hour: int, start: int, end: int) -> bool:
    return start <= hour < end if start < end else hour >= start or hour < end


def cci_conditions(cfg: Preferences, cci: dict, target, now: datetime):
    source = cci["device_id"]
    online = cci["state"] == "online"
    offline = cci["state"] == "offline"
    values = cci["values"]
    def point(rule, active):
        return Condition(rule, source, cci["name"], active)

    if cci["enabled"]:
        yield point("cci.offline", offline if online or offline else None)
        yield point("cci.partial", cci["quality"] == "partial" if online else None)
    if not cci["enabled"] or source != cfg.validated_source:
        return
    for rule in cfg.validated:
        if rule == "plant.mismatch":
            # Never compare aggregate inverter production with power at the grid meter.
            valid = (online and cci["valid_at"] and
                     0 <= (now - datetime.fromisoformat(cci["valid_at"])).total_seconds() <= 30
                     and target.updated_source == "modbus_tcp_slave"
                     and target.active_power_limit_percent is not None
                     and values.get("r33") is not None)
            active = (abs(values["r33"] - target.active_power_limit_percent)
                      >= cfg.mismatch_percent) if valid else None
        else:
            bit = values.get(rule.split(".")[1])
            active = not bit if online and isinstance(bit, bool) else None
        yield point(rule, active)


def observe(cfg: Preferences, now: datetime):
    """Use only existing runtime results. Do not start a poll or issue commands."""
    cci = monitor.snapshot()
    target = (fleet_setpoint_service.get_state() if "plant.dispatch" in cfg.rules
              or "plant.mismatch" in cfg.validated else None)
    yield from cci_conditions(cfg, cci, target, now)
    yield Condition("system.storage", "edge", "Edge", bool(cci["storage_error"]))
    yield Condition("system.slave", "edge", "Edge", bool(modbus_tcp_slave_service.get_startup_error()))
    runtime = polling_engine.peek_runtime_snapshot()
    yield Condition("system.polling", "edge", "Edge",
                    (not runtime["running"] or runtime["consecutive_loop_error_count"] >= 3)
                    if runtime["enabled"] else None)
    if "plant.dispatch" in cfg.rules:
        states = [s for s in fleet_setpoint_service.list_device_control_states()
                  if s.eligibility == "eligible" and s.desired_updated_at == target.updated_at]
        problem = any(s.control_state == "error" for s in states)
        aligned = states and all(s.control_state == "aligned" for s in states)
        yield Condition("plant.dispatch", "plant", "Impianto",
                        problem if target.active_power_limit_percent is not None and (problem or aligned) else None)

    devices = device_service.list_devices()
    night = in_night(now.astimezone(ROME).hour, cfg.night_from, cfg.night_to)
    producing = False
    for d in devices:
        entry = live_cache.get(d.device_id)
        if (d.status == "online" and entry and entry.metrics.physical_measurements_available
                and entry.metrics.power_kw > 0.1):
            producing = True
    availability = []
    for d in devices:
        key = d.device_id
        lifecycle = live_cache.get_connection_lifecycle(key)
        unavailable = d.status == "offline" or (
            d.status == "pending" and bool(lifecycle.last_attempt_timestamp) and not lifecycle.has_seen_success
        )
        known = unavailable or d.status in {"online", "fault", "degraded", "warning"}
        asleep = unavailable and key in cfg.sleep_devices and night and not producing
        availability.append(None if asleep or not known else unavailable)
        yield Condition("inverter.offline", key, d.name, availability[-1], asleep)
        yield Condition("inverter.degraded", key, d.name,
                        d.status == "degraded" if d.status in {"online", "degraded"} else None)
        # Clear an inverter fault only with a valid diagnostic read, never from lost contact.
        entry = live_cache.get(key)
        points = {p.key: p.value for p in entry.telemetry if p.quality == "valid"} if entry else {}
        clear = (d.status == "online" and points.get("fault_code") == 0
                 and points.get("system_state") is not None and points["system_state"] != 7)
        yield Condition("inverter.fault", key, d.name, True if d.status == "fault" else False if clear else None)
    plant = False if False in availability else True if len(availability) > 1 and all(availability) else None
    yield Condition("plant.offline", "plant", "Impianto", plant)
