import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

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
        self.assertNotIn('dam-greeter-fonts', g.LOCK.read_text())
        self.assertIn('dam-greeter-fonts', (g.DEST / 'cosmic-greeter').read_text())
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

    def test_legacy_entries_and_third_party_login(self):
        g = self.g
        g.apply(False)
        login = g.DEST / 'cosmic-greeter'
        old = g.launcher(g.DEST, legacy=True)
        g.LOCK.write_bytes(old)
        login.write_bytes(old + b'# privately modified\n')
        with self.assertRaises(ValueError):
            g.apply(False)
        self.assertEqual(g.LOCK.read_bytes(), old)
        login.write_bytes(old)
        g.apply(False)
        self.assertEqual(g.LOCK.read_bytes(), g.launcher(g.DEST))
        self.assertEqual(login.read_bytes(), g.launcher(g.DEST, login=True))
        home = g.DEST.parent
        entry = home / '.local/bin/cosmic-greeter'
        entry.parent.mkdir(parents=True)
        (home / '.local/lib').mkdir()
        directory = '"$HOME/.local/lib/dam-greeter-us"'
        entry.write_bytes(g.launcher(directory, local=True, legacy=True))
        with patch.dict(os.environ, HOME=str(home)):
            g.user_lock(False)
            self.assertEqual(entry.read_bytes(), g.launcher(directory, local=True))
            self.assertNotIn('dam-greeter-fonts', entry.read_text())
            g.user_lock(True)
            self.assertFalse(entry.exists())

    def test_checked_launcher_fallback(self):
        g = self.g
        g.apply(False)
        # Both exits here are test stubs. Never start a real greeter.
        custom = g.DEST / 'greeter-us'
        custom.write_text('#!/bin/sh\necho patched "$@"\n')
        stock = g.DEST / 'fallback'
        stock.write_text('#!/bin/sh\necho stock "$@"\n')
        stock.chmod(0o755)
        script = g.LOCK.read_text().replace('exec /usr/bin/cosmic-greeter ', f'exec {stock} ')
        manifest = g.DEST / 'checksums'
        valid = (''.join(g.digest(p, p.read_bytes()) for p in g.SYSTEM)
                 + g.digest('greeter-us', custom.read_bytes()))

        def run():
            return subprocess.check_output(['/bin/sh', '-c', script, 'check', 'arg'],
                                           text=True, stderr=subprocess.DEVNULL).strip()

        for malformed in ('', valid.splitlines()[0] + '\n', valid + 'extra', valid + '\n'):
            manifest.write_text(malformed)
            self.assertEqual(run(), 'stock arg')
        manifest.write_text(valid)
        self.assertEqual(run(), 'patched arg')
        for file in (*g.SYSTEM, custom):
            data = file.read_bytes()
            file.write_bytes(data + b'\n')
            self.assertEqual(run(), 'stock arg')
            file.unlink()
            self.assertEqual(run(), 'stock arg')
            file.write_bytes(data)
            file.chmod(0o755)
        self.assertEqual(run(), 'patched arg')
        # Even correct stdout must not hide an unsuccessful hash process.
        checker = g.DEST / 'fail-after-print'
        checker.write_text('#!/bin/sh\n/usr/bin/sha256sum "$@"\nexit 1\n')
        checker.chmod(0o755)
        original = script
        for target in (str(g.SYSTEM[0]), 'greeter-us'):
            script = original.replace(f'/usr/bin/sha256sum {target}', f'{checker} {target}')
            self.assertEqual(run(), 'stock arg')

    def test_native_label_no_executable_and_revert(self):
        g = self.g
        old = g.check_build(g.OUT)
        g.prepare(g.DEST)
        marker = b'native\n'
        sums = old[2].decode().splitlines(keepends=True)
        sums[-1] = g.digest('greeter-us',marker)
        g.publish(g.OUT, (marker,old[1],''.join(sums).encode()))
        g.publish(g.DEST, g.check_build(g.OUT))
        self.assertTrue(g.current())
        self.assertFalse((g.DEST/'greeter-us').stat().st_mode & 0o111)
        g.publish(g.DEST,old)
        self.assertTrue(g.current())
        self.assertTrue((g.DEST/'greeter-us').stat().st_mode & 0o111)

    def test_upgrade_only_changes_maintenance_scripts(self):
        g=self.g
        g.apply(False)
        before={p:p.read_bytes() for p in (g.CONFIG,g.LOCK,g.DEST/'greeter-us',g.DEST/'inputs')}
        (g.DEST/'build').write_text('custom')
        with self.assertRaises(ValueError):
            g.upgrade_probe()
        (g.DEST/'build').write_bytes((g.BASE/'build').read_bytes())
        g.upgrade_probe()
        self.assertEqual((g.DEST/'build').read_bytes(),(g.BASE/'build').read_bytes())
        self.assertTrue(all(path.read_bytes()==data for path,data in before.items()))
        g.systemctl.assert_called_with('start','--no-block',g.SERVICE)
        (g.DEST/'layout.patch').write_text('custom')
        with self.assertRaises(ValueError):
            g.upgrade_probe()
