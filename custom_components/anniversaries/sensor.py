"""Sensor platform for Anniversaries."""

from __future__ import annotations

from datetime import date
from typing import Any, override

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import ATTR_ATTRIBUTION, UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import (
    ATTR_DATE,
    ATTR_GROUP,
    ATTR_HALF_DATE,
    ATTR_HALF_DAYS,
    ATTR_NEXT_DATE,
    ATTR_TYPE,
    ATTR_WEEKS,
    ATTR_YEARS_CURRENT,
    ATTR_YEARS_NEXT,
    ATTRIBUTION,
    CONF_ICON_NORMAL,
    CONF_ICON_SOON,
    CONF_ICON_TODAY,
    CONF_SOON,
    DEFAULT_ICON_NORMAL,
    DEFAULT_ICON_SOON,
    DEFAULT_ICON_TODAY,
    DEFAULT_SOON,
)
from .manager import AnniversaryConfigEntry, AnniversaryItem


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AnniversaryConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up countdown and optional next-date sensors."""
    for subentry_id, item in entry.runtime_data.items.items():
        async_add_entities(
            [AnniversarySensor(item), AnniversaryNextDateSensor(item)],
            config_subentry_id=subentry_id,
        )


class AnniversaryEntity(SensorEntity):
    """Base entity backed by a runtime anniversary item."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, item: AnniversaryItem) -> None:
        """Initialize an item-backed entity."""
        self._item = item

    @property
    @override
    def available(self) -> bool:
        """Return whether the configured date source is valid."""
        return self._item.available

    async def async_added_to_hass(self) -> None:
        """Subscribe to calculated item changes."""
        await super().async_added_to_hass()
        self.async_on_remove(self._item.add_listener(self._handle_item_update))

    @callback
    def _handle_item_update(self) -> None:
        """Write the latest in-memory calculation."""
        self.async_write_ha_state()


class AnniversarySensor(AnniversaryEntity):
    """A sensor counting down to or up from an anniversary."""

    _attr_native_unit_of_measurement = UnitOfTime.DAYS
    _attr_suggested_display_precision = 0

    def __init__(self, item: AnniversaryItem) -> None:
        """Initialize the countdown sensor."""
        super().__init__(item)
        self._attr_name = item.name
        self._attr_unique_id = item.unique_id
        self._soon = int(item.config.get(CONF_SOON, DEFAULT_SOON))
        self._icon_normal = item.config.get(CONF_ICON_NORMAL, DEFAULT_ICON_NORMAL)
        self._icon_today = item.config.get(CONF_ICON_TODAY, DEFAULT_ICON_TODAY)
        self._icon_soon = item.config.get(CONF_ICON_SOON, DEFAULT_ICON_SOON)

    @property
    @override
    def native_value(self) -> int | None:
        """Return the calculated number of days."""
        return self._item.result.state if self._item.result else None

    @property
    @override
    def icon(self) -> str:
        """Return an icon reflecting today and soon thresholds."""
        if not self._item.result:
            return self._icon_normal
        days_remaining = self._item.result.days_remaining
        if days_remaining == 0:
            return self._icon_today
        if 0 < days_remaining <= self._soon:
            return self._icon_soon
        return self._icon_normal

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return anniversary details."""
        attributes: dict[str, Any] = {
            ATTR_ATTRIBUTION: ATTRIBUTION,
            ATTR_TYPE: self._item.anniversary_type,
        }
        if self._item.group:
            attributes[ATTR_GROUP] = self._item.group
        result = self._item.result
        if result is None:
            return attributes
        if result.years_at_next_anniversary is not None:
            attributes[ATTR_YEARS_NEXT] = result.years_at_next_anniversary
            attributes[ATTR_YEARS_CURRENT] = result.current_years
        attributes[ATTR_DATE] = result.date.isoformat()
        attributes[ATTR_NEXT_DATE] = result.next_date.isoformat()
        attributes[ATTR_WEEKS] = result.weeks_remaining
        if result.half_anniversary_date is not None:
            attributes[ATTR_HALF_DATE] = result.half_anniversary_date.isoformat()
            attributes[ATTR_HALF_DAYS] = result.days_until_half_anniversary
        return attributes


class AnniversaryNextDateSensor(AnniversaryEntity):
    """Disabled-by-default date sensor for the next occurrence."""

    _attr_device_class = SensorDeviceClass.DATE
    _attr_entity_registry_enabled_default = False

    def __init__(self, item: AnniversaryItem) -> None:
        """Initialize the next occurrence date sensor."""
        super().__init__(item)
        self._attr_name = f"{item.name} next occurrence"
        self._attr_unique_id = f"{item.unique_id}_next_occurrence"

    @property
    @override
    def native_value(self) -> date | None:
        """Return the next occurrence as a native date."""
        return self._item.result.next_date if self._item.result else None
