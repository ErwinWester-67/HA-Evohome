# Evohome Planner

## Override guard

A manual change (evohome app, thermostat, radiator valve, Home Assistant)
falls back to the schedule after a set time, counted from the moment the app
sees the change. Switchpoints during that time are ignored; afterwards the zone
follows the schedule of that moment.

- **Trial mode** ("proefstand") is on after installation: the page and the log
  show what the guard would do, but nothing is changed. Turn it off on the page.
- **Duration:** default from the app option (3 hours); change it on the page.
  Per zone: default, 30 min, 1, 2, 3, 4 hours, or off (zone is left alone).
  A new duration only applies to new changes.
- Also permanent overrides fall back after the duration.
- **Reaction time: a few minutes (up to about 6).** Nothing happens at once,
  and that is normal. A turn of a radiator valve travels by radio to the
  evohome controller, then through the gateway to the Honeywell cloud. The
  built-in evohome integration asks the cloud for the state every 5 minutes
  (more often is not allowed: Honeywell limits requests). The guard only sees
  the change once Home Assistant has it; it never asks Honeywell itself.
- Safety: at most 3 corrections per zone per hour.
- Settings and the end times the guard set are kept in `/data/state.json`.

It uses `evohome.set_zone_override` (target: the zone's climate entity,
`setpoint`, `duration` up to 1 day) of the built-in integration.

## Data formats (established 2026-12-06)

Measured on a real system with `tools/test-evohome.py` and Home Assistant
2026.11 (built-in evohome integration). Fixtures: `tests/fixtures/`.

### Schedules (evohome-async 3.1.0)

`zone.get_schedule()` returns a list of 7 days, snake_case keys, lowercase day
names, times as `HH:MM:SS`:

```json
[{"day_of_week": "monday",
  "switchpoints": [{"heat_setpoint": 15.0, "time_of_day": "01:00:00"}, ...]},
 ...]
```

`zone.set_schedule()` takes the same shape. The library's schema coerces
`"monday"` and `"Monday"` alike to its enum and sends `"Monday"`, camelCase
keys, to the API. `planner/schedule.py` converts to and from the readable
format `{"monday": [{"time": "01:00", "temperature": 15.0}, ...], ...}`.

- A day can have a single switchpoint (seen: Saturday `22:00 15.0`).
- Zone limits: `min_heat_setpoint` 5.0, `max_heat_setpoint` 35.0 for all zones.
- All observed times are on whole hours. Whether the API accepts any 10-minute
  step is **not yet verified**; validation keeps 10-minute steps until a write
  test shows otherwise.
- This system has **no hot water** (DHW) zone.
- **Writing verified** 2026-12-06 with `tools/backup-restore.py --force` on one
  zone (Hal voordeur): `set_schedule`, comm task awaited, read back, identical.

### Zone state in Home Assistant (`climate.*` of the evohome integration)

The UI shows the dict flattened; the state object nests it under `status`:

```yaml
temperature: 21              # current target setpoint
preset_mode: temporary       # none | temporary | permanent
status:
  zone_id: '7850499'         # string; links the entity to the evohome zone
  setpoint_status:
    target_heat_temperature: 21
    setpoint_mode: TemporaryOverride   # FollowSchedule | TemporaryOverride | PermanentOverride
    until: '2026-12-06T22:00:00+01:00' # ISO 8601 with offset
  setpoints:
    this_sp_from: '2026-12-05T22:00:00+01:00'
    this_sp_temp: 15
    next_sp_from: '2026-12-06T22:00:00+01:00'
    next_sp_temp: 15
```

- Entities are linked to zones by `status.zone_id`, not by name: names in Home
  Assistant can differ from the names in evohome.
- **Verified:** turning a radiator valve (HR92) gives `TemporaryOverride` with
  `until` = the next switchpoint (`next_sp_from`).
