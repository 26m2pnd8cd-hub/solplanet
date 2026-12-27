"""Pure parsing / scaling logic for Solplanet Pro Cloud responses.

This module has no Home Assistant imports so it can be tested standalone.

Scaling follows the official "Aiswei API-EU Business User V3" document,
sections 3.2, 3.5 and 3.7, verified against live data of plant "habib":

  pac/prc/sac 1 W | pf 0.01 | etd/eto 0.1 kWh | hto 1 h
  cf/tu/tv/tw/cb 0.1 °C | bv 0.1 V | v1..v4 (MPPT) 0.1 V | i1..i4 (MPPT) 0.01 A
  s1..s8 (string) 0.1 A | va1..va3 0.1 V | ia1..ia3 0.1 A | fac 0.01 Hz

Battery fields (batteryInfos / batArr) are not documented by Aiswei; the mapping
below follows the local Solplanet battery protocol field order and was checked
against the values shown in the Solplanet Pro Cloud portal for the same battery.
"""

from __future__ import annotations

from typing import Any

# Raw sentinel values meaning "no data" (e.g. tw = -32768 on 3-phase units
# that do not measure the W-phase temperature).
SENTINELS = {-32768, 32767, 65535, -1 * 32768}

PLANT_STATUS = {"0": "offline", "1": "normal", "2": "warning", "3": "error"}
PMU_STATE = {0: "offline", 1: "normal", 9: "not_active"}
INVERTER_STATE = {0: "offline", 1: "normal", 2: "cache"}
# Battery status (bst) as used by the Solplanet local protocol.
BATTERY_STATUS = {
    0: "unavailable",
    1: "idle",
    2: "charging",
    3: "discharging",
    4: "fault",
}

_ENERGY_TO_KWH = {"wh": 0.001, "kwh": 1.0, "mwh": 1000.0, "gwh": 1_000_000.0}
_POWER_TO_W = {"w": 1.0, "kw": 1000.0, "mw": 1_000_000.0}


