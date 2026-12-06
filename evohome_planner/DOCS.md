# Evohome Planner

## Setup

To read and change schedules, the app needs your Total Connect Comfort account
(the same email address and password as for the evohome app).

> **The fields are hidden until filled in.** Go to **Configuration**, turn on
> **Show unused optional configuration options** at the bottom, fill in
> **Email address** and **Password**, click **Save**, then restart the app.

- **With** an account: everything works (schedules, backups, override guard).
- **Without** (fields left empty): only the override guard works, because it
  only uses Home Assistant. The tabs Schema's and Back-ups then show a notice.
- A wrong password is reported on the page (Instellingen → Verbindingen). The
  app then waits 30 minutes before trying again, so Honeywell does not lock
  the account.

## Language

The page is in Dutch or English. Under **Settings → Language** you choose
*Automatic* (the language of your Home Assistant profile; English if that
language is not available) or a fixed language. The choice is kept in the
browser, so everyone in the house can pick their own.

Adding a language: a file `planner/static/i18n/<code>.json` (copy `en.json`),
one line in `LANGUAGES` at the top of `planner/static/app.js`, and a block in
`planner/messages.py` for the texts the app makes itself.

## Look

The page follows the light or dark mode and the colours of your Home Assistant
theme (Profile → Theme), and changes along within a few seconds.

## Schedules

Tab **Schema's**: pick a zone. Each day is a bar from 0 to 24 h, coloured by
temperature (blue is cold, red is warm). Before the first switchpoint of a day,
the last temperature of the previous day applies.

- Drag a dot to move a switchpoint (10-minute steps).
- Tap a day to type times and temperatures exactly, add or remove switchpoints
  (at most 6 a day), or copy the day to other days.
- **Deze zone kopiëren naar…** copies the whole week to other zones.
- Nothing is written until **Controleren en toepassen…** (Review and apply) → **Toepassen**. The app then
  makes a backup of all zones, writes, and reads back to check.
- Tab **Back-ups**: view a backup or restore it (again with a preview).

Schedules are read from Honeywell at start, after a write, and once an hour.
**Opnieuw ophalen** reads them at once (at most every 2 minutes).

## Override guard

A manual change (evohome app, thermostat, radiator valve, Home Assistant)
falls back to the schedule after a set time, counted from the moment the app
sees the change. Switchpoints during that time are ignored; afterwards the zone
follows the schedule of that moment.

- **Trial mode** ("proefstand") is on after installation: the page and the log
  show what the guard would do, but the guard changes nothing. Turn it off on the
  page. Trial mode is only for the guard: schedules you change yourself (with
  Review and apply → Apply, a backup first) and the API are written as usual.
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

## API for Home Assistant scripts

Home Assistant itself (not other devices on your network) can call the app at
`http://local-evohome-planner:8099`. It is an English API, like Home
Assistant's own services: field names, values and answers are always English,
whatever language the web page uses. Every answer has a `message`, a short
text meant for a notification or for Assist.

Ready to use: the Home Assistant package `examples/packages/evohome_planner.yaml`
in the repository, with the REST commands and three scripts in one file:

1. Copy it to `/config/packages/evohome_planner.yaml` (create the folder
   `packages` next to `configuration.yaml` if needed).
2. Once, in `configuration.yaml` (merge with an existing `homeassistant:` key):

   ```yaml
   homeassistant:
     packages: !include_dir_named packages
   ```

3. Developer tools → YAML → Check configuration, then restart Home Assistant.

The scripts are then under Developer tools → Actions:
`script.evohome_planner_propose_schedule`, `script.evohome_planner_apply_proposal`
and `script.evohome_planner_set_duration`.

| Request | What it does |
|---|---|
| `GET /api/zones` | Zones with state and guard setting |
| `GET /api/schedule/{zone}` | Weekly schedule of one zone (also as text) |
| `POST /api/schedule/propose` | Propose a period; writes nothing |
| `POST /api/schedule/apply/{id}` | Apply a proposal (backup first, then write and read back) |
| `POST /api/settings/duration` | Fallback time of a zone, or the default |

`{zone}` and `"zone"` may be the name (any case), the entity id or the zone id.

**Propose** – body `{"zone": "Woonkamer", "days": "mon-fri", "from": "07:00",
"to": "09:00", "temperature": 20}`.

- Days: `mon` … `sun` (or full names), ranges like `mon-fri`, lists like
  `sat,sun` (or a JSON list), and `weekdays`, `weekend`, `all`. Any case.
- Times: `HH:MM` in steps of 10 minutes; `to` may be `24:00`.
- On those days, switchpoints between `from` and `to` are removed; at `from`
  the new temperature starts, at `to` the temperature that applied there
  before comes back. `to` may be `24:00`; a period over midnight is not
  possible (make two).
- A period until 24:00 also changes the start of the next day (before its
  first switchpoint the previous day's last temperature applies); the app then
  adds a switchpoint at 00:00 on that day, so its night stays as it was.
- At most 6 switchpoints per day; otherwise the proposal is refused.
- The answer contains `id`, `summary` and `message`. A proposal is valid for
  30 minutes and is applied only with `apply`.

**Duration** – body `{"duration": "2h"}` sets the default (30m, 1h, 2h, 3h,
4h); `{"zone": "Hal voordeur", "duration": "30m"}` sets one zone, which can
also be `default` or `off`.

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
