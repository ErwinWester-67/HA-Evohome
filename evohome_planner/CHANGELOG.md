# Changelog

## 0.2.0

- Override guard: a manual change (app, thermostat, radiator valve) falls back
  to the schedule after a set time. Default 3 hours, per zone 30 min – 4 hours
  or off. Starts in trial mode ("proefstand"): it only shows what it would do.
- Settings and the overrides it set are kept in `/data/state.json`.
- Page shows each zone's state, the guard's settings and recent activity.

## 0.1.0

- App skeleton: web page in the sidebar (ingress) that shows the connection to
  Home Assistant and the evohome zones it knows. Changes nothing yet.