def to_number(value: Any) -> float | None:
    """Convert an API value to float; None/''/sentinel -> None."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, str):
        value = value.strip()
        if value == "" or value.lower() in ("null", "none", "nan"):
            return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    if num != num:  # NaN
        return None
    if num in SENTINELS or num == 65535:
        return None
    return num


def scaled(value: Any, factor: float = 1.0, digits: int | None = 3) -> float | None:
    """Scale an API value; returns None for missing/sentinel values."""
    num = to_number(value)
    if num is None:
        return None
    result = num * factor
    if digits is not None:
        result = round(result, digits)
    if result == 0:
        result = 0.0  # avoid -0.0
    return result


def _int_or_none(value: Any) -> int | None:
    num = to_number(value)
    return None if num is None else int(num)


def _unit_value(obj: Any, table: dict[str, float]) -> tuple[float | None, str | None]:
    """Read a {"unit": ..., "value": ...} object and normalise by unit."""
    if not isinstance(obj, dict):
        return scaled(obj), None
    value = to_number(obj.get("value"))
    unit = obj.get("unit")
    if value is None:
        return None, unit
    factor = table.get(str(unit or "").strip().lower(), 1.0)
    return round(value * factor, 3), unit


def parse_plant_overview(data: dict[str, Any] | None) -> dict[str, Any]:
    """Parse /pro/getPlantOverviewPro data (never keeps the apikey)."""
    data = data or {}
    out: dict[str, Any] = {}
    status = data.get("status")
    out["status"] = PLANT_STATUS.get(str(status), None) if status is not None else None
    out["last_update"] = data.get("ludt") or None
    out["power"] = _unit_value(data.get("Power"), _POWER_TO_W)[0]
    for key, field in (
        ("energy_today", "E-Today"),
        ("energy_month", "E-Month"),
        ("energy_year", "E-Year"),
        ("energy_total", "E-Total"),
    ):
        out[key] = _unit_value(data.get(field), _ENERGY_TO_KWH)[0]
    co2 = data.get("CO2Avoided")
    if isinstance(co2, dict):
        out["co2_avoided"] = to_number(co2.get("value"))
        out["co2_avoided_unit"] = co2.get("unit") or None
    else:
        out["co2_avoided"] = to_number(co2)
        out["co2_avoided_unit"] = None
    income = data.get("TotalYield")
    if isinstance(income, dict):
        out["income_total"] = to_number(income.get("value"))
        out["income_unit"] = income.get("unit") or None
    else:
        out["income_total"] = to_number(income)
        out["income_unit"] = None
    return out


def parse_device_list(data: list[dict[str, Any]] | None) -> dict[str, Any]:
    """Parse /pro/getDeviceListPro data into loggers and inverters."""
    loggers: list[dict[str, Any]] = []
    inverters: dict[str, dict[str, Any]] = {}
    for item in data or []:
        if not isinstance(item, dict):
            continue
        psn = item.get("psn")
        pstate = _int_or_none(item.get("pstate"))
        loggers.append(
            {"psn": psn, "state": PMU_STATE.get(pstate, "unknown") if pstate is not None else None}
        )
        for inv in item.get("inverters") or []:
            isn = inv.get("isn")
            if not isn:
                continue
            istate = _int_or_none(inv.get("istate"))
            inverters[isn] = {
                "psn": psn,
                "state": INVERTER_STATE.get(istate, "unknown") if istate is not None else None,
                "last_communication": inv.get("ludt") or None,
            }
    return {"loggers": loggers, "inverters": inverters}


# Inverter telemetry: key -> (factor, digits)
INVERTER_FIELDS: dict[str, tuple[str, float]] = {
    "ac_power": ("pac", 1),
    "reactive_power": ("prc", 1),
    "apparent_power": ("sac", 1),
    "power_factor": ("pf", 0.01),
    "energy_today": ("etd", 0.1),
    "energy_total": ("eto", 0.1),
    "grid_connection_hours": ("hto", 1),
    "temperature_heatsink": ("cf", 0.1),
    "temperature_phase_u": ("tu", 0.1),
    "temperature_phase_v": ("tv", 0.1),
    "temperature_phase_w": ("tw", 0.1),
    "temperature_boost": ("cb", 0.1),
    "bus_voltage": ("bv", 0.1),
    "mppt1_voltage": ("v1", 0.1),
    "mppt2_voltage": ("v2", 0.1),
    "mppt3_voltage": ("v3", 0.1),
    "mppt4_voltage": ("v4", 0.1),
    "mppt1_current": ("i1", 0.01),
    "mppt2_current": ("i2", 0.01),
    "mppt3_current": ("i3", 0.01),
    "mppt4_current": ("i4", 0.01),
    "string1_current": ("s1", 0.1),
    "string2_current": ("s2", 0.1),
    "string3_current": ("s3", 0.1),
    "string4_current": ("s4", 0.1),
    "string5_current": ("s5", 0.1),
    "string6_current": ("s6", 0.1),
    "string7_current": ("s7", 0.1),
    "string8_current": ("s8", 0.1),
    "ac_voltage_l1": ("va1", 0.1),
    "ac_voltage_l2": ("va2", 0.1),
    "ac_voltage_l3": ("va3", 0.1),
    "ac_current_l1": ("ia1", 0.1),
    "ac_current_l2": ("ia2", 0.1),
    "ac_current_l3": ("ia3", 0.1),
    "frequency": ("fac", 0.01),
    "load_voltage": ("loadVoltage", 0.1),
    "load_current": ("loadCurrent", 0.1),
    "load_frequency": ("loadFrequency", 0.01),
    "load_power": ("loadActivePower", 1),
    "load_energy_today": ("loadDailyEnergy", 0.1),
    "load_energy_total": ("loadTotalEnergy", 0.1),
    "pv_power": ("bat0", 1),
    "pv_energy_today": ("bat1", 0.1),
    "pv_energy_total": ("bat2", 0.1),
}

# Battery batArr index -> (name, factor)
BATTERY_FIELDS: dict[str, tuple[int, float]] = {
    "status_code": (3, 1),
    "voltage": (6, 0.01),
    "current": (7, 0.1),
    "power": (8, 1),
    "temperature": (9, 0.1),
    "soc": (10, 1),
    "soh": (11, 1),
    "charge_today": (12, 0.1),
    "discharge_today": (13, 0.1),
    "max_charge_current": (15, 0.1),
    "max_discharge_current": (16, 0.1),
    "grid_charge_today": (17, 0.1),
    "grid_charge_total": (18, 0.1),
}


def signed_battery_flow(value: float | None, status: str | None) -> float | None:
    """Sign battery power/current for the Home Assistant Energy Dashboard.

    The Pro Cloud ``batArr`` power and current fields arrive as unsigned
    magnitudes even while the battery is discharging. Home Assistant's
    Energy Dashboard *Standard* convention is house-centric:

    - positive W / A = discharging (energy leaving the battery)
    - negative W / A = charging (energy entering the battery)

    Status is the reliable direction: ``charging`` -> ``-abs(value)``,
    ``discharging`` -> ``+abs(value)``, ``idle`` -> ``0``. Already-signed
    API values are normalised the same way so a firmware that does send a
    sign cannot invert the dashboard. Unknown / fault / missing status
    leaves the scaled API value unchanged.
    """
    if value is None:
        return None
    if status == "idle":
        return 0.0
    magnitude = abs(value)
    if magnitude == 0:
        return 0.0
    if status == "charging":
        return -magnitude
    if status == "discharging":
        return magnitude
    return value


def parse_battery(info: dict[str, Any]) -> dict[str, Any]:
    """Parse one batteryInfos entry."""
    arr = info.get("batArr") or []
    out: dict[str, Any] = {
        "serial": info.get("batSn") or None,
        "rated_capacity": to_number(info.get("ratedCapacity")),
        "cycle_count": to_number(info.get("cycletime")),
    }
    for name, (idx, factor) in BATTERY_FIELDS.items():
        raw = arr[idx] if idx < len(arr) else None
        out[name] = scaled(raw, factor)
    code = out.get("status_code")
    out["status"] = BATTERY_STATUS.get(int(code)) if code is not None else None
    if out["status"] is None and code is not None:
        out["status"] = f"unknown_{int(code)}"
    out["power"] = signed_battery_flow(out.get("power"), out.get("status"))
    out["current"] = signed_battery_flow(out.get("current"), out.get("status"))
    return out


def battery_is_real(bat: dict[str, Any]) -> bool:
    """True if the battery entry describes a connected battery.

    The API repeats batteryInfos entries with no serial and 0 V; those are
    placeholders, and an inverter without a battery reports 0 V as well.
    """
    if not bat.get("serial"):
        return False
    voltage = bat.get("voltage")
    return voltage is not None and voltage > 0


def parse_inverter(raw: dict[str, Any]) -> dict[str, Any]:
    """Parse one /pro/getLastTsDataPro record (never keeps the apikey)."""
    out: dict[str, Any] = {
        "serial": raw.get("sn"),
        "timestamp": raw.get("tim") or None,
        "error_code": _int_or_none(raw.get("er")),
        "warning_code": _int_or_none(raw.get("wn0")),
    }
    for name, (key, factor) in INVERTER_FIELDS.items():
        if key in raw:
            out[name] = scaled(raw.get(key), factor)
    batteries = []
    seen: set[str] = set()
    for info in raw.get("batteryInfos") or []:
        if not isinstance(info, dict):
            continue
        bat = parse_battery(info)
        if battery_is_real(bat) and bat["serial"] not in seen:
            seen.add(bat["serial"])
            batteries.append(bat)
    out["batteries"] = batteries
    return out


def build_dataset(
    overview: dict[str, Any] | None,
    device_list: list[dict[str, Any]] | None,
    last_ts: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    """Combine the three responses into the coordinator dataset."""
    devices = parse_device_list(device_list)
    plant = parse_plant_overview(overview)
    loggers = devices["loggers"]
    plant["logger_serial"] = loggers[0]["psn"] if loggers else None
    plant["logger_state"] = loggers[0]["state"] if loggers else None

    inverters: dict[str, dict[str, Any]] = {}
    for sn, meta in devices["inverters"].items():
        inverters[sn] = dict(meta)
    for raw in last_ts or []:
        if not isinstance(raw, dict) or not raw.get("sn"):
            continue
        sn = raw["sn"]
        parsed = parse_inverter(raw)
        inverters.setdefault(sn, {}).update(parsed)
    return {"plant": plant, "inverters": inverters}


# ---------------------------------------------------------------------------
# ProCloud portal smart meter (meterListV2), added in v1.1.0
# ---------------------------------------------------------------------------

METER_STATUS = {0: "Offline", 1: "Normal", 2: "Warning", 3: "Fault", 9: "Inactive"}


def _portal_number(value: Any) -> float | None:
    """Portal values: numbers or strings; None / '' / '--' / non-numeric -> None."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, str):
        value = value.strip().replace(",", "")
        if not value or value.strip("-") == "":
            return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    if num != num or num in (float("inf"), float("-inf")):
        return None
    return num


