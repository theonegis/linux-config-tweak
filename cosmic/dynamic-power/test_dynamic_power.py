import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import dynamic_power as d


class PolicyTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.profile = "balanced"
        self.policy = d.Policy(self, self.root / "boost")

    def current(self):
        return self.profile

    def switch(self, expected, target):
        self.assertEqual(expected, self.profile)
        self.profile = target
        return True

    def repeat(self, count, load=0.7, ac=True, now=0):
        for _ in range(count):
            self.policy.sample(ac, load, now)

    def test_hysteresis(self):
        self.repeat(2)
        self.repeat(1, 0.3)
        self.repeat(2)
        self.assertEqual(self.profile, "balanced")
        self.repeat(1)
        self.assertEqual(self.profile, "performance")
        self.repeat(11, 0.1)
        self.repeat(1, 0.3)
        self.repeat(11, 0.1)
        self.assertEqual(self.profile, "performance")
        self.repeat(1, 0)
        self.assertEqual(self.profile, "balanced")

    def test_battery(self):
        self.repeat(3)
        self.repeat(1, ac=False)
        self.assertEqual(self.profile, "balanced")
        self.repeat(20, ac=False)
        self.assertEqual(self.profile, "balanced")

    def test_manual(self):
        self.repeat(3)
        self.profile = "balanced"
        self.repeat(10)
        self.assertEqual(self.profile, "balanced")
        self.repeat(3, now=301)
        self.assertEqual(self.profile, "performance")
        self.profile = "power-saver"
        self.repeat(10, now=1000)
        self.policy.release()
        self.assertEqual(self.profile, "power-saver")

    def test_manual_performance(self):
        self.profile = "performance"
        self.repeat(15, 0, ac=False)
        self.policy.release()
        self.assertEqual(self.profile, "performance")

    def test_cleanup(self):
        self.repeat(3)
        d.Policy(self, self.policy.marker).release()
        self.assertEqual(self.profile, "balanced")
        self.assertFalse(self.policy.marker.exists())

    def test_brightness(self):
        screen = self.root / "backlight" / "panel"
        screen.mkdir(parents=True)
        (screen / "max_brightness").write_text("552")
        (screen / "brightness").write_text("166")
        self.assertTrue(d.safe_brightness(self.root))
        (screen / "brightness").write_text("221")
        self.assertFalse(d.safe_brightness(self.root))

    def test_mains(self):
        self.assertFalse(d.on_ac(self.root))
        ac = self.root / "AC"
        ac.mkdir()
        (ac / "type").write_text("Mains")
        (ac / "online").write_text("0")
        self.assertFalse(d.on_ac(self.root))
        (ac / "online").write_text("1")
        self.assertTrue(d.on_ac(self.root))

    def test_ticks(self):
        self.assertEqual(d.utilization((100, 40), (200, 90)), .5)
        self.assertIsNone(d.utilization((100, 40), (99, 39)))

    def test_recheck_before_write(self):
        with patch("dynamic_power.dbus.SystemBus"), patch("dynamic_power.dbus.Interface"):
            profiles = d.Profiles()
        for state in [
            {"ActiveProfile": "power-saver"},
            {"ActiveProfile": "balanced", "ActiveProfileHolds": [1]},
            {"ActiveProfile": "balanced", "PerformanceInhibited": "lap"},
        ]:
            profiles.props.GetAll.return_value = state
            self.assertFalse(profiles.switch("balanced", "performance"))
        profiles.props.Set.assert_not_called()
