"""Tests for diagnostics and Repairs support."""

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.anniversaries.const import (
    CONF_DATE,
    CONF_DATE_ENTITY,
    CONF_DATE_SOURCE,
    DOMAIN,
    SOURCE_ENTITY,
)
from custom_components.anniversaries.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.anniversaries.manager import AnniversaryManager
from custom_components.anniversaries.repairs import async_create_fix_flow

from .test_sensor import config, subentry_data


async def test_diagnostics_redact_personal_data(hass: HomeAssistant, freezer) -> None:
    """Diagnostics expose health metadata but no names or dates."""
    freezer.move_to("2026-07-21 12:00:00+00:00")
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={},
        unique_id=DOMAIN,
        version=3,
        subentries_data=[subentry_data(config(name="Private person"))],
    )
    manager = AnniversaryManager(hass, entry)
    entry.runtime_data = manager
    await manager.async_setup()
    result = await async_get_config_entry_diagnostics(hass, entry)
    rendered = str(result)
    assert result["entry"]["subentry_count"] == 1
    assert "Private person" not in rendered
    assert "2000-08-01" not in rendered
    await manager.async_shutdown()


async def test_missing_and_unknown_sources_are_unavailable(
    hass: HomeAssistant, freezer
) -> None:
    """Incomplete and unsupported source configurations fail safely."""
    freezer.move_to("2026-07-21 12:00:00+00:00")
    payloads = [
        config(**{CONF_DATE_SOURCE: SOURCE_ENTITY}),
        config(**{CONF_DATE_SOURCE: "unsupported"}),
    ]
    for payload in payloads:
        payload.pop(CONF_DATE, None)
        payload.pop(CONF_DATE_ENTITY, None)
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={},
        version=3,
        subentries_data=[
            subentry_data(payloads[0], "missing-entity"),
            subentry_data(payloads[1], "unsupported"),
        ],
    )
    manager = AnniversaryManager(hass, entry)
    await manager.async_setup()
    assert all(not item.available for item in manager.items.values())
    assert all(item.error for item in manager.items.values())
    await manager.async_shutdown()


async def test_invalid_source_creates_fixable_repair(
    hass: HomeAssistant, freezer
) -> None:
    """An unavailable dynamic source can be replaced with a fixed date."""
    freezer.move_to("2026-07-21 12:00:00+00:00")
    payload = config(
        **{
            CONF_DATE_SOURCE: SOURCE_ENTITY,
            CONF_DATE_ENTITY: "date.missing",
        }
    )
    payload.pop(CONF_DATE)
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={},
        unique_id=DOMAIN,
        version=3,
        subentries_data=[subentry_data(payload, "broken-id")],
    )
    entry.add_to_hass(hass)
    manager = AnniversaryManager(hass, entry)
    entry.runtime_data = manager
    await manager.async_setup()
    subentry = next(iter(entry.subentries.values()))
    issue_id = f"invalid_date_source_{subentry.subentry_id}"
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is not None

    flow = await async_create_fix_flow(
        hass,
        issue_id,
        {"entry_id": entry.entry_id, "subentry_id": subentry.subentry_id},
    )
    flow.hass = hass
    invalid = await flow.async_step_init({CONF_DATE: "02-30"})
    assert invalid["errors"] == {"base": "invalid_date"}
    result = await flow.async_step_init({CONF_DATE: "08-02"})
    assert result["type"].value == "create_entry"
    assert subentry.data[CONF_DATE] == "08-02"
    assert subentry.data[CONF_DATE_SOURCE] == "fixed"
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None
    await manager.async_shutdown()
