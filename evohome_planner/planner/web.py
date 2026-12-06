"""Web server behind Home Assistant ingress.

Only the Supervisor (ingress) may connect. All links are relative, because
ingress serves the page under /api/hassio_ingress/<token>/.
"""

from __future__ import annotations

from datetime import datetime
from html import escape
import logging
import os

from aiohttp import web

from .guard import Action, Guard, format_minutes
from .ha import HomeAssistant
from .options import Options
from .store import DEFAULT, DEFAULT_CHOICES, OFF, ZONE_CHOICES, Store

_LOGGER = logging.getLogger(__name__)

INGRESS_IP = "172.30.32.2"
PORT = 8099

HA_KEY = web.AppKey("ha", HomeAssistant)
OPTIONS_KEY = web.AppKey("options", Options)
VERSION_KEY = web.AppKey("version", str)
STORE_KEY = web.AppKey("store", Store)
GUARD_KEY = web.AppKey("guard", Guard)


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


STYLE = """
  body { font-family: system-ui, sans-serif; margin: 0; padding: 12px;
         background: #f5f6f8; color: #1f2a3c; }
  main { max-width: 860px; margin: 0 auto; }
  h1 { font-size: 1.5rem; margin: 8px 0 16px; }
  h2 { font-size: 1.15rem; margin: 0 0 12px; }
  .card { background: #fff; border-radius: 12px; padding: 16px; margin-bottom: 16px;
          box-shadow: 0 1px 3px rgba(0,0,0,.08); overflow-x: auto; }
  table { width: 100%; border-collapse: collapse; }
  th, td { text-align: left; padding: 8px 6px; border-bottom: 1px solid #eee; vertical-align: top; }
  .ok { color: #1b7f3b; } .bad { color: #b3261e; } .muted { color: #667; font-size: .9em; }
  .warn { color: #a15c00; }
  .banner { background: #fff4d6; border: 1px solid #f0c36d; border-radius: 12px;
            padding: 12px 16px; margin-bottom: 16px; }
  select, button { font: inherit; padding: 6px 8px; border-radius: 8px; border: 1px solid #c4c9d2;
                   background: #fff; color: inherit; }
  button { background: #2b5cad; color: #fff; border: 0; cursor: pointer; }
  button.secondary { background: #e3e7ee; color: #1f2a3c; }
  form.inline { display: inline; }
  .row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
  @media (prefers-color-scheme: dark) {
    body { background: #111418; color: #e6e9ef; }
    .card { background: #1c2027; box-shadow: none; }
    th, td { border-color: #2a2f38; } .muted { color: #9aa3b2; }
    .banner { background: #3a2f14; border-color: #6b5420; }
    select { background: #111418; border-color: #3a404b; }
    button.secondary { background: #2a2f38; color: #e6e9ef; }
  }
"""

MODE_NL = {
    "FollowSchedule": "volgt schema",
    "TemporaryOverride": "tijdelijk aangepast",
    "PermanentOverride": "permanent aangepast",
}


def choice_label(choice) -> str:
    if choice == DEFAULT:
        return "standaard"
    if choice == OFF:
        return "uit (niet bewaken)"
    return format_minutes(int(choice))


def parse_choice(value: str):
    if value in (DEFAULT, OFF):
        return value
    return int(value)


def page(title: str, body: str) -> web.Response:
    html = (
        '<!DOCTYPE html><html lang="nl"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{escape(title)}</title><style>{STYLE}</style></head>"
        f"<body><main>{body}</main></body></html>"
    )
    return web.Response(text=html, content_type="text/html")


