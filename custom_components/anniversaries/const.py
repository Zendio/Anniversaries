"""Constants and legacy YAML schemas for Anniversaries."""

from __future__ import annotations

from typing import Any, Final

import homeassistant.helpers.config_validation as cv
import voluptuous as vol
from homeassistant.const import CONF_NAME

from .model import parse_anniversary_date

DOMAIN: Final = "anniversaries"
SUBENTRY_TYPE_ANNIVERSARY: Final = "anniversary"

CALENDAR_NAME: Final = "Anniversaries"
DATA_MIGRATED_TO: Final = "migrated_to"
DATA_PENDING_IMPORT: Final = "pending_import"

ATTRIBUTION: Final = "Sensor data calculated by Anniversaries"
ATTR_YEARS_NEXT: Final = "years_at_anniversary"
ATTR_YEARS_CURRENT: Final = "current_years"
ATTR_DATE: Final = "date"
ATTR_NEXT_DATE: Final = "next_date"
ATTR_WEEKS: Final = "weeks_remaining"
ATTR_HALF_DATE: Final = "half_anniversary_date"
ATTR_HALF_DAYS: Final = "days_until_half_anniversary"
ATTR_TYPE: Final = "anniversary_type"
ATTR_GROUP: Final = "group"

CONF_DATE: Final = "date"
CONF_DATE_TEMPLATE: Final = "date_template"
CONF_DATE_ENTITY: Final = "date_entity"
CONF_DATE_SOURCE: Final = "date_source"
CONF_TYPE: Final = "anniversary_type"
CONF_GROUP: Final = "group"
CONF_LEAP_DAY: Final = "leap_day_policy"
CONF_ICON_NORMAL: Final = "icon_normal"
CONF_ICON_TODAY: Final = "icon_today"
CONF_ICON_SOON: Final = "icon_soon"
CONF_DATE_FORMAT: Final = "date_format"  # Deprecated YAML option.
CONF_SENSORS: Final = "sensors"
CONF_SOON: Final = "days_as_soon"
CONF_HALF_ANNIVERSARY: Final = "show_half_anniversary"
CONF_UNIT_OF_MEASUREMENT: Final = "unit_of_measurement"  # Deprecated YAML option.
CONF_ID_PREFIX: Final = "id_prefix"  # Deprecated YAML identity input.
CONF_ONE_TIME: Final = "one_time"
CONF_COUNT_UP: Final = "count_up"
CONF_FORMAT: Final = "format"
CONF_CONTENT: Final = "content"

SERVICE_EXPORT: Final = "export"
SERVICE_IMPORT: Final = "import"
FORMAT_CSV: Final = "csv"
FORMAT_ICS: Final = "ics"
EXPORT_FORMATS: Final = (FORMAT_CSV, FORMAT_ICS)

SOURCE_FIXED: Final = "fixed"
SOURCE_ENTITY: Final = "entity"
SOURCE_TEMPLATE: Final = "template"
DATE_SOURCES: Final = (SOURCE_FIXED, SOURCE_ENTITY, SOURCE_TEMPLATE)

TYPE_BIRTHDAY: Final = "birthday"
TYPE_WEDDING: Final = "wedding"
TYPE_MEMORIAL: Final = "memorial"
TYPE_CUSTOM: Final = "custom"
ANNIVERSARY_TYPES: Final = (TYPE_BIRTHDAY, TYPE_WEDDING, TYPE_MEMORIAL, TYPE_CUSTOM)

LEAP_FEBRUARY_28: Final = "february_28"
LEAP_MARCH_1: Final = "march_1"
LEAP_ONLY: Final = "leap_years_only"
LEAP_POLICIES: Final = (LEAP_FEBRUARY_28, LEAP_MARCH_1, LEAP_ONLY)

DEFAULT_ICON_NORMAL: Final = "mdi:calendar-blank"
DEFAULT_ICON_TODAY: Final = "mdi:calendar-star"
DEFAULT_ICON_SOON: Final = "mdi:calendar"
DEFAULT_SOON: Final = 1
DEFAULT_HALF_ANNIVERSARY: Final = False
DEFAULT_ID_PREFIX: Final = "anniversary_"
DEFAULT_ONE_TIME: Final = False
DEFAULT_COUNT_UP: Final = False
DEFAULT_TYPE: Final = TYPE_CUSTOM
DEFAULT_GROUP: Final = ""
DEFAULT_DATE_SOURCE: Final = SOURCE_FIXED
DEFAULT_LEAP_DAY: Final = LEAP_FEBRUARY_28


def validate_date(value: str) -> str:
    """Validate a recurring anniversary date."""
    try:
        parse_anniversary_date(value)
    except ValueError as err:
        raise vol.Invalid(str(err)) from err
    return value


