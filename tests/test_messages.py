"""Tests for planner.messages and the page's language files."""

from __future__ import annotations

import json
from pathlib import Path
import re
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evohome_planner"))

from planner import messages  # noqa: E402
from planner.messages import msg  # noqa: E402

STATIC = Path(__file__).resolve().parent.parent / "evohome_planner" / "planner" / "static"


class MessagesTest(unittest.TestCase):
    def test_pick(self):
        self.assertEqual(messages.pick("nl-NL"), "nl")
        self.assertEqual(messages.pick("de-DE,en;q=0.8"), "en")
        self.assertEqual(messages.pick("fr"), "en")
        self.assertEqual(messages.pick(None, "nl"), "nl")

    def test_values_are_translated(self):
        m = msg("act_dry_manual", temp=20.5, minutes=180, time="17:14")
        self.assertEqual(m.text("nl"), "Proefstand bewaker: handmatige wijziging naar 20,5 °C; zou een override van 3 uur zetten (tot 17:14)")
        self.assertEqual(m.text("en"), "Guard trial mode: manual change to 20.5 °C; would set an override of 3 h (until 17:14)")
        self.assertEqual(msg("note_would_set", minutes=30).text("nl"), "zou 30 min zetten")
        self.assertEqual(
            msg("invalid_temperature", day="monday", time="06:00", min="5.0", max="35.0").text("nl"),
            "maandag 06:00: temperatuur moet tussen 5 en 35 °C liggen, in stappen van 0,5.",
        )

    def test_nested_and_unknown(self):
        m = msg("write_failed", zone="Kitchen", error=msg("timeout"))
        self.assertEqual(m.text("nl"), "Kitchen: schrijven mislukt (time-out)")
        self.assertEqual(msg("no_such_key").text("nl"), "no_such_key")
        self.assertEqual(str(msg("note_off")), "not guarded")

    def test_days_and_json(self):
        from planner.messages import msg_from_json, msg_to_json
        m = msg("act_schedule_changed", days="tuesday,wednesday", backup="20261208-184012.json")
        self.assertEqual(m.text("nl"), "weekschema gewijzigd (dinsdag, woensdag); back-up 20261208-184012.json")
        self.assertEqual(m.text("en"), "weekly schedule changed (Tuesday, Wednesday); backup 20261208-184012.json")
        nested = msg("act_schedule_not_written", error=msg("write_failed", zone="Kitchen", error=msg("timeout")))
        self.assertEqual(msg_from_json(msg_to_json(nested)), nested)

    def test_languages_have_the_same_keys(self):
        keys = set(messages.MESSAGES["en"])
        for language, texts in messages.MESSAGES.items():
            self.assertEqual(set(texts), keys, language)
            self.assertEqual(set(messages.DAY_NAMES[language]), set(messages.DAY_NAMES["en"]))

    def test_page_texts_match(self):
        """Every language file has the keys of en.json; the page uses only known keys."""
        files = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (STATIC / "i18n").glob("*.json")}
        self.assertIn("en", files)
        for language, texts in files.items():
            self.assertEqual(set(texts), set(files["en"]), language)
        html = (STATIC / "index.html").read_text(encoding="utf-8")
        script = (STATIC / "app.js").read_text(encoding="utf-8")
        used = set(re.findall(r'data-i18n(?:-html|-title)?="([^"]+)"', html))
        used |= set(re.findall(r'\bt\("([a-z0-9_.]+)"', script))
        self.assertEqual(used - set(files["en"]), set())


if __name__ == "__main__":
    unittest.main()