def convert_power_to_w(value: Any, unit: Any) -> float | None:
    """Normalise a portal power value to W (W / kW / MW)."""
    num = _portal_number(value)
    if num is None:
        return None
    factor = _POWER_TO_W.get(str(unit or "W").strip().lower(), 1.0)
    result = round(num * factor, 3)
    return 0.0 if result == 0 else result


def convert_energy_to_kwh(value: Any, unit: Any) -> float | None:
    """Normalise a portal energy value to kWh (Wh / kWh / MWh / GWh)."""
    num = _portal_number(value)
    if num is None:
        return None
    factor = _ENERGY_TO_KWH.get(str(unit or "kWh").strip().lower(), 1.0)
    result = round(num * factor, 3)
    return 0.0 if result == 0 else result


def _clean_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def parse_meter(raw: dict[str, Any], collector_sn: str | None = None) -> dict[str, Any] | None:
    """Parse one meter dict from meterListV2."""
    msno = _clean_str(raw.get("msno"))
    if not msno:
        return None
    status = _portal_number(raw.get("status"))
    status_int = int(status) if status is not None else None
    return {
        "serial": msno,
        "collector_serial": _clean_str(raw.get("psno")) or collector_sn,
        "model": _clean_str(raw.get("model")) or "Smart meter",
        "status": METER_STATUS.get(status_int, str(status_int) if status_int is not None else None),
        "status_code": status_int,
        "sub_type": _portal_number(raw.get("subType")),
        "meter_type": _portal_number(raw.get("meterType")),
        "grid_power": convert_power_to_w(raw.get("power"), raw.get("power_u")),
        "grid_import_today": convert_energy_to_kwh(raw.get("i_today"), raw.get("i_today_u")),
        "grid_export_today": convert_energy_to_kwh(raw.get("o_today"), raw.get("o_today_u")),
        "grid_import_total": convert_energy_to_kwh(raw.get("i_total"), raw.get("i_total_u")),
        "grid_export_total": convert_energy_to_kwh(raw.get("o_total"), raw.get("o_total_u")),
    }


def parse_meter_list(payload: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Extract and parse all meters from a meterListV2 response."""
    payload = payload or {}
    result = payload.get("result")
    if isinstance(result, dict):
        records = result.get("records")
    elif isinstance(result, list):
        records = result
    else:
        records = None
    meters: list[dict[str, Any]] = []
    seen: set[str] = set()
    for record in records or []:
        if not isinstance(record, dict):
            continue
        collector = _clean_str(record.get("psno"))
        meter_list = record.get("meterList")
        if meter_list is None and record.get("msno"):
            meter_list = [record]  # tolerate a flat record
        for raw in meter_list or []:
            if not isinstance(raw, dict):
                continue
            meter = parse_meter(raw, collector)
            if meter and meter["serial"] not in seen:
                seen.add(meter["serial"])
                meters.append(meter)
    return meters
