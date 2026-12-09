# Evohome Planner

View and change the weekly schedules of your evohome heating, and let manual
changes fall back to the schedule after a set time.

**Full manual:** [English](https://github.com/ErwinWester-67/HA-Evohome/blob/main/docs/manual.md) ·
[Nederlands](https://github.com/ErwinWester-67/HA-Evohome/blob/main/docs/handleiding.md)

## Getting started

1. **Enter your account.** Go to **Configuration**, turn on **Show unused
   optional configuration options** at the bottom, fill in **Email address** and
   **Password** of your Total Connect Comfort account (the same as for the
   evohome app), click **Save** and restart the app. Without an account only
   the guard works.
2. **Open Evohome Planner** in the sidebar (turn on **Show in sidebar** if needed).
3. **Look at the guard first.** It starts in trial mode: it only shows what it
   would do. Check **Overview → Activity**, then turn trial mode off under
   **Settings**.

## In short

- **Schedules:** drag dots or tap a day to type times. Nothing is sent to
  evohome until you click **Review and apply…** and then **Apply**.
- **Backups:** before every change the app saves all schedules. Restore one
  under **Backups**.
- **Guard:** when someone turns a radiator valve or thermostat, the guard gives
  that change an end time (for example 2 hours). Afterwards the room follows
  the schedule again. It takes a few minutes before the guard sees a change.
- **Settings:** default duration, a duration per zone (or off), trial mode and
  language.

## Scripts (optional)

Want to use the app from Home Assistant scripts and automations as well? This
is a manual step, the app does not do it by itself:

1. In the app, go to **Settings → Scripts** and click **Download package**
   (the app's address is already filled in).
2. Put the file in the folder `packages` next to `configuration.yaml` (create
   the folder if needed), for example with the Studio Code Server app.
3. Once, in `configuration.yaml`:

   ```yaml
   homeassistant:
     packages: !include_dir_named packages
   ```

4. **Tools → YAML → Check configuration**, then **Restart**.

The scripts then appear under **Settings → Automations & scenes → Scripts**.
Examples are in chapter 10 of the manual.

The weekly schedule and log cards from
[evohome-cards](https://github.com/ErwinWester-67/evohome-cards) also need
this package; for evohome-cards 0.5.0 download it from app 0.8.0 or newer.
Cards not showing after an update? See "Cards do not appear" in the
evohome-cards README (usually the browser or app cache).

## Sensors for dashboards

For every zone the app creates a sensor by itself, for example
`sensor.evohome_planner_kitchen` for `climate.kitchen`:

- the value `on` or `off` shows whether the guard watches the zone;
- the attributes tell whether a manual temperature is being reverted and until
  when (`reverting`, `own_until`), plus today's schedule (`today`).

Dashboard cards can use them. When the app stops they become `unavailable`.

## Options

| Option | Meaning |
|---|---|
| Email address, Password | Your Total Connect Comfort account. |
| Default duration | Starting value for how long a manual change may stay. You can change it later in the app. |
| Log level | How much the app writes to its log. |
