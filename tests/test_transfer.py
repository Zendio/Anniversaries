"""Tests for portable exports, imports and action responses."""

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.anniversaries.const import (
    CONF_CONTENT,
    CONF_FORMAT,
    DOMAIN,
    FORMAT_CSV,
    FORMAT_ICS,
    SERVICE_EXPORT,
    SERVICE_IMPORT,
)
from custom_components.anniversaries.transfer import (
    TransferRecord,
    export_records,
    import_records,
)

from .test_sensor import config, subentry_data


def test_csv_round_trip() -> None:
    """CSV preserves portable fields and stable unique IDs."""
    records = [TransferRecord(config(name="Ada", group="Family"), "ada-id")]
    content = export_records(records, FORMAT_CSV)
    imported = import_records(content, FORMAT_CSV)
    assert imported[0].unique_id == "ada-id"
    assert imported[0].data["name"] == "Ada"
    assert imported[0].data["group"] == "Family"


def test_ics_round_trip_with_unknown_year_and_escaped_text() -> None:
    """iCalendar output is folded and restores extension properties."""
    payload = config(name="Very long, escaped; anniversary \\" * 4, date="02-29")
    record = TransferRecord(payload, "leap-id")
    content = export_records([record], FORMAT_ICS)
    assert "\r\n " in content
    imported = import_records(content, FORMAT_ICS)
    assert imported[0].unique_id == "leap-id"
    assert imported[0].data["name"] == payload["name"]
    assert imported[0].data["date"] == "02-29"


async def test_export_and_import_actions(hass: HomeAssistant, freezer) -> None:
    """Actions return content and update matching subentries without duplicates."""
    freezer.move_to("2026-07-21 12:00:00+00:00")
    assert await async_setup_component(hass, DOMAIN, {})
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={},
        unique_id=DOMAIN,
        version=3,
        subentries_data=[subentry_data(config(name="Wedding"), "wedding-id")],
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    response = await hass.services.async_call(
        DOMAIN,
        SERVICE_EXPORT,
        {CONF_FORMAT: FORMAT_CSV},
        blocking=True,
        return_response=True,
    )
    assert response["count"] == 1
    assert "wedding-id" in response[CONF_CONTENT]

    changed = response[CONF_CONTENT].replace("Wedding", "Updated wedding")
    changed += "New event,09-02,custom,,False,False,False,february_28,new-id\n"
    imported = await hass.services.async_call(
        DOMAIN,
        SERVICE_IMPORT,
        {CONF_FORMAT: FORMAT_CSV, CONF_CONTENT: changed},
        blocking=True,
        return_response=True,
    )
    assert imported == {"created": 1, "updated": 1, "count": 2}
    assert len(entry.subentries) == 2
    assert {subentry.title for subentry in entry.subentries.values()} == {
        "Updated wedding",
        "New event",
    }

    assert await hass.config_entries.async_unload(entry.entry_id)


def test_external_ics_event_import() -> None:
    """A regular all-day VEVENT can be imported as a one-time item."""
    content = "\r\n".join(
        (
            "BEGIN:VCALENDAR",
            "BEGIN:VEVENT",
            "UID:event-id",
            "SUMMARY:Launch day",
            "DTSTART;VALUE=DATE:20270304",
            "END:VEVENT",
            "END:VCALENDAR",
        )
    )
    record = import_records(content, FORMAT_ICS)[0]
    assert record.data["date"] == "2027-03-04"
    assert record.data["one_time"] is True


@pytest.mark.parametrize(
    ("operation", "value"),
    [
        ("export", "json"),
        ("import", "json"),
        ("missing_name", ""),
        ("invalid_type", "unknown"),
        ("invalid_leap", "unknown"),
        ("missing_start", ""),
    ],
)
def test_invalid_transfer_content_is_rejected(operation: str, value: str) -> None:
    """Malformed formats, fields and events fail with useful validation errors."""
    with pytest.raises(ValueError):
        if operation == "export":
            export_records([], value)
        elif operation == "import":
            import_records("", value)
        elif operation == "missing_name":
            import_records("name,date\n,08-01\n", FORMAT_CSV)
        elif operation == "invalid_type":
            import_records(
                f"name,date,anniversary_type\nTest,08-01,{value}\n", FORMAT_CSV
            )
        elif operation == "invalid_leap":
            import_records(
                f"name,date,leap_day_policy\nTest,02-29,{value}\n", FORMAT_CSV
            )
        else:
            import_records("BEGIN:VEVENT\nSUMMARY:Broken\nEND:VEVENT", FORMAT_ICS)
