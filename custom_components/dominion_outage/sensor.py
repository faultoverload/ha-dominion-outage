"""Outage sensors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .coordinator import DominionOutageCoordinator
from .entity import DominionOutageEntity


def _etr(raw: Any) -> datetime | None:
    if not raw or str(raw).startswith("ETR-"):  # ETR-NULL etc. = no estimate posted
        return None
    return dt_util.parse_datetime(str(raw))


@dataclass(frozen=True, kw_only=True)
class DominionOutageSensorDescription(SensorEntityDescription):
    value_fn: Callable[[dict[str, Any]], Any]
    house: bool = False


def _house(d: dict[str, Any], key: str, default: Any = None) -> Any:
    outage = d.get("house")
    return outage.get(key, default) if outage else default


SENSORS: tuple[DominionOutageSensorDescription, ...] = (
    # ---- the outage that affects your address -----------------------------------
    DominionOutageSensorDescription(
        key="house_status",
        name="House outage status",
        icon="mdi:home-lightning-bolt",
        house=True,
        value_fn=lambda d: (
            (_house(d, "crew_status") or "Outage") if d.get("house") else "No outage"
        ),
    ),
    DominionOutageSensorDescription(
        key="house_customers",
        name="House outage customers affected",
        native_unit_of_measurement="customers",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:account-group",
        house=True,
        value_fn=lambda d: (_house(d, "customers_affected") or 0) if d.get("house") else 0,
    ),
    DominionOutageSensorDescription(
        key="house_etr",
        name="House outage estimated restoration",
        device_class=SensorDeviceClass.TIMESTAMP,
        icon="mdi:clock-end",
        house=True,
        value_fn=lambda d: _etr(_house(d, "etr")),
    ),
    DominionOutageSensorDescription(
        key="house_etr_range",
        name="House outage restoration note",
        icon="mdi:clock-outline",
        house=True,
        value_fn=lambda d: _house(d, "etr_range"),
    ),
    DominionOutageSensorDescription(
        key="house_cause",
        name="House outage cause",
        icon="mdi:help-circle-outline",
        house=True,
        value_fn=lambda d: _house(d, "cause"),
    ),
    DominionOutageSensorDescription(
        key="house_incident",
        name="House outage incident ID",
        entity_category=EntityCategory.DIAGNOSTIC,
        house=True,
        value_fn=lambda d: _house(d, "incident_id"),
    ),
    # ---- the followed county ----------------------------------------------------
    DominionOutageSensorDescription(
        key="customers_out",
        name="Customers out",
        native_unit_of_measurement="customers",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:transmission-tower-off",
        value_fn=lambda d: d["area"]["customers_out"],
    ),
    DominionOutageSensorDescription(
        key="percent_out",
        name="Percent of customers out",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:percent",
        value_fn=lambda d: d["area"]["percent_out"],
    ),
    DominionOutageSensorDescription(
        key="customers_served",
        name="Customers served",
        native_unit_of_measurement="customers",
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:account-group",
        value_fn=lambda d: d["area"]["customers_served"],
    ),
    DominionOutageSensorDescription(
        key="outages",
        name="Active outages",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:flash-off",
        value_fn=lambda d: d["area"]["outages"],
    ),
    DominionOutageSensorDescription(
        key="etr",
        name="Estimated restoration",
        device_class=SensorDeviceClass.TIMESTAMP,
        icon="mdi:clock-end",
        value_fn=lambda d: _etr(d["area"].get("etr")),
    ),
    DominionOutageSensorDescription(
        key="system_customers_out",
        name="System-wide customers out",
        native_unit_of_measurement="customers",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:transmission-tower-off",
        value_fn=lambda d: d["totals"]["customers_out"],
    ),
    DominionOutageSensorDescription(
        key="system_percent_out",
        name="System-wide percent out",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d["totals"]["percent_out"],
    ),
    DominionOutageSensorDescription(
        key="last_updated",
        name="Map last updated",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: dt_util.parse_datetime(d["generated"]) if d.get("generated") else None,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: DominionOutageCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(DominionOutageSensor(coordinator, entry, d) for d in SENSORS)


class DominionOutageSensor(DominionOutageEntity, SensorEntity):
    entity_description: DominionOutageSensorDescription

    def __init__(self, coordinator, entry, description) -> None:
        super().__init__(coordinator, entry, description.key)
        self.entity_description = description
        self._requires_house = description.house

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        data = self.coordinator.data
        key = self.entity_description.key
        if key == "customers_out":
            area = data["area"]
            return {
                "area": area["name"],
                "region": area["region"],
                "etr_raw": area["etr"],
                "etr_confidence": area["etr_confidence"],
            }
        if key == "house_status" and data.get("house"):
            return {k: v for k, v in data["house"].items() if k != "customers_affected"}
        return None
