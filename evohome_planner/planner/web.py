"""Web server behind Home Assistant ingress.

Only the Supervisor (ingress) may connect. The page (static/) talks to the
JSON API below with relative URLs, because ingress serves everything under
/api/hassio_ingress/<token>/. Open pages get a push over /ws when something
changes.
"""

from __future__ import annotations

from datetime import datetime, timedelta
import logging
import os
from pathlib import Path
import re

from aiohttp import web

from . import backups
from .evohome import Evohome, EvohomeUnavailable
from .guard import Action, Guard, format_minutes
from .ha import HomeAssistant
from .proposals import Change, Proposals
from .push import Push
from .schedule import DAY_NAMES_NL, ScheduleError, validate
from .store import DEFAULT_CHOICES, ZONE_CHOICES, Store

_LOGGER = logging.getLogger(__name__)

INGRESS_IP = "172.30.32.2"
PORT = 8099
STATIC = Path(__file__).resolve().parent / "static"
MANUAL_REFRESH_GAP = timedelta(minutes=2)

HA_KEY = web.AppKey("ha", HomeAssistant)
VERSION_KEY = web.AppKey("version", str)
STORE_KEY = web.AppKey("store", Store)
GUARD_KEY = web.AppKey("guard", Guard)
EVOHOME_KEY = web.AppKey("evohome", Evohome)
PROPOSALS_KEY = web.AppKey("proposals", Proposals)
PUSH_KEY = web.AppKey("push", Push)
LAST_REFRESH_KEY = web.AppKey("last_refresh", dict)

ERRORS_NL = {
    "not_a_schedule": "Geen geldig schema.",
    "unknown_day": "Onbekende dag: {day}.",
    "missing_day": "Dag ontbreekt: {day}.",
    "no_switchpoints": "{day}: minstens één schakelmoment nodig.",
    "too_many_switchpoints": "{day}: hoogstens {max} schakelmomenten.",
    "invalid_switchpoint": "{day}: onvolledig schakelmoment.",
    "invalid_time": "{day}: ongeldige tijd {time} (stappen van 10 minuten).",
    "invalid_temperature": "{day} {time}: temperatuur moet tussen {min} en {max} °C liggen, in stappen van 0,5.",
    "invalid_state": "{day} {time}: warm water moet aan of uit zijn.",
    "times_not_ascending": "{day}: tijden moeten oplopen en mogen niet dubbel voorkomen.",
}


def error_nl(err: ScheduleError) -> str:
    template = ERRORS_NL.get(err.key, err.key)
    values = dict(err.placeholders)
    if "day" in values:
        values["day"] = DAY_NAMES_NL.get(values["day"].lower(), values["day"])
    try:
        return template.format(**values)
    except KeyError:
        return template


def allowed_ips() -> set[str]:
    ips = {INGRESS_IP}
    if os.environ.get("PLANNER_DEV") == "1":  # local tests only
        ips |= {"127.0.0.1", "::1"}
    return ips


@web.middleware
async def only_ingress(request: web.Request, handler):
    if request.remote not in allowed_ips():
        _LOGGER.warning("Verzoek van %s geweigerd", request.remote)
        raise web.HTTPForbidden(text="Alleen via Home Assistant.")
    return await handler(request)


def bad(message: str, status: int = 400) -> web.Response:
    return web.json_response({"error": message}, status=status)


# --- page ---------------------------------------------------------------


async def index(request: web.Request) -> web.FileResponse:
    return web.FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})


# --- state and settings -------------------------------------------------


def _zone_note(store: Store, guard: Guard, zone_id: str) -> dict:
    decision = guard.decisions.get(zone_id)
    action = decision.action if decision else None
    if action is Action.OWN and store.own_override(zone_id):
        return {"kind": "ok", "text": "door de bewaker gezet"}
    if action is Action.SET and store.dry_run:
        return {"kind": "warn", "text": f"zou {format_minutes(decision.minutes)} zetten"}
    if action is Action.OFF:
        return {"kind": "muted", "text": "niet bewaakt"}
    if action is Action.LIMIT:
        return {"kind": "bad", "text": "te vaak gecorrigeerd, wacht"}
    if action is Action.WAIT:
        return {"kind": "muted", "text": "wacht op bevestiging"}
    return {"kind": "", "text": ""}


