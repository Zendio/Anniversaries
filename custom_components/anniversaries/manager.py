"""Runtime anniversary management independent of entity platforms."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.const import CONF_NAME, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Event, HomeAssistant, State, callback
from homeassistant.exceptions import TemplateError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import (
    EventStateChangedData,
    TrackTemplate,
    TrackTemplateResult,
    async_track_state_change_event,
    async_track_template_result,
    async_track_time_change,
)
from homeassistant.helpers.template import Template
from homeassistant.util import dt as dt_util

from .const import (
    CONF_COUNT_UP,
    CONF_DATE,
    CONF_DATE_ENTITY,
    CONF_DATE_SOURCE,
    CONF_DATE_TEMPLATE,
    CONF_GROUP,
    CONF_HALF_ANNIVERSARY,
    CONF_LEAP_DAY,
    CONF_ONE_TIME,
    CONF_TYPE,
    DEFAULT_COUNT_UP,
    DEFAULT_DATE_SOURCE,
    DEFAULT_GROUP,
    DEFAULT_HALF_ANNIVERSARY,
    DEFAULT_LEAP_DAY,
    DEFAULT_ONE_TIME,
    DEFAULT_TYPE,
    DOMAIN,
    SOURCE_ENTITY,
    SOURCE_FIXED,
    SOURCE_TEMPLATE,
)
from .model import (
    AnniversaryDate,
    AnniversaryResult,
    calculate_anniversary,
    iter_occurrences,
    parse_anniversary_date,
    shift_months,
)

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class AnniversaryOccurrence:
    """One expanded calendar occurrence."""

    date: date
    half: bool = False


class AnniversaryItem:
    """Hold one subentry's source, calculation and listeners."""

    def __init__(
        self,
        hass: HomeAssistant,
        subentry: ConfigSubentry,
        changed: Callable[[], None],
    ) -> None:
        """Initialize an anniversary item."""
        self.hass = hass
        self.subentry = subentry
        self.config = dict(subentry.data)
        self.name = self.config[CONF_NAME]
        self.unique_id = subentry.unique_id or subentry.subentry_id
        self.group = str(self.config.get(CONF_GROUP, DEFAULT_GROUP)).strip()
        self.anniversary_type = self.config.get(CONF_TYPE, DEFAULT_TYPE)
        self.one_time = self.config.get(CONF_ONE_TIME, DEFAULT_ONE_TIME)
        self.count_up = self.config.get(CONF_COUNT_UP, DEFAULT_COUNT_UP)
        self.show_half_anniversary = self.config.get(
            CONF_HALF_ANNIVERSARY, DEFAULT_HALF_ANNIVERSARY
        )
        self.leap_day_policy = self.config.get(CONF_LEAP_DAY, DEFAULT_LEAP_DAY)
        self.source = self.config.get(CONF_DATE_SOURCE, DEFAULT_DATE_SOURCE)
        self.anniversary: AnniversaryDate | None = None
        self.result: AnniversaryResult | None = None
        self.available = False
        self.error: str | None = None
        self._changed = changed
        self._listeners: set[Callable[[], None]] = set()
        self._unsubscribers: list[Callable[[], None]] = []
        self._template: Template | None = None

    async def async_setup(self) -> None:
        """Resolve the configured source and subscribe to changes."""
        if self.source == SOURCE_FIXED:
            self._set_source(self.config.get(CONF_DATE))
            return

        if self.source == SOURCE_ENTITY:
            entity_id = self.config.get(CONF_DATE_ENTITY)
            if not entity_id:
                self._set_error("No date entity configured")
                return
            self._set_source_from_state(self.hass.states.get(entity_id))
            self._unsubscribers.append(
                async_track_state_change_event(
                    self.hass, [entity_id], self._handle_entity_state
                )
            )
            return

        if self.source == SOURCE_TEMPLATE:
            template_source = self.config.get(CONF_DATE_TEMPLATE)
            if not template_source:
                self._set_error("No date template configured")
                return
            self._template = Template(template_source, self.hass)
            try:
                self._set_source(self._template.async_render(parse_result=False))
            except TemplateError as err:
                self._set_error(str(err))
            tracker = async_track_template_result(
                self.hass,
                [TrackTemplate(self._template, None)],
                self._handle_template_result,
            )
            self._unsubscribers.append(tracker.async_remove)
            return

        self._set_error(f"Unsupported date source: {self.source}")

    def async_shutdown(self) -> None:
        """Remove source listeners and repair issues."""
        for unsubscribe in self._unsubscribers:
            unsubscribe()
        self._unsubscribers.clear()

    def add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Subscribe an entity to item changes."""
        self._listeners.add(listener)

        def remove_listener() -> None:
            self._listeners.discard(listener)

        return remove_listener

    @callback
    def _notify(self) -> None:
        """Notify entities and aggregate calendars."""
        for listener in tuple(self._listeners):
            listener()
        self._changed()

    @callback
    def _handle_entity_state(self, event: Event[EventStateChangedData]) -> None:
        """Update from an input_datetime or date entity."""
        self._set_source_from_state(event.data["new_state"])

    @callback
    def _handle_template_result(
        self,
        event: Event[EventStateChangedData] | None,
        updates: list[TrackTemplateResult],
    ) -> None:
        """Update from a tracked template result."""
        result = updates[0].result
        if isinstance(result, TemplateError):
            self._set_error(str(result))
            return
        self._set_source(result)

    def _set_source_from_state(self, state: State | None) -> None:
        """Extract a date value from a Home Assistant entity state."""
        if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            self._set_error("Date entity is unavailable")
            return
        self._set_source(state.state.split(" ", maxsplit=1)[0])

    def _set_source(self, raw_value: object) -> None:
        """Parse a source value and calculate the current result."""
        try:
            self.anniversary = parse_anniversary_date(
                str(raw_value), one_time=self.one_time
            )
        except (TypeError, ValueError) as err:
            self._set_error(str(err))
            return
        self.error = None
        ir.async_delete_issue(self.hass, DOMAIN, self.issue_id)
        self.calculate(dt_util.now().date())

    def _set_error(self, message: str) -> None:
        """Mark the source invalid and create a repair issue."""
        changed = self.error != message or self.available
        self.error = message
        self.available = False
        self.result = None
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            self.issue_id,
            is_fixable=True,
            is_persistent=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="invalid_date_source",
            translation_placeholders={"name": self.name},
            data={
                "entry_id": self.manager_entry_id,
                "subentry_id": self.subentry.subentry_id,
            },
        )
        if changed:
            LOGGER.warning("Invalid anniversary source for %s: %s", self.name, message)
            self._notify()

    @property
    def issue_id(self) -> str:
        """Return the stable repair issue ID."""
        return f"invalid_date_source_{self.subentry.subentry_id}"

    manager_entry_id: str = ""

    def calculate(self, today: date) -> None:
        """Calculate the current state."""
        if self.anniversary is None:
            return
        self.result = calculate_anniversary(
            self.anniversary,
            today,
            one_time=self.one_time,
            count_up=self.count_up,
            show_half_anniversary=self.show_half_anniversary,
            leap_day_policy=self.leap_day_policy,
        )
        self.available = True
        self._notify()

    def occurrences(self, start: date, end: date) -> list[AnniversaryOccurrence]:
        """Expand all occurrences in a half-open date range."""
        if self.anniversary is None:
            return []
        result = [
            AnniversaryOccurrence(value)
            for value in iter_occurrences(
                self.anniversary,
                start,
                end,
                one_time=self.one_time,
                leap_day_policy=self.leap_day_policy,
            )
        ]
        if self.show_half_anniversary:
            half = AnniversaryDate(
                shift_months(self.anniversary.value, 6),
                self.anniversary.year_known,
            )
            result.extend(
                AnniversaryOccurrence(value, half=True)
                for value in iter_occurrences(
                    half,
                    start,
                    end,
                    one_time=self.one_time,
                    leap_day_policy=self.leap_day_policy,
                )
            )
        return sorted(result, key=lambda occurrence: occurrence.date)


class AnniversaryManager:
    """Own all anniversary runtime items for one hub entry."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the manager."""
        self.hass = hass
        self.entry = entry
        self.items: dict[str, AnniversaryItem] = {}
        self._calendars: set[Any] = set()
        self._unsubscribe_midnight: Callable[[], None] | None = None

    async def async_setup(self) -> None:
        """Create items and source listeners."""
        for subentry in self.entry.subentries.values():
            item = AnniversaryItem(self.hass, subentry, self._data_changed)
            item.manager_entry_id = self.entry.entry_id
            self.items[subentry.subentry_id] = item
            await item.async_setup()
        self._unsubscribe_midnight = async_track_time_change(
            self.hass, self._handle_midnight, hour=0, minute=0, second=0
        )

    async def async_shutdown(self) -> None:
        """Stop all runtime listeners."""
        if self._unsubscribe_midnight:
            self._unsubscribe_midnight()
            self._unsubscribe_midnight = None
        for item in self.items.values():
            item.async_shutdown()
        self.items.clear()
        self._calendars.clear()

    @callback
    def _handle_midnight(self, now: datetime) -> None:
        """Recalculate every anniversary at local midnight."""
        for item in self.items.values():
            item.calculate(now.date())

    def add_calendar(self, calendar: Any) -> Callable[[], None]:
        """Register a calendar for state and event-list updates."""
        self._calendars.add(calendar)

        def remove_calendar() -> None:
            self._calendars.discard(calendar)

        return remove_calendar

    @callback
    def _data_changed(self) -> None:
        """Push changed data to all loaded calendars."""
        for calendar in tuple(self._calendars):
            if getattr(calendar, "hass", None):
                calendar.async_write_ha_state()
                calendar.async_update_event_listeners()

    @property
    def groups(self) -> set[str]:
        """Return configured non-empty calendar groups."""
        return {item.group for item in self.items.values() if item.group}

    def filtered_items(self, group: str | None = None) -> list[AnniversaryItem]:
        """Return available items for an aggregate or group calendar."""
        return [
            item
            for item in self.items.values()
            if item.available and (group is None or item.group == group)
        ]


type AnniversaryConfigEntry = ConfigEntry[AnniversaryManager]
