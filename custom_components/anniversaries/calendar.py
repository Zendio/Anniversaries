"""Aggregate calendar platform for Anniversaries."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import CALENDAR_NAME, DATA_CALENDAR, DOMAIN

if TYPE_CHECKING:
    from .sensor import AnniversarySensor


async def async_setup_platform(
    hass: HomeAssistant,
    config: dict,
    async_add_entities: AddEntitiesCallback,
    discovery_info: dict | None = None,
) -> None:
    """Set up the single aggregate anniversaries calendar."""
    data: EntitiesCalendarData = hass.data[DOMAIN][DATA_CALENDAR]
    entity = AnniversariesCalendar(data)
    data.set_calendar_entity(entity)
    async_add_entities([entity])


class AnniversariesCalendar(CalendarEntity):
    """Calendar containing configured anniversaries."""

    _attr_has_entity_name = True
    _attr_name = CALENDAR_NAME
    _attr_should_poll = False
    _attr_unique_id = DOMAIN

    def __init__(self, data: EntitiesCalendarData) -> None:
        """Initialize the calendar."""
        self._data = data

    @property
    def event(self) -> CalendarEvent | None:
        """Return the next upcoming event."""
        return self._data.event

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Return sorted events within the requested half-open interval."""
        return self._data.get_events(start_date, end_date)


class EntitiesCalendarData:
    """Hold sensors and derived aggregate calendar data."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize shared calendar data."""
        self._hass = hass
        self._entities: dict[str, AnniversarySensor] = {}
        self._calendar_entity: AnniversariesCalendar | None = None
        self.event: CalendarEvent | None = None

    def set_calendar_entity(self, entity: AnniversariesCalendar) -> None:
        """Store the calendar entity used for state writes."""
        self._calendar_entity = entity
        self.refresh(write_state=False)

    def add_entity(self, entity: AnniversarySensor) -> None:
        """Add a sensor to the calendar."""
        assert entity.entity_id is not None
        self._entities[entity.entity_id] = entity
        self.refresh()

    def remove_entity(self, entity: AnniversarySensor) -> None:
        """Remove a sensor from the calendar."""
        if entity.entity_id is not None:
            self._entities.pop(entity.entity_id, None)
        self.refresh()

    def _valid_entities(self) -> Iterable[AnniversarySensor]:
        """Yield entities with calculated dates."""
        return (entity for entity in self._entities.values() if entity.next_date)

    @staticmethod
    def _event_for(entity: AnniversarySensor) -> CalendarEvent:
        """Create an all-day event for an entity."""
        assert entity.next_date is not None
        return CalendarEvent(
            summary=entity.name or CALENDAR_NAME,
            start=entity.next_date,
            end=entity.next_date + timedelta(days=1),
        )

    @callback
    def refresh(self, *, write_state: bool = True) -> None:
        """Recompute the next event from in-memory sensor data."""
        today = dt_util.now().date()
        candidates = [
            entity
            for entity in self._valid_entities()
            if entity.next_date is not None and entity.next_date >= today
        ]
        next_entity = (
            min(candidates, key=lambda entity: entity.next_date) if candidates else None
        )
        self.event = self._event_for(next_entity) if next_entity else None
        if (
            write_state
            and self._calendar_entity
            and getattr(self._calendar_entity, "hass", None)
        ):
            self._calendar_entity.async_write_ha_state()

    def get_events(
        self, start_datetime: datetime, end_datetime: datetime
    ) -> list[CalendarEvent]:
        """Return events that overlap the requested half-open interval."""

        def overlaps(entity: AnniversarySensor) -> bool:
            assert entity.next_date is not None
            event_start = dt_util.start_of_local_day(entity.next_date)
            event_end = event_start + timedelta(days=1)
            return event_end > start_datetime and event_start < end_datetime

        events = [
            self._event_for(entity)
            for entity in self._valid_entities()
            if overlaps(entity)
        ]
        return sorted(events, key=lambda event: event.start)