async def api_state(request: web.Request) -> web.Response:
    ha = request.app[HA_KEY]
    store = request.app[STORE_KEY]
    guard = request.app[GUARD_KEY]
    evohome = request.app[EVOHOME_KEY]

    def iso(moment: datetime | None) -> str | None:
        return ha.local(moment).isoformat(timespec="seconds") if moment else None

    zones = [
        {
            "zone_id": z.zone_id,
            "name": z.name,
            "entity_id": z.entity_id,
            "mode": z.mode,
            "until": iso(z.until),
            "target": z.target,
            "current": z.current,
            "choice": store.zone_choice(z.zone_id),
            "note": _zone_note(store, guard, z.zone_id),
        }
        for z in sorted(guard.zones.values(), key=lambda z: z.name.lower())
    ]
    return web.json_response(
        {
            "version": request.app[VERSION_KEY],
            "now": iso(guard.now()),
            "ha": {"connected": ha.connected.is_set(), "version": ha.version, "error": ha.last_error},
            "evohome": {
                "configured": evohome.configured,
                "error": evohome.error,
                "blocked_until": iso(evohome.blocked_until),
            },
            "settings": {
                "dry_run": store.dry_run,
                "default_minutes": store.default_minutes,
                "default_from_option": store.default_from_option,
                "default_choices": list(DEFAULT_CHOICES),
                "zone_choices": list(ZONE_CHOICES),
            },
            "zones": zones,
            "activity": [
                {"time": iso(a.time), "zone": a.zone, "text": a.text, "level": a.level}
                for a in list(guard.activity)[:50]
            ],
        }
    )


async def api_settings(request: web.Request) -> web.Response:
    store = request.app[STORE_KEY]
    guard = request.app[GUARD_KEY]
    try:
        body = await request.json()
    except ValueError:
        return bad("Ongeldige invoer.")
    try:
        if "dry_run" in body:
            store.set_dry_run(bool(body["dry_run"]))
            _LOGGER.info("Proefstand %s", "aan" if store.dry_run else "uit")
        if "default_minutes" in body:
            store.set_default_minutes(int(body["default_minutes"]))
            _LOGGER.info("Standaardduur: %s min", store.default_minutes)
        if "zone_id" in body:
            zone_id = str(body["zone_id"])
            if zone_id not in guard.zones:
                return bad("Onbekende zone.")
            choice = body.get("choice")
            store.set_zone_choice(zone_id, choice if choice in ("default", "off") else int(choice))
            _LOGGER.info("Zone %s: %s", guard.zones[zone_id].name, store.zone_choice(zone_id))
    except (TypeError, ValueError) as err:
        return bad(f"Ongeldige invoer: {err}")
    if request.app[HA_KEY].connected.is_set():
        try:
            await guard.check_all()  # apply the new settings to the current states
        except Exception:  # the setting is saved; the next check catches up
            _LOGGER.exception("Controle na wijziging mislukt")
    request.app[PUSH_KEY].notify("state")
    return web.json_response({"ok": True})


# --- schedules ----------------------------------------------------------


def _zone_name(request: web.Request, zone_id: str, fallback: str) -> str:
    zone = request.app[GUARD_KEY].zones.get(zone_id)
    return zone.name if zone else fallback


async def api_schedules(request: web.Request) -> web.Response:
    evohome = request.app[EVOHOME_KEY]
    ha = request.app[HA_KEY]
    zones = [
        {
            "zone_id": c.id,
            "name": _zone_name(request, c.id, c.name),
            "evohome_name": c.name,
            "dhw": c.dhw,
            "min": c.min_temp,
            "max": c.max_temp,
            "schedule": c.schedule,
            "fetched_at": ha.local(c.fetched_at).isoformat(timespec="seconds") if c.fetched_at else None,
        }
        for c in evohome.children.values()
    ]
    zones.sort(key=lambda z: (z["dhw"], z["name"].lower()))
    return web.json_response({"zones": zones, "error": evohome.error, "configured": evohome.configured})


async def api_refresh(request: web.Request) -> web.Response:
    """Read all schedules again (at most every 2 minutes)."""
    last = request.app[LAST_REFRESH_KEY]
    now = datetime.now().astimezone()
    if last.get("at") and now - last["at"] < MANUAL_REFRESH_GAP:
        return bad("Net al opgehaald; probeer het over twee minuten opnieuw.", 429)
    last["at"] = now
    try:
        await request.app[EVOHOME_KEY].refresh(force=True)
    except EvohomeUnavailable as err:
        return bad(str(err), 503)
    return web.json_response({"ok": True})


def _make_change(request: web.Request, zone_id: str, schedule) -> Change:
    evohome = request.app[EVOHOME_KEY]
    child = evohome.child(zone_id)
    if child.schedule is None:
        raise EvohomeUnavailable("Schema van deze zone is nog niet opgehaald.")
    checked = validate(schedule, dhw=child.dhw, min_temp=child.min_temp, max_temp=child.max_temp)
    return Change(zone_id, _zone_name(request, zone_id, child.name), child.schedule, checked)


