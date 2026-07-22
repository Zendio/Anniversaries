"""The Anniversaries integration."""

from __future__ import annotations

from hashlib import sha256
from types import MappingProxyType
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.const import CONF_NAME, Platform
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.typing import ConfigType

from .const import (
    CALENDAR_NAME,
    CONF_CONTENT,
    CONF_DATE,
    CONF_DATE_ENTITY,
    CONF_DATE_FORMAT,
    CONF_DATE_SOURCE,
    CONF_DATE_TEMPLATE,
    CONF_FORMAT,
    CONF_SENSORS,
    DATA_MIGRATED_TO,
    DATA_PENDING_IMPORT,
    DOMAIN,
    EXPORT_FORMATS,
    FORMAT_CSV,
    SERVICE_EXPORT,
    SERVICE_IMPORT,
    SOURCE_FIXED,
    SUBENTRY_TYPE_ANNIVERSARY,
    normalize_config,
)
from .const import (
    CONFIG_SCHEMA as CONFIG_SCHEMA,
)
from .manager import AnniversaryConfigEntry, AnniversaryManager
from .transfer import TransferRecord, export_records, import_records

PLATFORMS: tuple[Platform, ...] = (Platform.SENSOR, Platform.CALENDAR)

EXPORT_SCHEMA = vol.Schema(
    {vol.Optional(CONF_FORMAT, default=FORMAT_CSV): vol.In(EXPORT_FORMATS)}
)
IMPORT_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_CONTENT): str,
        vol.Optional(CONF_FORMAT, default=FORMAT_CSV): vol.In(EXPORT_FORMATS),
    }
)


def _hub_entry(hass: HomeAssistant) -> ConfigEntry:
    """Return the active Anniversaries hub."""
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.version >= 3 and DATA_MIGRATED_TO not in entry.data:
            return entry
    raise ServiceValidationError("Anniversaries is not configured")


def _transfer_records(entry: ConfigEntry) -> list[TransferRecord]:
    """Create portable records, resolving dynamic sources when necessary."""
    manager = entry.runtime_data
    if not isinstance(manager, AnniversaryManager):
        raise ServiceValidationError("Anniversaries is not loaded")
    records: list[TransferRecord] = []
    for subentry in entry.subentries.values():
        data = dict(subentry.data)
        if data.get(CONF_DATE_SOURCE, SOURCE_FIXED) != SOURCE_FIXED:
            item = manager.items.get(subentry.subentry_id)
            if item is None or item.anniversary is None:
                raise ServiceValidationError(
                    f"The date source for {subentry.title} is unavailable"
                )
            resolved = item.anniversary
            data[CONF_DATE] = (
                resolved.value.isoformat()
                if resolved.year_known
                else resolved.value.strftime("%m-%d")
            )
            data[CONF_DATE_SOURCE] = SOURCE_FIXED
            data.pop(CONF_DATE_ENTITY, None)
            data.pop(CONF_DATE_TEMPLATE, None)
        records.append(
            TransferRecord(
                data=normalize_config(data),
                unique_id=subentry.unique_id or subentry.subentry_id,
            )
        )
    return records


async def _async_export(call: ServiceCall) -> ServiceResponse:
    """Return every anniversary as CSV or iCalendar text."""
    entry = _hub_entry(call.hass)
    try:
        content = export_records(_transfer_records(entry), call.data[CONF_FORMAT])
    except (KeyError, ValueError) as err:
        raise ServiceValidationError(str(err)) from err
    return {
        CONF_FORMAT: call.data[CONF_FORMAT],
        CONF_CONTENT: content,
        "count": len(entry.subentries),
    }


async def _async_import(call: ServiceCall) -> ServiceResponse:
    """Create or update anniversary subentries from portable text."""
    entry = _hub_entry(call.hass)
    try:
        records = import_records(call.data[CONF_CONTENT], call.data[CONF_FORMAT])
    except (KeyError, TypeError, ValueError) as err:
        raise ServiceValidationError(str(err)) from err

    existing = {
        subentry.unique_id: subentry
        for subentry in entry.subentries.values()
        if subentry.unique_id
    }
    created = updated = 0
    for record in records:
        data = normalize_config(record.data)
        if subentry := existing.get(record.unique_id):
            call.hass.config_entries.async_update_subentry(
                entry, subentry, title=data[CONF_NAME], data=data
            )
            updated += 1
            continue
        subentry = ConfigSubentry(
            data=MappingProxyType(data),
            subentry_type=SUBENTRY_TYPE_ANNIVERSARY,
            title=data[CONF_NAME],
            unique_id=record.unique_id,
        )
        call.hass.config_entries.async_add_subentry(entry, subentry)
        existing[record.unique_id] = subentry
        created += 1
    return {"created": created, "updated": updated, "count": len(records)}


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register actions and import legacy YAML entries sequentially."""
    hass.services.async_register(
        DOMAIN,
        SERVICE_EXPORT,
        _async_export,
        schema=EXPORT_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_IMPORT,
        _async_import,
        schema=IMPORT_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    yaml_config = config.get(DOMAIN)
    if yaml_config:

        async def async_import_yaml() -> None:
            for sensor_config in yaml_config.get(CONF_SENSORS, []):
                import_data: dict[str, Any] = dict(sensor_config)
                import_data.pop(CONF_DATE_FORMAT, None)
                await hass.config_entries.flow.async_init(
                    DOMAIN,
                    context={"source": config_entries.SOURCE_IMPORT},
                    data=import_data,
                )

        hass.async_create_task(async_import_yaml(), f"import {DOMAIN} YAML entries")
    return True


async def _async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Schedule a reload when subentries change."""
    hass.config_entries.async_schedule_reload(entry.entry_id)


