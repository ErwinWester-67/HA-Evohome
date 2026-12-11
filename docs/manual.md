# Evohome Planner manual

*[Nederlandse versie](handleiding.md)*

Evohome Planner is an app for Home Assistant to view and change the weekly
schedules of your Honeywell evohome heating, and to stop the heating from
staying up longer than needed after a manual change.

> **Unofficial.** This app is not made or supported by Honeywell or Resideo. It
> uses the same online service as the evohome app (Total Connect Comfort).

## Contents

1. [What does the app do?](#1-what-does-the-app-do)
2. [What do you need?](#2-what-do-you-need)
3. [Installation](#3-installation)
4. [First-time setup](#4-first-time-setup)
5. [Overview](#5-overview)
6. [Viewing and changing schedules](#6-viewing-and-changing-schedules)
7. [Backups](#7-backups)
8. [The guard](#8-the-guard)
9. [Settings](#9-settings)
10. [Scripts and automations (advanced)](#10-scripts-and-automations-advanced)
11. [Frequently asked questions](#11-frequently-asked-questions)
12. [Troubleshooting](#12-troubleshooting)

## 1. What does the app do?

**Schedules.** You see the weekly schedule of every room (zone) as coloured
bars: blue is cool, yellow 18°, orange 20° and red 22° or warmer. You change a
schedule by dragging dots or typing times, and you can copy a day or a whole
zone. Only when you review it and click **Apply** does the change go to
evohome.

**Backups.** Before every change the app first keeps a copy of all schedules.
If something goes wrong, one click puts the old schedule back.

**The guard.** When someone turns a radiator valve or thermostat, that
temperature normally stays until the next moment in the schedule, sometimes
not until the evening. With a *permanent* change, even forever. The guard turns
it into a temporary change, for example for 2 hours. After that the room
follows the schedule again by itself.

The built-in evohome integration of Home Assistant keeps working. The app works
next to it.

## 2. What do you need?

- **Home Assistant OS** (for example on a Home Assistant Green or Yellow, or a
  Raspberry Pi). Apps (formerly "add-ons") do not work with a Container or Core
  installation.
- The built-in **evohome** integration in Home Assistant, already set up.
- The email address and password of your **Total Connect Comfort** account (the
  same as for the evohome app). Without an account only the guard works.

## 3. Installation

1. In Home Assistant go to **Settings → Apps** and click **Install app** at the
   bottom right. The app store opens.
2. Click **⋮ → Repositories** at the top right.
3. Paste this address and click **Add**:
   `https://github.com/ErwinWester-67/HA-Evohome`
4. Close the window. **Evohome Planner** now appears at the bottom of the store.
   Open it and click **Install**. The first time this takes a few minutes.
5. Click **Start** and turn on **Show in sidebar**.
6. **Evohome Planner** now appears in the sidebar.

**Updating:** when a new version is out, you see it under **Settings → Updates**
or on the app page. Click **Update**.

## 4. First-time setup

### Enter your account

To read and change schedules, the app needs your Total Connect Comfort account.

1. Go to **Settings → Apps → Evohome Planner → Configuration**.
2. The fields are hidden while they are empty. At the bottom, turn on
   **Show unused optional configuration options**.
3. Fill in **Email address** and **Password** and click **Save**.
4. Go to the **Info** tab and click **Restart**.

Your password is only stored in Home Assistant and only sent to Honeywell. If
the password is wrong, the app says so under **Settings → Connections**. It
then waits 30 minutes before trying again, so Honeywell does not lock your
account.

### Guard trial mode

After installation the guard is in **trial mode**: it only shows what it would
do, but changes nothing yet. That way you can watch first. After a few manual
changes, look at **Overview → Activity** to see what the guard would have done.
If that looks right, turn trial mode off under **Settings → Trial mode**.

## 5. Overview

![Overview with zones and guard activity](images/overview.png)

The **Overview** tab shows:

- **Zones**: per room the temperature, what is set now and whether the room
  follows the schedule. For a temporary change you see until when.
- **Activity**: what the guard did or (in trial mode) would do, with the time.
  For example: *"Bedroom: manual change to 21 °C; override of 2 hours
  set"* and later *"Bedroom: follows the schedule again"*. Every applied
  schedule change is listed too, with the days and the backup made just
  before. The last 100 lines are kept, also after a restart or update of the
  app.

At the top right, **live** means the page is connected. **Refresh** fetches
everything again at once.

## 6. Viewing and changing schedules

### Reading the schedule

Pick a zone at the top. Each row is a day, from 0 to 24 h. A dot is a
**switchpoint**: from that time the temperature to its right applies, until the
next dot. Before the first dot of a day, the last temperature of the previous
day still applies.

### Changing

![Weekly schedule with the day editor open](images/schedule.png)

- **Drag a dot**: moves a switchpoint (in steps of 10 minutes).
- **Tap a day**: opens a panel where you type times and temperatures exactly,
  add a switchpoint (**+ switchpoint**) or remove one (✕). A day can have at
  most 6 switchpoints.
- **Copy to** (in the same panel): tick days, or choose **Mo–Fr** or **all**,
  and click **Copy**. The day is then taken over on those days.
- **Close**: with **Close**, the ✕ at the top right or the Esc key.
- **Copy zone … to…** (with the name of the chosen zone): takes over the whole
  weekly schedule of this zone in other zones.
- **Cancel the changes of this zone**: puts this zone back as it is in
  evohome. This button only shows when the zone has changes.

A changed day or zone gets a dot (•). A bar appears at the bottom: *"Not sent
to evohome yet"*. Your changes are then only in your browser.

### Applying

![Reviewing the changes before applying them](images/review.png)

1. Click **Review and apply…** at the bottom.
2. You see per zone and per day the old schedule (struck through) and the new
   one.
3. Click **Apply**. The app first makes a backup, then writes the new schedule
   to evohome and reads it back to check. This takes a few seconds per zone.

**Cancel** in the bar drops all your changes.

> **Note:** changes you have not applied are lost when you close the page or
> when the app is updated.

### Example: warm for longer at the weekend

The living room is at 20° every day from 06:30 to 22:00. At the weekend you
want 21° from 08:00 to 23:00.

1. Choose **Living room** and tap **Sa**.
2. Set the time 06:30 to **08:00** and the temperature to **21**.
3. Set the time 22:00 to **23:00**.
4. Under *Copy to* tick **Su** and click **Copy**.
5. Click **Review and apply…**, check Saturday and Sunday and click **Apply**.

### Example: the same schedule for all bedrooms

1. Make the schedule of one bedroom the way you want it.
2. Click **Copy this zone to…**, tick the other bedrooms and click **Copy**.
3. Click **Review and apply…** and then **Apply**. All zones go at once.

### When does the app fetch schedules?

At start, after every change and then every hour. If you just changed something
in the evohome app, click **Fetch again** (at most once every 2 minutes, so as
not to overload the Honeywell service).

## 7. Backups

Before every change the app makes a backup of **all** zones. The newest 50 are
kept.

- **View**: shows the schedule in the backup.
- **Restore…**: shows what changes compared to now. After **Apply** the
  schedules from the backup go back to evohome (and first another backup is
  made, so a restore can be undone too).

**Example:** you applied a wrong schedule by mistake. Go to **Backups**, pick
the backup from just before that change, click **Restore…** and **Apply**.

## 8. The guard

### Why?

In evohome a manual change stays until the next switchpoint in the schedule.
If you turn up the kitchen at 14:00 and the next switchpoint is at 22:00, the
kitchen heats at that higher temperature for eight hours. A *permanent* change
even stays until someone resets it.

### What does it do?

The guard sees a manual change and turns it into a temporary change: **the same
temperature, but with an end time**. After that the room follows the schedule
again by itself.

**Example:** the schedule has the kitchen at 15°. At 14:00 someone turns the
radiator valve to 21°. With a duration of 2 hours the guard adds "until 16:00".
At 16:00 the kitchen goes back to 15°.

### Good to know

- **It takes a few minutes (up to about 6).** A turn of the valve travels via
  the evohome controller to the Honeywell service, and Home Assistant fetches
  the state from there every 5 minutes. The duration counts from the moment the
  guard sees the change.
- **Permanent changes** get an end time too.
- **If you change the schedule yourself**, the guard does not step in. After
  the end time the room follows the schedule as it is at that moment.
- **If you set the room back to the schedule yourself**, the guard's end time
  simply lapses.
- **If you choose the temperature the schedule wants at that moment**, the
  guard sets the room back to the schedule instead of setting an end time.
  This also applies when you change the temperature while the guard's end
  time is still running.
- **If a temporary change stays after its end time** (Honeywell sometimes
  still reports it while the controller already follows the schedule), the
  guard sets the room back to the schedule 10 minutes after the end time.
- **Safety:** when the guard has to step in 4 times in quick succession in a
  zone (each within 15 minutes of the previous one), it leaves that zone
  alone for an hour. So it never ends up fighting something else that keeps
  setting a temperature. Someone who turns the knob now and then never
  notices this.
- **Hot water** is not guarded.

### Leaving a room alone

If a room should be left alone (for example a room where you often change the
temperature on purpose), choose **off** under **Settings → Per zone**.

## 9. Settings

![Guard settings (dark theme)](images/settings.png)

- **Default duration**: how long a manual change may stay (30 minutes to
  4 hours). Applies to all zones set to *default*.
- **Per zone**: a duration of its own per room, or **off**.
- **Trial mode**: on = the guard only reports what it would do; off = it sets
  the end times itself. Trial mode is only for the guard: changing schedules
  and restoring backups always work.
- **Language**: **Automatic** follows the language of your Home Assistant
  profile; you can also pick English or Dutch. The choice is per browser.
- **Connections**: whether the app is connected to Home Assistant and to
  Honeywell.

A new duration applies to new changes; running end times stay as they are. The
page follows the light or dark theme of Home Assistant by itself.

## 10. Scripts and automations (advanced)

You can also use the app from Home Assistant scripts and automations. There is a
ready-made **package** for this: one file with everything in it.

### Installing

The steps are also in the app, under **Settings → Scripts**.

1. In the app, under **Settings → Scripts**, click **Download package**. The
   address of the app is already in it.
2. Put it in the folder `packages` next to `configuration.yaml` (create that
   folder if it does not exist yet), for example with the **Studio Code Server**
   app.
3. Add this once to `configuration.yaml` (if there already is a line
   `homeassistant:`, put the second line under it):

   ```yaml
   homeassistant:
     packages: !include_dir_named packages
   ```

4. Go to **Tools → YAML**, click **Check configuration** and then
   **Restart**.

> **Package from somewhere else?** The file is also on
> [GitHub](../evohome_planner/planner/package/evohome_planner.yaml), with the
> address `http://local-evohome-planner:8099`. Then replace that with the
> address the app shows under **Settings → Scripts** and restart Home
> Assistant.

> **Dashboard cards.** The weekly schedule and log cards from
> [evohome-cards](https://github.com/ErwinWester-67/evohome-cards) use this
> package. For evohome-cards 0.5.0 (with the day editor) download the package
> again from app 0.8.0 and restart Home Assistant; for evohome-cards 0.6.0
> (copying a zone) from app 0.9.0; for evohome-cards 0.7.0 (drafts, as on the
> web page) from app 0.10.0. Cards not showing after an
> update? See "Cards do not appear" in the evohome-cards README; usually it is
> the cache of the browser or the app.

### The scripts

They are under **Tools → Actions** and under **Settings → Automations &
scenes → Scripts**. Just like in the app, a schedule change takes two steps:
first a proposal, only then apply.

| Script | What it does |
|---|---|
| **Evohome Planner: propose schedule change** | Makes a proposal: on certain days, from–to, a temperature. Nothing changes yet. You get a notification with what would change and a code. |
| **Evohome Planner: apply proposed schedule change** | Carries out a proposal with that code (within 30 minutes). |
| **Evohome Planner: set fallback time** | Sets the duration of the guard, for one zone or as the default. |

For the days you use for example `mon-fri`, `sat,sun`, `weekend` or `all`.
Times in steps of 10 minutes; the end time may be `24:00` (midnight).

### Example: a proposal from an automation

Every Friday at 16:00, propose a warm living room for the weekend. You get a
notification and decide yourself whether to apply it.

```yaml
automation:
  - alias: "Weekend: living room warmer in the evening (proposal)"
    triggers:
      - trigger: time
        at: "16:00:00"
    conditions:
      - condition: time
        weekday: [fri]
    actions:
      - action: script.evohome_planner_propose_schedule
        data:
          zone: "Living room"
          days: "sat,sun"
          start_time: "19:00"
          end_time: "23:00"
          temperature: 21
```

### Example: do not guard the bathroom while there are guests

```yaml
actions:
  - action: script.evohome_planner_set_duration
    data:
      zone: "Bathroom"
      duration: "off"
```

With `duration: "default"` the zone goes back to the default duration.

### Sensors for your dashboard

The app creates a sensor in Home Assistant for every zone by itself, for
example `sensor.evohome_planner_kitchen` for `climate.kitchen`. There is nothing
to install. You find them under **Tools → States**.

- The value is `on` when the guard watches the zone, and `off` when it does not.
- The extra data includes:
  - whether a manual temperature is running that the guard will end (`reverting`);
  - until when (`own_until`);
  - today's schedule (`today`).

Dashboard cards can show this information. When the app stops, the sensors
become `unavailable`.

## 11. Frequently asked questions

**Has anything changed when I drag a dot?**
No. Only after **Review and apply… → Apply** does anything go to evohome.

**My change does not show in the evohome app right away.**
Writing takes a few seconds per zone; the evohome app itself sometimes
refreshes later. Close the evohome app and open it again.

**I turned the valve but the guard does nothing.**
Wait up to about 6 minutes. Also check that trial mode is off and that the zone
is not set to **off**.

**Can the guard get into a loop?**
No. It recognises its own changes. And when it has to step in 4 times in
quick succession (each within 15 minutes), it leaves the zone alone for an
hour.

**Does the app work without internet?**
No. evohome is controlled through Honeywell's online service, just like the
evohome app.

**Can my housemates see the app in another language?**
Yes, the language choice is per browser.

## 12. Troubleshooting

| Message or problem | What to do |
|---|---|
| **Schedules** or **Connections** says no account has been filled in | Enter your account (see [chapter 4](#4-first-time-setup)) and restart the app. |
| "Email address or password is wrong" | Check the email address and password in the evohome app, change them in Configuration and restart. The app tries again after 30 minutes. |
| "Too many requests at Honeywell" | Honeywell limits the number of requests. The app waits by itself; try again later. |
| The page shows an old version | Reload the page. |
| Something else | Look at the log: **Settings → Apps → Evohome Planner → Log**. |

Found a bug or have an idea? Report it on
[GitHub](https://github.com/ErwinWester-67/HA-Evohome/issues).