def normalize_config(config: dict[str, Any]) -> dict[str, Any]:
    """Return a current configuration from legacy or modern input."""
    normalized = dict(config)
    if CONF_DATE_TEMPLATE in normalized:
        normalized[CONF_DATE_SOURCE] = SOURCE_TEMPLATE
    elif CONF_DATE_ENTITY in normalized:
        normalized[CONF_DATE_SOURCE] = SOURCE_ENTITY
    else:
        normalized[CONF_DATE_SOURCE] = SOURCE_FIXED
    normalized.setdefault(CONF_TYPE, DEFAULT_TYPE)
    normalized.setdefault(CONF_GROUP, DEFAULT_GROUP)
    normalized.setdefault(CONF_LEAP_DAY, DEFAULT_LEAP_DAY)
    normalized.setdefault(CONF_COUNT_UP, DEFAULT_COUNT_UP)
    normalized.setdefault(CONF_ONE_TIME, DEFAULT_ONE_TIME)
    normalized.setdefault(CONF_HALF_ANNIVERSARY, DEFAULT_HALF_ANNIVERSARY)
    normalized.setdefault(CONF_SOON, DEFAULT_SOON)
    normalized.setdefault(CONF_ICON_NORMAL, DEFAULT_ICON_NORMAL)
    normalized.setdefault(CONF_ICON_TODAY, DEFAULT_ICON_TODAY)
    normalized.setdefault(CONF_ICON_SOON, DEFAULT_ICON_SOON)
    for deprecated in (
        CONF_DATE_FORMAT,
        CONF_UNIT_OF_MEASUREMENT,
        CONF_ID_PREFIX,
        "unique_id",
    ):
        normalized.pop(deprecated, None)
    return normalized


def _validate_sensor_config(config: dict[str, Any]) -> dict[str, Any]:
    """Require exactly one legacy date source and validate fixed dates."""
    date_sources = sum(
        key in config for key in (CONF_DATE, CONF_DATE_TEMPLATE, CONF_DATE_ENTITY)
    )
    if date_sources != 1:
        raise vol.Invalid("Configure exactly one date source")
    if CONF_DATE in config:
        try:
            parse_anniversary_date(config[CONF_DATE], one_time=config[CONF_ONE_TIME])
        except ValueError as err:
            raise vol.Invalid(str(err)) from err
    return config


SENSOR_SCHEMA = vol.All(
    vol.Schema(
        {
            vol.Required(CONF_NAME): cv.string,
            vol.Optional(CONF_DATE): cv.string,
            vol.Optional(CONF_DATE_TEMPLATE): cv.string,
            vol.Optional(CONF_DATE_ENTITY): cv.entity_id,
            vol.Optional(CONF_SOON, default=DEFAULT_SOON): vol.All(
                vol.Coerce(int), vol.Range(min=0)
            ),
            vol.Optional(CONF_ICON_NORMAL, default=DEFAULT_ICON_NORMAL): cv.icon,
            vol.Optional(CONF_ICON_TODAY, default=DEFAULT_ICON_TODAY): cv.icon,
            vol.Optional(CONF_ICON_SOON, default=DEFAULT_ICON_SOON): cv.icon,
            vol.Optional(CONF_DATE_FORMAT): cv.string,
            vol.Optional(CONF_UNIT_OF_MEASUREMENT): cv.string,
            vol.Optional(
                CONF_HALF_ANNIVERSARY, default=DEFAULT_HALF_ANNIVERSARY
            ): cv.boolean,
            vol.Optional(CONF_ID_PREFIX, default=DEFAULT_ID_PREFIX): cv.string,
            vol.Optional(CONF_ONE_TIME, default=DEFAULT_ONE_TIME): cv.boolean,
            vol.Optional(CONF_COUNT_UP, default=DEFAULT_COUNT_UP): cv.boolean,
            vol.Optional(CONF_TYPE, default=DEFAULT_TYPE): vol.In(ANNIVERSARY_TYPES),
            vol.Optional(CONF_GROUP, default=DEFAULT_GROUP): cv.string,
            vol.Optional(CONF_LEAP_DAY, default=DEFAULT_LEAP_DAY): vol.In(
                LEAP_POLICIES
            ),
        }
    ),
    _validate_sensor_config,
)

CONFIG_SCHEMA = vol.Schema(
    {
        DOMAIN: vol.Schema(
            {
                vol.Optional(CONF_SENSORS, default=[]): vol.All(
                    cv.ensure_list, [SENSOR_SCHEMA]
                )
            }
        )
    },
    extra=vol.ALLOW_EXTRA,
)
