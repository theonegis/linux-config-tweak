import importlib.util
import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch


class GreeterBootTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / 'system/greeter.py'
        spec = importlib.util.spec_from_file_location('dam_appearance', path)
        self.guard = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.guard)
        self.enterContext(patch.dict(os.environ, TRIGGER_UNIT='dam-greeter.path'))
        self.time = self.enterContext(patch.object(self.guard.time, 'monotonic', return_value=9))
        self.run = self.enterContext(patch.object(subprocess, 'run'))

    def test_early_path_is_coalesced_only_with_running_timer(self):
        self.run.return_value.returncode = 0
        self.assertTrue(self.guard.covered_by_boot_timer())
        self.assertIn('dam-greeter.timer', self.run.call_args.args[0])
        self.run.return_value.returncode = 3
        self.assertFalse(self.guard.covered_by_boot_timer())
        for error in (OSError(), subprocess.TimeoutExpired('systemctl', 2)):
            self.run.side_effect = error
            self.assertFalse(self.guard.covered_by_boot_timer())

    def test_timer_manual_and_later_path_always_run(self):
        for trigger in ('dam-greeter.timer', ''):
            with patch.dict(os.environ, TRIGGER_UNIT=trigger):
                self.assertFalse(self.guard.covered_by_boot_timer())
        self.time.return_value = 45
        self.assertFalse(self.guard.covered_by_boot_timer())
        self.run.assert_not_called()
