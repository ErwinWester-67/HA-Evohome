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
2. **Open Evohome** in the sidebar (turn on **Show in sidebar** if needed).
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
- **Scripts:** a ready-made Home Assistant package lets you change schedules
  and settings from scripts and automations. See chapter 10 of the manual.

## Options

| Option | Meaning |
|---|---|
| Email address, Password | Your Total Connect Comfort account. |
| Default duration | Starting value for how long a manual change may stay. You can change it later in the app. |
| Log level | How much the app writes to its log. |
