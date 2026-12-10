"""Web server behind Home Assistant ingress.

Only the Supervisor (ingress) may connect, and Home Assistant itself for the
API (scripts, rest_command: http://local-evohome-planner:8099/api/...). The
page (static/) talks to the JSON API below with relative URLs, because ingress
serves everything under /api/hassio_ingress/<token>/. Open pages get a push
over /ws when something changes.
"""

from __future__ import annotations

import copy
from datetime import datetime, timedelta
import logging
import os
from pathlib import Path
import re
import socket

from aiohttp import web

from . import backups
from .evohome import Evohome, EvohomeUnavailable
from .guard import Action, Guard
from .ha import HomeAssistant
from .messages import Msg, day_name, describe_points, msg, msg_to_json, pick
from .options import DURATIONS
from .period import PeriodError, apply_period, heat_minutes, parse_days, parse_points, parse_time, set_points
from .proposals import Change, Proposals
from .push import Push
from .schedule import ScheduleError, validate
from .store import DEFAULT, DEFAULT_CHOICES, OFF, ZONE_CHOICES, Store

_LOGGER = logging.getLogger(__name__)

INGRESS_IP = "172.30.32.2"
HA_CORE_IP = "172.30.32.1"  # Home Assistant itself: only the /api/ routes
PORT = 8099


def api_address() -> str:
    """The address Home Assistant uses to reach this app (for the package).

    The Supervisor gives each app container its own host name: "local-..." for a
    local app, "<repository code>-..." for an app from a repository."""
    host = os.environ.get("PLANNER_HOSTNAME") or socket.gethostname()
    return f"http://{host}:{PORT}"
STATIC = Path(__file__).resolve().parent / "static"
PACKAGE = Path(__file__).resolve().parent / "package" / "evohome_planner.yaml"
PACKAGE_ADDRESS = "http://local-evohome-planner:8099"
MANUAL_REFRESH_GAP = timedelta(minutes=2)

HA_KEY = web.AppKey("ha", HomeAssistant)
VERSION_KEY = web.AppKey("version", str)
STORE_KEY = web.AppKey("store", Store)
GUARD_KEY = web.AppKey("guard", Guard)
EVOHOME_KEY = web.AppKey("evohome", Evohome)
PROPOSALS_KEY = web.AppKey("proposals", Proposals)
PUSH_KEY = web.AppKey("push", Push)
LAST_REFRESH_KEY = web.AppKey("last_refresh", dict)

def schedule_msg(err: ScheduleError) -> Msg:
    return Msg(err.key, dict(err.placeholders))


def lang(request: web.Request) -> str:
    """Language of a request: ?lang=, the page's header, else Home Assistant's.
    The API for scripts is always English (see _api)."""
    if request.get("api"):
        return "en"
    wanted = request.query.get("lang") or request.headers.get("X-Planner-Lang")
    return pick(wanted, pick(request.app[HA_KEY].language))


def allowed_ips() -> set[str]:
    ips = {INGRESS_IP}
    if os.environ.get("PLANNER_DEV") == "1":  # local tests only
        ips |= {"127.0.0.1", "::1"}
    return ips


@web.middleware
async def only_ingress(request: web.Request, handler):
    from_core = request.remote == HA_CORE_IP and request.path.startswith("/api/")
    if request.remote not in allowed_ips() and not from_core:
        _LOGGER.warning("Verzoek van %s geweigerd", request.remote)
        raise web.HTTPForbidden(text="Only through Home Assistant.")
    response = await handler(request)
    if request.path.startswith("/static/"):
        # Always ask whether a file changed, so an update shows at once.
        response.headers["Cache-Control"] = "no-cache"
    return response


def bad(request: web.Request, message: Msg, status: int = 400) -> web.Response:
    return web.json_response({"error": message.text(lang(request)), "code": message.key}, status=status)


# --- page ---------------------------------------------------------------


async def index(request: web.Request) -> web.Response:
    """The page, with the version in the file names, so a browser loads new files after an update."""
    version = request.app[VERSION_KEY]
    html = (STATIC / "index.html").read_text(encoding="utf-8").replace("{{version}}", version)
    return web.Response(text=html, content_type="text/html", headers={"Cache-Control": "no-cache"})


