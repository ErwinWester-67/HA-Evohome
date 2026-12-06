# Evohome Planner for Home Assistant (unofficial)

A Home Assistant app (formerly "add-on") with a web UI in the sidebar that:

1. Lets manual changes (app, thermostat, radiator valve) fall back to the
   schedule after a set time per zone.
2. Reads, edits, backs up and restores the weekly schedules of each zone.
3. Offers a small API for Home Assistant scripts.

It works next to the built-in evohome integration, which keeps working.

> **Unofficial.** Not made, endorsed or supported by Honeywell or Resideo. It
> uses the Total Connect Comfort cloud API through
> [evohome-async](https://github.com/zxdavb/evohome-async).

**Status:** under construction. Installation instructions follow once the app
can be installed.

## Layout

- `evohome_planner/` – the app (`planner/` holds the Python code)
- `tests/` – unit tests, standard library only:
  `python -m unittest discover -s tests -v`
- `tools/` – stand-alone scripts to check the account and the data format
