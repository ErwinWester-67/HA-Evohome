# Evohome Planner for Home Assistant

A Home Assistant app for Honeywell evohome heating:

- **Weekly schedules** – view and change them in a clear weekly overview,
  copy days and zones, and only send them to evohome after you have checked
  the changes.
- **Backups** – before every change all schedules are saved; restoring takes
  one click.
- **Guard** – a manual change (radiator valve, thermostat, evohome app) falls
  back to the schedule after a time you choose, instead of staying until the
  evening.
- **Scripts** – change schedules and settings from Home Assistant scripts and
  automations.
- **Sensors for dashboards** – per zone: whether the guard is active, until
  when a manual temperature lasts, and today's schedule.

The page follows your Home Assistant theme and is available in English and
Dutch.

## Screenshots

**Overview** – every room at a glance, and what the guard did.

![Overview with zones and guard activity](docs/images/overview.png)

**Schedules** – drag the dots or tap a day to type times. Changes are only
sent to evohome after you review them.

![Weekly schedule with the day editor open](docs/images/schedule.png)

![Reviewing the changes before applying them](docs/images/review.png)

**Settings** – how long a manual change may stay, per room, with a trial mode
to try it out first. Shown here in the dark theme.

![Guard settings in the dark theme](docs/images/settings.png)

> **Unofficial.** Not made, endorsed or supported by Honeywell or Resideo. It
> uses the Total Connect Comfort service through
> [evohome-async](https://github.com/zxdavb/evohome-async).

## Installation

Requirements: Home Assistant OS on a 64-bit system (aarch64 or amd64) and the
built-in evohome integration.

[![Add repository to Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FErwinWester-67%2FHA-Evohome)

Or by hand: **Settings → Apps → Install app → ⋮ → Repositories**, add
`https://github.com/ErwinWester-67/HA-Evohome`, then install **Evohome Planner**.

## Dashboard card

[Evohome Zone Card](https://github.com/ErwinWester-67/evohome-cards) shows each
zone as a coloured tile with the next schedule change. It works on its own;
with this app it also shows the guard and a bar with today's schedule.

## Documentation

- [Manual (English)](docs/manual.md)
- [Handleiding (Nederlands)](docs/handleiding.md)
- [Development notes](docs/development.md)
- [Changelog](evohome_planner/CHANGELOG.md)

## Feedback

Bugs and ideas are welcome as an
[issue](https://github.com/ErwinWester-67/HA-Evohome/issues).

## License

Copyright (C) 2026 ErwinWester-67

This program is free software: you can redistribute it and/or modify it under
the terms of the GNU General Public License as published by the Free Software
Foundation, either version 3 of the License, or (at your option) any later
version. It is distributed in the hope that it will be useful, but WITHOUT ANY
WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A
PARTICULAR PURPOSE. See [LICENSE](LICENSE) for the full text.
