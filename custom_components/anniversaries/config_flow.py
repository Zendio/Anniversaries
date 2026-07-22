"""Config entry and anniversary subentry flows."""

from __future__ import annotations

import uuid
from types import MappingProxyType
from typing import Any, override

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.config_entries import (
    SOURCE_USER,
    ConfigEntry,
    ConfigFlowResult,
    ConfigSubentry,
    ConfigSubentryFlow,
    FlowType,
    SubentryFlowContext,
    SubentryFlowResult,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    ANNIVERSARY_TYPES,
    CALENDAR_NAME,
    CONF_COUNT_UP,
    CONF_DATE,
    CONF_DATE_ENTITY,
    CONF_DATE_SOURCE,
    CONF_DATE_TEMPLATE,
    CONF_GROUP,
    CONF_HALF_ANNIVERSARY,
    CONF_ICON_NORMAL,
    CONF_ICON_SOON,
    CONF_ICON_TODAY,
    CONF_LEAP_DAY,
    CONF_ONE_TIME,
    CONF_SOON,
    CONF_TYPE,
    DATA_MIGRATED_TO,
    DATA_PENDING_IMPORT,
    DATE_SOURCES,
    DEFAULT_COUNT_UP,
    DEFAULT_DATE_SOURCE,
    DEFAULT_GROUP,
    DEFAULT_HALF_ANNIVERSARY,
    DEFAULT_ICON_NORMAL,
    DEFAULT_ICON_SOON,
    DEFAULT_ICON_TODAY,
    DEFAULT_LEAP_DAY,
    DEFAULT_ONE_TIME,
    DEFAULT_SOON,
    DEFAULT_TYPE,
    DOMAIN,
    LEAP_POLICIES,
    SOURCE_ENTITY,
    SOURCE_FIXED,
    SOURCE_TEMPLATE,
    SUBENTRY_TYPE_ANNIVERSARY,
    normalize_config,
)
from .model import parse_anniversary_date


def _select(options: tuple[str, ...], translation_key: str) -> selector.SelectSelector:
    """Return a translated dropdown selector."""
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=list(options),
            mode=selector.SelectSelectorMode.DROPDOWN,
            translation_key=translation_key,
        )
    )


