"""Sensor platform for Anniversaries."""

from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_ATTRIBUTION, CONF_NAME, UnitOfTime
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import TemplateError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import (
    EventStateChangedData,
    TrackTemplate,
    TrackTemplateResult,
    async_track_template_result,
    async_track_time_change,
)
from homeassistant.helpers.template import Template
from homeassistant.util import dt as dt_util

from .calendar import EntitiesCalendarData
from .const import (
    ATTR_DATE,
    ATTR_HALF_DATE,
    ATTR_HALF_DAYS,
    ATTR_NEXT_DATE,
    ATTR_WEEKS,
    ATTR_YEARS_CURRENT,
    ATTR_YEARS_NEXT,
    ATTRIBUTION,
    CONF_COUNT_UP,
    CONF_DATE,
    CONF_DATE_TEMPLATE,
    CONF_HALF_ANNIVERSARY,
    CONF_ICON_NORMAL,
    CONF_ICON_SOON,
    CONF_ICON_TODAY,
    CONF_ONE_TIME,
    CONF_SOON,
    DATA_CALENDAR,
    DEFAULT_COUNT_UP,
    DEFAULT_HALF_ANNIVERSARY,
    DEFAULT_ICON_NORMAL,
    DEFAULT_ICON_SOON,
    DEFAULT_ICON_TODAY,
    DEFAULT_ONE_TIME,
    DEFAULT_SOON,
    DOMAIN,
)
from .model import (
    AnniversaryDate,
    AnniversaryResult,
    calculate_anniversary,
    parse_anniversary_date,
)

LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up an anniversary sensor from a config entry."""
    config = dict(entry.data)
    config.update(entry.options)
    async_add_entities([AnniversarySensor(hass, entry, config)], update_before_add=True)


class AnniversarySensor(SensorEntity):
    """A sensor that counts down to, or up from, an anniversary."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_native_unit_of_measurement = UnitOfTime.DAYS
    _attr_suggested_display_precision = 0

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, config: dict[str, Any]
    ) -> None:
        """Initialize an anniversary sensor."""
        self._entry = entry
        self._config = config
        self._attr_name = config[CONF_NAME]
        self._attr_unique_id = entry.unique_id or entry.entry_id

        self._one_time = config.get(CONF_ONE_TIME, DEFAULT_ONE_TIME)
        self._count_up = config.get(CONF_COUNT_UP, DEFAULT_COUNT_UP)
        self._show_half_anniversary = config.get(
            CONF_HALF_ANNIVERSARY, DEFAULT_HALF_ANNIVERSARY
        )
        self._soon = int(config.get(CONF_SOON, DEFAULT_SOON))
        self._icon_normal = config.get(CONF_ICON_NORMAL, DEFAULT_ICON_NORMAL)
        self._icon_today = config.get(CONF_ICON_TODAY, DEFAULT_ICON_TODAY)
        self._icon_soon = config.get(CONF_ICON_SOON, DEFAULT_ICON_SOON)
        self._attr_icon = self._icon_normal

        template_value = config.get(CONF_DATE_TEMPLATE)
        self._date_template = Template(template_value, hass) if template_value else None
        self._anniversary: AnniversaryDate | None = None
        if self._date_template is None:
            self._anniversary = parse_anniversary_date(
                config[CONF_DATE], one_time=self._one_time
            )
        self._result: AnniversaryResult | None = None
        self._template_error_logged = False

    @property
    def native_value(self) -> int | None:
        """Return the number of days."""
        return self._result.state if self._result else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return anniversary details."""
        attributes: dict[str, Any] = {ATTR_ATTRIBUTION: ATTRIBUTION}
        if not self._result:
            return attributes
        if self._result.years_at_next_anniversary is not None:
            attributes[ATTR_YEARS_NEXT] = self._result.years_at_next_anniversary
            attributes[ATTR_YEARS_CURRENT] = self._result.current_years
        attributes[ATTR_DATE] = self._result.date.isoformat()
        attributes[ATTR_NEXT_DATE] = self._result.next_date.isoformat()
        attributes[ATTR_WEEKS] = self._result.weeks_remaining
        if self._result.half_anniversary_date is not None:
            attributes[ATTR_HALF_DATE] = self._result.half_anniversary_date.isoformat()
            attributes[ATTR_HALF_DAYS] = self._result.days_until_half_anniversary
        return attributes

    @property
    def next_date(self) -> date | None:
        """Return the next calendar date."""
        return self._result.next_date if self._result else None

    @property
    def is_one_time(self) -> bool:
        """Return whether this is a non-recurring anniversary."""
        return self._one_time

    async def async_update(self) -> None:
        """Perform the initial update before the entity is added."""
        if self._date_template is not None:
            try:
                rendered = self._date_template.async_render(parse_result=False)
                self._anniversary = parse_anniversary_date(
                    str(rendered), one_time=self._one_time
                )
            except (TemplateError, ValueError, TypeError) as err:
                self._set_template_error(err)
                return
        self._calculate(dt_util.now().date())

    @callback
    def _calculate(self, today: date) -> None:
        """Calculate and store state from in-memory data."""
        if self._anniversary is None:
            self._attr_available = False
            self._result = None
            return
        self._result = calculate_anniversary(
            self._anniversary,
            today,
            one_time=self._one_time,
            count_up=self._count_up,
            show_half_anniversary=self._show_half_anniversary,
        )
        self._attr_available = True
        self._template_error_logged = False
        days_remaining = self._result.days_remaining
        if days_remaining == 0:
            self._attr_icon = self._icon_today
        elif 0 < days_remaining <= self._soon:
            self._attr_icon = self._icon_soon
        else:
            self._attr_icon = self._icon_normal

    @callback
    def _set_template_error(self, err: Exception) -> None:
        """Mark the entity unavailable after an invalid template result."""
        self._attr_available = False
        self._result = None
        if not self._template_error_logged:
            LOGGER.warning("Invalid anniversary template for %s: %s", self.name, err)
            self._template_error_logged = True

    @callback
    def _handle_midnight(self, now: datetime) -> None:
        """Update at local midnight."""
        self._calculate(now.date())
        self.async_write_ha_state()
        self._calendar_data.refresh()

    @callback
    def _handle_template_result(
        self,
        event: Event[EventStateChangedData] | None,
        updates: list[TrackTemplateResult],
    ) -> None:
        """Handle a tracked template result."""
        update = updates[0]
        if isinstance(update.result, TemplateError):
            self._set_template_error(update.result)
        else:
            try:
                self._anniversary = parse_anniversary_date(
                    str(update.result), one_time=self._one_time
                )
            except (ValueError, TypeError) as err:
                self._set_template_error(err)
            else:
                self._calculate(dt_util.now().date())
        self.async_write_ha_state()
        self._calendar_data.refresh()

    async def async_added_to_hass(self) -> None:
        """Register calendar and time/template listeners."""
        await super().async_added_to_hass()
        self._calendar_data = self.hass.data[DOMAIN][DATA_CALENDAR]
        assert isinstance(self._calendar_data, EntitiesCalendarData)
        self._calendar_data.add_entity(self)

        self.async_on_remove(
            async_track_time_change(
                self.hass, self._handle_midnight, hour=0, minute=0, second=0
            )
        )
        if self._date_template is not None:
            tracker = async_track_template_result(
                self.hass,
                [TrackTemplate(self._date_template, None)],
                self._handle_template_result,
            )
            self.async_on_remove(tracker.async_remove)

    async def async_will_remove_from_hass(self) -> None:
        """Remove this sensor from the shared calendar."""
        self._calendar_data.remove_entity(self)
        await super().async_will_remove_from_hass()
