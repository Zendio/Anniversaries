"""Native aggregate and group calendars for Anniversaries."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from hashlib import sha256
from types import MappingProxyType
from typing import Any, override

from homeassistant.components.calendar import (
    EVENT_RRULE,
    EVENT_START,
    EVENT_SUMMARY,
    CalendarEntity,
    CalendarEntityFeature,
    CalendarEvent,
)
from homeassistant.config_entries import ConfigSubentry
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import (
    CALENDAR_NAME,
    CONF_COUNT_UP,
    CONF_DATE,
    CONF_DATE_SOURCE,
    CONF_GROUP,
    CONF_HALF_ANNIVERSARY,
    CONF_LEAP_DAY,
    CONF_ONE_TIME,
    CONF_TYPE,
    DEFAULT_COUNT_UP,
    DEFAULT_HALF_ANNIVERSARY,
    DEFAULT_LEAP_DAY,
    DEFAULT_TYPE,
    DOMAIN,
    SOURCE_FIXED,
    SUBENTRY_TYPE_ANNIVERSARY,
)
from .manager import AnniversaryConfigEntry, AnniversaryItem, AnniversaryManager


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AnniversaryConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the aggregate calendar and optional group calendars."""
    manager = entry.runtime_data
    calendars = [AnniversariesCalendar(manager)]
    calendars.extend(
        AnniversariesCalendar(manager, group=group) for group in sorted(manager.groups)
    )
    async_add_entities(calendars)


