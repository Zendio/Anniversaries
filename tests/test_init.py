"""Tests for Anniversaries setup and migration lifecycle."""

from unittest.mock import AsyncMock, patch

from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.anniversaries import async_unload_entry
from custom_components.anniversaries.const import CONFIG_SCHEMA, DOMAIN


async def test_yaml_is_imported_as_config_entry(hass: HomeAssistant) -> None:
    """Every legacy YAML sensor becomes a reloadable config entry."""
    config = CONFIG_SCHEMA(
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

    assert await async_setup_component(hass, DOMAIN, config)
    await hass.async_block_till_done()

    entries = hass.config_entries.async_entries(DOMAIN)
    assert len(entries) == 1
    assert entries[0].source == config_entries.SOURCE_IMPORT
    assert entries[0].data["date"] == "02-29"
    assert entries[0].unique_id is not None

    assert await hass.config_entries.async_unload(entries[0].entry_id)
    await hass.async_block_till_done()


async def test_unload_uses_plural_platform_api(hass: HomeAssistant) -> None:
    """Unload delegates to the current multi-platform API."""
    entry: ConfigEntry = MockConfigEntry(domain=DOMAIN, data={})
    with patch.object(
        hass.config_entries,
        "async_unload_platforms",
        AsyncMock(return_value=True),
    ) as unload:
        assert await async_unload_entry(hass, entry)
    unload.assert_awaited_once()
