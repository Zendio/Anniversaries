"""End-to-end tests for Anniversaries sensors."""

from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.anniversaries.const import (
    ATTR_HALF_DATE,
    ATTR_NEXT_DATE,
    CONF_COUNT_UP,
    CONF_DATE,
    CONF_DATE_TEMPLATE,
    CONF_HALF_ANNIVERSARY,
    CONF_ICON_NORMAL,
    CONF_ICON_SOON,
    CONF_ICON_TODAY,
    CONF_ONE_TIME,
    CONF_SOON,
    DOMAIN,
)


def config(**updates: object) -> dict[str, object]:
    """Return a complete config-entry payload."""
    data: dict[str, object] = {
        "name": "Wedding",
        CONF_DATE: "2000-08-01",
        CONF_COUNT_UP: False,
        CONF_ONE_TIME: False,
        CONF_HALF_ANNIVERSARY: True,
        CONF_ICON_NORMAL: "mdi:calendar-blank",
        CONF_ICON_TODAY: "mdi:calendar-star",
        CONF_SOON: 1,
        CONF_ICON_SOON: "mdi:calendar",
    }
    data.update(updates)
    return data


async def test_sensor_and_calendar_setup(hass: HomeAssistant, freezer) -> None:
    """A config entry creates a modern sensor and aggregate calendar event."""
    freezer.move_to("2026-07-21 12:00:00+00:00")
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=config(),
        unique_id="wedding",
        version=2,
        minor_version=1,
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
    assert calendar.attributes["message"] == "Wedding"

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_template_updates_and_half_anniversary(
    hass: HomeAssistant, freezer
) -> None:
    """Template changes are tracked and half dates are recalculated safely."""
    freezer.move_to("2026-07-21 12:00:00+00:00")
    hass.states.async_set("input_text.anniversary", "08-01")
    payload = config(**{CONF_DATE_TEMPLATE: "{{ states('input_text.anniversary') }}"})
    payload.pop(CONF_DATE)
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=payload,
        unique_id="template-anniversary",
        version=2,
        minor_version=1,
    )
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    state = hass.states.get("sensor.wedding")
    assert state is not None
    assert state.state == "11"

    hass.states.async_set("input_text.anniversary", "08-02")
    await hass.async_block_till_done()
    state = hass.states.get("sensor.wedding")
    assert state is not None
    assert state.state == "12"
    assert state.attributes[ATTR_HALF_DATE] == "2027-02-02"

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
