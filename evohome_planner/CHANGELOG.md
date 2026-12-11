# Changelog

## 0.10.4

- Guard: the fuse no longer stops after 3 corrections per hour. It now only
  blows on a fight: 4 corrections of a zone in quick succession (each within
  15 minutes of the previous one); then the guard leaves that zone alone for
  an hour. Someone who turns the knob now and then, even often in a day, no
  longer runs into it. Log: "corrected 4 times in quick succession; waiting
  an hour". Evohome Cards 0.9.2 shows this line in Dutch too.

## 0.10.3

- Login: when Honeywell refuses the stored token with an error other than
  "wrong password" or "too many requests" (shown as
  `AuthenticationFailedError`), the app forgets the stored tokens, so the
  next try logs in with the email address and password again. Before, it
  kept trying the same token, also after a restart. It waits longer after
  each failure (1 minute up to 30 minutes), and the message shows the HTTP
  status.

## 0.10.2

- The web page shows the right version again (it showed 0.8.3 since 0.9.0).
  A test now checks that it matches the version of the app.

## 0.10.1

- API: `GET /api/zones` gives per zone `heat_minutes`: the minutes per week
  above the lowest temperature of its schedule. The weekly schedule card
  (evohome-cards 0.8.0) puts the most heated zones first. The package has
  not changed.

## 0.10.0

- API: `POST /api/schedule/propose_schedules` with
  `{"changes": [{"zone": ..., "schedule": {...}}]}` proposes whole weekly
  schedules for one or more zones as one proposal, with the same checks as
  the web page. The package has a new REST command,
  `evohome_planner_propose_schedules`, for the drafts of the weekly schedule
  card (evohome-cards 0.7.0): **download the package again** and restart
  Home Assistant.

## 0.9.0

- API: `POST /api/schedule/copy` with `{"zone": source, "to": "Hall,Bedroom"}`
  (or a list) proposes the whole weekly schedule of one zone on other zones,
  as one proposal. Apply it as usual. The package has a new REST command,
  `evohome_planner_copy`, for the weekly schedule card (evohome-cards 0.6.0):
  **download the package again** and restart Home Assistant.

## 0.8.3

- The sidebar item is now called **Evohome Planner**, with the icon
  `mdi:home-thermometer` (was **Evohome** with a radiator). If the old name
  stays after the update, turn **Show in sidebar** off and on again.

## 0.8.2

- Guard: a temperature changed *during* the guard's own override was taken
  for the guard's override (only the end time was compared), so it showed
  "set by the guard" and logged nothing. The guard now also remembers the
  temperature it set; another temperature counts as a new manual change.
- Guard: a manual change to the temperature the schedule wants at that moment
  sets the zone back to the schedule (preset `none`), instead of an override
  with an end time.
- Guard: a temporary override whose end time passed more than 10 minutes ago
  but that Honeywell still reports is set back to the schedule. Seen on
  2026-12-09: the evohome app followed the schedule, Home Assistant still
  showed "until 10:04" in the evening.
- Setting back to the schedule (both cases above) counts towards the limit of
  3 corrections per hour, respects "off" per zone and the trial mode, and has
  its own line in the activity log.

## 0.8.1

- Restoring a backup now has its own line in the activity log, with which
  backup was restored and the backup made just before: "Kitchen: backup of
  2026-12-08 18:40 restored (Tuesday, Wednesday); backup before:
  20261208-201512.json". Other changes keep "weekly schedule changed".

## 0.8.0

- The activity log now also shows every applied schedule change (from the
  page, a dashboard card, a script or a restored backup): zone, days and the
  backup made just before. A change that could not be written shows as a
  warning.
- The activity log is kept in `/data/activity.json` (the last 100 lines), so
  it survives a restart or update of the app.
