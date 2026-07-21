"""Tests for aggregate anniversary calendar ordering and bounds."""

from datetime import date, datetime
from unittest.mock import patch

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.anniversaries.calendar import EntitiesCalendarData


class FakeAnniversary:
    """Minimal anniversary object used by calendar tests."""

    def __init__(self, entity_id: str, name: str, next_date: date) -> None:
        self.entity_id = entity_id
        self.name = name
        self.next_date = next_date


def test_calendar_is_sorted_and_end_is_exclusive(hass: HomeAssistant) -> None:
    """Calendar results are ordered and use a half-open interval."""
    data = EntitiesCalendarData(hass)
    data.add_entity(FakeAnniversary("sensor.later", "Later", date(2026, 8, 2)))
    data.add_entity(FakeAnniversary("sensor.first", "First", date(2026, 8, 1)))

    events = data.get_events(
        datetime(2026, 8, 1, tzinfo=dt_util.UTC),
        datetime(2026, 8, 2, tzinfo=dt_util.UTC),
    )
    assert [event.summary for event in events] == ["First"]


def test_calendar_state_uses_earliest_future_event(hass: HomeAssistant) -> None:
    """The aggregate state represents the earliest upcoming event."""
    data = EntitiesCalendarData(hass)
    data.add_entity(FakeAnniversary("sensor.later", "Later", date(2026, 8, 2)))
    data.add_entity(FakeAnniversary("sensor.first", "First", date(2026, 8, 1)))
    with patch("custom_components.anniversaries.calendar.dt_util.now") as now:
        now.return_value = datetime(2026, 7, 21, tzinfo=dt_util.UTC)
        data.refresh(write_state=False)
    assert data.event is not None
    assert data.event.summary == "First"