async def index(request: web.Request) -> web.Response:
    ha = request.app[HA_KEY]
    store = request.app[STORE_KEY]
    guard = request.app[GUARD_KEY]

    def when(moment: datetime | None) -> str:
        if moment is None:
            return ""
        local = ha.local(moment)
        today = ha.local(guard.now()).date()
        return f"{local:%H:%M}" if local.date() == today else f"{local:%d-%m %H:%M}"

    parts = [f'<h1>Evohome Planner <span class="muted">{escape(request.app[VERSION_KEY])}</span></h1>']

    if store.dry_run:
        parts.append(
            '<div class="banner"><b>Proefstand staat aan.</b> De bewaker kijkt mee en schrijft '
            "hieronder wat hij zou doen, maar wijzigt niets. "
            '<form class="inline" method="post" action="settings">'
            '<input type="hidden" name="dry_run" value="0">'
            "<button>Proefstand uitzetten</button></form></div>"
        )

    if ha.connected.is_set():
        ha_status = f'<span class="ok">verbonden</span> (versie {escape(ha.version or "?")})'
    else:
        ha_status = f'<span class="bad">niet verbonden</span> – {escape(ha.last_error or "bezig met verbinden")}'

    # Zones
    rows = []
    for zone in sorted(guard.zones.values(), key=lambda z: z.name.lower()):
        decision = guard.decisions.get(zone.zone_id)
        own = store.own_override(zone.zone_id)
        if zone.mode == "FollowSchedule":
            state = MODE_NL[zone.mode]
        else:
            state = MODE_NL.get(zone.mode or "", zone.mode or "?")
            state += f" tot {when(zone.until)}" if zone.until else " (geen eindtijd)"
        if decision and decision.action is Action.OWN and own:
            note = '<span class="ok">door de bewaker gezet</span>'
        elif decision and decision.action is Action.SET and store.dry_run:
            note = f'<span class="warn">zou {format_minutes(decision.minutes)} zetten</span>'
        elif decision and decision.action is Action.OFF:
            note = '<span class="muted">niet bewaakt</span>'
        elif decision and decision.action is Action.LIMIT:
            note = '<span class="bad">te vaak gecorrigeerd, wacht</span>'
        elif decision and decision.action is Action.WAIT:
            note = '<span class="muted">wacht op bevestiging</span>'
        else:
            note = ""
        options = "".join(
            f'<option value="{c}"{" selected" if c == store.zone_choice(zone.zone_id) else ""}>'
            f"{escape(choice_label(c))}</option>"
            for c in ZONE_CHOICES
        )
        target = f"{zone.target:g} °C" if zone.target is not None else "?"
        rows.append(
            "<tr>"
            f"<td>{escape(zone.name)}<br><span class='muted'>{escape(zone.entity_id)}</span></td>"
            f"<td>{target}</td>"
            f"<td>{escape(state)}<br>{note}</td>"
            '<td><form method="post" action="settings" class="row">'
            f'<input type="hidden" name="zone" value="{escape(zone.zone_id)}">'
            f'<select name="choice" onchange="this.form.submit()">{options}</select>'
            "<noscript><button>Opslaan</button></noscript></form></td>"
            "</tr>"
        )
    zones_html = (
        "<table><tr><th>Zone</th><th>Doel</th><th>Stand</th><th>Terugvallen na</th></tr>"
        + "".join(rows)
        + "</table>"
        if rows
        else '<p class="muted">Nog geen evohome-zones ontvangen van Home Assistant.</p>'
    )
    parts.append(f'<div class="card"><h2>Zones</h2>{zones_html}</div>')

    # Settings
    default_options = "".join(
        f'<option value="{m}"{" selected" if m == store.default_minutes else ""}>{format_minutes(m)}</option>'
        for m in DEFAULT_CHOICES
    )
    source = "uit de app-opties" if store.default_from_option else "hier ingesteld"
    dry = (
        '<input type="hidden" name="dry_run" value="0"><button class="secondary">Proefstand uitzetten</button>'
        if store.dry_run
        else '<input type="hidden" name="dry_run" value="1"><button class="secondary">Proefstand aanzetten</button>'
    )
    parts.append(
        '<div class="card"><h2>Instellingen</h2>'
        '<form method="post" action="settings" class="row">'
        "<label>Standaardduur handmatige wijziging "
        f'<select name="default" onchange="this.form.submit()">{default_options}</select></label>'
        f'<span class="muted">({source})</span>'
        "<noscript><button>Opslaan</button></noscript></form>"
        '<p class="muted">Een nieuwe duur geldt alleen voor nieuwe wijzigingen; lopende overrides blijven staan.</p>'
        f'<form method="post" action="settings" class="row">{dry}</form>'
        f'<p class="muted">Home Assistant: {ha_status}</p></div>'
    )

    # Activity
    items = "".join(
        f"<tr><td class='muted'>{when(item.time)}</td><td>{escape(item.zone)}</td>"
        f"<td class='{'warn' if item.level == 'warning' else ''}'>{escape(item.text)}</td></tr>"
        for item in list(guard.activity)[:30]
    )
    parts.append(
        '<div class="card"><h2>Activiteit</h2>'
        + (f"<table>{items}</table>" if items else '<p class="muted">Nog niets gebeurd sinds de start.</p>')
        + "</div>"
    )
    return page("Evohome Planner", "".join(parts))


async def settings(request: web.Request) -> web.Response:
    store = request.app[STORE_KEY]
    guard = request.app[GUARD_KEY]
    form = await request.post()
    try:
        if "dry_run" in form:
            store.set_dry_run(form["dry_run"] == "1")
            _LOGGER.info("Proefstand %s", "aan" if store.dry_run else "uit")
        if "default" in form:
            store.set_default_minutes(int(form["default"]))
            _LOGGER.info("Standaardduur: %s min", store.default_minutes)
        if "zone" in form and "choice" in form:
            zone_id = str(form["zone"])
            if zone_id not in guard.zones:
                raise ValueError("onbekende zone")
            store.set_zone_choice(zone_id, parse_choice(str(form["choice"])))
            _LOGGER.info("Zone %s: %s", guard.zones[zone_id].name, store.zone_choice(zone_id))
    except ValueError as err:
        raise web.HTTPBadRequest(text=f"Ongeldige invoer: {err}") from err
    # Apply the new settings to the current states right away.
    if request.app[HA_KEY].connected.is_set():
        try:
            await guard.check_all()
        except Exception:  # the setting is saved; the next check will catch up
            _LOGGER.exception("Controle na wijziging mislukt")
    raise web.HTTPSeeOther("./")


def create_app(
    ha: HomeAssistant, options: Options, version: str, store: Store, guard: Guard
) -> web.Application:
    app = web.Application(middlewares=[only_ingress])
    app[HA_KEY] = ha
    app[OPTIONS_KEY] = options
    app[VERSION_KEY] = version
    app[STORE_KEY] = store
    app[GUARD_KEY] = guard
    app.router.add_get("/", index)
    app.router.add_post("/settings", settings)
    return app