# --- state and settings -------------------------------------------------


def _zone_note(store: Store, guard: Guard, zone_id: str, language: str) -> dict:
    decision = guard.decisions.get(zone_id)
    action = decision.action if decision else None
    note: tuple[str, Msg] | None = None
    if action is Action.OWN and store.own_override(zone_id):
        note = ("ok", msg("note_own"))
    elif action is Action.SET and store.dry_run:
        note = ("warn", msg("note_would_set", minutes=decision.minutes))
    elif action in (Action.RESET, Action.EXPIRED) and store.dry_run:
        note = ("warn", msg("note_would_reset"))
    elif action is Action.OFF:
        note = ("muted", msg("note_off"))
    elif action is Action.LIMIT:
        note = ("bad", msg("note_limit"))
    elif action is Action.WAIT:
        note = ("muted", msg("note_wait"))
    if note is None:
        return {"kind": "", "text": ""}
    return {"kind": note[0], "text": note[1].text(language)}


async def package(request: web.Request) -> web.Response:
    """The Home Assistant package, with this app's own address filled in."""
    text = PACKAGE.read_text(encoding="utf-8").replace(PACKAGE_ADDRESS, api_address())
    return web.Response(
        text=text,
        content_type="text/plain",
        charset="utf-8",
        headers={"Content-Disposition": 'attachment; filename="evohome_planner.yaml"'},
    )


