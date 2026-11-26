"""Shared entity base."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_AREA_NAME, DOMAIN
from .coordinator import DominionOutageCoordinator


class DominionOutageEntity(CoordinatorEntity[DominionOutageCoordinator]):
    _attr_has_entity_name = True
    _requires_house = False

    def __init__(
        self, coordinator: DominionOutageCoordinator, entry: ConfigEntry, key: str
    ) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=f"Dominion Outages - {entry.data[CONF_AREA_NAME]}",
            manufacturer="Dominion Energy",
            model="Public outage map (KUBRA StormCenter)",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def available(self) -> bool:
        if not super().available:
            return False
        # House-level entities go unavailable if the tile lookup failed, so a failed
        # lookup is never mistaken for "no outage at my address".
        return not self._requires_house or bool(self.coordinator.data.get("house_ok"))
