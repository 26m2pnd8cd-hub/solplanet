"""Sensor platform for Solplanet Pro Cloud."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    PERCENTAGE,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfPower,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    CONF_PLANT_NAME,
    DEFAULT_PLANT_NAME,
    DOMAIN,
    MANUFACTURER,
    METER_MANUFACTURER,
)
from .coordinator import SolplanetProCoordinator

M = SensorStateClass.MEASUREMENT
TI = SensorStateClass.TOTAL_INCREASING
T = SensorStateClass.TOTAL


@dataclass(frozen=True, kw_only=True)
class SolplanetSensorDescription(SensorEntityDescription):
    """Sensor description with a value function over the parsed dict."""

    value_fn: Callable[[dict[str, Any]], Any] | None = None
    unit_fn: Callable[[dict[str, Any]], str | None] | None = None
    requires: str | None = None  # raw key that must exist in parsed data


def _v(key: str) -> Callable[[dict[str, Any]], Any]:
    return lambda d: d.get(key)


def _power(key: str, name: str, enabled: bool = True) -> SolplanetSensorDescription:
    return SolplanetSensorDescription(
        key=key, translation_key=key, name=name,
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=M, value_fn=_v(key), requires=key,
        entity_registry_enabled_default=enabled,
    )


def _energy(key: str, name: str, total_increasing: bool = True) -> SolplanetSensorDescription:
    return SolplanetSensorDescription(
        key=key, translation_key=key, name=name,
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=TI if total_increasing else T, value_fn=_v(key), requires=key,
    )


def _volt(key: str, name: str, enabled: bool = True) -> SolplanetSensorDescription:
    return SolplanetSensorDescription(
        key=key, translation_key=key, name=name,
        device_class=SensorDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        state_class=M, value_fn=_v(key), requires=key,
        entity_registry_enabled_default=enabled,
    )


def _amp(key: str, name: str, enabled: bool = True) -> SolplanetSensorDescription:
    return SolplanetSensorDescription(
        key=key, translation_key=key, name=name,
        device_class=SensorDeviceClass.CURRENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        state_class=M, value_fn=_v(key), requires=key,
        entity_registry_enabled_default=enabled,
    )


def _temp(key: str, name: str, enabled: bool = True) -> SolplanetSensorDescription:
    return SolplanetSensorDescription(
        key=key, translation_key=key, name=name,
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=M, value_fn=_v(key), requires=key,
        entity_registry_enabled_default=enabled,
    )


def _diag(key: str, name: str, enabled: bool = True) -> SolplanetSensorDescription:
    return SolplanetSensorDescription(
        key=key, translation_key=key, name=name,
        entity_category=EntityCategory.DIAGNOSTIC, value_fn=_v(key), requires=key,
        entity_registry_enabled_default=enabled,
    )


PLANT_SENSORS: tuple[SolplanetSensorDescription, ...] = (
    _power("power", "Power"),
    _energy("energy_today", "Energy today"),
    SolplanetSensorDescription(
        key="energy_month", translation_key="energy_month", name="Energy this month",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=T, value_fn=_v("energy_month"), requires="energy_month",
    ),
    SolplanetSensorDescription(
        key="energy_year", translation_key="energy_year", name="Energy this year",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=T, value_fn=_v("energy_year"), requires="energy_year",
    ),
    _energy("energy_total", "Energy total"),
    SolplanetSensorDescription(
        key="co2_avoided", translation_key="co2_avoided", name="CO2 avoided",
        state_class=T, value_fn=_v("co2_avoided"), requires="co2_avoided",
        unit_fn=lambda d: {"t": "t", "kg": "kg"}.get(
            str(d.get("co2_avoided_unit") or "").lower(), d.get("co2_avoided_unit")
        ),
        icon="mdi:molecule-co2",
    ),
    SolplanetSensorDescription(
        key="income_total", translation_key="income_total", name="Total income",
        device_class=SensorDeviceClass.MONETARY,
        state_class=T, value_fn=_v("income_total"), requires="income_total",
        unit_fn=lambda d: {"€": "EUR", "$": "USD"}.get(
            d.get("income_unit"), d.get("income_unit")
        ),
    ),
    _diag("status", "Plant status"),
    _diag("logger_state", "Ai-Hub state"),
    _diag("last_update", "Last update"),
)

INVERTER_SENSORS: tuple[SolplanetSensorDescription, ...] = (
    _power("ac_power", "AC power"),
    SolplanetSensorDescription(
        key="reactive_power", translation_key="reactive_power", name="Reactive power",
        device_class=SensorDeviceClass.REACTIVE_POWER,
        native_unit_of_measurement="var", state_class=M,
        value_fn=_v("reactive_power"), requires="reactive_power",
        entity_registry_enabled_default=False,
    ),
    SolplanetSensorDescription(
        key="apparent_power", translation_key="apparent_power", name="Apparent power",
        device_class=SensorDeviceClass.APPARENT_POWER,
        native_unit_of_measurement="VA", state_class=M,
        value_fn=_v("apparent_power"), requires="apparent_power",
        entity_registry_enabled_default=False,
    ),
    SolplanetSensorDescription(
        key="power_factor", translation_key="power_factor", name="Power factor",
        device_class=SensorDeviceClass.POWER_FACTOR, state_class=M,
        value_fn=_v("power_factor"), requires="power_factor",
        entity_registry_enabled_default=False,
    ),
    _energy("energy_today", "Energy today"),
    _energy("energy_total", "Energy total"),
    SolplanetSensorDescription(
        key="grid_connection_hours", translation_key="grid_connection_hours",
        name="Grid connection hours",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.HOURS,
        state_class=TI, value_fn=_v("grid_connection_hours"),
        requires="grid_connection_hours", entity_registry_enabled_default=False,
    ),
    _power("pv_power", "PV power"),
    _energy("pv_energy_today", "PV energy today"),
    _energy("pv_energy_total", "PV energy total"),
    *(
        _volt(f"mppt{n}_voltage", f"MPPT {n} voltage")
        for n in range(1, 5)
    ),
    *(
        _amp(f"mppt{n}_current", f"MPPT {n} current")
        for n in range(1, 5)
    ),
    *(
        _amp(f"string{n}_current", f"String {n} current", enabled=False)
        for n in range(1, 9)
    ),
    *(_volt(f"ac_voltage_l{n}", f"AC voltage L{n}") for n in range(1, 4)),
    *(_amp(f"ac_current_l{n}", f"AC current L{n}") for n in range(1, 4)),
    SolplanetSensorDescription(
        key="frequency", translation_key="frequency", name="Grid frequency",
        device_class=SensorDeviceClass.FREQUENCY,
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
        state_class=M, value_fn=_v("frequency"), requires="frequency",
    ),
    _volt("bus_voltage", "Bus voltage", enabled=False),
    _temp("temperature_heatsink", "Heat sink temperature"),
    _temp("temperature_boost", "Boost temperature", enabled=False),
    _temp("temperature_phase_u", "Phase U temperature", enabled=False),
    _temp("temperature_phase_v", "Phase V temperature", enabled=False),
    _temp("temperature_phase_w", "Phase W temperature", enabled=False),
    _volt("load_voltage", "Backup load voltage", enabled=False),
    _amp("load_current", "Backup load current", enabled=False),
    _power("load_power", "Backup load power", enabled=False),
    _energy("load_energy_today", "Backup load energy today"),
    _energy("load_energy_total", "Backup load energy total"),
    _diag("state", "Inverter state"),
    _diag("error_code", "Error code"),
    _diag("warning_code", "Warning code"),
    _diag("last_communication", "Last communication", enabled=False),
    _diag("timestamp", "Data timestamp", enabled=False),
)
# Backup load energy keys are disabled by default? keep enabled; harmless.

BATTERY_SENSORS: tuple[SolplanetSensorDescription, ...] = (
    SolplanetSensorDescription(
        key="soc", translation_key="battery_soc", name="Battery state of charge",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE, state_class=M, value_fn=_v("soc"),
    ),
    SolplanetSensorDescription(
        key="soh", translation_key="battery_soh", name="Battery state of health",
        native_unit_of_measurement=PERCENTAGE, state_class=M, value_fn=_v("soh"),
        icon="mdi:battery-heart-variant",
    ),
    _volt("voltage", "Battery voltage"),
    _amp("current", "Battery current"),
    _power("power", "Battery power"),
    _temp("temperature", "Battery temperature"),
    _energy("charge_today", "Battery charge today"),
    _energy("discharge_today", "Battery discharge today"),
    _energy("grid_charge_today", "Battery grid charge today"),
    _energy("grid_charge_total", "Battery grid charge total"),
    _amp("max_charge_current", "Battery max charge current", enabled=False),
    _amp("max_discharge_current", "Battery max discharge current", enabled=False),
    SolplanetSensorDescription(
        key="rated_capacity", translation_key="battery_rated_capacity",
        name="Battery rated capacity", native_unit_of_measurement="Ah",
        entity_category=EntityCategory.DIAGNOSTIC, value_fn=_v("rated_capacity"),
        entity_registry_enabled_default=False,
    ),
    SolplanetSensorDescription(
        key="cycle_count", translation_key="battery_cycle_count",
        name="Battery cycle count", state_class=TI,
        entity_category=EntityCategory.DIAGNOSTIC, value_fn=_v("cycle_count"),
        entity_registry_enabled_default=False,
    ),
    SolplanetSensorDescription(
        key="status", translation_key="battery_status", name="Battery status",
        entity_category=EntityCategory.DIAGNOSTIC, value_fn=_v("status"),
    ),
)


# Battery sensors reuse generic keys (power, voltage, ...); give them their own
# translation keys so they don't collide with plant/inverter names.
METER_SENSORS: tuple[SolplanetSensorDescription, ...] = (
    SolplanetSensorDescription(
        key="grid_power", translation_key="meter_grid_power", name="Grid power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=M, value_fn=_v("grid_power"),
    ),
    SolplanetSensorDescription(
        key="grid_import_today", translation_key="meter_grid_import_today",
        name="Grid import today",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=TI, value_fn=_v("grid_import_today"),
    ),
    SolplanetSensorDescription(
        key="grid_export_today", translation_key="meter_grid_export_today",
        name="Grid export today",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=TI, value_fn=_v("grid_export_today"),
    ),
    SolplanetSensorDescription(
        key="grid_import_total", translation_key="meter_grid_import_total",
        name="Grid import total",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=TI, value_fn=_v("grid_import_total"),
    ),
    SolplanetSensorDescription(
        key="grid_export_total", translation_key="meter_grid_export_total",
        name="Grid export total",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=TI, value_fn=_v("grid_export_total"),
    ),
    SolplanetSensorDescription(
        key="status", translation_key="meter_status", name="Meter status",
        entity_category=EntityCategory.DIAGNOSTIC, value_fn=_v("status"),
    ),
)


BATTERY_SENSORS = tuple(
    d if (d.translation_key or "").startswith("battery_")
    else replace(d, translation_key=f"battery_{d.key}")
    for d in BATTERY_SENSORS
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up sensors, adding new inverters/batteries as they appear."""
    coordinator: SolplanetProCoordinator = hass.data[DOMAIN][entry.entry_id]
    plant_name = entry.data.get(CONF_PLANT_NAME) or DEFAULT_PLANT_NAME
    plant_id = entry.unique_id or entry.entry_id
    known: set[str] = set()

    @callback
    def _add_new() -> None:
        data = coordinator.data or {}
        new: list[SensorEntity] = []
        if "plant" not in known:
            known.add("plant")
            for desc in PLANT_SENSORS:
                new.append(SolplanetPlantSensor(coordinator, desc, plant_id, plant_name))
        for sn, inv in (data.get("inverters") or {}).items():
            if f"inv:{sn}" not in known:
                known.add(f"inv:{sn}")
                for desc in INVERTER_SENSORS:
                    if desc.requires and desc.requires not in inv:
                        continue
                    new.append(
                        SolplanetInverterSensor(coordinator, desc, plant_id, plant_name, sn)
                    )
            for bat in inv.get("batteries") or []:
                bsn = bat["serial"]
                if f"bat:{bsn}" in known:
                    continue
                known.add(f"bat:{bsn}")
                for desc in BATTERY_SENSORS:
                    new.append(
                        SolplanetBatterySensor(
                            coordinator, desc, plant_id, plant_name, sn, bsn
                        )
                    )
        for meter in data.get("meters") or []:
            msno = meter.get("serial")
            if not msno or f"meter:{msno}" in known:
                continue
            known.add(f"meter:{msno}")
            for desc in METER_SENSORS:
                new.append(
                    SolplanetMeterSensor(coordinator, desc, plant_id, msno, meter)
                )
        if new:
            async_add_entities(new)

    _add_new()
    entry.async_on_unload(coordinator.async_add_listener(_add_new))


