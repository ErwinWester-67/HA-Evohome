# Evohome Schedule for Home Assistant (unofficial)

A custom integration that reads and changes the **weekly schedules** of a
Honeywell / Resideo evohome system from Home Assistant. It works next to the
built-in evohome integration ("Honeywell Total Connect Comfort (Europe)"), which
can set temperatures and modes but cannot edit schedules.

> **Unofficial.** This integration is not made, endorsed or supported by
> Honeywell or Resideo. It uses the Total Connect Comfort cloud API through
> [evohome-async](https://github.com/zxdavb/evohome-async), the same library as
> the built-in evohome integration. Resideo may change or block this API at any
> time.

## How it works

- You add the integration with the email address and password of your Total
  Connect Comfort account (the same as for the app).
- It adds **no entities** and **does not poll**. It only contacts Resideo when
  you run one of its actions, because Resideo limits the number of requests.
- You choose a zone with the entity of the built-in evohome integration (for
  example `climate.woonkamer`), the zone name or the zone ID.
- Before every change, the current schedule is saved to a backup file. After a
  change, the schedule is read back to check that it was stored.

## Requirements

- Home Assistant 2025.x or newer (written for 2026.11.3, Home Assistant Green).
- An evohome system with an internet gateway and a Total Connect Comfort
  account.
- Recommended: the built-in evohome integration, so you can pick zones by
  entity.

## Installation

1. Make a backup of Home Assistant.
2. Copy the folder `custom_components/evohome_schedule` to the
   `custom_components` folder of your Home Assistant configuration, for example
   with the Studio Code Server or Samba app.
3. Restart Home Assistant.
4. Go to **Settings > Devices & services > Add integration** and search for
   **Evohome Schedule (unofficial)**.
5. Enter the email address and password of your Total Connect Comfort account.
   If the account has more than one location, choose one.

Home Assistant stores these credentials so it can log in again. They are also
included in Home Assistant backups. The access token is kept in
`.storage/evohome_schedule.<hash>`, so a restart does not need a new login.

## Schedule format

A schedule has one entry per day, `monday` to `sunday`. Each day has 1 to 6
switchpoints. From each switchpoint until the next, the zone uses that
temperature.

```yaml
monday:
  - time: "06:30"
    temperature: 20
  - time: "08:30"
    temperature: 17
  - time: "17:00"
    temperature: 20.5
  - time: "22:30"
    temperature: 15
tuesday:
  - ...
```

| Rule | Value |
|---|---|
| Days | `monday` … `sunday` (any case) |
| Switchpoints per day | 1–6, times in increasing order |
| Time | `HH:MM`, in steps of 10 minutes; put it in quotes in YAML |
| Temperature | Within the limits of the zone (usually 5–35 °C), steps of 0.5 °C |
| Hot water | `state: "on"` or `"off"` instead of `temperature` |

## Actions

Run them from **Developer tools > Actions**, a script or an automation.

### `evohome_schedule.get_schedule`

Returns the schedule of one zone as response data.

```yaml
action: evohome_schedule.get_schedule
data:
  zone: climate.woonkamer
```

In **Developer tools > Actions**, tick **Return response** (it is on by
default for this action) to see the result. You can copy the `schedule` part,
change it and use it in `set_schedule`.

### `evohome_schedule.set_schedule`

Checks and writes the schedule of one zone. **Days you leave out stay as they
are.** Nothing is written if the schedule is the same as the current one.

```yaml
action: evohome_schedule.set_schedule
data:
  zone: climate.woonkamer
  schedule:
    saturday:
      - time: "08:00"
        temperature: 20
      - time: "23:00"
        temperature: 15
    sunday:
      - time: "08:00"
        temperature: 20
      - time: "22:30"
        temperature: 15
```

- Add `validate_only: true` to only check the schedule and see the result,
  without writing anything.
- The response shows `changed`, `written`, the name of the `backup` file and
  the resulting schedule.
- Writing usually takes 5–30 seconds: the gateway carries out one task at a
  time.

### `evohome_schedule.backup_schedules`

Saves the schedules of all zones and the hot water to
`/config/evohome_schedule/backup-<date>T<time>.json`. Files are never deleted
by the integration.

### `evohome_schedule.restore_schedules`

Writes the schedules from a backup file back. Only zones that differ are
written, and the current schedules are backed up first.

```yaml
action: evohome_schedule.restore_schedules
data:
  file: backup-2026-12-05T14-30-00.json
  zone: climate.woonkamer   # optional: only this zone
  validate_only: true       # optional: only show what would happen
```

Every file name in `/config/evohome_schedule/` works, including the
automatic `...-before_change.json` and `...-before_restore.json` files.

## Known limitations

- The built-in evohome integration keeps its own copy of the schedules for up
  to one hour. Its "next setpoint" attributes may show the old schedule until
  then. The thermostats themselves use the new schedule right away.
- Zones are looked up when the integration starts. After adding or removing a
  zone in evohome, reload the integration.
- If Resideo answers "too many requests", wait a few minutes. Avoid running
  `backup_schedules` in a frequent automation: it reads every zone.

## Test script

`test-evohome.py` is a standalone Python script that only reads. It asks for
your credentials, lists your locations, zones and hot water with their IDs and
shows the current schedules. It changes and stores nothing. Its messages are in
Dutch.

```powershell
python -m venv $env:TEMP\evohome-venv
& $env:TEMP\evohome-venv\Scripts\pip install "evohome-async>=3.1.0" aiohttp
& $env:TEMP\evohome-venv\Scripts\python test-evohome.py
```

## Unit tests

The conversion and checks in `schedule.py` have tests that only need the
Python standard library:

```powershell
python -m unittest discover -s tests -v
```

## Privacy and security

- Response bodies from Resideo are never logged; errors only show the error
  type.
- The login screen always checks the password itself; it does not reuse a
  stored token.
- Never commit passwords, tokens or `secrets.yaml` to this repository.

## Status

Version 0.1.0. Not yet tested against a real account or in Home Assistant.

To verify:

- `test-evohome.py` shows all zones and schedules as in the app.
- The integration loads on the Green and finds the zones.
- `get_schedule` matches the app; a small change with `set_schedule` shows up
  in the app and on the controller; `restore_schedules` puts it back.

Planned: a dashboard card to edit schedules in a week view.

The icon is an original design (`assets/icon.svg`), not the Honeywell or
Resideo logo. PNG versions for `brand/` still have to be made.
