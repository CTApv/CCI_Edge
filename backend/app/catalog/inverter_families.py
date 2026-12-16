"""Display families only. Device identity remains brand, model and protocol."""
import re

from app.models.inverter_model import InverterModel


_SINGLE = {
    "Bonfiglioli": "RPS TL · AEC 500", "Delta": "PSU Solar Inverter",
    "Generic": "Aurora", "Ingeteam": "Ingecon SUN TL", "Solis": "5G PRO",
    "ZCS": "Azzurro 3PH KTL-V3", "Xantrex": "GT", "SINVERT RA1": "420 · S7-300",
}
# Match the most specific designations first.
_RULES = {
    "ABB/FIMER": ("TRIO-TM", "TRIO"),
    "Fronius": ("Tauro ECO", "Tauro", "Symo GEN24"),
    "GOODWE": ("BMS", "Grid-tied", "Hybrid", "HT"),
    "GROWATT": ("MIN", "MAX / MID / MAC", "MAX", "MOD", "MIX", "SPA", "SPH"),
    "Kaco": ("gridsave", "Powador", "blueplanet"),
    "Kostal": ("PIKO CI", "Plenticore"),
    "PowerOne": ("CENTRAL", "MODULE", "TRIO", "UNO", "IND", "OUTD", "PVI"),
    "SIAC SIEL": ("DSPX TRL", "DSPX TLH", "SPX-B-H", "SPX-3F", "SRT S2", "SRT-3F", "TL"),
    "SINVERT": ("SINVERT BOX", "M/TL S7-300", "SunSpec", "Modbus"),
    "SOLAX POWER": ("DataHub", "EMS", "X3-MIC-G2 / X3-PRO-G2", "X3-MEGA-G2 / X3-FORTH",
                    "X3-GRAND HV", "X3-ULTRA", "X3-AELIO"),
    "SUNGROW": ("SG110CX", "SG CX/RT/HX", "SG KTL/KTL-M/HV", "PV Grid-Connected"),
    "Santerno": ("SUNWAY TG TE", "SUNWAY TG"),
    "Schneider": ("Conext CL", "Conext RL", "Conext XC"),
}


def family(model: InverterModel) -> str:
    brand, name = model.brand, model.model
    if brand in _SINGLE:
        return _SINGLE[brand] if brand != "Xantrex" else model.catalog_meta.get("series") or "GT"
    if model.catalog_meta.get("series"):
        return str(model.catalog_meta["series"])
    if brand == "Huawei":
        return re.sub(r"-[\d.]+K(?:TL)?", "", name).replace("-", " · ", 1)
    if brand == "Kehua":
        return "SPI " + name.split("-", 1)[1].removesuffix(" series")
    if brand == "Peimar":
        return "PSI-X3P " + name.rsplit("-", 1)[1]
    for token in _RULES.get(brand, ()):
        if token.lower() in name.lower():
            if brand == "Fronius" and name.endswith(" Plus"):
                return token + " Plus"
            if brand == "PowerOne" and token in ("CENTRAL", "MODULE", "IND", "OUTD"):
                return "PVI " + token
            if brand == "SIAC SIEL":
                return "Soleil " + token
            if name.endswith(" Storage"):
                return token + " · Accumulo"
            return token
    return "Altri modelli"
