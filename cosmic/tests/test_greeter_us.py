import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from dam import system

SCRIPT = Path(__file__).resolve().parents[1] / 'system/greeter-us/install.py'
STOCK = '[default_session]\ncommand = "cosmic-greeter-start"\nuser = "cosmic-greeter"\n'


class TestGreeterUS(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('greeter_us', SCRIPT)
        g = self.g = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(g)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        g.DEST = root / 'install'
        g.OUT = root / 'out'
        g.UNITS = root / 'units'
        g.CONFIG = root / 'greetd.toml'
        g.LOCK = root / 'cosmic-greeter'
        g.CONFIG.write_text(STOCK)
        g.OUT.mkdir()
        g.UNITS.mkdir()
        g.systemctl = Mock()
        g.SYSTEM = (root / 'bin', root / 'start')
        for p in g.SYSTEM:
            p.write_bytes(b'stock')
        g.subprocess = Mock()
        g.subprocess.check_output.return_value = '1.0'
        sums = ''.join(g.digest(p, p.read_bytes()) for p in g.SYSTEM)
        recipe = ''.join(g.digest(name, (g.BASE / name).read_bytes()) for name in ('layout.patch', 'build'))
        binary = b'\x7fELFmock'
        g.publish(g.OUT, (binary, ('1.0\n' + sums + recipe).encode(),
                          (sums + g.digest('greeter-us', binary)).encode()))

    def test_enable_update_restore(self):
        g = self.g
        g.apply(False)
        g.apply(False)
        self.assertIn(g.COMMAND, g.CONFIG.read_text())
        self.assertEqual((g.DEST / 'before.toml').read_text(), STOCK)
        self.assertTrue(g.current())
        self.assertEqual(g.LOCK.read_bytes(), (g.DEST / 'cosmic-greeter').read_bytes())
        g.systemctl.assert_called_with('enable', '--now', *g.TRIGGERS)
        self.assertIn('greeter-us', system.ROOT_TASKS)
        self.assertEqual(system.triggers('greeter-us'), list(reversed(g.TRIGGERS)))
        g.SYSTEM[0].write_bytes(b'upgrade')
        self.assertFalse(g.current())
        with self.assertRaises(ValueError):
            g.check_build(g.OUT)
        g.apply(True)
        self.assertEqual(g.CONFIG.read_text(), STOCK)
        self.assertFalse(g.LOCK.exists())
        g.systemctl.assert_any_call('disable', '--now', *g.TRIGGERS)

    def test_reject_symlink_or_stale_build(self):
        g = self.g
        path = g.OUT / 'greeter-us'
        path.rename(g.OUT / 'other')
        path.symlink_to('other')
        with self.assertRaises(OSError):
            g.check_build(g.OUT)
        path.unlink()
        path.write_bytes(b'\x7fELFbroken')
        with self.assertRaises(ValueError):
            g.check_build(g.OUT)
        self.assertFalse(g.DEST.exists())

    def test_leave_unrelated_launchers_alone(self):
        g = self.g
        g.LOCK.write_text('# local')
        with self.assertRaises(ValueError):
            g.apply(False)
        self.assertEqual(g.CONFIG.read_text(), STOCK)
        self.assertEqual(g.LOCK.read_text(), '# local')
        with self.assertRaises(ValueError):
            g.change_command(STOCK.replace(g.STOCK, 'custom'), g.STOCK, g.COMMAND)
