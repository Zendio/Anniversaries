"""CSV and iCalendar import/export helpers."""

from __future__ import annotations

import csv
import uuid
from dataclasses import dataclass
from io import StringIO
from typing import Any

from .const import (
    ANNIVERSARY_TYPES,
    CONF_COUNT_UP,
    CONF_DATE,
    CONF_DATE_SOURCE,
    CONF_GROUP,
    CONF_HALF_ANNIVERSARY,
    CONF_LEAP_DAY,
    CONF_ONE_TIME,
    CONF_TYPE,
    DEFAULT_COUNT_UP,
    DEFAULT_GROUP,
    DEFAULT_HALF_ANNIVERSARY,
    DEFAULT_LEAP_DAY,
    DEFAULT_ONE_TIME,
    DEFAULT_TYPE,
    FORMAT_CSV,
    FORMAT_ICS,
    LEAP_POLICIES,
    SOURCE_FIXED,
)
from .model import parse_anniversary_date

CSV_FIELDS = (
    "name",
    CONF_DATE,
    CONF_TYPE,
    CONF_GROUP,
    CONF_ONE_TIME,
    CONF_COUNT_UP,
    CONF_HALF_ANNIVERSARY,
    CONF_LEAP_DAY,
    "unique_id",
)


@dataclass(frozen=True, slots=True)
class TransferRecord:
    """Portable anniversary configuration."""

    data: dict[str, Any]
    unique_id: str


def _as_bool(value: object, default: bool = False) -> bool:
    """Parse common portable boolean representations."""
    if value in (None, ""):
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _record(data: dict[str, Any], unique_id: str | None = None) -> TransferRecord:
    """Validate and normalize one portable record."""
    name = str(data.get("name", "")).strip()
    raw_date = str(data.get(CONF_DATE, "")).strip()
    if not name:
        raise ValueError("An imported anniversary has no name")
    one_time = _as_bool(data.get(CONF_ONE_TIME), DEFAULT_ONE_TIME)
    parse_anniversary_date(raw_date, one_time=one_time)
    anniversary_type = data.get(CONF_TYPE) or DEFAULT_TYPE
    if anniversary_type not in ANNIVERSARY_TYPES:
        raise ValueError(f"Unsupported anniversary type: {anniversary_type}")
    leap_policy = data.get(CONF_LEAP_DAY) or DEFAULT_LEAP_DAY
    if leap_policy not in LEAP_POLICIES:
        raise ValueError(f"Unsupported leap-day policy: {leap_policy}")
    normalized = {
        "name": name,
        CONF_DATE: raw_date,
        CONF_DATE_SOURCE: SOURCE_FIXED,
        CONF_TYPE: anniversary_type,
        CONF_GROUP: str(data.get(CONF_GROUP) or DEFAULT_GROUP).strip(),
        CONF_ONE_TIME: one_time,
        CONF_COUNT_UP: _as_bool(data.get(CONF_COUNT_UP), DEFAULT_COUNT_UP),
        CONF_HALF_ANNIVERSARY: _as_bool(
            data.get(CONF_HALF_ANNIVERSARY), DEFAULT_HALF_ANNIVERSARY
        ),
        CONF_LEAP_DAY: leap_policy,
    }
    return TransferRecord(normalized, unique_id or str(uuid.uuid4()))


def export_records(records: list[TransferRecord], file_format: str) -> str:
    """Serialize records as CSV or a portable RFC5545 calendar."""
    if file_format == FORMAT_CSV:
        output = StringIO()
        writer = csv.DictWriter(output, fieldnames=CSV_FIELDS, lineterminator="\n")
        writer.writeheader()
        for record in records:
            row = record.data | {"unique_id": record.unique_id}
            writer.writerow({field: row.get(field, "") for field in CSV_FIELDS})
        return output.getvalue()
    if file_format != FORMAT_ICS:
        raise ValueError(f"Unsupported export format: {file_format}")

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Zendio//Anniversaries 8.0//EN",
        "CALSCALE:GREGORIAN",
    ]
    for record in records:
        data = record.data
        anniversary = parse_anniversary_date(
            data[CONF_DATE], one_time=data.get(CONF_ONE_TIME, False)
        )
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{_ics_escape(record.unique_id)}",
                f"SUMMARY:{_ics_escape(data['name'])}",
                f"DTSTART;VALUE=DATE:{anniversary.value.strftime('%Y%m%d')}",
                f"X-ANNIVERSARIES-TYPE:{data.get(CONF_TYPE, DEFAULT_TYPE)}",
                f"X-ANNIVERSARIES-GROUP:{_ics_escape(data.get(CONF_GROUP, ''))}",
                "X-ANNIVERSARIES-COUNT-UP:"
                f"{str(data.get(CONF_COUNT_UP, False)).upper()}",
                "X-ANNIVERSARIES-HALF:"
                f"{str(data.get(CONF_HALF_ANNIVERSARY, False)).upper()}",
                "X-ANNIVERSARIES-LEAP-POLICY:"
                f"{data.get(CONF_LEAP_DAY, DEFAULT_LEAP_DAY)}",
            ]
        )
        if not anniversary.year_known:
            lines.append("X-ANNIVERSARIES-YEAR-UNKNOWN:TRUE")
        if not data.get(CONF_ONE_TIME, False):
            lines.append("RRULE:FREQ=YEARLY")
        lines.append("END:VEVENT")
    lines.extend(("END:VCALENDAR", ""))
    return "\r\n".join(_fold_ics_line(line) for line in lines)


