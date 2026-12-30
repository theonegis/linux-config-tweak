from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

from dam import fcitx_modules as tray, packages, performance, system

WRAPPER = Path(__file__).resolve().parents[2]/'wps-office/ime/fcitx5-wps'


class TrayTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.task = tray.Task(self.home, 'fcitx-tray')
        self.task.root.mkdir(parents=True)
        self.task.wrapper.parent.mkdir(parents=True)
        # Run the real launch decision without starting an input method.
        self.task.wrapper.write_text(WRAPPER.read_text().replace(
            'exec /usr/bin/fcitx5 "$@"', 'echo "$FCITX_ADDON_DIRS"'))
        self.task.wrapper.chmod(0o755)
        (self.home/'dpkg-query').write_text('#!/bin/sh\necho "installed $VERSION"\n')
        (self.home/'dpkg-query').chmod(0o755)
        for name in self.task.addon.assets:
            (self.task.root/name).write_text('recipe')
        self.version = '5.1.19-1'
        for target, kwargs in [
            ('dam.fcitx_modules.installed', dict(side_effect=self.versions)),
            ('dam.fcitx_modules.packages.installing', dict(return_value=False)),
        ]:
            patch = mock.patch(target, **kwargs)
            patch.start()
            self.addCleanup(patch.stop)
        build = mock.patch.object(tray, 'build', return_value=b'release')
        self.build = build.start()
        self.addCleanup(build.stop)

    def versions(self, key):
        return {n.split(':')[0]:[self.version, self.version] for n in packages.INPUTS[key]}

    def launcher(self):
        return subprocess.check_output([self.task.wrapper], text=True, env={
            'VERSION':self.version, 'HOME':str(self.home),
            'PATH':str(self.home)+':/usr/bin:/bin'}).strip().split(':')

    def test_only_installed_versions_trigger_build(self):
        rows = {'fcitx5-modules:amd64':'installed\t5.1.19-1'}
        packages.publish(rows, 1, self.home)
        rows['fcitx5-modules:amd64'] = 'unpacked\t5.1.20-1'
        self.assertEqual(packages.publish(rows, 2, self.home), [])
        rows['fcitx5-modules:amd64'] = 'installed\t5.1.20-1'
        self.assertEqual(packages.publish(rows, 3, self.home), ['fcitx-tray', 'fcitx-wps'])
        self.assertEqual(packages.publish(rows, 4, self.home), [])
        unit = 'cosmic-local-build@fcitx-tray'
        self.assertEqual(system.triggers('fcitx-tray'), [unit+'.timer', unit+'.path'])
        config = dict(performance.configs())
        self.assertIn('flock', config[unit+'.service'])
        self.assertIn('OnUnitInactiveSec=6h', config[unit+'.timer'])

    def test_upgrade_independent_of_wps_and_no_redundant_build(self):
        (self.task.wrapper.parent/'libclassicui.so').write_bytes(b'wps')
        self.task.maintain()
        self.task.maintain()
        self.build.assert_called_once()
        self.assertNotIn(str(self.task.wrapper.parent), self.launcher())
        self.assertTrue(self.task.component()['valid'])
        self.version = '1:5.1.20-2'
        self.assertFalse(self.task.component()['valid'])
        self.assertEqual(self.launcher(), [''])
        self.task.maintain()
        self.assertEqual(self.build.call_count, 2)
        self.assertEqual(self.launcher()[0], str(self.task.path(self.version).parent))
        self.assertNotIn(str(self.task.wrapper.parent), self.launcher())
        self.assertEqual((self.task.wrapper.parent/'libclassicui.so').read_bytes(), b'wps')

    def test_wps_and_tray_load_independently(self):
        wps = tray.Task(self.home, 'fcitx-wps')
        for name in wps.addon.assets:
            (wps.root/name).write_text('recipe')
        for task in (self.task, wps):
            task.maintain()
            task.maintain()
            self.assertIn(str(task.path(self.version).parent), self.launcher())
        self.assertEqual(self.build.call_count, 2)
        wps.path(self.version).write_bytes(b'bad')
        self.assertFalse(wps.component()['valid'])
        self.assertEqual(self.launcher()[0], str(self.task.path(self.version).parent))
        self.version = '1:5.1.20-2'
        self.assertEqual(self.launcher(), [''])
        wps.maintain()
        self.assertEqual(self.launcher()[0], str(wps.path(self.version).parent))
        self.assertTrue(wps.component()['valid'])

    def test_corruption_and_recipe_change(self):
        self.task.maintain()
        self.task.path(self.version).write_bytes(b'bad')
        self.assertEqual(self.launcher(), [''])
        self.task.maintain()
        (self.task.root/'tray.patch').write_text('changed')
        self.task.maintain()
        self.assertEqual(self.build.call_count, 3)
        self.assertTrue(self.task.component()['valid'])

    def test_failure_and_package_race_leave_previous_artifact_intact(self):
        self.task.maintain()
        previous = self.task.path(self.version)
        self.version = '5.1.20-1'
        self.build.side_effect = subprocess.CalledProcessError(1, 'patch')
        with self.assertRaises(subprocess.CalledProcessError):
            self.task.maintain()
        self.assertEqual(self.launcher(), [''])
        target = self.task.path(self.version)
        def upgrade(*args):
            self.version = '5.1.21-1'
            return b'stale'
        self.build.side_effect = upgrade
        with self.assertRaises(ValueError):
            self.task.maintain()
        self.assertFalse(target.exists())
        self.assertEqual(previous.read_bytes(), b'release')

    def test_custom_module_is_preserved(self):
        legacy = self.task.wrapper.parent/self.task.addon.module
        legacy.write_bytes(b'custom')
        with self.assertRaises(ValueError):
            self.task.maintain()
        self.build.assert_not_called()
        self.assertEqual(legacy.read_bytes(), b'custom')
