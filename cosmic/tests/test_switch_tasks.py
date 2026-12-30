import unittest
from unittest.mock import patch

from dam import system


class SwitchTasks(unittest.TestCase):
    def test_independent_units(self):
        self.assertEqual(system.triggers('drag'), [
            'cosmic-local-build@drag.timer', 'cosmic-local-build@drag.path'])
        for key, unit in [('window', 'dam-window.service'), ('switcher', 'cosmic-switcher.service'),
                          ('grid', 'cosmic-app-grid.service'), ('light', 'cosmic-search-light.service')]:
            self.assertEqual(system.triggers(key), [unit])
            with patch.object(system.subprocess, 'run') as run:
                run.return_value.returncode = 0
                system.control('run', key)
                self.assertEqual(run.call_args.args[0],
                                 ['systemctl', '--user', 'start', '--no-block', unit])

    def test_switcher_optional(self):
        units = 'Id=dam-window.service\nLoadState=loaded\nActiveState=active'
        with patch.object(system, 'output', return_value=units):
            rows = system.status()
        self.assertEqual(rows['switcher'], '未安装')
        self.assertEqual(rows['window'], '已启用')