class AnniversariesCalendar(CalendarEntity):
    """Calendar containing expanded anniversary occurrences."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_supported_features = (
        CalendarEntityFeature.CREATE_EVENT
        | CalendarEntityFeature.DELETE_EVENT
        | CalendarEntityFeature.UPDATE_EVENT
    )

    def __init__(self, manager: AnniversaryManager, group: str | None = None) -> None:
        """Initialize an aggregate or group calendar."""
        self._manager = manager
        self._group = group
        self._attr_name = group or CALENDAR_NAME
        self._attr_unique_id = (
            DOMAIN
            if group is None
            else f"{DOMAIN}_group_{sha256(group.encode()).hexdigest()[:16]}"
        )

    async def async_added_to_hass(self) -> None:
        """Register for runtime event-list updates."""
        await super().async_added_to_hass()
        self.async_on_remove(self._manager.add_calendar(self))

    @property
    @override
    def event(self) -> CalendarEvent | None:
        """Return the current or next upcoming event."""
        today = dt_util.now().date()
        candidates: list[CalendarEvent] = []
        for item in self._manager.filtered_items(self._group):
            if item.result is None:
                continue
            if item.result.next_date >= today:
                candidates.append(self._event_for(item, item.result.next_date))
            if (
                item.result.half_anniversary_date is not None
                and item.result.half_anniversary_date >= today
            ):
                candidates.append(
                    self._event_for(item, item.result.half_anniversary_date, half=True)
                )
        return min(candidates, key=lambda event: event.start) if candidates else None

    @override
    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Return every expanded occurrence in the requested interval."""
        range_start = start_date.date() - timedelta(days=1)
        range_end = end_date.date() + timedelta(days=1)
        events: list[CalendarEvent] = []
        for item in self._manager.filtered_items(self._group):
            for occurrence in item.occurrences(range_start, range_end):
                event_start = dt_util.start_of_local_day(occurrence.date)
                event_end = event_start + timedelta(days=1)
                if event_end > start_date and event_start < end_date:
                    events.append(
                        self._event_for(item, occurrence.date, half=occurrence.half)
                    )
        return sorted(events, key=lambda event: (event.start, event.summary))

    @staticmethod
    def _milestone(item: AnniversaryItem, event_date: date) -> int | None:
        """Return the year milestone for a known original year."""
        if item.anniversary is None or not item.anniversary.year_known:
            return None
        return event_date.year - item.anniversary.value.year

    @classmethod
    def _event_for(
        cls, item: AnniversaryItem, event_date: date, *, half: bool = False
    ) -> CalendarEvent:
        """Create one stable, all-day calendar event."""
        milestone = cls._milestone(item, event_date)
        summary = item.name
        if milestone is not None:
            summary = f"{summary} ({milestone}{'½' if half else ''})"
        elif half:
            summary = f"{summary} (½)"
        uid = f"{item.unique_id}-half" if half else item.unique_id
        description = f"Type: {item.anniversary_type}"
        if item.anniversary and item.anniversary.year_known:
            description += f"\nOriginal date: {item.anniversary.value.isoformat()}"
        return CalendarEvent(
            summary=summary,
            start=event_date,
            end=event_date + timedelta(days=1),
            description=description,
            uid=uid,
            recurrence_id=event_date.isoformat(),
            rrule=None if item.one_time else "FREQ=YEARLY",
        )

    @staticmethod
    def _event_date(value: date | datetime) -> date:
        """Return a local date from a calendar service value."""
        if isinstance(value, datetime):
            return dt_util.as_local(value).date()
        return value

    @override
    async def async_create_event(self, **kwargs: Any) -> None:
        """Create a recurring anniversary from the native calendar UI."""
        rrule = kwargs.get(EVENT_RRULE)
        if rrule and "FREQ=YEARLY" not in str(rrule).upper():
            raise HomeAssistantError("Anniversaries only supports yearly recurrence")
        name = str(kwargs.get(EVENT_SUMMARY, "")).strip()
        if not name:
            raise HomeAssistantError("An anniversary name is required")
        start = kwargs.get(EVENT_START)
        if not isinstance(start, (date, datetime)):
            raise HomeAssistantError("An anniversary date is required")
        event_date = self._event_date(start)
        data = {
            CONF_NAME: name,
            CONF_DATE: event_date.isoformat(),
            CONF_DATE_SOURCE: SOURCE_FIXED,
            CONF_TYPE: DEFAULT_TYPE,
            CONF_GROUP: self._group or "",
            CONF_ONE_TIME: False,
            CONF_COUNT_UP: DEFAULT_COUNT_UP,
            CONF_HALF_ANNIVERSARY: DEFAULT_HALF_ANNIVERSARY,
            CONF_LEAP_DAY: DEFAULT_LEAP_DAY,
        }
        unique_id = str(uuid.uuid4())
        subentry = ConfigSubentry(
            data=MappingProxyType(data),
            subentry_type=SUBENTRY_TYPE_ANNIVERSARY,
            title=name,
            unique_id=unique_id,
        )
        self.hass.config_entries.async_add_subentry(self._manager.entry, subentry)

    def _item_for_uid(self, uid: str) -> AnniversaryItem:
        """Find an editable anniversary by its calendar UID."""
        if uid.endswith("-half"):
            raise HomeAssistantError(
                "Half-anniversary events cannot be edited separately"
            )
        for item in self._manager.items.values():
            if item.unique_id == uid:
                return item
        raise HomeAssistantError(f"Unknown anniversary event: {uid}")

    @override
    async def async_update_event(
        self,
        uid: str,
        event: dict[str, Any],
        recurrence_id: str | None = None,
        recurrence_range: str | None = None,
    ) -> None:
        """Update the complete recurring anniversary series."""
        item = self._item_for_uid(uid)
        data = dict(item.subentry.data)
        if summary := str(event.get(EVENT_SUMMARY, "")).strip():
            data[CONF_NAME] = summary
        if isinstance(start := event.get(EVENT_START), (date, datetime)):
            data[CONF_DATE] = self._event_date(start).isoformat()
            data[CONF_DATE_SOURCE] = SOURCE_FIXED
            data.pop("date_entity", None)
            data.pop("date_template", None)
        self.hass.config_entries.async_update_subentry(
            self._manager.entry,
            item.subentry,
            title=data[CONF_NAME],
            data=data,
        )

    @override
    async def async_delete_event(
        self,
        uid: str,
        recurrence_id: str | None = None,
        recurrence_range: str | None = None,
    ) -> None:
        """Delete the complete recurring anniversary series."""
        item = self._item_for_uid(uid)
        self.hass.config_entries.async_remove_subentry(
            self._manager.entry, item.subentry.subentry_id
        )
