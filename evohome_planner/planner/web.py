"""Web server behind Home Assistant ingress.

Only the Supervisor (ingress) may connect. All links are relative, because
ingress serves the page under /api/hassio_ingress/<token>/.
"""

from __future__ import annotations

from html import escape
import logging
import os

from aiohttp import web

from .ha import HaError, HomeAssistant
from .options import Options

_LOGGER = logging.getLogger(__name__)

INGRESS_IP = "172.30.32.2"
PORT = 8099

HA_KEY = web.AppKey("ha", HomeAssistant)
OPTIONS_KEY = web.AppKey("options", Options)
VERSION_KEY = web.AppKey("version", str)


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


PAGE = """<!DOCTYPE html>
<html lang="nl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Evohome Planner</title>
<style>
  body {{ font-family: system-ui, sans-serif; margin: 0; padding: 16px;
         background: #f5f6f8; color: #1f2a3c; }}
  main {{ max-width: 720px; margin: 0 auto; }}
  .card {{ background: #fff; border-radius: 12px; padding: 16px; margin-bottom: 16px;
          box-shadow: 0 1px 3px rgba(0,0,0,.08); }}
  table {{ width: 100%; border-collapse: collapse; }}
  th, td {{ text-align: left; padding: 6px 4px; border-bottom: 1px solid #eee; }}
  .ok {{ color: #1b7f3b; }} .bad {{ color: #b3261e; }} .muted {{ color: #667; }}
  @media (prefers-color-scheme: dark) {{
    body {{ background: #111418; color: #e6e9ef; }}
    .card {{ background: #1c2027; box-shadow: none; }}
    th, td {{ border-color: #2a2f38; }} .muted {{ color: #9aa3b2; }}
  }}
</style>
</head>
<body><main>
<h1>Evohome Planner – hallo</h1>
<div class="card">
  <p>Versie {version}. Deze pagina wijzigt niets.</p>
  <p>Home Assistant: {ha_status}</p>
  <p>Evohome-account in de opties: {account}</p>
</div>
<div class="card">
  <h2>Zones volgens Home Assistant</h2>
  {zones}
</div>
</main></body>
</html>
"""


async def index(request: web.Request) -> web.Response:
    ha = request.app[HA_KEY]
    options = request.app[OPTIONS_KEY]

    if ha.connected.is_set():
        ha_status = f'<span class="ok">verbonden</span> (versie {escape(ha.version or "?")})'
    else:
        ha_status = f'<span class="bad">niet verbonden</span> – {escape(ha.last_error or "bezig met verbinden")}'

    account = (
        '<span class="ok">ingevuld</span>'
        if options.username and options.password
        else '<span class="muted">nog niet ingevuld (pas nodig vanaf de volgende versie)</span>'
    )

    try:
        zones = await ha.evohome_zones() if ha.connected.is_set() else []
    except (HaError, TimeoutError) as err:
        zones_html = f'<p class="bad">Ophalen mislukt: {escape(str(err))}</p>'
    else:
        if zones:
            rows = []
            for zone in zones:
                status = zone.attributes.get("status") or {}
                setpoint = status.get("setpoint_status") or {}
                mode = setpoint.get("setpoint_mode", "?")
                until = setpoint.get("until") or ""
                rows.append(
                    "<tr>"
                    f"<td>{escape(zone.name)}<br><span class='muted'>{escape(zone.entity_id)} · zone {escape(zone.zone_id)}</span></td>"
                    f"<td>{escape(str(zone.attributes.get('current_temperature', '?')))} °C</td>"
                    f"<td>{escape(str(zone.attributes.get('temperature', '?')))} °C</td>"
                    f"<td>{escape(str(mode))}<br><span class='muted'>{escape(str(until))}</span></td>"
                    "</tr>"
                )
            zones_html = (
                "<table><tr><th>Zone</th><th>Nu</th><th>Doel</th><th>Stand</th></tr>"
                + "".join(rows)
                + "</table>"
            )
        else:
            zones_html = '<p class="muted">Geen evohome-zones gevonden.</p>'

    html = PAGE.format(
        version=escape(request.app[VERSION_KEY]),
        ha_status=ha_status,
        account=account,
        zones=zones_html,
    )
    return web.Response(text=html, content_type="text/html")


def create_app(ha: HomeAssistant, options: Options, version: str) -> web.Application:
    app = web.Application(middlewares=[only_ingress])
    app[HA_KEY] = ha
    app[OPTIONS_KEY] = options
    app[VERSION_KEY] = version
    app.router.add_get("/", index)
    return app