async def api_propose(request: web.Request) -> web.Response:
    """Body: {"changes": [{"zone_id": ..., "schedule": {...}}]}. Writes nothing."""
    try:
        body = await request.json()
        items = body["changes"]
        assert isinstance(items, list) and items
    except (ValueError, KeyError, TypeError, AssertionError):
        return bad("Ongeldige invoer.")
    changes = []
    for item in items:
        try:
            changes.append(_make_change(request, str(item.get("zone_id")), item.get("schedule")))
        except KeyError:
            return bad("Onbekende zone.")
        except ScheduleError as err:
            return bad(error_nl(err))
        except EvohomeUnavailable as err:
            return bad(str(err), 503)
    proposal = request.app[PROPOSALS_KEY].add(changes, source="editor")
    return web.json_response(proposal.as_dict())


async def api_apply(request: web.Request) -> web.Response:
    proposals = request.app[PROPOSALS_KEY]
    proposal = proposals.get(request.match_info["proposal_id"])
    if proposal is None:
        return bad("Voorstel bestaat niet (meer); maak het opnieuw.", 404)
    proposals.remove(proposal.id)
    if not proposal.changes:
        return web.json_response({"ok": True, "backup": None, "problems": []})
    try:
        path, problems = await request.app[EVOHOME_KEY].write(
            [(c.zone_id, c.before, c.after) for c in proposal.changes]
        )
    except EvohomeUnavailable as err:
        return bad(f"Niets geschreven: {err}", 503)
    _LOGGER.info("Voorstel %s toegepast (%s zones)", proposal.id, len(proposal.changes))
    request.app[PUSH_KEY].notify("schedules", "backups")
    return web.json_response({"ok": not problems, "backup": path.name, "problems": problems})


async def api_discard(request: web.Request) -> web.Response:
    request.app[PROPOSALS_KEY].remove(request.match_info["proposal_id"])
    return web.json_response({"ok": True})


# --- backups ------------------------------------------------------------

_BACKUP_NAME = re.compile(r"^\d{8}-\d{6}(-\d+)?\.json$")


def _backup_path(request: web.Request) -> Path:
    name = request.match_info["name"]
    if not _BACKUP_NAME.match(name):
        raise web.HTTPNotFound()
    path = request.app[EVOHOME_KEY].backup_dir / name
    if not path.is_file():
        raise web.HTTPNotFound()
    return path


async def api_backups(request: web.Request) -> web.Response:
    items = []
    for path in backups.list_files(request.app[EVOHOME_KEY].backup_dir):
        try:
            data = backups.load(path)
        except backups.BackupError:
            continue
        items.append(
            {
                "name": path.name,
                "created": data["created"],
                "zones": [_zone_name(request, z["id"], z["name"]) for z in data["zones"]],
            }
        )
    return web.json_response({"backups": items})


async def api_backup(request: web.Request) -> web.Response:
    try:
        data = backups.load(_backup_path(request))
    except backups.BackupError as err:
        return bad(str(err))
    for zone in data["zones"]:
        zone["name"] = _zone_name(request, zone["id"], zone["name"])
    return web.json_response(data)


async def api_restore(request: web.Request) -> web.Response:
    """Make a proposal that restores the backup (only zones that differ)."""
    try:
        data = backups.load(_backup_path(request))
    except backups.BackupError as err:
        return bad(str(err))
    changes = []
    for zone in data["zones"]:
        if zone["id"] not in request.app[EVOHOME_KEY].children:
            continue
        try:
            changes.append(_make_change(request, zone["id"], zone["schedule"]))
        except ScheduleError as err:
            return bad(f"{zone['name']}: {error_nl(err)}")
        except EvohomeUnavailable as err:
            return bad(str(err), 503)
    proposal = request.app[PROPOSALS_KEY].add(changes, source=f"back-up {data['created']}")
    return web.json_response(proposal.as_dict())


def create_app(
    ha: HomeAssistant,
    version: str,
    store: Store,
    guard: Guard,
    evohome: Evohome,
    push: Push,
) -> web.Application:
    app = web.Application(middlewares=[only_ingress])
    app[HA_KEY] = ha
    app[VERSION_KEY] = version
    app[STORE_KEY] = store
    app[GUARD_KEY] = guard
    app[EVOHOME_KEY] = evohome
    app[PROPOSALS_KEY] = Proposals()
    app[PUSH_KEY] = push
    app[LAST_REFRESH_KEY] = {}
    app.router.add_get("/", index)
    app.router.add_static("/static/", STATIC, append_version=False)
    app.router.add_get("/ws", push.handler)
    app.router.add_get("/api/state", api_state)
    app.router.add_post("/api/settings", api_settings)
    app.router.add_get("/api/schedules", api_schedules)
    app.router.add_post("/api/schedules/refresh", api_refresh)
    app.router.add_post("/api/proposals", api_propose)
    app.router.add_post("/api/proposals/{proposal_id}/apply", api_apply)
    app.router.add_delete("/api/proposals/{proposal_id}", api_discard)
    app.router.add_get("/api/backups", api_backups)
    app.router.add_get("/api/backups/{name}", api_backup)
    app.router.add_post("/api/backups/{name}/restore", api_restore)
    return app
