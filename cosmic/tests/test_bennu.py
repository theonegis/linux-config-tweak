from pathlib import Path
from subprocess import CalledProcessError
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

from dam import packages, performance, system


class TestBennu(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)

    def test_only_completed_package_change_schedules_bennu(self):
        packages.publish({'bennu':'installed\t0.6.2-1'}, 1, self.home)
        self.assertEqual(packages.publish({'bennu':'unpacked\t0.6.3-1'}, 2, self.home), [])
        self.assertEqual(packages.publish({'bennu':'installed\t0.6.3-1'}, 3, self.home), ['bennu'])
        self.assertEqual(packages.publish({'bennu':'installed\t0.6.3-1'}, 4, self.home), [])
        unit = 'cosmic-local-build@bennu'
        self.assertEqual(system.triggers('bennu'), [unit+'.timer', unit+'.path'])
        configs = dict(performance.configs())
        self.assertIn('/usr/bin/flock', configs[unit+'.service'])
        self.assertIn('OnUnitInactiveSec=6h', configs[unit+'.timer'])

    def task(self):
        from dam import bennu
        # Supply only external dependencies. File publication and launch decisions are real.
        self.version = '0.6.2-1'
        self.calls = []
        self.stock = self.home/'stock'
        self.stock.write_text('packaged build')
        self.stock.chmod(0o755)
        self.probe_result = 'fail'
        self.probes = []
        self.helper = self.home/'helpers'
        self.helper.mkdir()
        for name in ['bennu-confine','bennu-decoder','bennu-searchd']:
            path = self.helper/name
            path.touch(mode=0o755)
        def probe(binary):
            self.probes.append(binary)
            return self.probe_result
        for override in [
            mock.patch.object(bennu, 'STOCK', self.stock),
            mock.patch.object(bennu, 'probe', probe, create=True),
            mock.patch.object(bennu, 'HELPERS', self.helper),
            mock.patch.object(bennu, 'installed', lambda: self.version),
            mock.patch.object(bennu, 'build', self.compile),
        ]:
            override.start()
            self.addCleanup(override.stop)
        return bennu.Task(self.home)

    def compile(self, version, work, cache):
        self.calls.append(version)
        out = work/'app-ui'
        out.write_text(version)
        out.chmod(0o755)
        return out, 'a'*40

    def test_upgrade_then_skip_and_safely_disable(self):
        task = self.task()
        task.maintain()
        task.maintain()
        self.assertEqual(self.calls, ['0.6.2-1'])
        self.assertEqual(task.resolve().read_text(), '0.6.2-1')
        self.version = '0.7.0-2'
        self.assertEqual(task.resolve(), self.stock)
        task.maintain()
        self.assertEqual(task.resolve().read_text(), '0.7.0-2')
        self.assertEqual(self.calls, ['0.6.2-1','0.7.0-2'])
        (task.root/'disabled').touch()
        self.assertEqual(task.resolve(), self.stock)
        self.version = '0.7.1-1'
        task.maintain()
        self.assertEqual(len(self.calls), 2)

    def test_failed_build_or_mid_build_upgrade_never_publishes(self):
        task = self.task()
        task.maintain()
        old = task.resolve()
        record = task.ready.read_bytes()
        self.version = '0.6.3-1'
        with mock.patch('dam.bennu.build', side_effect=CalledProcessError(1, 'cargo')):
            with self.assertRaises(CalledProcessError):
                task.maintain()
        self.assertEqual(task.resolve(), self.stock)
        with mock.patch('dam.bennu.installed', side_effect=['0.6.3-1','0.6.4-1']):
            with self.assertRaises(ValueError):
                task.maintain()
        self.assertEqual(old.read_text(), '0.6.2-1')
        self.assertEqual(task.ready.read_bytes(), record)

    def test_invalid_receipt_and_modified_binary_fail_closed(self):
        task = self.task()
        task.maintain()
        binary = task.resolve()
        binary.write_text('invalid')
        self.assertEqual(task.resolve(), self.stock)
        task.maintain()
        self.assertEqual(task.resolve().read_text(), self.version)
        task.ready.write_text('[]')
        self.assertEqual(task.resolve(), self.stock)

    def test_missing_package_and_foreign_launcher(self):
        task = self.task()
        self.version = None
        task.maintain()
        self.assertFalse(self.calls)
        self.version = '0.6.3-1'
        launcher = self.home/'.local/bin/bennu'
        launcher.parent.mkdir(parents=True, exist_ok=True)
        launcher.write_text('mine')
        with self.assertRaises(ValueError):
            task.maintain()
        self.assertEqual(launcher.read_text(), 'mine')
        self.assertFalse(self.calls)

    def test_version_tag_does_not_guess_pre_releases(self):
        from dam.bennu import tag
        self.assertEqual(tag('0.6.2-1'), 'v0.6.2')
        self.assertEqual(tag('1:0.7.0-2ubuntu1'), 'v0.7.0')
        for invalid in ('0.6.4~rc1-1', 'latest', '0.7.0/other', '0.7.1-beta1'):
            with self.assertRaises(ValueError):
                tag(invalid)

    def test_skip_build_without_available_runtime_helpers(self):
        task = self.task()
        (self.helper/'bennu-confine').unlink()
        with self.assertRaises(ValueError):
            task.maintain()
        self.assertFalse(self.calls)
        self.assertFalse(task.ready.exists())

    def test_can_refresh_own_launcher_but_not_follow_external_bin_directory(self):
        task = self.task()
        external = self.home/'external'
        external.mkdir()
        task.exe.parent.parent.mkdir(parents=True,exist_ok=True)
        task.exe.parent.symlink_to(external)
        with self.assertRaises(ValueError):
            task.maintain()
        self.assertFalse(list(external.iterdir()))
        task.exe.parent.unlink()
        task.maintain()
        task.launcher.unlink()
        task.maintain()
        self.assertTrue(task.launcher.stat().st_mode & 0o100)
        self.assertEqual(len(self.calls), 1)

    def test_real_git_merge_preserves_upstream_context_but_rejects_conflicts(self):
        from dam import bennu
        import subprocess

        origin, new = self.home/'origin', self.home/'release'
        origin.mkdir()
        def git(*args):
            return subprocess.check_output(['git', '-c','user.name=Tester','-c','user.email=t@example.org',
                                            '-c','commit.gpgsign=false',*args],cwd=origin)
        git('init','-q')
        src = origin/'scan'
        src.write_text('a\nb\nc\nd\ne\nf\ng\n')
        git('add','scan')
        git('commit','-qm','base')
        reference = git('rev-parse','HEAD').decode().strip()
        patch = self.home/'fix.patch'
        src.write_text('a\nb\nc\npatched\ne\nf\ng\n')
        patch.write_bytes(git('diff'))
        with mock.patch.object(bennu, 'PATCH', patch), mock.patch.object(bennu,'BASE_COMMIT',reference):
            for conflict in (False,True):
                src.write_text('a\nupstream\nc\n'+('other' if conflict else 'd')+'\ne\nf\ng\n')
                git('commit','-qam','updated')
                checkout = new/str(conflict)
                git('clone','--quiet','--depth=1',origin.as_uri(),checkout)
                if conflict:
                    with self.assertRaises(CalledProcessError):
                        bennu.apply_patch(checkout)
                else:
                    bennu.apply_patch(checkout)
                    self.assertEqual((checkout/'scan').read_text(), 'a\nupstream\nc\npatched\ne\nf\ng\n')

    def test_repair_launcher_permissions_and_report_next_launch(self):
        task = self.task()
        task.maintain()
        task.launcher.chmod(0o600)
        task.maintain()
        self.assertTrue(task.launcher.stat().st_mode & 0o100)
        self.assertEqual(len(self.calls), 1)
        self.assertTrue(task.component()['valid'])
        self.version = '0.6.3-1'
        self.assertFalse(task.component()['valid'])
        self.assertEqual(task.resolve(), self.stock)

    def test_patch_change_invalidates_receipt_until_rebuilt(self):
        task = self.task()
        task.maintain()
        patch = self.home/'dot-hidden.patch'
        patch.write_text('new recipe')
        with mock.patch('dam.bennu.PATCH', patch):
            self.assertEqual(task.resolve(), self.stock)
            task.maintain()
            self.assertTrue(task.valid(self.version, full=True))
            self.assertEqual(len(self.calls), 2)

    def test_native_skips_build_and_rechecks_on_regression(self):
        task = self.task()
        task.maintain()
        previous = task.exe.read_bytes()
        self.version = '0.7.0-1'
        self.probe_result = 'pass'
        task.maintain()
        task.maintain()
        self.assertEqual(self.calls, ['0.6.2-1'])
        self.assertEqual(task.resolve(), self.stock)
        self.assertEqual(task.exe.read_bytes(), previous)
        self.assertEqual(self.probes, [self.stock, self.stock])
        self.assertTrue(task.component()['native'])
        self.assertEqual(task.component()['patches']['dot-hidden.patch']['decision'], 'tested')
        self.version = '0.7.1-1'
        self.probe_result = 'fail'
        task.maintain()
        self.assertFalse(task.component()['native'])
        self.assertEqual(task.resolve().read_text(), '0.7.1-1')

    def test_native_does_not_depend_on_old_helpers_or_local_binary(self):
        task = self.task()
        self.probe_result = 'pass'
        (self.helper/'bennu-confine').unlink()
        task.maintain()
        self.assertFalse(self.calls)
        self.assertTrue(task.component()['native'])
        self.assertTrue(task.component()['valid'])
        self.assertEqual(task.resolve(), self.stock)
        self.assertFalse(task.exe.exists())

    def test_unknown_does_not_disable_or_rebuild_a_working_patch(self):
        task = self.task()
        self.probe_result = 'unknown'
        task.maintain()
        task.maintain()
        self.assertEqual(self.calls, ['0.6.2-1'])
        self.assertEqual(task.resolve(), task.exe)
        self.assertFalse(task.component()['native'])
        self.probe_result = 'pass'
        task.maintain()
        self.assertEqual(task.resolve(), self.stock)
        self.assertTrue(task.component()['native'])

    def test_replaced_system_binary_invalidates_same_version_result(self):
        task = self.task()
        self.probe_result = 'pass'
        task.maintain()
        self.stock.write_text('replacement package')
        self.assertFalse(task.component()['native'])
        self.probe_result = 'fail'
        task.maintain()
        self.assertEqual(task.resolve(), task.exe)
        self.assertEqual(self.probes, [self.stock, self.stock])

    def test_failed_probe_is_cached_and_package_change_during_probe_is_rejected(self):
        task = self.task()
        task.maintain()
        task.maintain()
        self.assertEqual(self.probes, [self.stock])
        record = task.ready.read_bytes()
        self.probe_result = 'pass'
        with mock.patch('dam.bennu.installed', side_effect=['0.7.0-1','0.7.1-1']):
            with self.assertRaises(ValueError):
                task.maintain()
        self.assertEqual(task.ready.read_bytes(), record)
