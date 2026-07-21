"""Tests for anniversary date calculations."""

from datetime import date

import pytest

from custom_components.anniversaries.const import SENSOR_SCHEMA
from custom_components.anniversaries.model import (
    calculate_anniversary,
    parse_anniversary_date,
)


@pytest.mark.parametrize(
    ("raw", "year_known"),
    [("2000-08-01", True), ("08-01", False), ("02-29", False)],
)
def test_parse_supported_dates(raw: str, year_known: bool) -> None:
    """Supported date forms, including unknown-year leap day, parse."""
    assert parse_anniversary_date(raw).year_known is year_known


@pytest.mark.parametrize("raw", ["", "13-01", "02-30", "2026/01/01"])
def test_parse_invalid_dates(raw: str) -> None:
    """Invalid dates are rejected."""
    with pytest.raises(ValueError):
        parse_anniversary_date(raw)


def test_one_time_requires_year() -> None:
    """One-time anniversaries cannot omit their year."""
    with pytest.raises(ValueError):
        parse_anniversary_date("08-01", one_time=True)


def test_countdown_and_age_before_anniversary() -> None:
    """Countdown and year attributes are correct before an anniversary."""
    result = calculate_anniversary(
        parse_anniversary_date("2000-08-01"), date(2026, 7, 21)
    )
    assert result.state == 11
    assert result.next_date == date(2026, 8, 1)
    assert result.years_at_next_anniversary == 26
    assert result.current_years == 25


def test_count_up_uses_previous_occurrence() -> None:
    """Recurring count-up sensors count from the previous occurrence."""
    result = calculate_anniversary(
        parse_anniversary_date("08-01"),
        date(2026, 8, 11),
        count_up=True,
    )
    assert result.state == 10
    assert result.next_date == date(2027, 8, 1)


def test_leap_day_maps_to_february_28() -> None:
    """Leap-day anniversaries remain usable in non-leap years."""
    result = calculate_anniversary(parse_anniversary_date("02-29"), date(2026, 2, 27))
    assert result.next_date == date(2026, 2, 28)
    assert result.days_remaining == 1


def test_half_anniversary_is_calculated() -> None:
    """Half-anniversary dates are calculated for every date source."""
    result = calculate_anniversary(
        parse_anniversary_date("2000-01-31"),
        date(2026, 2, 1),
        show_half_anniversary=True,
    )
    assert result.half_anniversary_date == date(2026, 7, 31)
    assert result.days_until_half_anniversary == 180


def test_one_time_event_after_date() -> None:
    """Past one-time dates retain a signed countdown and count-up."""
    anniversary = parse_anniversary_date("2026-07-01", one_time=True)
    countdown = calculate_anniversary(anniversary, date(2026, 7, 21), one_time=True)
    count_up = calculate_anniversary(
        anniversary, date(2026, 7, 21), one_time=True, count_up=True
    )
    assert countdown.state == -20
    assert count_up.state == 20


def test_legacy_yaml_options_remain_accepted() -> None:
    """Deprecated YAML presentation options do not break configuration."""
    validated = SENSOR_SCHEMA(
        {
            "name": "Leap day",
            "date": "02-29",
            "unit_of_measurement": "Days",
            "id_prefix": "anniversary_",
        }
    )
    assert validated["date"] == "02-29"
    assert validated["unit_of_measurement"] == "Days"
