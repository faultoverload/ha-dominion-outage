"""Binary sensors: outage at your address, and any outage in the followed county."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import DominionOutageEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [DominionHouseOutage(coordinator, entry), DominionAreaOutage(coordinator, entry)]
    )


class DominionHouseOutage(DominionOutageEntity, BinarySensorEntity):
    """On when Dominion's map shows an outage that covers the Home Assistant home location."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_name = "Outage at house"
    _requires_house = True

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry, "house_outage")

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.get("house") is not None


class DominionAreaOutage(DominionOutageEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_name = "Outage in area"

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry, "area_outage")

    @property
    def is_on(self) -> bool:
        return self.coordinator.data["area"]["customers_out"] > 0
