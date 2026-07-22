"""Repair flows for invalid anniversary date sources."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components.repairs import RepairsFlow
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers import selector

from .const import (
    CONF_DATE,
    CONF_DATE_ENTITY,
    CONF_DATE_SOURCE,
    CONF_DATE_TEMPLATE,
    CONF_ONE_TIME,
    DOMAIN,
    SOURCE_FIXED,
)
from .model import parse_anniversary_date


class InvalidDateSourceRepairFlow(RepairsFlow):
    """Replace an invalid dynamic source with a valid fixed date."""

    def __init__(self, entry_id: str, subentry_id: str, issue_id: str) -> None:
        """Initialize the repair flow."""
        self._entry_id = entry_id
        self._subentry_id = subentry_id
        self._issue_id = issue_id

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Collect a valid replacement date."""
        errors: dict[str, str] = {}
        entry = self.hass.config_entries.async_get_entry(self._entry_id)
        if entry is None or self._subentry_id not in entry.subentries:
            return self.async_abort(reason="anniversary_not_found")
        subentry = entry.subentries[self._subentry_id]
        if user_input is not None:
            try:
                parse_anniversary_date(
                    user_input[CONF_DATE],
                    one_time=subentry.data.get(CONF_ONE_TIME, False),
                )
            except ValueError:
                errors["base"] = "invalid_date"
            else:
                data = dict(subentry.data)
                data[CONF_DATE_SOURCE] = SOURCE_FIXED
                data[CONF_DATE] = user_input[CONF_DATE]
                data.pop(CONF_DATE_ENTITY, None)
                data.pop(CONF_DATE_TEMPLATE, None)
                self.hass.config_entries.async_update_subentry(
                    entry, subentry, data=data
                )
                ir.async_delete_issue(self.hass, DOMAIN, self._issue_id)
                return self.async_create_entry(title="", data={})
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema({vol.Required(CONF_DATE): selector.TextSelector()}),
            errors=errors,
            description_placeholders={"name": subentry.title},
        )


async def async_create_fix_flow(
    hass: HomeAssistant,
    issue_id: str,
    data: dict[str, str | int | float | None] | None,
) -> RepairsFlow:
    """Create the appropriate repairs flow."""
    if (
        not data
        or not isinstance(data.get("entry_id"), str)
        or not isinstance(data.get("subentry_id"), str)
    ):
        raise ValueError(f"Invalid repair data for {issue_id}")
    return InvalidDateSourceRepairFlow(data["entry_id"], data["subentry_id"], issue_id)
