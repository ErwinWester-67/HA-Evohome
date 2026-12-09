# Development notes

Technical notes for people who want to work on the app. For using the app, see
the [manual](manual.md).

## Layout

- `evohome_planner/` – the app (`planner/` holds the Python code, `planner/static/`
  the web page)
- `tests/` – unit tests: `python -m unittest discover -s tests -v`
  (the tests for `planner/ha.py` need `aiohttp` and are skipped without it)
- `tools/` – stand-alone scripts to check an account and the data format
- `evohome_planner/planner/package/evohome_planner.yaml` – Home Assistant
  package (REST commands and scripts) that uses the API. The app serves it at
  `package/evohome_planner.yaml` with its own address filled in
- `assets/icon.svg` – source of the icon and logo
- `docs/` – manual (Dutch and English) and these notes

## Installing as a local app (for testing)

1. Install the **Studio Code Server** app (or another app with access to the
   `/addons` share) and open the folder `/addons`.
2. Copy the folder `evohome_planner` into it, so that
   `/addons/evohome_planner/config.yaml` exists.
3. **Settings → Apps → Install app → ⋮ → Check for updates**. The app appears
   under **Local apps**. Install and start it.

After a change: raise `version` in `config.yaml` (and `VERSION` in
`planner/__main__.py`), then **Check for updates** and **Update**. With the same
version, use **Rebuild**. The page loads its scripts with the version in the
address, so a new version is never served from the browser cache.

## Languages

The page texts are in `planner/static/i18n/<code>.json`. Texts the app makes
itself (activity, errors) are in `planner/messages.py`. To add a language: copy
`en.json`, add one line to `LANGUAGES` at the top of `planner/static/app.js`,
and add a block to `planner/messages.py`.

## API

Only Home Assistant itself can call the API, at
`http://local-evohome-planner:8099` (for an app installed from a repository the
host name starts with the repository code instead of `local`). The app shows
its own address under Settings → Scripts (`api_address` in `/api/state`,
from the container's host name) and fills it in when the package is
downloaded. The API is in
English. Every answer has a `message`, a short text for a notification or for
Assist.

| Request | What it does |
|---|---|
| `GET /api/zones` | Zones with state and guard setting |
| `GET /api/schedule/{zone}` | Weekly schedule of one zone (also as text) |
| `POST /api/schedule/propose` | Propose a period; writes nothing |
| `POST /api/schedule/apply/{id}` | Apply a proposal (backup first, then write and read back) |
| `POST /api/settings/duration` | Fallback time of a zone, or the default |

`{zone}` and `"zone"` may be the name (any case), the entity id or the zone id.

**Propose** – body `{"zone": "Living room", "days": "mon-fri", "from": "07:00",
"to": "09:00", "temperature": 20}`.

- Days: `mon` … `sun` (or full names), ranges like `mon-fri`, lists like
  `sat,sun` (or a JSON list), and `weekdays`, `weekend`, `all`. Any case.
- Times: `HH:MM` in steps of 10 minutes; `to` may be `24:00`. A period over
  midnight is not possible (make two).
- On those days, switchpoints between `from` and `to` are removed; at `from`
  the new temperature starts, at `to` the temperature that applied there
  before comes back.
- A period until 24:00 also changes the start of the next day (before its
  first switchpoint the previous day's last temperature applies); the app then
  adds a switchpoint at 00:00 on that day, so its night stays as it was.
- At most 6 switchpoints per day; otherwise the proposal is refused.
- The answer contains `id`, `summary` and `message`. A proposal is valid for
  30 minutes and is applied only with `apply`.

**Duration** – body `{"duration": "2h"}` sets the default (30m, 1h, 2h, 3h,
4h); `{"zone": "Bathroom", "duration": "30m"}` sets one zone, which can also
be `default` or `off`.

## Guard

The guard uses `evohome.set_zone_override` (target: the zone's climate entity,
`setpoint`, `duration` up to 1 day) of the built-in integration, and
`climate.set_preset_mode` with `preset_mode: none` to go back to the schedule
(`evohome.clear_zone_override` is not offered in every Home Assistant version).
What the schedule wants now comes from the state attribute
`status.setpoints.this_sp_temp` (valid until `next_sp_from`). It never asks
Honeywell itself; it only reacts to state changes in Home Assistant. Settings
and the end times it set are kept in `/data/state.json`.

## Data formats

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
  zone: `set_schedule`, comm task awaited, read back, identical.

### Zone state in Home Assistant (`climate.*` of the evohome integration)

The UI shows the dict flattened; the state object nests it under `status`:

```yaml
temperature: 21              # current target setpoint
preset_mode: temporary       # none | temporary | permanent
status:
  zone_id: '1000001'         # string; links the entity to the evohome zone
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
