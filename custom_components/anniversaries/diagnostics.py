"""Privacy-preserving diagnostics for Anniversaries."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from .const import (
    CONF_COUNT_UP,
    CONF_DATE_SOURCE,
    CONF_GROUP,
    CONF_HALF_ANNIVERSARY,
    CONF_LEAP_DAY,
    CONF_ONE_TIME,
    CONF_TYPE,
)
from .manager import AnniversaryConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: AnniversaryConfigEntry
) -> dict[str, Any]:
    """Return diagnostics without names, dates, templates or entity IDs."""
    manager = entry.runtime_data
    return {
        "entry": {
            "version": entry.version,
            "minor_version": entry.minor_version,
            "subentry_count": len(entry.subentries),
            "timezone": str(hass.config.time_zone),
        },
        "anniversaries": {
            subentry_id: {
                CONF_TYPE: item.config.get(CONF_TYPE),
                CONF_DATE_SOURCE: item.config.get(CONF_DATE_SOURCE),
                CONF_GROUP: bool(item.config.get(CONF_GROUP)),
                CONF_ONE_TIME: item.config.get(CONF_ONE_TIME),
                CONF_COUNT_UP: item.config.get(CONF_COUNT_UP),
                CONF_HALF_ANNIVERSARY: item.config.get(CONF_HALF_ANNIVERSARY),
                CONF_LEAP_DAY: item.config.get(CONF_LEAP_DAY),
                "available": item.available,
                "has_error": item.error is not None,
            }
            for subentry_id, item in manager.items.items()
        },
    }
