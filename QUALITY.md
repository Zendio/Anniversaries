# Quality checklist

This project tracks the Home Assistant Integration Quality Scale principles that
also apply to custom integrations.

- [x] UI configuration, reconfiguration and removal
- [x] Stable unique IDs and entity-registry-safe migration
- [x] Runtime data stored on the typed config entry
- [x] Push updates for dynamic sources; no unnecessary polling
- [x] Unavailable states and fixable Repairs issues for bad sources
- [x] Privacy-redacted config entry diagnostics
- [x] Native calendar entities with recurring range expansion and CRUD
- [x] Backup and transfer through CSV and iCalendar response actions
- [x] Translations with selectors, errors, aborts and repair text
- [x] Ruff linting and formatting
- [x] Home Assistant 2026.7 integration tests with at least 95% coverage
- [x] Hassfest and HACS validation in CI
- [x] Tag-driven HACS zip releases with manifest/tag version verification

## Deliberate scope

Notifications are not implemented inside the integration: Home Assistant's
calendar triggers and notify actions provide more flexible delivery, offsets and
conditions. A custom dashboard card is also out of scope because native calendar
and sensor cards already consume the entities without a frontend dependency.
