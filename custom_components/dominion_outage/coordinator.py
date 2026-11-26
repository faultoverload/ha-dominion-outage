"""Polling coordinator for the Dominion outage feed."""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import KubraError, KubraOutageClient
from .const import (
    CONF_AREA_ID,
    CONF_INSTANCE_ID,
    CONF_RADIUS_M,
    CONF_VIEW_ID,
    DEFAULT_INSTANCE_ID,
    DEFAULT_RADIUS_M,
    DEFAULT_VIEW_ID,
    DOMAIN,
    SCAN_INTERVAL_SECONDS,
)

_LOGGER = logging.getLogger(__name__)


class DominionOutageCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Fetch the outage feed: followed county, system totals, and the outage at home."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=SCAN_INTERVAL_SECONDS),
        )
        self.area_id: str = entry.data[CONF_AREA_ID]
        self.radius_m: float = entry.options.get(CONF_RADIUS_M, DEFAULT_RADIUS_M)
        self.client = KubraOutageClient(
            async_get_clientsession(hass),
            entry.data.get(CONF_INSTANCE_ID, DEFAULT_INSTANCE_ID),
            entry.data.get(CONF_VIEW_ID, DEFAULT_VIEW_ID),
        )

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            data = await self.client.async_fetch(
                self.hass.config.latitude, self.hass.config.longitude, self.radius_m
            )
        except KubraError as err:
            raise UpdateFailed(str(err)) from err
        area = data["areas"].get(self.area_id)
        if area is None:
            raise UpdateFailed(f"Area {self.area_id} not present in outage report")
        return {
            "area": area,
            "totals": data["totals"],
            "generated": data["generated"],
            "house_ok": data["house_ok"],
            "house": data["house"],
        }
