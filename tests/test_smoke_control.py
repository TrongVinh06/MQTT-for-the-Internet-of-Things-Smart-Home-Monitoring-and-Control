"""Local tests for simulated smoke and sprinkler state transitions."""

import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from smart_home.controller import HomeController
import json


class SmokeControlTests(unittest.TestCase):
    def setUp(self):
        self.controller = HomeController.__new__(HomeController)
        self.controller.lock = threading.RLock()
        self.controller.smoke_rooms = set()
        self.controller.command = Mock()
        self.controller.on_fire = Mock()

    def send_smoke(self, room, detected):
        message = SimpleNamespace(
            topic=f"home/{room}/sensors/smoke",
            payload=json.dumps({"detected": detected}).encode(),
            retain=False,
        )
        self.controller.on_message(None, None, message)

    def test_sprinkler_stays_on_until_all_rooms_clear(self):
        self.send_smoke("living-room", True)
        self.send_smoke("bedroom", True)
        self.send_smoke("living-room", False)
        self.assertEqual(self.controller.command.call_count, 1)
        self.assertTrue(self.controller.command.call_args.args[1]["on"])
        self.send_smoke("bedroom", False)
        self.assertEqual(self.controller.command.call_count, 2)
        self.assertFalse(self.controller.command.call_args.args[1]["on"])

    def test_duplicate_signal_does_not_repeat_alert(self):
        self.send_smoke("living-room", True)
        self.send_smoke("living-room", True)
        self.controller.on_fire.assert_called_once()
        self.controller.command.assert_called_once()


if __name__ == "__main__":
    unittest.main()
