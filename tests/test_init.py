"""Tests for hub setup, YAML import and legacy-entry consolidation."""

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.anniversaries import async_migrate_entry
from custom_components.anniversaries.const import (
    CONFIG_SCHEMA,
    DATA_MIGRATED_TO,
    DOMAIN,
)

from .test_sensor import config


async def test_yaml_is_imported_as_hub_subentry(hass: HomeAssistant) -> None:
    """Legacy YAML sensors are imported into the single hub entry."""
    validated = CONFIG_SCHEMA(
        {
            DOMAIN: {
                "sensors": [
                    {
                        "name": "Leap day",
                        "date": "02-29",
                        "unit_of_measurement": "Days",
                    }
                ]
            }
        }
    )
    assert await async_setup_component(hass, DOMAIN, validated)
    await hass.async_block_till_done()

    entries = hass.config_entries.async_entries(DOMAIN)
    assert len(entries) == 1
    assert entries[0].source == config_entries.SOURCE_IMPORT
    assert entries[0].data == {}
    assert len(entries[0].subentries) == 1
    subentry = next(iter(entries[0].subentries.values()))
    assert subentry.data["date"] == "02-29"
    assert subentry.unique_id is not None
    assert await hass.config_entries.async_unload(entries[0].entry_id)


async def test_migration_consolidates_entries_and_preserves_registry(
    hass: HomeAssistant,
) -> None:
    """Version 2 entries become subentries under one canonical hub."""
    first = MockConfigEntry(
        domain=DOMAIN,
        data=config(name="First"),
        unique_id="first-id",
        version=2,
        minor_version=1,
    )
    second = MockConfigEntry(
        domain=DOMAIN,
        data=config(name="Second"),
        unique_id="second-id",
        version=2,
        minor_version=1,
    )
    first.add_to_hass(hass)
    second.add_to_hass(hass)
    registry = er.async_get(hass)
    registry.async_get_or_create(
        "sensor",
        DOMAIN,
        "second-id",
        suggested_object_id="second",
        config_entry=second,
    )

    assert await async_migrate_entry(hass, second)
    canonical = first if first.version == 3 and not first.data else second
    obsolete = second if canonical is first else first
    assert canonical.unique_id == DOMAIN
    assert len(canonical.subentries) == 2
    assert obsolete.data[DATA_MIGRATED_TO] == canonical.entry_id

    registry_entry = registry.async_get("sensor.second")
    assert registry_entry is not None
    assert registry_entry.config_entry_id == canonical.entry_id
    assert registry_entry.config_subentry_id is not None
