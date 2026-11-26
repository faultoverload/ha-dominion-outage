"""Config flow: pick the county to follow; options: match radius for point outages."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import voluptuous as vol

from .api import KubraError, KubraOutageClient
from .const import (
    CONF_AREA_ID,
    CONF_AREA_NAME,
    CONF_INSTANCE_ID,
    CONF_RADIUS_M,
    CONF_VIEW_ID,
    DEFAULT_AREA_ID,
    DEFAULT_INSTANCE_ID,
    DEFAULT_RADIUS_M,
    DEFAULT_VIEW_ID,
    DOMAIN,
)


class DominionOutageConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._areas: dict[str, dict[str, Any]] = {}

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return DominionOutageOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if not self._areas:
            client = KubraOutageClient(
                async_get_clientsession(self.hass), DEFAULT_INSTANCE_ID, DEFAULT_VIEW_ID
            )
            try:
                self._areas = (await client.async_fetch())["areas"]
            except KubraError:
                return self.async_abort(reason="cannot_connect")

        if user_input is not None:
            area_id = user_input[CONF_AREA_ID]
            await self.async_set_unique_id(area_id)
            self._abort_if_unique_id_configured()
            area = self._areas[area_id]
            return self.async_create_entry(
                title=f"Dominion outages - {area['name']}",
                data={
                    CONF_AREA_ID: area_id,
                    CONF_AREA_NAME: area["name"],
                    CONF_INSTANCE_ID: DEFAULT_INSTANCE_ID,
                    CONF_VIEW_ID: DEFAULT_VIEW_ID,
                },
            )

        options = {
            aid: f"{a['name']} ({a['region']})"
            for aid, a in sorted(self._areas.items(), key=lambda kv: kv[1]["name"] or "")
        }
        default = DEFAULT_AREA_ID if DEFAULT_AREA_ID in options else next(iter(options))
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_AREA_ID, default=default): vol.In(options)}),
        )


class DominionOutageOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        current = self.config_entry.options.get(CONF_RADIUS_M, DEFAULT_RADIUS_M)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_RADIUS_M, default=current): vol.All(
                        vol.Coerce(int), vol.Range(min=10, max=2000)
                    )
                }
            ),
        )
