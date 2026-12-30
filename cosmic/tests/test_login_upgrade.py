"""Run the existing-installation upgrade against a disposable tree only."""
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parents[1] / 'system/greeter-us'


class TestLoginUpgrade(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('upgrade', HERE / 'optimize.py')
        m = self.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        work = self.enterContext(tempfile.TemporaryDirectory())
        root = Path(work)
        m.ADMIN = os.geteuid()
        m.GUARD = root / 'greeter.py'
        m.BACKUP = root / 'backup'
        m.fonts.DEST = root / 'font-profile'
        m.fonts.trusted = Mock()
        m.fonts.check_sources = Mock()
        m.fonts.preflight = Mock()
        g = m.greeter
        g.SYSTEM = root / 'stock', root / 'start'
        for f in g.SYSTEM:
            f.write_bytes(b'stock')
        g.subprocess = Mock()
        g.subprocess.check_output.return_value = '1.0'
        g.CONFIG = root / 'greeter.toml'
        g.CONFIG.write_text(f'[default_session]\nuser="cosmic-greeter"\ncommand="{g.COMMAND}"\n')
        g.LOCK = root / 'cosmic-greeter'
        g.OUT = root / 'out'
        g.DEST = root / 'installed'
        g.OUT.mkdir()
        g.DEST.mkdir()
        for p in (g.LOCK, g.DEST / 'cosmic-greeter'):
            g.write(p, g.launcher(g.DEST, legacy=True), 0o755)
        sums = ''.join(g.digest(p, p.read_bytes()) for p in g.SYSTEM)
        recipe = ''.join(g.digest(n, (HERE / n).read_bytes()) for n in ('layout.patch', 'build'))
        for folder, binary in [(g.DEST, b'\x7fELForiginal'), (g.OUT, b'\x7fELFfast')]:
            g.publish(folder, (binary, ('1.0\n' + sums + recipe).encode(),
                               (sums + g.digest('greeter-us', binary)).encode()))
        for name in ('layout.patch', 'build', 'install.py'):
            g.write(g.DEST / name, (HERE / name).read_bytes(), 0o644)
        g.write(m.GUARD, (HERE.parent / 'greeter.py').read_bytes(), 0o644)
        self.old = m.snapshot()

    def test_round_trip(self):
        m = self.m
        cfg = m.greeter.CONFIG.read_bytes()
        m.main('--check')
        self.assertFalse(m.BACKUP.exists())
        m.install()
        m.install()
        m.main('verify')
        self.assertTrue(m.greeter.current())
        self.assertEqual(cfg, m.greeter.CONFIG.read_bytes())
        self.assertIn(b'select.sh', (m.greeter.DEST / 'cosmic-greeter').read_bytes())
        self.assertNotIn(b'select.sh', m.greeter.LOCK.read_bytes())
        m.rollback()
        self.assertEqual(self.old, m.snapshot())
        self.assertFalse(m.fonts.DEST.exists())

    def test_failed_verification_restores_previous_files(self):
        m = self.m
        with patch.object(m.greeter, 'current', return_value=False), self.assertRaises(ValueError):
            m.install()
        self.assertEqual(self.old, m.snapshot())
        self.assertFalse(m.fonts.DEST.exists())

    def test_keep_local_changes(self):
        m = self.m
        m.GUARD.write_text('# edited')
        with self.assertRaises(ValueError):
            m.install()
        self.assertFalse(m.BACKUP.exists())
        self.assertEqual(m.GUARD.read_text(), '# edited')

    def test_newer_package_prevents_rollback(self):
        m = self.m
        m.install()
        m.greeter.LOCK.write_text('# upgraded')
        with self.assertRaises(ValueError):
            m.rollback()
        self.assertEqual(m.greeter.LOCK.read_text(), '# upgraded')
