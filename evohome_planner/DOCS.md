# Evohome Planner

User documentation follows once the app can be installed.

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