async def async_setup_entry(hass: HomeAssistant, entry: AnniversaryConfigEntry) -> bool:
    """Set up the anniversary hub entry."""
    if migrated_to := entry.data.get(DATA_MIGRATED_TO):

        async def async_remove_migrated_entry() -> None:
            await hass.config_entries.async_remove(entry.entry_id)

        hass.async_create_task(
            async_remove_migrated_entry(),
            f"remove {DOMAIN} entry migrated to {migrated_to}",
        )
        return True

    if pending := entry.data.get(DATA_PENDING_IMPORT):
        data = pending["data"]
        hass.config_entries.async_add_subentry(
            entry,
            ConfigSubentry(
                data=MappingProxyType(data),
                subentry_type=SUBENTRY_TYPE_ANNIVERSARY,
                title=data[CONF_NAME],
                unique_id=pending["unique_id"],
            ),
        )
        hass.config_entries.async_update_entry(entry, data={})

    manager = AnniversaryManager(hass, entry)
    entry.runtime_data = manager
    await manager.async_setup()
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: AnniversaryConfigEntry
) -> bool:
    """Unload all platforms and runtime listeners."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_shutdown()
    return unloaded


def _entry_identity(entry: ConfigEntry) -> str:
    """Return the unique ID historically used by an anniversary sensor."""
    return (
        entry.unique_id
        or entry.data.get("unique_id")
        or entry.options.get("unique_id")
        or entry.entry_id
    )


def _move_registry_entities(
    hass: HomeAssistant,
    old_entry: ConfigEntry,
    canonical: ConfigEntry,
    subentry: ConfigSubentry,
) -> None:
    """Move registry rows before obsolete config entries are removed."""
    registry = er.async_get(hass)
    for entity in er.async_entries_for_config_entry(registry, old_entry.entry_id):
        registry.async_update_entity(
            entity.entity_id,
            config_entry_id=canonical.entry_id,
            config_subentry_id=subentry.subentry_id,
        )


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Consolidate legacy per-anniversary entries into one subentry hub."""
    if entry.version > 3:
        return False
    if entry.version == 3:
        return True

    entries = hass.config_entries.async_entries(DOMAIN)
    hubs = [
        candidate
        for candidate in entries
        if candidate.version >= 3
        and CONF_NAME not in candidate.data
        and DATA_MIGRATED_TO not in candidate.data
    ]
    canonical = min(hubs or entries, key=lambda candidate: candidate.created_at)
    existing_unique_ids = {
        subentry.unique_id for subentry in canonical.subentries.values()
    }

    for legacy in entries:
        if legacy.version >= 3 or CONF_NAME not in legacy.data:
            continue
        unique_id = _entry_identity(legacy)
        if unique_id in existing_unique_ids:
            continue
        data = normalize_config(dict(legacy.data) | dict(legacy.options))
        subentry = ConfigSubentry(
            data=MappingProxyType(data),
            subentry_type=SUBENTRY_TYPE_ANNIVERSARY,
            title=data[CONF_NAME],
            unique_id=unique_id,
        )
        hass.config_entries.async_add_subentry(canonical, subentry)
        _move_registry_entities(hass, legacy, canonical, subentry)
        existing_unique_ids.add(unique_id)

    hass.config_entries.async_update_entry(
        canonical,
        data={},
        options={},
        title=CALENDAR_NAME,
        unique_id=DOMAIN,
        version=3,
        minor_version=0,
    )
    for obsolete in entries:
        if obsolete.entry_id == canonical.entry_id or obsolete.version >= 3:
            continue
        hass.config_entries.async_update_entry(
            obsolete,
            data={DATA_MIGRATED_TO: canonical.entry_id},
            options={},
            version=3,
            minor_version=0,
        )
    return True


def yaml_unique_id(data: dict[str, Any]) -> str:
    """Create a stable unique ID for a YAML anniversary."""
    identity = f"{data.get('id_prefix', '')}:{data.get('name', '')}"
    return f"yaml_{sha256(identity.encode()).hexdigest()[:24]}"
