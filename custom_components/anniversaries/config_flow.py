"""Config and options flows for Anniversaries."""

from __future__ import annotations

import uuid
from copy import deepcopy
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntry, ConfigFlowResult
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_COUNT_UP,
    CONF_DATE,
    CONF_HALF_ANNIVERSARY,
    CONF_ICON_NORMAL,
    CONF_ICON_SOON,
    CONF_ICON_TODAY,
    CONF_ONE_TIME,
    CONF_SOON,
    DEFAULT_COUNT_UP,
    DEFAULT_HALF_ANNIVERSARY,
    DEFAULT_ICON_NORMAL,
    DEFAULT_ICON_SOON,
    DEFAULT_ICON_TODAY,
    DEFAULT_ONE_TIME,
    DEFAULT_SOON,
    DOMAIN,
)
from .model import parse_anniversary_date


def _main_schema(defaults: dict[str, Any]) -> vol.Schema:
    """Return the main config schema."""
    return vol.Schema(
        {
            vol.Required(
                CONF_NAME, default=defaults.get(CONF_NAME, "")
            ): selector.TextSelector(),
            vol.Required(
                CONF_DATE, default=defaults.get(CONF_DATE, "")
            ): selector.TextSelector(),
            vol.Required(
                CONF_COUNT_UP, default=defaults.get(CONF_COUNT_UP, DEFAULT_COUNT_UP)
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_ONE_TIME, default=defaults.get(CONF_ONE_TIME, DEFAULT_ONE_TIME)
            ): selector.BooleanSelector(),
            vol.Required(
                CONF_HALF_ANNIVERSARY,
                default=defaults.get(CONF_HALF_ANNIVERSARY, DEFAULT_HALF_ANNIVERSARY),
            ): selector.BooleanSelector(),
        }
    )


def _icon_schema(defaults: dict[str, Any]) -> vol.Schema:
    """Return the icon config schema."""
    return vol.Schema(
        {
            vol.Required(
                CONF_ICON_NORMAL,
                default=defaults.get(CONF_ICON_NORMAL, DEFAULT_ICON_NORMAL),
            ): selector.IconSelector(),
            vol.Required(
                CONF_ICON_TODAY,
                default=defaults.get(CONF_ICON_TODAY, DEFAULT_ICON_TODAY),
            ): selector.IconSelector(),
            vol.Required(
                CONF_SOON, default=defaults.get(CONF_SOON, DEFAULT_SOON)
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=0, mode=selector.NumberSelectorMode.BOX
                )
            ),
            vol.Required(
                CONF_ICON_SOON,
                default=defaults.get(CONF_ICON_SOON, DEFAULT_ICON_SOON),
            ): selector.IconSelector(),
        }
    )


def _valid_date(user_input: dict[str, Any]) -> bool:
    """Return whether input contains a valid supported date."""
    try:
        parse_anniversary_date(
            user_input[CONF_DATE], one_time=user_input[CONF_ONE_TIME]
        )
    except ValueError:
        return False
    return True


class AnniversariesConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle an Anniversaries config flow."""

    VERSION = 2
    MINOR_VERSION = 1

    def __init__(self) -> None:
        """Initialize the flow."""
        self._data: dict[str, Any] = {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if not _valid_date(user_input):
                errors["base"] = "invalid_date"
            else:
                self._data.update(user_input)
                return await self.async_step_icons()
        return self.async_show_form(
            step_id="user",
            data_schema=_main_schema(user_input or {}),
            errors=errors,
        )

    async def async_step_icons(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Configure icons."""
        if user_input is not None:
            self._data.update(user_input)
            await self.async_set_unique_id(str(uuid.uuid4()))
            return self.async_create_entry(title=self._data[CONF_NAME], data=self._data)
        return self.async_show_form(step_id="icons", data_schema=_icon_schema({}))

    async def async_step_import(self, user_input: dict[str, Any]) -> ConfigFlowResult:
        """Import one legacy YAML anniversary as a normal config entry."""
        from . import yaml_unique_id

        await self.async_set_unique_id(yaml_unique_id(user_input))
        self._abort_if_unique_id_configured(updates=user_input)
        return self.async_create_entry(title=user_input[CONF_NAME], data=user_input)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlowHandler:
        """Return the options flow."""
        return OptionsFlowHandler()


class OptionsFlowHandler(config_entries.OptionsFlowWithReload):
    """Edit Anniversaries options and reload automatically."""

    def __init__(self) -> None:
        """Initialize the options flow."""
        self._data: dict[str, Any] = {}

    def _current(self) -> dict[str, Any]:
        """Return merged current configuration."""
        current = deepcopy(dict(self.config_entry.data))
        current.update(self.config_entry.options)
        return current

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Edit primary parameters."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if not _valid_date(user_input):
                errors["base"] = "invalid_date"
            else:
                self._data.update(user_input)
                return await self.async_step_icons()
        defaults = user_input or self._current()
        return self.async_show_form(
            step_id="init", data_schema=_main_schema(defaults), errors=errors
        )

    async def async_step_icons(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Edit icon parameters."""
        if user_input is not None:
            self._data.update(user_input)
            if self.config_entry.title != self._data[CONF_NAME]:
                self.hass.config_entries.async_update_entry(
                    self.config_entry, title=self._data[CONF_NAME]
                )
            return self.async_create_entry(data=self._data)
        return self.async_show_form(
            step_id="icons", data_schema=_icon_schema(self._current())
        )
