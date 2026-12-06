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

**Status:** under construction. Version 0.1.0 only shows a page with the
connection to Home Assistant and the evohome zones; it changes nothing.

## Installation as a local app

Requirements: Home Assistant OS (or Supervised) on aarch64 or amd64, and the
built-in evohome integration.

1. Install the **Studio Code Server** app (or another app with access to the
   `/addons` share).
2. In Studio Code Server: **File → Open Folder…**, type `/addons`, **OK**.
3. Copy the folder `evohome_planner` from this repository into it, so that
   `/addons/evohome_planner/config.yaml` exists.
4. **Settings → Apps**, button **Install app** (bottom right) to open the app
   store, then menu **⋮ → Check for updates**. "Evohome Planner" appears under
   **Local apps**.
5. Open it, **Install** (the first build takes a few minutes), then **Start**.
   Turn on **Show in sidebar**.
6. Open **Evohome** in the sidebar.

To update: replace the folder in `/addons`, raise `version` in `config.yaml`,
then **Check for updates** and **Update** (or **Rebuild**).

Later this repository can also be added as an app repository on GitHub
(`repository.yaml`).

## Layout

- `evohome_planner/` – the app (`planner/` holds the Python code)
- `tests/` – unit tests: `python -m unittest discover -s tests -v`
  (the tests for `planner/ha.py` need `aiohttp` and are skipped without it)
- `tools/` – stand-alone scripts to check the account and the data format
- `examples/packages/evohome_planner.yaml` – Home Assistant package (REST commands and
  scripts) that uses the app's API
- `assets/icon.svg` – source of the icon and logo
