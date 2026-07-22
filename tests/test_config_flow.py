"""Tests for the hub and anniversary subentry flows."""

from homeassistant import config_entries, data_entry_flow
from homeassistant.config_entries import SubentryFlowContext
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.anniversaries.const import (
    CONF_COUNT_UP,
    CONF_DATE,
    CONF_DATE_SOURCE,
    CONF_GROUP,
    CONF_HALF_ANNIVERSARY,
    CONF_ICON_NORMAL,
    CONF_ICON_SOON,
    CONF_ICON_TODAY,
    CONF_LEAP_DAY,
    CONF_ONE_TIME,
    CONF_SOON,
    CONF_TYPE,
    DEFAULT_LEAP_DAY,
    DOMAIN,
    SOURCE_FIXED,
    SUBENTRY_TYPE_ANNIVERSARY,
)

DETAILS_INPUT = {
    "name": "Wedding",
    CONF_TYPE: "wedding",
    CONF_DATE_SOURCE: SOURCE_FIXED,
    CONF_GROUP: "Family",
    CONF_COUNT_UP: False,
    CONF_ONE_TIME: False,
    CONF_HALF_ANNIVERSARY: True,
}
DISPLAY_INPUT = {
    CONF_LEAP_DAY: DEFAULT_LEAP_DAY,
    CONF_ICON_NORMAL: "mdi:calendar-blank",
    CONF_ICON_TODAY: "mdi:calendar-star",
    CONF_SOON: 2,
    CONF_ICON_SOON: "mdi:calendar",
}


async def test_user_flow_creates_hub_then_subentry(hass: HomeAssistant) -> None:
    """Initial setup creates one hub and immediately starts an anniversary flow."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is data_entry_flow.FlowResultType.CREATE_ENTRY
    assert result["title"] == "Anniversaries"
    assert result["result"].unique_id == DOMAIN
    hub_entry = result["result"]
    assert result["next_flow"][0] is config_entries.FlowType.CONFIG_SUBENTRIES_FLOW

    flow_id = result["next_flow"][1]
    result = await hass.config_entries.subentries.async_configure(
        flow_id, DETAILS_INPUT
    )
    assert result["step_id"] == "date"
    result = await hass.config_entries.subentries.async_configure(
        flow_id, {CONF_DATE: "2000-08-01"}
    )
    assert result["step_id"] == "display"
    result = await hass.config_entries.subentries.async_configure(
        flow_id, DISPLAY_INPUT
    )
    assert result["type"] is data_entry_flow.FlowResultType.CREATE_ENTRY
    assert len(hub_entry.subentries) == 1


async def test_invalid_fixed_date_stays_on_form(hass: HomeAssistant) -> None:
    """Invalid fixed dates are rejected inside the subentry flow."""
    entry = MockConfigEntry(domain=DOMAIN, data={}, unique_id=DOMAIN, version=3)
    entry.add_to_hass(hass)
    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, SUBENTRY_TYPE_ANNIVERSARY),
        context=SubentryFlowContext(source=config_entries.SOURCE_USER),
    )
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], DETAILS_INPUT
    )
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {CONF_DATE: "02-30"}
    )
    assert result["type"] is data_entry_flow.FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_date"}


async def test_subentry_reconfigure(hass: HomeAssistant) -> None:
    """Required anniversary data can be edited with a reconfigure flow."""
    from .test_sensor import config, subentry_data

    entry = MockConfigEntry(
        domain=DOMAIN,
        data={},
        unique_id=DOMAIN,
        version=3,
        subentries_data=[subentry_data(config())],
    )
    entry.add_to_hass(hass)
    subentry = next(iter(entry.subentries.values()))
    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, SUBENTRY_TYPE_ANNIVERSARY),
        context=SubentryFlowContext(
            source=config_entries.SOURCE_RECONFIGURE,
            subentry_id=subentry.subentry_id,
        ),
    )
    assert result["step_id"] == "reconfigure"
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {**DETAILS_INPUT, "name": "Updated wedding"}
    )
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {CONF_DATE: "2001-09-02"}
    )
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], DISPLAY_INPUT
    )
    assert result["type"] is data_entry_flow.FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert subentry.title == "Updated wedding"
    assert subentry.data[CONF_DATE] == "2001-09-02"


async def test_yaml_import_adds_and_updates_existing_subentry(
    hass: HomeAssistant,
) -> None:
    """Repeated YAML imports update the stable subentry instead of duplicating it."""
    entry = MockConfigEntry(domain=DOMAIN, data={}, unique_id=DOMAIN, version=3)
    entry.add_to_hass(hass)
    imported = config_entries.SOURCE_IMPORT
    payload = {"name": "Imported", "date": "08-01"}
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": imported}, data=payload
    )
    assert result["reason"] == "imported"
    assert len(entry.subentries) == 1
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": imported},
        data={**payload, "days_as_soon": 4},
    )
    assert result["reason"] == "imported"
    assert len(entry.subentries) == 1
    assert next(iter(entry.subentries.values())).data[CONF_SOON] == 4


async def test_single_hub_only(hass: HomeAssistant) -> None:
    """A second top-level hub cannot be configured."""
    MockConfigEntry(domain=DOMAIN, data={}, unique_id=DOMAIN, version=3).add_to_hass(
        hass
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["reason"] == "single_instance_allowed"