- `POST /api/schedule/propose` (and `rest_command.evohome_planner_propose`)
  takes an optional `points` list instead of from/to/temperature: the chosen
  days get exactly these switchpoints. Used by the day editor of
  [evohome-cards](https://github.com/ErwinWester-67/evohome-cards) 0.5.0: download the package again (Settings → Scripts)
  and restart Home Assistant.

## 0.7.1

- Copying a zone to a zone that already has the same schedule now says so
  ("Living room already has this schedule"), instead of "Copied" with a
  button that does not appear. The count only includes zones that change.

## 0.7.0

- New: `GET /api/activity` with what the guard did (newest first, at most
  50), and `rest_command.evohome_planner_activity` in the package. Besides the
  English `text`, each item has `key` and `params`, so a dashboard card can
  show it in its own language. The API itself stays English.
- For the weekly schedule and log cards in
  [evohome-cards](https://github.com/ErwinWester-67/evohome-cards) 0.4.0:
  download the package again (Settings → Scripts) and restart Home Assistant.
- Schedules: the copy button names the chosen zone ("Copy zone Kitchen to…").
  "Cancel the changes of this zone" only shows when that zone has changes.
- "Discard" is now called "Cancel" (in the bar at the bottom and in the help).

## 0.6.1

- Texts and documentation use Home Assistant's current menu name **Tools**
  (formerly Developer tools).
- README: link to the Evohome Zone Card.

## 0.6.0

- New: a sensor in Home Assistant for every zone
  (`sensor.evohome_planner_<zone>`), for dashboard cards: whether the guard
  watches the zone, whether a manual temperature is being reverted and until
  when, and today's schedule. The sensors become `unavailable` when the app
  stops.

## 0.5.7

- After the screen has been off (for example on a phone), the page fetches
  its data again by itself. If Home Assistant's session for the page has
  expired, a clear message with a Reload button appears instead of
  "Error 401", and the status shows "session expired".
- Temperatures are only shown in blocks wide enough for them, so a narrow
  block no longer shows a cut-off label.
- The tabs are more compact on narrow screens, so all four fit.

## 0.5.6

- Package: the example temperature is a quoted string, so the Home Assistant
  editor extension no longer reports a type error.

## 0.5.5

- New card Settings → Scripts: download the Home Assistant package with the
  app's own address already filled in (an app installed from GitHub has a
  different address than `local-evohome-planner`), with the install steps.
  The address itself is shown too, with a Copy button.
- The package file moved into the app (`planner/package/`).
- DOCS.md explains the package as an optional manual step.

## 0.5.4

- New manual in English and Dutch (`docs/`), with examples; shorter app
  documentation and README for new users.
- Repository address filled in, for installing from GitHub.

## 0.5.3

- Settings page: the guard is explained with an example, explanations are in
  smaller text, the parts (default duration, per zone, trial mode) are spaced
  and separated, zones are listed closer together, and trial mode is at the
  bottom with its own explanation.

## 0.5.2

- The button for changes that are not applied yet is now called "Controleren en
  toepassen…" (Review and apply…) instead of "Voorvertoning" (Preview); the bar
  says the changes are not sent to evohome yet, and the window is called
  "Wijzigingen controleren" (Review changes).

## 0.5.1

- The API for scripts is an English API, as is usual (like Home Assistant's
  own services): input and answers, including `message`, are always English.
  Days `mon-fri`, `sat,sun`, `weekdays`, `weekend`, `all`; duration
  `default`/`off`; field names `days`, `from`, `to`, `temperature`,
  `duration`. Other input gets a clear error with the allowed values.
  `?lang=` no longer applies to it; the web page keeps its own language.
- The examples are now one Home Assistant package, `examples/packages/evohome_planner.yaml`
  (REST commands and scripts together, in English), instead of
  `examples/ha-scripts.yaml`.
  Selectors are written out in full (Home Assistant refused the short form),
  and applying waits up to 120 seconds (a backup of all zones comes first).

## 0.5.0

- API for Home Assistant scripts (and later Assist): list zones, read a
  schedule, propose a period ("ma-vr 07:00-09:00 20 °C"), apply a proposal,
  set the fallback time. Every answer has a short `message` in Dutch or
  English. Home Assistant may call the API at
  `http://local-evohome-planner:8099`; the web page stays ingress-only.
- Examples with `rest_command`s and scripts: `examples/ha-scripts.yaml`.
- The editor of a day has a ✕ at the top right to close it; Esc also works.
- Trial mode is called "guard trial mode" everywhere, and the page says it
  does not apply to schedules.

## 0.4.0

- The page is available in Dutch and English. Settings → Language: automatic
  (the language of Home Assistant, else of the browser) or a fixed language,
  kept per browser. Messages from the app itself (activity, notes, errors,
  summaries) follow the same choice.
- After an update the browser loads the new page files at once (version in the
  file names), so Ctrl+F5 is no longer needed.

## 0.3.3

- Schedule colours: a smooth scale from blue (cold) via yellow (18 °C) and
  orange (20 °C) to red (22 °C and warmer), with a colour legend above the
  week. Text on light colours is dark, so it stays readable.
- Help text on the Schema's tab: how to read the schedule and what each button does.
- New square icon and logo (white flame and clock on a blue-to-red gradient).
- The trial-mode banner takes its colours from the theme, so its text is
  readable in every theme. Dark themes are also recognised by their background
  colour, not only by Home Assistant's dark mode.

## 0.3.2

- The page follows Home Assistant's light/dark mode and the colours of the
  active theme (accent, backgrounds, text), also when the theme changes.
  Outside Home Assistant it follows the browser setting.

## 0.3.1

- Email address is an email field again. Empty account fields are hidden by
  Home Assistant; the app description, the field help, DOCS, the app page and
  the log explain how to show and fill them in.

## 0.3.0

- Schedule editor: week grid per zone; drag switchpoints (10-minute steps) or
  type times and temperatures; copy a day to other days and a zone to other
  zones. Preview with before/after, then "Toepassen".
- Before every write: a backup of all zones in `/data/backups` (newest 50
  kept). Backups can be viewed and restored from the page (with preview).
- Writes are read back to check; a zone that changed elsewhere in the meantime
  is not overwritten.
- Live updates: open pages update by themselves (WebSocket); a "Verversen"
  button and a once-a-minute reload serve as fallback.
- Schedules are read at start, after a write and once an hour; the token is
  kept in `/data/token.json`; on a rate limit the app waits (backoff).
- New page layout with tabs: Overzicht, Schema's, Back-ups, Instellingen.

## 0.2.0

- Override guard: a manual change (app, thermostat, radiator valve) falls back
  to the schedule after a set time. Default 3 hours, per zone 30 min – 4 hours
  or off. Starts in trial mode ("proefstand"): it only shows what it would do.
- Settings and the overrides it set are kept in `/data/state.json`.
- Page shows each zone's state, the guard's settings and recent activity.

## 0.1.0

- App skeleton: web page in the sidebar (ingress) that shows the connection to
  Home Assistant and the evohome zones it knows. Changes nothing yet.
