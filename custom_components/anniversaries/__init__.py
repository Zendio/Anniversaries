"""The Anniversaries integration."""

from __future__ import annotations

from hashlib import sha256
from typing import Any

from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import discovery
from homeassistant.helpers.typing import ConfigType

from .calendar import EntitiesCalendarData
from .const import (
    CONF_DATE_FORMAT,
    CONF_SENSORS,
    DATA_CALENDAR,
    DATA_CALENDAR_LOADED,
    DOMAIN,
)

PLATFORMS: tuple[Platform, ...] = (Platform.SENSOR,)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up shared state and import legacy YAML entries."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    domain_data.setdefault(DATA_CALENDAR, EntitiesCalendarData(hass))

    if not domain_data.get(DATA_CALENDAR_LOADED):
        await discovery.async_load_platform(hass, Platform.CALENDAR, DOMAIN, {}, config)
        domain_data[DATA_CALENDAR_LOADED] = True

    yaml_config = config.get(DOMAIN)
    if yaml_config:
        for sensor_config in yaml_config.get(CONF_SENSORS, []):
            import_data: dict[str, Any] = dict(sensor_config)
            import_data.pop(CONF_DATE_FORMAT, None)
            hass.async_create_task(
                hass.config_entries.flow.async_init(
                    DOMAIN,
                    context={"source": config_entries.SOURCE_IMPORT},
                    data=import_data,
                ),
                f"import {DOMAIN} YAML entry {import_data.get('name', '')}",
            )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Anniversaries from a config entry."""
    if not entry.data:
        # Remove the empty placeholder created by releases before 7.0.0 for YAML.
        hass.async_create_task(
            hass.config_entries.async_remove(entry.entry_id),
            f"remove obsolete {DOMAIN} YAML placeholder",
        )
        return True
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload an Anniversaries config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Migrate legacy config entries to the current schema."""
    if entry.version > 2:
        return False
    legacy_unique_id = entry.data.get("unique_id") or entry.options.get("unique_id")
    hass.config_entries.async_update_entry(
        entry,
        unique_id=entry.unique_id or legacy_unique_id,
        version=2,
        minor_version=1,
    )
    return True


def yaml_unique_id(data: dict[str, Any]) -> str:
    """Create a stable unique ID for a YAML anniversary."""
    identity = f"{data.get('id_prefix', '')}:{data.get('name', '')}"
    return f"yaml_{sha256(identity.encode()).hexdigest()[:24]}"
