"""Every log line of the app has a Dutch text in the log card (evohome-cards).

The card translates the activity itself; a key it does not know shows in
English. Runs only when the evohome-cards repository sits next to this one.
"""

from __future__ import annotations

from pathlib import Path
import re
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evohome_planner"))

from planner.messages import MESSAGES  # noqa: E402

CARD = Path(__file__).resolve().parents[2] / "evohome-cards" / "evohome-cards.js"


@unittest.skipUnless(CARD.exists(), "evohome-cards not next to this repository")
class CardTextsTest(unittest.TestCase):
    def test_every_activity_key_in_card(self):
        card = CARD.read_text(encoding="utf-8")
        known = set(re.findall(r"^\s*(act_\w+):", card, re.MULTILINE))
        missing = sorted(key for key in MESSAGES["nl"] if key.startswith("act_") and key not in known)
        self.assertEqual(missing, [], "add these to TEXT.nl.activity in evohome-cards.js")

    def test_same_dutch_text(self):
        card = CARD.read_text(encoding="utf-8")
        for key, text in re.findall(r'^\s*(act_\w+):\s*"([^"]*)"', card, re.MULTILINE):
            with self.subTest(key=key):
                self.assertEqual(text, MESSAGES["nl"].get(key))


if __name__ == "__main__":
    unittest.main()
