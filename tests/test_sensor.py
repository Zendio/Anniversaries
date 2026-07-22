"""End-to-end tests for Anniversaries entities and dynamic sources."""

from typing import Any

from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.anniversaries.const import (
    ATTR_HALF_DATE,
    ATTR_NEXT_DATE,
    CONF_COUNT_UP,
    CONF_DATE,
    CONF_DATE_ENTITY,
    CONF_DATE_SOURCE,
    CONF_DATE_TEMPLATE,
    CONF_GROUP,
    CONF_HALF_ANNIVERSARY,
    CONF_ICON_NORMAL,
    CONF_ICON_SOON,
    CONF_ICON_TODAY,
    CONF_LEAP_DAY,
    CONF_ONE_TIME,
    CONF_SOON,
    CONF_TYPE,
    DEFAULT_LEAP_DAY,
    DOMAIN,
    SOURCE_ENTITY,
    SOURCE_FIXED,
    SOURCE_TEMPLATE,
    SUBENTRY_TYPE_ANNIVERSARY,
)


def config(**updates: object) -> dict[str, object]:
    """Return a complete anniversary subentry payload."""
    data: dict[str, object] = {
        "name": "Wedding",
        CONF_DATE: "2000-08-01",
        CONF_DATE_SOURCE: SOURCE_FIXED,
        CONF_TYPE: "wedding",
        CONF_GROUP: "",
        CONF_COUNT_UP: False,
        CONF_ONE_TIME: False,
        CONF_HALF_ANNIVERSARY: True,
        CONF_LEAP_DAY: DEFAULT_LEAP_DAY,
        CONF_ICON_NORMAL: "mdi:calendar-blank",
        CONF_ICON_TODAY: "mdi:calendar-star",
        CONF_SOON: 1,
        CONF_ICON_SOON: "mdi:calendar",
    }
    if "name" in updates:
        data["name"] = updates.pop("name")
    if "group" in updates:
        data[CONF_GROUP] = updates.pop("group")
    data.update(updates)
    return data


def subentry_data(
    data: dict[str, object] | None = None, unique_id: str = "wedding"
) -> dict[str, Any]:
    """Return serialized config-subentry data for tests."""
    payload = data or config()
    return {
        "data": payload,
        "subentry_type": SUBENTRY_TYPE_ANNIVERSARY,
        "title": payload["name"],
        "unique_id": unique_id,
    }


async def test_sensor_and_calendar_setup(hass: HomeAssistant, freezer) -> None:
    """A hub entry creates sensors plus aggregate and group calendars."""
    freezer.move_to("2026-07-21 12:00:00+00:00")
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={},
        unique_id=DOMAIN,
        version=3,
        minor_version=0,
        subentries_data=[subentry_data(config(group="Family"))],
    )
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get("sensor.wedding")
    assert state is not None
    assert state.state == "11"
    assert state.attributes[ATTR_UNIT_OF_MEASUREMENT] == "d"
    assert state.attributes[ATTR_NEXT_DATE] == "2026-08-01"
    assert state.attributes[ATTR_HALF_DATE] == "2027-02-01"

    calendar = hass.states.get("calendar.anniversaries")
    assert calendar is not None
    assert calendar.attributes["message"] == "Wedding (26)"
    assert hass.states.get("calendar.family") is not None

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_template_source_updates(hass: HomeAssistant, freezer) -> None:
    """Tracked templates recalculate entities and half dates."""
    freezer.move_to("2026-07-21 12:00:00+00:00")
    hass.states.async_set("input_text.anniversary", "08-01")
    payload = config(
        **{
            CONF_DATE_SOURCE: SOURCE_TEMPLATE,
            CONF_DATE_TEMPLATE: "{{ states('input_text.anniversary') }}",
        }
    )
    payload.pop(CONF_DATE)
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={},
        unique_id=DOMAIN,
        version=3,
        subentries_data=[subentry_data(payload, "template-anniversary")],
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.wedding").state == "11"

    hass.states.async_set("input_text.anniversary", "08-02")
    await hass.async_block_till_done()
    state = hass.states.get("sensor.wedding")
    assert state is not None
    assert state.state == "12"
    assert state.attributes[ATTR_HALF_DATE] == "2027-02-02"
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_date_entity_source_updates(hass: HomeAssistant, freezer) -> None:
    """Date and input_datetime entities are native dynamic sources."""
    freezer.move_to("2026-07-21 12:00:00+00:00")
    hass.states.async_set("input_datetime.anniversary", "2000-08-01 12:00:00")
    payload = config(
        **{
            CONF_DATE_SOURCE: SOURCE_ENTITY,
            CONF_DATE_ENTITY: "input_datetime.anniversary",
        }
    )
    payload.pop(CONF_DATE)
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={},
        version=3,
        subentries_data=[subentry_data(payload, "entity-anniversary")],
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.wedding").state == "11"

    hass.states.async_set("input_datetime.anniversary", "2000-08-03 12:00:00")
    await hass.async_block_till_done()
    assert hass.states.get("sensor.wedding").state == "13"
    assert await hass.config_entries.async_unload(entry.entry_id)
