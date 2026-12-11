"""Texts the server produces (activity, notes, errors, summaries), per language.

A message is kept as a key with values (``Msg``) and only turned into text
when it is shown, in the language of the request. The web page has its own
texts in static/i18n/<language>.json.

Adding a language: add a block to MESSAGES and DAY_NAMES, and a file
static/i18n/<language>.json. Missing keys fall back to English.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

DEFAULT = "en"

DAY_NAMES = {
    "nl": {
        "monday": "maandag", "tuesday": "dinsdag", "wednesday": "woensdag", "thursday": "donderdag",
        "friday": "vrijdag", "saturday": "zaterdag", "sunday": "zondag",
    },
    "en": {
        "monday": "Monday", "tuesday": "Tuesday", "wednesday": "Wednesday", "thursday": "Thursday",
        "friday": "Friday", "saturday": "Saturday", "sunday": "Sunday",
    },
}

MESSAGES: dict[str, dict[str, str]] = {
    "nl": {
        # schedule validation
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
        # requests
        "invalid_input": "Ongeldige invoer.",
        "invalid_input_detail": "Ongeldige invoer: {detail}",
        "unknown_zone": "Onbekende zone.",
        "refresh_too_soon": "Net al opgehaald; probeer het over twee minuten opnieuw.",
        "proposal_gone": "Voorstel bestaat niet (meer); maak het opnieuw.",
        "nothing_written": "Niets geschreven: {error}",
        "zone_error": "{zone}: {error}",
        "backup_invalid": "Back-up onleesbaar: {detail}",
        # Honeywell
        "no_account": "Geen e-mailadres en wachtwoord in de app-opties (Configuration; eerst \"Show unused optional configuration options\" aanzetten).",
        "rate_limited": "Te veel verzoeken bij Honeywell; nieuwe poging na {time}.",
        "bad_credentials": "E-mailadres of wachtwoord klopt niet (app-opties).",
        "unreachable": "Honeywell niet bereikbaar ({error}).",
        "please_wait": "Even wachten.",
        "not_fetched": "Schema van deze zone is nog niet opgehaald.",
        "changed_meanwhile": "{zone}: intussen gewijzigd, niet geschreven",
        "write_failed": "{zone}: schrijven mislukt ({error})",
        "timeout": "time-out",
        "readback_differs": "{zone}: geschreven, maar teruglezen geeft iets anders",
        # guard: notes per zone
        "note_own": "door de bewaker gezet",
        "note_would_set": "zou {minutes} zetten",
        "note_off": "niet bewaakt",
        "note_limit": "te vaak gecorrigeerd, wacht",
        "note_wait": "wacht op bevestiging",
        "note_would_reset": "zou terug naar schema zetten",
        # guard: activity
        "act_follows_again": "volgt het schema weer",
        "act_limit": "{max} keer snel na elkaar gecorrigeerd; ik wacht een uur",
        "act_dry_manual": "Proefstand bewaker: handmatige wijziging naar {temp} °C; zou een override van {minutes} zetten (tot {time})",
        "act_dry_permanent": "Proefstand bewaker: permanente wijziging naar {temp} °C; zou een override van {minutes} zetten (tot {time})",
        "act_set_manual": "handmatige wijziging naar {temp} °C; override van {minutes} gezet",
        "act_set_permanent": "permanente wijziging naar {temp} °C; override van {minutes} gezet",
        "act_set_failed": "override zetten mislukt: {error}",
        "act_reset_schedule": "handmatige wijziging naar {temp} °C, gelijk aan het schema; terug naar schema gezet",
        "act_expired": "tijdelijke wijziging tot {time} is verlopen, maar Honeywell meldt hem nog; terug naar schema gezet",
        "act_dry_reset_schedule": "Proefstand bewaker: handmatige wijziging naar {temp} °C, gelijk aan het schema; zou terug naar schema zetten",
        "act_dry_expired": "Proefstand bewaker: tijdelijke wijziging tot {time} is verlopen, maar Honeywell meldt hem nog; zou terug naar schema zetten",
        "act_reset_failed": "terugzetten naar schema mislukt: {error}",
        "act_schedule_changed": "weekschema gewijzigd ({days}); back-up {backup}",
        "act_schedule_not_written": "weekschema niet gewijzigd: {error}",
        "act_backup_restored": "back-up van {restored} teruggezet ({days}); vooraf back-up {backup}",
        # API for scripts (and Assist)
        "bad_days": "Onbekende dagen: {days}. De API verwacht Engels: mon-fri, sat,sun, weekdays, weekend, all of een dagnaam (monday … sunday).",
        "bad_time": "Ongeldige tijd: {time}. Gebruik UU:MM, bijvoorbeeld 07:30 (stappen van 10 minuten, tot 24:00).",
        "bad_points": "Ongeldige schakelpunten: geef een lijst met tijd (UU:MM) en temperatuur.",
        "period_order": "De eindtijd ({end}) moet na de begintijd ({start}) liggen; een periode over middernacht kan niet.",
        "zone_not_found": "Zone \"{zone}\" niet gevonden. Bekende zones: {zones}.",
        "missing_field": "Ontbreekt: {field}.",
        "not_for_hot_water": "Dit kan niet voor warm water; gebruik daarvoor de webpagina.",
        "same_zone": "Een zone kan niet naar zichzelf gekopieerd worden ({zone}).",
        "bad_duration": "Ongeldige duur: {duration}. Kies 30m, 1h, 2h, 3h, 4h, default of off.",
        "duration_default_set": "De standaardduur is nu {minutes}.",
        "duration_zone_set": "{zone}: {choice}.",
        "choice_default": "valt terug na de standaardduur ({minutes})",
        "choice_minutes": "valt terug na {minutes}",
        "choice_off": "wordt niet bewaakt",
        "proposal_hint": "Dit is nog een voorstel (30 minuten geldig); er is niets gewijzigd.",
        "applied": "Toegepast en gecontroleerd.",
        "applied_problems": "Niet alles is gelukt: {problems}",
        # summaries
        "no_changes": "Geen wijzigingen.",
        "none": "(geen)",
        "on": "aan",
        "off": "uit",
        "min": "{n} min",
        "hours": "{n} uur",
    },
    "en": {
        "not_a_schedule": "Not a valid schedule.",
        "unknown_day": "Unknown day: {day}.",
        "missing_day": "Day missing: {day}.",
        "no_switchpoints": "{day}: at least one switchpoint needed.",
        "too_many_switchpoints": "{day}: at most {max} switchpoints.",
        "invalid_switchpoint": "{day}: incomplete switchpoint.",
        "invalid_time": "{day}: invalid time {time} (steps of 10 minutes).",
        "invalid_temperature": "{day} {time}: temperature must be between {min} and {max} °C, in steps of 0.5.",
        "invalid_state": "{day} {time}: hot water must be on or off.",
        "times_not_ascending": "{day}: times must go up and may not repeat.",
        "invalid_input": "Invalid input.",
        "invalid_input_detail": "Invalid input: {detail}",
        "unknown_zone": "Unknown zone.",
        "refresh_too_soon": "Just fetched; try again in two minutes.",
        "proposal_gone": "Proposal does not exist (any more); make it again.",
        "nothing_written": "Nothing written: {error}",
        "zone_error": "{zone}: {error}",
        "backup_invalid": "Backup cannot be read: {detail}",
        "no_account": "No email address and password in the app options (Configuration; first turn on \"Show unused optional configuration options\").",
        "rate_limited": "Too many requests at Honeywell; next try after {time}.",
        "bad_credentials": "Email address or password is wrong (app options).",
        "unreachable": "Honeywell not reachable ({error}).",
        "please_wait": "Please wait.",
        "not_fetched": "The schedule of this zone has not been fetched yet.",
        "changed_meanwhile": "{zone}: changed in the meantime, not written",
        "write_failed": "{zone}: writing failed ({error})",
        "timeout": "time-out",
        "readback_differs": "{zone}: written, but reading back gives something else",
        "note_own": "set by the guard",
        "note_would_set": "would set {minutes}",
        "note_off": "not guarded",
        "note_limit": "corrected too often, waiting",
        "note_wait": "waiting for confirmation",
        "note_would_reset": "would set back to the schedule",
        "act_follows_again": "follows the schedule again",
        "act_limit": "corrected {max} times in quick succession; waiting an hour",
        "act_dry_manual": "Guard trial mode: manual change to {temp} °C; would set an override of {minutes} (until {time})",
        "act_dry_permanent": "Guard trial mode: permanent change to {temp} °C; would set an override of {minutes} (until {time})",
        "act_set_manual": "manual change to {temp} °C; override of {minutes} set",
        "act_set_permanent": "permanent change to {temp} °C; override of {minutes} set",
        "act_set_failed": "setting the override failed: {error}",
        "act_reset_schedule": "manual change to {temp} °C, the same as the schedule; set back to the schedule",
        "act_expired": "temporary change until {time} has ended, but Honeywell still reports it; set back to the schedule",
        "act_dry_reset_schedule": "Guard trial mode: manual change to {temp} °C, the same as the schedule; would set back to the schedule",
        "act_dry_expired": "Guard trial mode: temporary change until {time} has ended, but Honeywell still reports it; would set back to the schedule",
        "act_reset_failed": "setting back to the schedule failed: {error}",
        "act_schedule_changed": "weekly schedule changed ({days}); backup {backup}",
        "act_schedule_not_written": "weekly schedule not changed: {error}",
        "act_backup_restored": "backup of {restored} restored ({days}); backup before: {backup}",
        "bad_days": "Unknown days: {days}. Use mon-fri, sat,sun, weekdays, weekend, all or a day name (monday … sunday).",
        "bad_time": "Invalid time: {time}. Use HH:MM, for example 07:30 (steps of 10 minutes, up to 24:00).",
        "bad_points": "Invalid switchpoints: give a list with time (HH:MM) and temperature.",
        "period_order": "The end time ({end}) must be after the start time ({start}); a period over midnight is not possible.",
        "zone_not_found": "Zone \"{zone}\" not found. Known zones: {zones}.",
        "missing_field": "Missing: {field}.",
        "not_for_hot_water": "This is not possible for hot water; use the web page for that.",
        "same_zone": "A zone cannot be copied to itself ({zone}).",
        "bad_duration": "Invalid duration: {duration}. Choose 30m, 1h, 2h, 3h, 4h, default or off.",
        "duration_default_set": "The default duration is now {minutes}.",
        "duration_zone_set": "{zone}: {choice}.",
        "choice_default": "falls back after the default duration ({minutes})",
        "choice_minutes": "falls back after {minutes}",
        "choice_off": "is not guarded",
        "proposal_hint": "This is only a proposal (valid for 30 minutes); nothing has been changed.",
        "applied": "Applied and checked.",
        "applied_problems": "Not everything worked: {problems}",
        "no_changes": "No changes.",
        "none": "(none)",
        "on": "on",
        "off": "off",
        "min": "{n} min",
        "hours": "{n} h",
    },
}

LANGUAGES = tuple(MESSAGES)


def pick(value: str | None, fallback: str = DEFAULT) -> str:
    """A supported language from e.g. "nl", "nl-NL" or "en-GB,en;q=0.9"."""
    for part in (value or "").replace(";", ",").split(","):
        code = part.strip().lower()[:2]
        if code in MESSAGES:
            return code
    return fallback if fallback in MESSAGES else DEFAULT


def template(lang: str, key: str) -> str:
    return MESSAGES.get(lang, {}).get(key) or MESSAGES[DEFAULT].get(key) or key


def day_name(lang: str, day: str) -> str:
    return DAY_NAMES.get(lang, DAY_NAMES[DEFAULT]).get(str(day).lower(), str(day))


def number(lang: str, value: float, decimals: int | None = None) -> str:
    text = f"{value:.{decimals}f}" if decimals is not None else f"{value:g}"
    return text.replace(".", ",") if lang == "nl" else text


def duration(lang: str, minutes: int) -> str:
    if minutes < 60:
        return template(lang, "min").format(n=minutes)
    return template(lang, "hours").format(n=number(lang, minutes / 60))


@dataclass(frozen=True)
class Msg:
    """A message to translate later. Values may be Msg themselves."""

    key: str
    params: dict[str, Any] = field(default_factory=dict)

    def text(self, lang: str = DEFAULT) -> str:
        values = {}
        for name, value in self.params.items():
            if isinstance(value, Msg):
                value = value.text(lang)
            elif name == "day":
                value = day_name(lang, value)
            elif name == "days":  # "tuesday,wednesday"
                value = ", ".join(day_name(lang, d) for d in str(value).split(",") if d)
            elif name == "minutes":
                value = duration(lang, int(value))
            elif name in ("temp", "min", "max"):
                try:
                    value = number(lang, float(value))
                except (TypeError, ValueError):
                    pass
            values[name] = value
        try:
            return template(lang, self.key).format(**values)
        except (KeyError, IndexError, ValueError):
            return template(lang, self.key)

    def __str__(self) -> str:  # logs are in English
        return self.text(DEFAULT)


def msg(key: str, **params: Any) -> Msg:
    return Msg(key, params)


def msg_to_json(message: Msg) -> dict[str, Any]:
    """A message as data, {"key": ..., "params": {...}}; a value may again be
    such a dict. For the activity file and for clients that translate."""
    params = {}
    for name, value in message.params.items():
        if isinstance(value, Msg):
            value = msg_to_json(value)
        elif not isinstance(value, (str, int, float, bool, type(None))):
            value = str(value)
        params[name] = value
    return {"key": message.key, "params": params}


def msg_from_json(data: dict[str, Any]) -> Msg:
    params = {}
    for name, value in (data.get("params") or {}).items():
        if isinstance(value, dict) and "key" in value:
            value = msg_from_json(value)
        params[name] = value
    return Msg(str(data["key"]), params)


def describe_points(lang: str, points: list[dict[str, Any]]) -> str:
    """Short text for one day, e.g. "06:00 20,0° · 22:00 15,0°"."""
    if not points:
        return template(lang, "none")
    parts = []
    for point in points:
        if "temperature" in point:
            value = f"{number(lang, float(point['temperature']), 1)}°"
        else:
            value = template(lang, str(point.get("state", "?")))
        parts.append(f"{point['time']} {value}")
    return " · ".join(parts)
