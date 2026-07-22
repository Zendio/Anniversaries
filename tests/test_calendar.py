"""Tests for expanded, grouped and editable anniversary calendars."""

from datetime import date, datetime
from unittest.mock import patch

import pytest
from homeassistant.components.calendar import EVENT_START, EVENT_SUMMARY
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.anniversaries.calendar import AnniversariesCalendar
from custom_components.anniversaries.const import DOMAIN
from custom_components.anniversaries.manager import AnniversaryManager

from .test_sensor import config, subentry_data


async def test_calendar_expands_years_and_half_anniversaries(
    hass: HomeAssistant, freezer
) -> None:
    """Calendar queries return every recurring occurrence in range."""
    freezer.move_to("2026-07-21 12:00:00+00:00")
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={},
        unique_id=DOMAIN,
        version=3,
        subentries_data=[subentry_data(config(group="Family"))],
    )
    manager = AnniversaryManager(hass, entry)
    await manager.async_setup()
    calendar = AnniversariesCalendar(manager)

    events = await calendar.async_get_events(
        hass,
        datetime(2026, 1, 1, tzinfo=dt_util.UTC),
        datetime(2030, 1, 1, tzinfo=dt_util.UTC),
    )
    assert [event.start for event in events] == [
        date(2026, 2, 1),
        date(2026, 8, 1),
        date(2027, 2, 1),
        date(2027, 8, 1),
        date(2028, 2, 1),
        date(2028, 8, 1),
        date(2029, 2, 1),
        date(2029, 8, 1),
    ]
    assert all(event.uid for event in events)
    await manager.async_shutdown()


async def test_group_calendar_filters_items(hass: HomeAssistant, freezer) -> None:
    """Group calendars contain only matching subentries."""
    freezer.move_to("2026-07-21 12:00:00+00:00")
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={},
        version=3,
        subentries_data=[
            subentry_data(config(name="Family event", group="Family"), "family"),
            subentry_data(config(name="Work event", group="Work"), "work"),
        ],
    )
    manager = AnniversaryManager(hass, entry)
    await manager.async_setup()
    calendar = AnniversariesCalendar(manager, group="Family")
    events = await calendar.async_get_events(
        hass,
        datetime(2026, 8, 1, tzinfo=dt_util.UTC),
        datetime(2026, 8, 2, tzinfo=dt_util.UTC),
    )
    assert [event.summary for event in events] == ["Family event (26)"]
    await manager.async_shutdown()


async def test_calendar_can_create_update_and_delete(
    hass: HomeAssistant, freezer
) -> None:
    """Native calendar mutations map to config subentries."""
    freezer.move_to("2026-07-21 12:00:00+00:00")
    entry = MockConfigEntry(domain=DOMAIN, data={}, unique_id=DOMAIN, version=3)
    entry.add_to_hass(hass)
    manager = AnniversaryManager(hass, entry)
    await manager.async_setup()
    calendar = AnniversariesCalendar(manager)
    calendar.hass = hass
    with patch.object(hass.config_entries, "async_schedule_reload"):
        await calendar.async_create_event(
            **{EVENT_SUMMARY: "Created", EVENT_START: date(2001, 9, 2)}
        )
    assert len(entry.subentries) == 1

    await manager.async_shutdown()
    manager = AnniversaryManager(hass, entry)
    await manager.async_setup()
    calendar = AnniversariesCalendar(manager)
    calendar.hass = hass
    item = next(iter(manager.items.values()))
    with patch.object(hass.config_entries, "async_schedule_reload"):
        await calendar.async_update_event(
            item.unique_id,
            {EVENT_SUMMARY: "Updated", EVENT_START: date(2002, 10, 3)},
        )
    assert item.subentry.data["name"] == "Updated"
    assert item.subentry.data["date"] == "2002-10-03"

    with patch.object(hass.config_entries, "async_schedule_reload"):
        await calendar.async_delete_event(item.unique_id)
    assert not entry.subentries
    await manager.async_shutdown()


async def test_calendar_rejects_unsupported_mutations(
    hass: HomeAssistant, freezer
) -> None:
    """Calendar editing protects recurrence semantics and stable half events."""
    freezer.move_to("2026-07-21 12:00:00+00:00")
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={},
        unique_id=DOMAIN,
        version=3,
        subentries_data=[subentry_data(config(), "wedding")],
    )
    entry.add_to_hass(hass)
    manager = AnniversaryManager(hass, entry)
    await manager.async_setup()
    calendar = AnniversariesCalendar(manager)
    calendar.hass = hass
    assert calendar._event_date(datetime(2027, 1, 2, 12, 0)) == date(2027, 1, 2)
    with pytest.raises(HomeAssistantError):
        await calendar.async_create_event(
            **{
                EVENT_SUMMARY: "Monthly",
                EVENT_START: date.today(),
                "rrule": "FREQ=MONTHLY",
            }
        )
    with pytest.raises(HomeAssistantError):
        await calendar.async_create_event(**{EVENT_START: date.today()})
    with pytest.raises(HomeAssistantError):
        await calendar.async_create_event(**{EVENT_SUMMARY: "No date"})
    with pytest.raises(HomeAssistantError):
        await calendar.async_delete_event("wedding-half")
    with pytest.raises(HomeAssistantError):
        await calendar.async_delete_event("missing")
    await manager.async_shutdown()
