"""Login errors in planner.evohome: tokens are forgotten, and the app waits."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evohome_planner"))

try:
    import evohomeasync2 as evo

    from planner.evohome import BACKOFF_MAX, BACKOFF_START, Evohome, EvohomeUnavailable
except ImportError:  # evohome-async not installed
    evo = None


async def fail(err):
    raise err


@unittest.skipIf(evo is None, "evohome-async not installed")
class LoginErrorTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data = Path(self._tmp.name)
        self.token_file = self.data / "token.json"
        self.token_file.write_text(json.dumps({"username": "user"}), encoding="utf-8")
        self.evohome = Evohome(None, "user", "secret", self.data)
        self.evohome._tokens._refresh_token = "old"  # a stored refresh token

    async def asyncTearDown(self):
        self._tmp.cleanup()

    async def test_login_error_forgets_tokens(self):
        err = evo.AuthenticationFailedError("refused", status=401)
        with self.assertRaises(EvohomeUnavailable) as caught:
            await self.evohome._call(fail(err))
        self.assertEqual(self.evohome._tokens._refresh_token, "")
        self.assertFalse(self.token_file.exists())
        self.assertIn("AuthenticationFailedError, HTTP 401", str(caught.exception))
        self.assertIsNotNone(self.evohome.blocked_until)
        self.assertEqual(self.evohome._backoff, BACKOFF_START * 2)  # waits longer next time

    async def test_waits_before_trying_again(self):
        with self.assertRaises(EvohomeUnavailable):
            await self.evohome._call(fail(evo.AuthenticationFailedError("refused")))

        async def ok():
            return "ok"

        request = ok()
        with self.assertRaises(EvohomeUnavailable):
            await self.evohome._call(request)  # still waiting: not sent
        request.close()

    async def test_bad_password_keeps_its_message(self):
        err = evo.BadUserCredentialsError("invalid_grant", status=400)
        with self.assertRaises(EvohomeUnavailable):
            await self.evohome._call(fail(err))
        self.assertEqual(self.evohome.error.key, "bad_credentials")
        self.assertTrue(self.token_file.exists())

    async def test_login_rate_limit_keeps_its_message(self):
        err = evo.AuthRateLimitExceededError("too many")
        with self.assertRaises(EvohomeUnavailable):
            await self.evohome._call(fail(err))
        self.assertEqual(self.evohome.error.key, "rate_limited")
        self.assertTrue(self.token_file.exists())
        self.assertLessEqual(self.evohome._backoff, BACKOFF_MAX)


if __name__ == "__main__":
    unittest.main()