def import_records(content: str, file_format: str) -> list[TransferRecord]:
    """Parse portable CSV or iCalendar records."""
    if file_format == FORMAT_CSV:
        return [
            _record(dict(row), row.get("unique_id") or None)
            for row in csv.DictReader(StringIO(content))
        ]
    if file_format != FORMAT_ICS:
        raise ValueError(f"Unsupported import format: {file_format}")
    return _import_ics(content)


def _ics_escape(value: object) -> str:
    """Escape a simple iCalendar text value."""
    return (
        str(value)
        .replace("\\", "\\\\")
        .replace("\n", "\\n")
        .replace(",", "\\,")
        .replace(";", "\\;")
    )


def _ics_unescape(value: str) -> str:
    """Unescape a simple iCalendar text value."""
    return (
        value.replace("\\\\", "\0")
        .replace("\\n", "\n")
        .replace("\\,", ",")
        .replace("\\;", ";")
        .replace("\0", "\\")
    )


def _fold_ics_line(line: str) -> str:
    """Fold an iCalendar content line to the RFC5545 byte limit."""
    chunks: list[str] = []
    current = ""
    for character in line:
        candidate = current + character
        if current and len(candidate.encode()) > 73:
            chunks.append(current)
            current = character
        else:
            current = candidate
    chunks.append(current)
    return "\r\n ".join(chunks)


def _unfold(content: str) -> list[str]:
    """Unfold RFC5545 continuation lines."""
    lines: list[str] = []
    for line in content.replace("\r\n", "\n").split("\n"):
        if line.startswith((" ", "\t")) and lines:
            lines[-1] += line[1:]
        else:
            lines.append(line)
    return lines


def _import_ics(content: str) -> list[TransferRecord]:
    """Import VEVENT blocks as anniversaries."""
    records: list[TransferRecord] = []
    event: dict[str, str] | None = None
    for line in _unfold(content):
        if line == "BEGIN:VEVENT":
            event = {}
            continue
        if line == "END:VEVENT":
            if event is None:
                continue
            raw_start = event.get("DTSTART", "")
            if len(raw_start) < 8:
                raise ValueError("An imported calendar event has no valid start date")
            full_date = f"{raw_start[:4]}-{raw_start[4:6]}-{raw_start[6:8]}"
            raw_date = (
                full_date[5:]
                if _as_bool(event.get("X-ANNIVERSARIES-YEAR-UNKNOWN"))
                else full_date
            )
            records.append(
                _record(
                    {
                        "name": _ics_unescape(event.get("SUMMARY", "")),
                        CONF_DATE: raw_date,
                        CONF_TYPE: event.get("X-ANNIVERSARIES-TYPE", DEFAULT_TYPE),
                        CONF_GROUP: _ics_unescape(
                            event.get("X-ANNIVERSARIES-GROUP", "")
                        ),
                        CONF_ONE_TIME: "RRULE" not in event,
                        CONF_COUNT_UP: event.get("X-ANNIVERSARIES-COUNT-UP"),
                        CONF_HALF_ANNIVERSARY: event.get("X-ANNIVERSARIES-HALF"),
                        CONF_LEAP_DAY: event.get(
                            "X-ANNIVERSARIES-LEAP-POLICY", DEFAULT_LEAP_DAY
                        ),
                    },
                    _ics_unescape(event.get("UID", "")) or None,
                )
            )
            event = None
            continue
        if event is None or ":" not in line:
            continue
        key, value = line.split(":", maxsplit=1)
        event[key.split(";", maxsplit=1)[0]] = value
    return records
