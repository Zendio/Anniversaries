"""Tests for Anniversaries config and options flows."""

from homeassistant import config_entries, data_entry_flow
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.anniversaries import async_migrate_entry
from custom_components.anniversaries.const import (
    CONF_COUNT_UP,
    CONF_DATE,
    CONF_HALF_ANNIVERSARY,
    CONF_ICON_NORMAL,
    CONF_ICON_SOON,
    CONF_ICON_TODAY,
    CONF_ONE_TIME,
    CONF_SOON,
    DOMAIN,
)

MAIN_INPUT = {
    "name": "Wedding",
    CONF_DATE: "2000-08-01",
    CONF_COUNT_UP: False,
    CONF_ONE_TIME: False,
    CONF_HALF_ANNIVERSARY: True,
}
ICON_INPUT = {
    CONF_ICON_NORMAL: "mdi:calendar-blank",
    CONF_ICON_TODAY: "mdi:calendar-star",
    CONF_SOON: 2,
    CONF_ICON_SOON: "mdi:calendar",
}


async def test_user_flow(hass: HomeAssistant) -> None:
    """A valid two-step user flow creates an entry with a unique ID."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], MAIN_INPUT
    )
    assert result["step_id"] == "icons"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], ICON_INPUT
    )
    assert result["type"] is data_entry_flow.FlowResultType.CREATE_ENTRY
    assert result["title"] == "Wedding"
    assert result["result"].unique_id is not None


async def test_invalid_date(hass: HomeAssistant) -> None:
    """An invalid date keeps the user on the form."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**MAIN_INPUT, CONF_DATE: "02-30"}
    )
    assert result["type"] is data_entry_flow.FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_date"}


async def test_options_flow(hass: HomeAssistant) -> None:
    """Options retain all fields and can be changed without manual listeners."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={**MAIN_INPUT, **ICON_INPUT},
        unique_id="test-anniversary",
        version=2,
        minor_version=1,
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**MAIN_INPUT, CONF_COUNT_UP: True}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], ICON_INPUT
    )
    assert result["type"] is data_entry_flow.FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_COUNT_UP] is True
    assert entry.title == "Wedding"


async def test_migration_preserves_legacy_entity_unique_id(
    hass: HomeAssistant,
) -> None:
    """Version 1 entries keep the unique ID previously stored in their data."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={**MAIN_INPUT, **ICON_INPUT, "unique_id": "legacy-sensor-id"},
        unique_id=None,
        version=1,
    )
    entry.add_to_hass(hass)

    assert await async_migrate_entry(hass, entry)
    assert entry.version == 2
    assert entry.minor_version == 1
    assert entry.unique_id == "legacy-sensor-id"