def _details_schema(defaults: dict[str, Any]) -> vol.Schema:
    """Return general anniversary fields."""
    return vol.Schema(
        {
            vol.Required(
                CONF_NAME, default=defaults.get(CONF_NAME, "")
            ): selector.TextSelector(),
            vol.Required(
                CONF_TYPE, default=defaults.get(CONF_TYPE, DEFAULT_TYPE)
            ): _select(ANNIVERSARY_TYPES, "anniversary_type"),
            vol.Required(
                CONF_DATE_SOURCE,
                default=defaults.get(CONF_DATE_SOURCE, DEFAULT_DATE_SOURCE),
            ): _select(DATE_SOURCES, "date_source"),
            vol.Optional(
                CONF_GROUP, default=defaults.get(CONF_GROUP, DEFAULT_GROUP)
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


def _date_schema(source: str, defaults: dict[str, Any]) -> vol.Schema:
    """Return source-specific date fields."""
    if source == SOURCE_ENTITY:
        return vol.Schema(
            {
                vol.Required(
                    CONF_DATE_ENTITY, default=defaults.get(CONF_DATE_ENTITY)
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain=["date", "input_datetime"])
                )
            }
        )
    if source == SOURCE_TEMPLATE:
        return vol.Schema(
            {
                vol.Required(
                    CONF_DATE_TEMPLATE, default=defaults.get(CONF_DATE_TEMPLATE, "")
                ): selector.TemplateSelector()
            }
        )
    return vol.Schema(
        {
            vol.Required(
                CONF_DATE, default=defaults.get(CONF_DATE, "")
            ): selector.TextSelector()
        }
    )


def _display_schema(defaults: dict[str, Any]) -> vol.Schema:
    """Return presentation and leap-day fields."""
    return vol.Schema(
        {
            vol.Required(
                CONF_LEAP_DAY,
                default=defaults.get(CONF_LEAP_DAY, DEFAULT_LEAP_DAY),
            ): _select(LEAP_POLICIES, "leap_day_policy"),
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


class AnniversarySubentryFlowHandler(ConfigSubentryFlow):
    """Add and reconfigure anniversary subentries."""

    def __init__(self) -> None:
        """Initialize a subentry flow."""
        self._data: dict[str, Any] = {}
        self._reconfigure = False

    def _defaults(self) -> dict[str, Any]:
        """Return existing values when reconfiguring."""
        if self._reconfigure:
            return dict(self._get_reconfigure_subentry().data)
        return {}

    @override
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Collect general anniversary details."""
        if user_input is not None:
            self._data.update(user_input)
            return await self.async_step_date()
        return self.async_show_form(
            step_id="user", data_schema=_details_schema(self._defaults())
        )

    @override
    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Reconfigure an existing anniversary."""
        self._reconfigure = True
        if not self._data:
            self._data.update(self._defaults())
        if user_input is not None:
            self._data.update(user_input)
            return await self.async_step_date()
        return self.async_show_form(
            step_id="reconfigure", data_schema=_details_schema(self._data)
        )

    async def async_step_date(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Collect and validate the selected date source."""
        errors: dict[str, str] = {}
        source = self._data[CONF_DATE_SOURCE]
        if user_input is not None:
            if source == SOURCE_FIXED:
                try:
                    parse_anniversary_date(
                        user_input[CONF_DATE],
                        one_time=self._data[CONF_ONE_TIME],
                    )
                except ValueError:
                    errors["base"] = "invalid_date"
            if not errors:
                for key in (CONF_DATE, CONF_DATE_ENTITY, CONF_DATE_TEMPLATE):
                    self._data.pop(key, None)
                self._data.update(user_input)
                return await self.async_step_display()
        return self.async_show_form(
            step_id="date",
            data_schema=_date_schema(
                source, user_input or self._data or self._defaults()
            ),
            errors=errors,
        )

    async def async_step_display(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Collect presentation options and finish the flow."""
        if user_input is not None:
            self._data.update(user_input)
            name = self._data[CONF_NAME]
            if self._reconfigure:
                entry = self._get_entry()
                subentry = self._get_reconfigure_subentry()
                return self.async_update_and_abort(
                    entry, subentry, title=name, data=self._data
                )
            return self.async_create_entry(
                title=name,
                data=self._data,
                unique_id=str(uuid.uuid4()),
            )
        return self.async_show_form(
            step_id="display", data_schema=_display_schema(self._data)
        )


class AnniversariesConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Create the single Anniversaries hub entry."""

    VERSION = 3
    MINOR_VERSION = 0

    @classmethod
    @callback
    @override
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """Return supported subentry flow handlers."""
        return {SUBENTRY_TYPE_ANNIVERSARY: AnniversarySubentryFlowHandler}

    @override
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Create the one hub entry; adding an anniversary follows immediately."""
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(title=CALENDAR_NAME, data={})

    @override
    async def async_on_create_entry(self, result: ConfigFlowResult) -> ConfigFlowResult:
        """Start the first anniversary subentry flow after UI setup."""
        if self.source != SOURCE_USER:
            return result
        entry = result["result"]
        subentry_result = await self.hass.config_entries.subentries.async_init(
            (entry.entry_id, SUBENTRY_TYPE_ANNIVERSARY),
            context=SubentryFlowContext(source=SOURCE_USER),
        )
        result["next_flow"] = (
            FlowType.CONFIG_SUBENTRIES_FLOW,
            subentry_result["flow_id"],
        )
        return result

    @override
    async def async_step_import(self, user_input: dict[str, Any]) -> ConfigFlowResult:
        """Import a legacy YAML anniversary into the hub."""
        from . import yaml_unique_id

        data = normalize_config(user_input)
        unique_id = yaml_unique_id(user_input)
        entries = [
            entry
            for entry in self._async_current_entries()
            if DATA_MIGRATED_TO not in entry.data
        ]
        if not entries:
            await self.async_set_unique_id(DOMAIN)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title=CALENDAR_NAME,
                data={DATA_PENDING_IMPORT: {"data": data, "unique_id": unique_id}},
            )

        entry = entries[0]
        for subentry in entry.subentries.values():
            if subentry.unique_id == unique_id:
                self.hass.config_entries.async_update_subentry(
                    entry, subentry, title=data[CONF_NAME], data=data
                )
                return self.async_abort(reason="imported")
        self.hass.config_entries.async_add_subentry(
            entry,
            ConfigSubentry(
                data=MappingProxyType(data),
                subentry_type=SUBENTRY_TYPE_ANNIVERSARY,
                title=data[CONF_NAME],
                unique_id=unique_id,
            ),
        )
        return self.async_abort(reason="imported")
