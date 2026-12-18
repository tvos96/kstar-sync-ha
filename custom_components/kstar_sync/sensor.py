from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfEnergy, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import KstarCoordinator


def _num(data: dict[str, Any], key: str) -> float | None:
    try:
        return float(data["logic"][key])
    except (KeyError, TypeError, ValueError):
        return None


def _battery_power(data: dict[str, Any]) -> float | None:
    """Signed battery power in W: positive = discharging, negative = charging (HA convention)."""
    p = _num(data, "battery_power")
    if p is None:
        return None
    status = str((data.get("version") or {}).get("DCDC Status", "")).lower()
    if "discharg" in status:
        return abs(p)
    if "charg" in status:
        return -abs(p)
    return p


def _charge(data: dict[str, Any]) -> float | None:
    p = _battery_power(data)
    return None if p is None else max(0.0, -p)


def _discharge(data: dict[str, Any]) -> float | None:
    p = _battery_power(data)
    return None if p is None else max(0.0, p)


@dataclass(frozen=True, kw_only=True)
class KstarSensorDescription(SensorEntityDescription):
    value: Callable[[dict[str, Any]], Any]


def _power(key: str, name: str, icon: str | None = None, enabled: bool = True) -> KstarSensorDescription:
    return KstarSensorDescription(
        key=key,
        name=name,
        icon=icon,
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=enabled,
        value=lambda d, k=key: _num(d, k),
    )


def _status(key: str, name: str) -> KstarSensorDescription:
    return KstarSensorDescription(
        key="status_" + key.lower().replace(" ", "_"),
        name=name,
        icon="mdi:information-outline",
        value=lambda d, k=key: (d.get("version") or {}).get(k),
    )


SENSORS: tuple[KstarSensorDescription, ...] = (
    KstarSensorDescription(
        key="battery_soc",
        name="Batterij laadniveau",
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda d: _num(d, "battery_soc"),
    ),
    KstarSensorDescription(
        key="battery_power",
        name="Batterij vermogen",
        icon="mdi:battery-charging",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        value=_battery_power,
    ),
    KstarSensorDescription(
        key="battery_charge_power",
        name="Batterij laadvermogen",
        icon="mdi:battery-arrow-up",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        value=_charge,
    ),
    KstarSensorDescription(
        key="battery_discharge_power",
        name="Batterij ontlaadvermogen",
        icon="mdi:battery-arrow-down",
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        value=_discharge,
    ),
    _power("load_power", "Huisverbruik", "mdi:home-lightning-bolt"),
    _power("grid_power", "Netvermogen", "mdi:transmission-tower"),
    _power("inver_power", "Omvormer vermogen", "mdi:sine-wave"),
    _power("pv_power", "Zonnepanelen vermogen (DC)", "mdi:solar-power"),
    _power("ac_couple_power", "AC-gekoppeld vermogen", "mdi:solar-power-variant"),
    _power("backup_load", "Noodstroomgroep vermogen", "mdi:power-plug-battery", enabled=False),
    _status("System Status", "Systeemstatus"),
    _status("INV Status", "Omvormerstatus"),
    _status("DCDC Status", "Batterijstatus"),
    _status("System Application Scenario", "Werkmodus"),
)

# Energy counters from the portal's overview; names are translated for the UI.
_WORDS = [
    ("Daily", "vandaag"), ("Monthly", "deze maand"), ("Yearly", "dit jaar"), ("Total", "totaal"),
]
_ENERGY_HINT = re.compile(r"generation|consumption|charg|purchase|sell|energy|feed|discharg", re.I)


def _energy_name(key: str) -> str:
    period = next((nl for en, nl in _WORDS if key.startswith(en + " ") or f" {en} " in f" {key} "), "")
    rest = key
    for en, _ in _WORDS:
        rest = re.sub(rf"\b{en}\b", "", rest)
    rest = " ".join(rest.split())
    names = {
        "PV Generation": "Zonne-opwek (KSTAR)",
        "Energy Consumption Purchase": "Netafname (KSTAR)",
        "Energy Consumption Sell": "Teruglevering (KSTAR)",
        "Load Energy Consumption": "Huisverbruik energie",
        "Battery Charge": "Batterij geladen",
        "Battery Discharge": "Batterij ontladen",
        "Battery Charging": "Batterij geladen",
        "Battery Discharging": "Batterij ontladen",
        "Battery Charge Energy": "Batterij geladen",
        "Battery Discharge Energy": "Batterij ontladen",
    }
    label = names.get(rest, rest)
    return f"{label} {period}".strip()


class KstarSensor(CoordinatorEntity[KstarCoordinator], SensorEntity):
    _attr_has_entity_name = True
    entity_description: KstarSensorDescription

    def __init__(self, coordinator: KstarCoordinator, description: KstarSensorDescription, uid: str) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{uid}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, uid)},
            name="KSTAR thuisbatterij",
            manufacturer="KSTAR",
            model=coordinator.model,
        )

    @property
    def native_value(self) -> Any:
        if not self.coordinator.data:
            return None
        return self.entity_description.value(self.coordinator.data)


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: KstarCoordinator = entry.runtime_data
    uid = entry.unique_id or entry.entry_id
    entities: list[SensorEntity] = [KstarSensor(coordinator, d, uid) for d in SENSORS]
    for key in sorted((coordinator.data or {}).get("energy", {})):
        if not _ENERGY_HINT.search(key):
            continue
        slug = re.sub(r"[^a-z0-9]+", "_", key.lower()).strip("_")
        main = key.startswith("Daily") or key.startswith("Total") or " Daily " in key or " Total " in key
        desc = KstarSensorDescription(
            key="energy_" + slug,
            name=_energy_name(key),
            native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
            device_class=SensorDeviceClass.ENERGY,
            state_class=SensorStateClass.TOTAL_INCREASING,
            entity_registry_enabled_default=main,
            value=lambda d, k=key: (d.get("energy") or {}).get(k),
        )
        entities.append(KstarSensor(coordinator, desc, uid))
    async_add_entities(entities)
