"""Pure date calculations for the Anniversaries integration."""

from __future__ import annotations

from calendar import isleap, monthrange
from dataclasses import dataclass
from datetime import date

LEAP_FEBRUARY_28 = "february_28"
LEAP_MARCH_1 = "march_1"
LEAP_ONLY = "leap_years_only"


@dataclass(frozen=True, slots=True)
class AnniversaryDate:
    """A parsed anniversary date."""

    value: date
    year_known: bool


@dataclass(frozen=True, slots=True)
class AnniversaryResult:
    """Calculated state for an anniversary."""

    state: int
    date: date
    next_date: date
    days_remaining: int
    weeks_remaining: int
    years_at_next_anniversary: int | None
    current_years: int | None
    half_anniversary_date: date | None
    days_until_half_anniversary: int | None


def parse_anniversary_date(value: str, *, one_time: bool = False) -> AnniversaryDate:
    """Parse YYYY-MM-DD or MM-DD, including an unknown-year leap day."""
    value = value.strip()
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        parsed = None

    if parsed is not None and len(value) == 10:
        return AnniversaryDate(parsed, True)

    if one_time:
        raise ValueError("A one-time anniversary requires a year")

    parts = value.split("-")
    if len(parts) != 2:
        raise ValueError(f"Invalid anniversary date: {value}")
    try:
        month, day = (int(part) for part in parts)
        parsed = date(2000, month, day)
    except ValueError as err:
        raise ValueError(f"Invalid anniversary date: {value}") from err
    return AnniversaryDate(parsed, False)


def date_in_year(value: date, year: int, leap_day_policy: str) -> date | None:
    """Return an occurrence in a year using the configured leap-day policy."""
    if value.month != 2 or value.day != 29 or isleap(year):
        return value.replace(year=year)
    if leap_day_policy == LEAP_FEBRUARY_28:
        return date(year, 2, 28)
    if leap_day_policy == LEAP_MARCH_1:
        return date(year, 3, 1)
    if leap_day_policy == LEAP_ONLY:
        return None
    raise ValueError(f"Unknown leap-day policy: {leap_day_policy}")


def shift_months(value: date, months: int) -> date:
    """Shift a date by a number of months, clamping to the final valid day."""
    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    day = min(value.day, monthrange(year, month)[1])
    return date(year, month, day)


def _next_recurring(value: date, today: date, leap_day_policy: str) -> date:
    """Return today's or the next annual occurrence."""
    year = today.year
    while True:
        candidate = date_in_year(value, year, leap_day_policy)
        if candidate is not None and candidate >= today:
            return candidate
        year += 1


def _previous_recurring(value: date, today: date, leap_day_policy: str) -> date:
    """Return today's or the previous annual occurrence."""
    year = today.year
    while True:
        candidate = date_in_year(value, year, leap_day_policy)
        if candidate is not None and candidate <= today:
            return candidate
        year -= 1


def iter_occurrences(
    anniversary: AnniversaryDate,
    start: date,
    end: date,
    *,
    one_time: bool = False,
    leap_day_policy: str = LEAP_FEBRUARY_28,
) -> list[date]:
    """Return occurrences in the half-open date range."""
    original = anniversary.value
    if one_time:
        return [original] if start <= original < end else []
    occurrences: list[date] = []
    for year in range(start.year - 1, end.year + 1):
        candidate = date_in_year(original, year, leap_day_policy)
        if candidate is not None and start <= candidate < end:
            occurrences.append(candidate)
    return sorted(set(occurrences))


def calculate_anniversary(
    anniversary: AnniversaryDate,
    today: date,
    *,
    one_time: bool = False,
    count_up: bool = False,
    show_half_anniversary: bool = False,
    leap_day_policy: str = LEAP_FEBRUARY_28,
) -> AnniversaryResult:
    """Calculate the anniversary state and attributes."""
    original = anniversary.value
    next_date = (
        original if one_time else _next_recurring(original, today, leap_day_policy)
    )
    days_remaining = (next_date - today).days

    if count_up:
        previous_date = (
            original
            if one_time
            else _previous_recurring(original, today, leap_day_policy)
        )
        state = (today - previous_date).days
    else:
        state = days_remaining

    years_at_next: int | None = None
    current_years: int | None = None
    if anniversary.year_known:
        years_at_next = next_date.year - original.year
        most_recent = (
            original
            if one_time
            else _previous_recurring(original, today, leap_day_policy)
        )
        current_years = most_recent.year - original.year

    half_date: date | None = None
    half_days: int | None = None
    if show_half_anniversary:
        first_half = shift_months(original, 6)
        half_date = (
            first_half
            if one_time
            else _next_recurring(first_half, today, leap_day_policy)
        )
        half_days = (half_date - today).days

    display_date = original if anniversary.year_known else next_date
    return AnniversaryResult(
        state=state,
        date=display_date,
        next_date=next_date,
        days_remaining=days_remaining,
        weeks_remaining=days_remaining // 7,
        years_at_next_anniversary=years_at_next,
        current_years=current_years,
        half_anniversary_date=half_date,
        days_until_half_anniversary=half_days,
    )
