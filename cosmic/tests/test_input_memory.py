import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[1] / 'maintenance/scripts/cosmic-input-memory/remember.py'
spec = importlib.util.spec_from_file_location('input_memory', path)
memory = importlib.util.module_from_spec(spec)
spec.loader.exec_module(memory)

WAYLAND = '  IC [a] program: frontend:wayland_v2 cap:72 focus:1'


class Controller:
    focus = WAYLAND
    current = 'wowtype'

    def DebugInfo(self, timeout):
        return self.focus

    def CurrentInputMethod(self, timeout):
        return self.current

    def SetCurrentIM(self, name, timeout):
        self.current = name


class TestMemory(unittest.TestCase):
    def setUp(self):
        self.m = memory.Memory()
        self.im = Controller()

    def select(self, app):
        self.m.change(app, '2', app)
        self.m.sync(self.im)

    def test_late_focus_and_missing_icon(self):
        self.im.focus = WAYLAND.replace('focus:1', 'focus:0')
        self.select('a')
        self.assertEqual(self.im.current, 'wowtype')
        self.im.focus = WAYLAND
        self.m.sync(self.im)
        self.assertEqual(self.im.current, 'keyboard-us')
        self.im.current = 'wowtype'
        self.m.sync(self.im)
        self.select('b')
        self.assertEqual(self.im.current, 'keyboard-us')
        self.select('a')
        self.assertEqual(self.im.current, 'wowtype')
        self.im.current = 'keyboard-us'
        self.m.sync(self.im)
        self.select('b')
        self.im.current = 'wowtype'
        self.m.sync(self.im)
        self.select('a')
        self.assertEqual(self.im.current, 'keyboard-us')

    def test_focus_loss_and_named_context(self):
        self.select('a')
        self.im.current = 'wowtype'
        self.m.sync(self.im)
        self.im.current = 'keyboard-us'
        self.im.focus = WAYLAND.replace('program:', 'program:qt')
        self.m.sync(self.im)
        self.assertEqual(self.im.current, 'keyboard-us')
        self.im.focus = WAYLAND
        self.m.sync(self.im)
        self.assertEqual(self.im.current, 'wowtype')

    def test_windows_share_state_until_last_closed(self):
        self.select('a')
        self.im.current = 'wowtype'
        self.m.sync(self.im)
        self.m.change('other', '1', 'a')
        self.m.change('a', '0', '-')
        self.select('b')
        self.m.change('other', '2', 'a')
        self.m.change('b', '1', 'b')
        self.m.sync(self.im)
        self.assertEqual(self.im.current, 'wowtype')
        self.m.change('other', '0', '-')
        self.select('a')
        self.assertEqual(self.im.current, 'keyboard-us')

    def test_no_stale_restore_after_rapid_switch(self):
        self.m.change('a', '2', 'a')
        self.m.change('b', '2', 'b')
        self.m.change('a', '1', 'a')
        self.m.sync(self.im)
        self.im.current = 'wowtype'
        self.m.sync(self.im)
        self.select('a')
        self.assertEqual(self.im.current, 'keyboard-us')
        self.select('b')
        self.assertEqual(self.im.current, 'wowtype')
