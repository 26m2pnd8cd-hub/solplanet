"""Standalone unit tests for Solplanet Pro Cloud parsing.

``parser.py`` has no Home Assistant imports, so these tests load it directly
and do not need a Home Assistant install.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

PARSER_PATH = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "solplanet_pro"
    / "parser.py"
)
_SPEC = importlib.util.spec_from_file_location("solplanet_parser", PARSER_PATH)
assert _SPEC is not None and _SPEC.loader is not None
parser = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(parser)


def _bat_arr(
    *,
    status_code: int | float | None = 3,
    voltage_raw: float = 52850,
    current_raw: float = 15,
    power_raw: float = 792,
    extra: dict[int, float] | None = None,
) -> list[float | None]:
    """Build a batArr with the live habib field layout."""
    arr: list[float | None] = [None] * 19
    arr[3] = status_code
    arr[6] = voltage_raw
    arr[7] = current_raw
    arr[8] = power_raw
    arr[9] = 250
    arr[10] = 64
    arr[11] = 98
    arr[12] = 12
    arr[13] = 32
    arr[15] = 250
    arr[16] = 250
    arr[17] = 0
    arr[18] = 10
    if extra:
        for idx, value in extra.items():
            arr[idx] = value
    return arr


def _battery(**kwargs) -> dict:
    return parser.parse_battery(
        {
            "batSn": "CH23020266250058",
            "ratedCapacity": 100,
            "cycletime": 12,
            "batArr": _bat_arr(**kwargs),
        }
    )


def test_live_habib_discharge_is_positive_for_ha_standard():
    """Plant habib: discharging, 1.5 A, 528.5 V, unsigned +792 W from the API."""
    bat = _battery(status_code=3, current_raw=15, power_raw=792, voltage_raw=52850)
    assert bat["status"] == "discharging"
    assert bat["voltage"] == 528.5
    assert bat["current"] == 1.5
    assert bat["power"] == 792.0
    assert bat["discharge_today"] == 3.2


def test_charging_unsigned_magnitude_becomes_negative():
    bat = _battery(status_code=2, current_raw=15, power_raw=792)
    assert bat["status"] == "charging"
    assert bat["power"] == -792.0
    assert bat["current"] == -1.5


def test_idle_forces_power_and_current_to_zero():
    bat = _battery(status_code=1, current_raw=4, power_raw=120)
    assert bat["status"] == "idle"
    assert bat["power"] == 0.0
    assert bat["current"] == 0.0


@pytest.mark.parametrize(
    ("status_code", "power_raw", "current_raw", "expected_power", "expected_current"),
    [
        (2, -792, -15, -792.0, -1.5),  # already-negative charging stays charging
        (2, 792, 15, -792.0, -1.5),  # unsigned charging becomes negative
        (3, -792, -15, 792.0, 1.5),  # already-negative discharge becomes positive
        (3, 792, 15, 792.0, 1.5),  # unsigned discharge stays positive
        (1, -50, -2, 0.0, 0.0),
        (1, 50, 2, 0.0, 0.0),
    ],
)
def test_signed_and_unsigned_api_values(
    status_code, power_raw, current_raw, expected_power, expected_current
):
    bat = _battery(
        status_code=status_code, power_raw=power_raw, current_raw=current_raw
    )
    assert bat["power"] == expected_power
    assert bat["current"] == expected_current


def test_missing_status_leaves_scaled_values_unchanged():
    bat = _battery(status_code=None, power_raw=-400, current_raw=-8)
    assert bat["status"] is None
    assert bat["power"] == -400.0
    assert bat["current"] == -0.8


def test_fault_status_leaves_scaled_values_unchanged():
    bat = _battery(status_code=4, power_raw=250, current_raw=5)
    assert bat["status"] == "fault"
    assert bat["power"] == 250.0
    assert bat["current"] == 0.5


def test_signed_battery_flow_helper():
    assert parser.signed_battery_flow(None, "charging") is None
    assert parser.signed_battery_flow(0, "discharging") == 0.0
    assert parser.signed_battery_flow(100, "charging") == -100.0
    assert parser.signed_battery_flow(-100, "discharging") == 100.0
    assert parser.signed_battery_flow(12, "idle") == 0.0
    assert parser.signed_battery_flow(-12, None) == -12.0


def test_placeholder_battery_is_ignored():
    parsed = parser.parse_inverter(
        {
            "sn": "INV1",
            "batteryInfos": [
                {"batSn": "", "batArr": _bat_arr()},
                {
                    "batSn": "CH23020266250058",
                    "batArr": _bat_arr(voltage_raw=0),
                },
                {
                    "batSn": "CH23020266250058",
                    "ratedCapacity": 100,
                    "batArr": _bat_arr(),
                },
            ],
        }
    )
    assert [b["serial"] for b in parsed["batteries"]] == ["CH23020266250058"]
    assert parsed["batteries"][0]["power"] == 792.0


def test_sentinel_battery_power_stays_unknown():
    bat = _battery(power_raw=65535, current_raw=32767)
    assert bat["power"] is None
    assert bat["current"] is None


def test_meter_power_sign_is_unchanged():
    meter = parser.parse_meter(
        {
            "msno": "M1",
            "power": -1.25,
            "power_u": "kW",
            "i_today": 3.2,
            "i_today_u": "kWh",
            "o_today": 1.1,
            "o_today_u": "kWh",
            "i_total": 100,
            "i_total_u": "kWh",
            "o_total": 40,
            "o_total_u": "kWh",
            "status": 1,
        }
    )
    assert meter is not None
    assert meter["grid_power"] == -1250.0
    assert meter["grid_import_today"] == 3.2


def test_scaled_avoids_negative_zero():
    assert parser.scaled(-0.0) == 0.0
    assert parser.scaled("-0") == 0.0
