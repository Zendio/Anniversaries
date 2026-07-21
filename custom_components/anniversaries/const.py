"""Constants and YAML schemas for Anniversaries."""

from __future__ import annotations

from typing import Any

import homeassistant.helpers.config_validation as cv
import voluptuous as vol
from homeassistant.const import CONF_NAME

from .model import parse_anniversary_date

DOMAIN = "anniversaries"

CALENDAR_NAME = "Anniversaries"
DATA_CALENDAR = "calendar_data"
DATA_CALENDAR_LOADED = "calendar_loaded"

ATTRIBUTION = "Sensor data calculated by Anniversaries"
ATTR_YEARS_NEXT = "years_at_anniversary"
ATTR_YEARS_CURRENT = "current_years"
ATTR_DATE = "date"
ATTR_NEXT_DATE = "next_date"
ATTR_WEEKS = "weeks_remaining"
ATTR_HALF_DATE = "half_anniversary_date"
ATTR_HALF_DAYS = "days_until_half_anniversary"

CONF_DATE = "date"
CONF_DATE_TEMPLATE = "date_template"
CONF_ICON_NORMAL = "icon_normal"
CONF_ICON_TODAY = "icon_today"
CONF_ICON_SOON = "icon_soon"
CONF_DATE_FORMAT = "date_format"  # Deprecated YAML compatibility option.
CONF_SENSORS = "sensors"
CONF_SOON = "days_as_soon"
CONF_HALF_ANNIVERSARY = "show_half_anniversary"
CONF_UNIT_OF_MEASUREMENT = "unit_of_measurement"  # Deprecated YAML option.
CONF_ID_PREFIX = "id_prefix"  # Deprecated; retained for YAML entity IDs.
CONF_ONE_TIME = "one_time"
CONF_COUNT_UP = "count_up"

DEFAULT_ICON_NORMAL = "mdi:calendar-blank"
DEFAULT_ICON_TODAY = "mdi:calendar-star"
DEFAULT_ICON_SOON = "mdi:calendar"
DEFAULT_SOON = 1
DEFAULT_HALF_ANNIVERSARY = False
DEFAULT_ID_PREFIX = "anniversary_"
DEFAULT_ONE_TIME = False
DEFAULT_COUNT_UP = False


def validate_date(value: str) -> str:
    """Validate a recurring anniversary date."""
    try:
        parse_anniversary_date(value)
    except ValueError as err:
        raise vol.Invalid(str(err)) from err
    return value


def _validate_sensor_config(config: dict[str, Any]) -> dict[str, Any]:
    """Require exactly one date source and validate one-time dates."""
    if (CONF_DATE in config) == (CONF_DATE_TEMPLATE in config):
        raise vol.Invalid("Configure exactly one of date or date_template")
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