class _Base(CoordinatorEntity[SolplanetProCoordinator], SensorEntity):
    entity_description: SolplanetSensorDescription
    _attr_has_entity_name = True

    def __init__(self, coordinator: SolplanetProCoordinator, description: SolplanetSensorDescription) -> None:
        super().__init__(coordinator)
        self.entity_description = description

    def _source(self) -> dict[str, Any] | None:
        raise NotImplementedError

    @property
    def native_value(self) -> Any:
        src = self._source()
        if src is None:
            return None
        fn = self.entity_description.value_fn
        return fn(src) if fn else src.get(self.entity_description.key)

    @property
    def native_unit_of_measurement(self) -> str | None:
        if self.entity_description.unit_fn:
            src = self._source() or {}
            return self.entity_description.unit_fn(src)
        return self.entity_description.native_unit_of_measurement


class SolplanetPlantSensor(_Base):
    def __init__(self, coordinator, description, plant_id: str, plant_name: str) -> None:
        super().__init__(coordinator, description)
        self._attr_unique_id = f"{plant_id}_plant_{description.key}"
        logger = ((coordinator.data or {}).get("plant") or {}).get("logger_serial")
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{plant_id}_plant")},
            name=f"Solplanet {plant_name}",
            manufacturer=MANUFACTURER,
            model="Ai-Hub" if logger else "Plant",
            serial_number=logger,
        )

    def _source(self) -> dict[str, Any] | None:
        return (self.coordinator.data or {}).get("plant")