async def api_state(request: web.Request) -> web.Response:
    ha = request.app[HA_KEY]
    store = request.app[STORE_KEY]
    guard = request.app[GUARD_KEY]
    evohome = request.app[EVOHOME_KEY]
    language = lang(request)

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
            "note": _zone_note(store, guard, z.zone_id, language),
        }
        for z in sorted(guard.zones.values(), key=lambda z: z.name.lower())
    ]
    return web.json_response(
        {
            "version": request.app[VERSION_KEY],
            "language": language,
            "api_address": api_address(),
            "now": iso(guard.now()),
            "ha": {"connected": ha.connected.is_set(), "version": ha.version, "error": ha.last_error},
            "evohome": {
                "configured": evohome.configured,
                "error": evohome.error.text(language) if evohome.error else None,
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
                {"time": iso(a.time), "zone": a.zone, "text": a.text.text(language), "level": a.level}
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
        return bad(request, msg("invalid_input"))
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
                return bad(request, msg("unknown_zone"))
            choice = body.get("choice")
            store.set_zone_choice(zone_id, choice if choice in ("default", "off") else int(choice))
            _LOGGER.info("Zone %s: %s", guard.zones[zone_id].name, store.zone_choice(zone_id))
    except (TypeError, ValueError) as err:
        return bad(request, msg("invalid_input_detail", detail=str(err)))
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
    error = evohome.error.text(lang(request)) if evohome.error else None
    return web.json_response({"zones": zones, "error": error, "configured": evohome.configured})


async def api_refresh(request: web.Request) -> web.Response:
    """Read all schedules again (at most every 2 minutes)."""
    last = request.app[LAST_REFRESH_KEY]
    now = datetime.now().astimezone()
    if last.get("at") and now - last["at"] < MANUAL_REFRESH_GAP:
        return bad(request, msg("refresh_too_soon"), 429)
    last["at"] = now
    try:
        await request.app[EVOHOME_KEY].refresh(force=True)
    except EvohomeUnavailable as err:
        return bad(request, err.msg, 503)
    return web.json_response({"ok": True})


def _make_change(request: web.Request, zone_id: str, schedule) -> Change:
    evohome = request.app[EVOHOME_KEY]
    child = evohome.child(zone_id)
    if child.schedule is None:
        raise EvohomeUnavailable(msg("not_fetched"))
    checked = validate(schedule, dhw=child.dhw, min_temp=child.min_temp, max_temp=child.max_temp)
    return Change(zone_id, _zone_name(request, zone_id, child.name), child.schedule, checked)


async def api_propose(request: web.Request) -> web.Response:
    """Body: {"changes": [{"zone_id": ..., "schedule": {...}}]}. Writes nothing."""
    try:
        body = await request.json()
        items = body["changes"]
        assert isinstance(items, list) and items
    except (ValueError, KeyError, TypeError, AssertionError):
        return bad(request, msg("invalid_input"))
    changes = []
    for item in items:
        try:
            changes.append(_make_change(request, str(item.get("zone_id")), item.get("schedule")))
        except KeyError:
            return bad(request, msg("unknown_zone"))
        except ScheduleError as err:
            return bad(request, schedule_msg(err))
        except EvohomeUnavailable as err:
            return bad(request, err.msg, 503)
    proposal = request.app[PROPOSALS_KEY].add(changes, source="editor")
    return web.json_response(proposal.as_dict(lang(request)))


async def _write(request: web.Request, proposal) -> tuple[Path, list[Msg]]:
    """Write a proposal and note every zone in the log (both APIs use this)."""
    evohome = request.app[EVOHOME_KEY]
    guard = request.app[GUARD_KEY]
    try:
        path, problems = await evohome.write([(c.zone_id, c.before, c.after) for c in proposal.changes])
    except EvohomeUnavailable as err:
        for change in proposal.changes:
            guard.note(change.name, msg("act_schedule_not_written", error=err.msg), "warning")
        raise
    for change in proposal.changes:
        child = evohome.children.get(change.zone_id)
        if child is not None and child.schedule == change.after:
            days = ",".join(change.days)
            if proposal.restored:
                text = msg("act_backup_restored", restored=proposal.restored, days=days, backup=path.name)
            else:
                text = msg("act_schedule_changed", days=days, backup=path.name)
            guard.note(change.name, text)
        else:
            mine = [p for p in problems if p.params.get("zone") in (change.name, child.name if child else None)]
            error = mine[0] if mine else msg("readback_differs", zone=change.name)
            guard.note(change.name, msg("act_schedule_not_written", error=error), "warning")
    return path, problems


async def api_apply(request: web.Request) -> web.Response:
    proposals = request.app[PROPOSALS_KEY]
    proposal = proposals.get(request.match_info["proposal_id"])
    if proposal is None:
        return bad(request, msg("proposal_gone"), 404)
    proposals.remove(proposal.id)
    if not proposal.changes:
        return web.json_response({"ok": True, "backup": None, "problems": []})
    try:
        path, problems = await _write(request, proposal)
    except EvohomeUnavailable as err:
        return bad(request, msg("nothing_written", error=err.msg), 503)
    _LOGGER.info("Voorstel %s toegepast (%s zones)", proposal.id, len(proposal.changes))
    request.app[PUSH_KEY].notify("schedules", "backups")
    language = lang(request)
    return web.json_response(
        {"ok": not problems, "backup": path.name, "problems": [p.text(language) for p in problems]}
    )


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
        return bad(request, msg("backup_invalid", detail=str(err)))
    for zone in data["zones"]:
        zone["name"] = _zone_name(request, zone["id"], zone["name"])
    return web.json_response(data)


async def api_restore(request: web.Request) -> web.Response:
    """Make a proposal that restores the backup (only zones that differ)."""
    try:
        data = backups.load(_backup_path(request))
    except backups.BackupError as err:
        return bad(request, msg("backup_invalid", detail=str(err)))
    changes = []
    for zone in data["zones"]:
        if zone["id"] not in request.app[EVOHOME_KEY].children:
            continue
        try:
            changes.append(_make_change(request, zone["id"], zone["schedule"]))
        except ScheduleError as err:
            return bad(request, msg("zone_error", zone=zone["name"], error=schedule_msg(err)))
        except EvohomeUnavailable as err:
            return bad(request, err.msg, 503)
    created = str(data["created"])
    proposal = request.app[PROPOSALS_KEY].add(
        changes, source=f"back-up {created}", restored=created[:16].replace("T", " "))
    return web.json_response(proposal.as_dict(lang(request)))


# --- API for Home Assistant scripts (and later Assist) -----------------
# An English API: input (field names and values) and answers, including the
# "message" for people, are always English, whatever the page language is.

_DURATION = re.compile(r"^(\d+(?:\.\d+)?)\s*(m|min|h)?$")
_DURATION_WORDS = {"default": DEFAULT, "off": OFF}


def _field(body: dict, *names: str):
    for name in names:
        if body.get(name) not in (None, ""):
            return body[name]
    raise _ApiError(msg("missing_field", field=names[0]))


class _ApiError(Exception):
    def __init__(self, message: Msg, status: int = 400) -> None:
        super().__init__(str(message))
        self.msg = message
        self.status = status


def _find_zone(request: web.Request, text) -> str:
    """Zone id from a name (any case), entity_id or zone id."""
    wanted = str(text or "").strip().lower()
    guard = request.app[GUARD_KEY]
    evohome = request.app[EVOHOME_KEY]
    names: dict[str, str] = {}
    for child in evohome.children.values():
        names[child.id.lower()] = child.id
        names[child.name.lower()] = child.id
    for zone in guard.zones.values():
        names[zone.zone_id.lower()] = zone.zone_id
        names[zone.name.lower()] = zone.zone_id
        names[zone.entity_id.lower()] = zone.zone_id
        names[zone.entity_id.lower().removeprefix("climate.")] = zone.zone_id
    if wanted in names:
        return names[wanted]
    known = sorted({_zone_name(request, z, c.name) for z, c in evohome.children.items()}
                   | {z.name for z in guard.zones.values()})
    raise _ApiError(msg("zone_not_found", zone=str(text or ""), zones=", ".join(known)), 404)


async def _body(request: web.Request) -> dict:
    try:
        body = await request.json()
    except ValueError:
        raise _ApiError(msg("invalid_input")) from None
    if not isinstance(body, dict):
        raise _ApiError(msg("invalid_input"))
    return body


def _api(handler):
    """Turn _ApiError, PeriodError and friends into a JSON answer with a message."""
    async def wrapped(request: web.Request) -> web.Response:
        request["api"] = True  # always English
        try:
            return await handler(request)
        except _ApiError as err:
            return bad(request, err.msg, err.status)
        except PeriodError as err:
            return bad(request, Msg(err.key, err.params))
        except ScheduleError as err:
            return bad(request, schedule_msg(err))
        except EvohomeUnavailable as err:
            return bad(request, err.msg, 503)
    return wrapped


@_api
async def api_zones(request: web.Request) -> web.Response:
    guard = request.app[GUARD_KEY]
    store = request.app[STORE_KEY]
    ha = request.app[HA_KEY]
    children = request.app[EVOHOME_KEY].children
    zones = []
    for z in sorted(guard.zones.values(), key=lambda z: z.name.lower()):
        child = children.get(z.zone_id)
        zones.append({
            "zone_id": z.zone_id, "name": z.name, "entity_id": z.entity_id,
            "mode": z.mode, "target": z.target, "current": z.current,
            "until": ha.local(z.until).isoformat(timespec="seconds") if z.until else None,
            "choice": store.zone_choice(z.zone_id), "minutes": store.zone_minutes(z.zone_id),
            # Minutes per week above the zone's lowest temperature (for the order in the card).
            "heat_minutes": heat_minutes(child.schedule) if child else None,
        })
    names = ", ".join(z["name"] for z in zones)
    return web.json_response({"zones": zones, "message": names})


@_api
async def api_activity(request: web.Request) -> web.Response:
    """What the guard did, newest first (at most 50). English "text", plus
    "key" and "params" for a client that shows it in another language."""
    ha = request.app[HA_KEY]
    items = []
    for a in list(request.app[GUARD_KEY].activity)[:50]:
        items.append({
            "time": ha.local(a.time).isoformat(timespec="seconds"),
            "zone": a.zone, "level": a.level, "text": a.text.text("en"), **msg_to_json(a.text),
        })
    lines = [f"{i['time'][11:16]} {i['zone']}: {i['text']}" for i in items[:10]]
    return web.json_response({"activity": items, "message": "\n".join(lines) or "No activity."})


@_api
async def api_zone_schedule(request: web.Request) -> web.Response:
    zone_id = _find_zone(request, request.match_info["zone"])
    child = request.app[EVOHOME_KEY].children.get(zone_id)
    if child is None or child.schedule is None:
        raise _ApiError(msg("not_fetched"), 503)
    language = lang(request)
    name = _zone_name(request, zone_id, child.name)
    lines = [f"{day_name(language, d)}: {describe_points(language, pts)}" for d, pts in child.schedule.items()]
    return web.json_response({
        "zone_id": zone_id, "name": name, "dhw": child.dhw, "schedule": child.schedule,
        "message": name + ":\n" + "\n".join(lines),
    })


@_api
async def api_schedule_propose(request: web.Request) -> web.Response:
    """{"zone", "days", "from", "to", "temperature"}: a period on those days.
    Or {"zone", "days", "points": [{"time", "temperature"}, ...]}: exactly
    these switchpoints on those days (the day editor of the dashboard card)."""
    body = await _body(request)
    zone_id = _find_zone(request, _field(body, "zone"))
    child = _schedule_child(request, zone_id)
    days = parse_days(_field(body, "days"))
    if body.get("points") not in (None, "", []):
        new = set_points(child.schedule, days, parse_points(body["points"]))
    else:
        start = parse_time(_field(body, "from"))
        end = parse_time(_field(body, "to"))
        try:
            temperature = float(_field(body, "temperature"))
        except (TypeError, ValueError):
            raise _ApiError(msg("invalid_input_detail", detail="temperature")) from None
        new = apply_period(child.schedule, days, start, end, temperature)
    return _proposal_answer(request, [_make_change(request, zone_id, new)])


def _proposal_answer(request: web.Request, changes: list[Change]) -> web.Response:
    """A proposal from the API, with a message for people."""
    proposal = request.app[PROPOSALS_KEY].add(changes, source="api")
    language = lang(request)
    data = proposal.as_dict(language)
    hint = msg("proposal_hint").text(language) if proposal.changes else ""
    data["message"] = f"{data['summary']}\n{hint}".strip()
    return web.json_response(data)


def _schedule_child(request: web.Request, zone_id: str):
    """A heating zone whose schedule has been fetched (not hot water)."""
    child = request.app[EVOHOME_KEY].child(zone_id)
    if child.dhw:
        raise _ApiError(msg("not_for_hot_water"))
    if child.schedule is None:
        raise _ApiError(msg("not_fetched"), 503)
    return child


@_api
async def api_schedule_copy(request: web.Request) -> web.Response:
    """{"zone": source, "to": "Hall,Bedroom" or a list}: the whole weekly
    schedule of the source on the other zones, as one proposal."""
    body = await _body(request)
    source_id = _find_zone(request, _field(body, "zone"))
    source = _schedule_child(request, source_id)
    targets = _field(body, "to")
    if isinstance(targets, str):
        targets = targets.split(",")
    if not isinstance(targets, list):
        raise _ApiError(msg("invalid_input_detail", detail="to"))
    target_ids = list(dict.fromkeys(_find_zone(request, t) for t in targets if str(t).strip()))
    if not target_ids:
        raise _ApiError(msg("missing_field", field="to"))
    changes = []
    for target_id in target_ids:
        if target_id == source_id:
            raise _ApiError(msg("same_zone", zone=_zone_name(request, source_id, source.name)))
        _schedule_child(request, target_id)
        changes.append(_make_change(request, target_id, copy.deepcopy(source.schedule)))
    return _proposal_answer(request, changes)


@_api
async def api_schedule_propose_schedules(request: web.Request) -> web.Response:
    """{"changes": [{"zone", "schedule": {"monday": [{"time", "temperature"}, ...], ...}}]}:
    whole weekly schedules for one or more zones, as one proposal (the
    drafts of the dashboard card). Writes nothing."""
    body = await _body(request)
    items = _field(body, "changes")
    if items == []:
        raise _ApiError(msg("missing_field", field="changes"))
    if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
        raise _ApiError(msg("invalid_input_detail", detail="changes"))
    changes = []
    for item in items:
        zone_id = _find_zone(request, _field(item, "zone"))
        _schedule_child(request, zone_id)
        changes.append(_make_change(request, zone_id, _field(item, "schedule")))
    return _proposal_answer(request, changes)


@_api
async def api_schedule_apply(request: web.Request) -> web.Response:
    proposals = request.app[PROPOSALS_KEY]
    proposal = proposals.get(request.match_info["proposal_id"])
    if proposal is None:
        raise _ApiError(msg("proposal_gone"), 404)
    proposals.remove(proposal.id)
    language = lang(request)
    if not proposal.changes:
        return web.json_response({"ok": True, "backup": None, "problems": [],
                                  "message": msg("no_changes").text(language)})
    try:
        path, problems = await _write(request, proposal)
    except EvohomeUnavailable as err:
        raise _ApiError(msg("nothing_written", error=err.msg), 503) from err
    _LOGGER.info("Voorstel %s toegepast via de API", proposal.id)
    request.app[PUSH_KEY].notify("schedules", "backups")
    texts = [p.text(language) for p in problems]
    message = msg("applied_problems", problems="; ".join(texts)) if problems else msg("applied")
    return web.json_response({"ok": not problems, "backup": path.name, "problems": texts,
                              "message": message.text(language)})


def _parse_duration(value) -> int | str:
    text = str(value).strip().lower()
    if text in _DURATION_WORDS:
        return _DURATION_WORDS[text]
    if text in DURATIONS:
        return DURATIONS[text]
    match = _DURATION.match(text)
    if match:
        return round(float(match.group(1)) * (60 if match.group(2) == "h" else 1))
    raise _ApiError(msg("bad_duration", duration=str(value)))


@_api
async def api_settings_duration(request: web.Request) -> web.Response:
    """{"duration": "2h"} sets the default; with "zone" it sets that zone."""
    body = await _body(request)
    choice = _parse_duration(_field(body, "duration"))
    store = request.app[STORE_KEY]
    guard = request.app[GUARD_KEY]
    zone = body.get("zone")
    language = lang(request)
    if zone in (None, ""):
        if choice not in DEFAULT_CHOICES:
            raise _ApiError(msg("bad_duration", duration=str(body.get("duration"))))
        store.set_default_minutes(int(choice))
        message = msg("duration_default_set", minutes=store.default_minutes)
    else:
        zone_id = _find_zone(request, zone)
        if zone_id not in guard.zones:
            raise _ApiError(msg("unknown_zone"), 404)
        if choice not in ZONE_CHOICES:
            raise _ApiError(msg("bad_duration", duration=str(body.get("duration"))))
        store.set_zone_choice(zone_id, choice)
        if choice == OFF:
            text = msg("choice_off")
        elif choice == DEFAULT:
            text = msg("choice_default", minutes=store.default_minutes)
        else:
            text = msg("choice_minutes", minutes=choice)
        message = msg("duration_zone_set", zone=guard.zones[zone_id].name, choice=text)
    _LOGGER.info("Duur via de API: %s", message)
    if request.app[HA_KEY].connected.is_set():
        try:
            await guard.check_all()
        except Exception:
            _LOGGER.exception("Controle na wijziging mislukt")
    request.app[PUSH_KEY].notify("state")
    return web.json_response({"ok": True, "message": message.text(language)})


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
    app.router.add_get("/package/evohome_planner.yaml", package)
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
    # API for Home Assistant scripts (see package/evohome_planner.yaml)
    app.router.add_get("/api/zones", api_zones)
    app.router.add_get("/api/activity", api_activity)
    app.router.add_get("/api/schedule/{zone}", api_zone_schedule)
    app.router.add_post("/api/schedule/propose", api_schedule_propose)
    app.router.add_post("/api/schedule/copy", api_schedule_copy)
    app.router.add_post("/api/schedule/propose_schedules", api_schedule_propose_schedules)
    app.router.add_post("/api/schedule/apply/{proposal_id}", api_schedule_apply)
    app.router.add_post("/api/settings/duration", api_settings_duration)
    return app