class SolplanetInverterSensor(_Base):
    def __init__(self, coordinator, description, plant_id: str, plant_name: str, sn: str) -> None:
        super().__init__(coordinator, description)
        self._sn = sn
        self._attr_unique_id = f"{plant_id}_inv_{sn}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{plant_id}_inv_{sn}")},
            name=f"Solplanet inverter {sn}",
            manufacturer=MANUFACTURER,
            model="Inverter",
            serial_number=sn,
            via_device=(DOMAIN, f"{plant_id}_plant"),
        )

    def _source(self) -> dict[str, Any] | None:
        return ((self.coordinator.data or {}).get("inverters") or {}).get(self._sn)


class SolplanetBatterySensor(_Base):
    def __init__(self, coordinator, description, plant_id, plant_name, sn: str, bsn: str) -> None:
        super().__init__(coordinator, description)
        self._sn = sn
        self._bsn = bsn
        self._attr_unique_id = f"{plant_id}_bat_{bsn}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{plant_id}_bat_{bsn}")},
            name=f"Solplanet battery {bsn}",
            manufacturer=MANUFACTURER,
            model="Battery",
            serial_number=bsn,
            via_device=(DOMAIN, f"{plant_id}_inv_{sn}"),
        )

    def _source(self) -> dict[str, Any] | None:
        inv = ((self.coordinator.data or {}).get("inverters") or {}).get(self._sn) or {}
        for bat in inv.get("batteries") or []:
            if bat.get("serial") == self._bsn:
                return bat
        return None

    @property
    def available(self) -> bool:
        return super().available and self._source() is not None


class SolplanetMeterSensor(_Base):
    """Smart meter read from the ProCloud portal (optional, v1.1.0)."""

    def __init__(self, coordinator, description, plant_id: str, msno: str, meter: dict[str, Any]) -> None:
        super().__init__(coordinator, description)
        self._msno = msno
        self._attr_unique_id = f"meter_{msno}_{description.key}"
        model = meter.get("model") or "Smart meter"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"meter_{msno}")},
            name=f"Solplanet Meter {model} ({msno})",
            manufacturer=METER_MANUFACTURER,
            model=model,
            serial_number=msno,
            via_device=(DOMAIN, f"{plant_id}_plant"),
        )

    def _source(self) -> dict[str, Any] | None:
        for meter in (self.coordinator.data or {}).get("meters") or []:
            if meter.get("serial") == self._msno:
                return meter
        return None

    @property
    def available(self) -> bool:
        return super().available and self._source() is not None
