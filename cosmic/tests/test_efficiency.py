import json
import tempfile
from pathlib import Path
from unittest import TestCase, mock

from dam import packages, performance, system


class TestEfficiency(TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)

    def test_refresh_only_loads_visible_page(self):
        from dam.ui import Screen
        manager=mock.Mock()
        with mock.patch.object(system,'check') as check, \
             mock.patch.object(system,'status') as status, \
             mock.patch.object(system.audit,'inspect',return_value=[]) as inspect:
            screen=Screen(None,manager)
            check.assert_called_once_with(manager)
            status.assert_not_called()
            screen.key('2',None)
            self.assertEqual(manager.discover.call_count,2)
            screen.key('3',None)
            status.assert_called_once_with({key:[] for key in system.policy.P2})
            self.assertEqual(inspect.call_count,len(system.policy.P2))
            screen.key('4',None)
            self.assertEqual(manager.discover.call_count,2)
            self.assertEqual(manager.reload.call_count,4)
            check.assert_called_once()
            status.assert_called_once()

    def test_independent_path_and_timer_selection(self):
        from dam import dispatch
        units = ('  dam-policy@theme.timer loaded active waiting\n'
                 'dam-policy@fonts.path\tloaded active waiting\n'
                 'dam-scan.path loaded active waiting\n')
        with mock.patch.object(performance,'ctl',return_value=units):
            self.assertEqual(dispatch.enabled('theme'), {'fonts'})
            self.assertEqual(performance.active_timers('theme'), {'theme'})
            self.assertEqual(dispatch.enabled('scan'), {'scan'})

    def test_unrelated_does_not_wake_policies(self):
        d = {'cosmic-comp':'installed\t1','fcitx5':'installed\t1'}
        packages.publish(d, 1, self.root)
        old = {p.name:p.read_bytes() for p in self.root.iterdir()}
        packages.publish(dict(d,unrelated='installed\t1'), 2, self.root)
        self.assertEqual(old, {p.name:p.read_bytes() for p in self.root.iterdir()})
        d['fcitx5']='installed\t2'
        packages.publish(d,3,self.root)
        changed={p.name for p in self.root.iterdir() if old.get(p.name)!=p.read_bytes()}
        self.assertTrue({'fcitx','terminal','fcitx-tray','fcitx-wps'}<=changed)
        self.assertFalse(changed & {'flatpak','fonts','cursor','icons','mirrors','session'})

    def test_reinstall(self):
        info=self.root/'info'
        info.mkdir()
        with mock.patch.object(packages,'INFO',info):
            d={'cosmic-comp':'installed\t1'}
            packages.publish(d, 1, self.root)
            (info/'cosmic-comp.list').write_text('x')
            self.assertEqual(set(packages.publish(d,2,self.root)),{'comp','drag','terminal'})

    def test_watcher_only(self):
        for k in ('shortcuts','dwt'):
            self.assertEqual(system.triggers(k),['dam-'+k+'.path'])
        self.assertEqual(len(performance.BUILD),14)
        self.assertIn('cosmic-local-build@fcitx-tray', performance.BUILD)
        self.assertIn('cosmic-local-build@privacy', performance.BUILD)

    def test_stamp_reuses_same_read_and_not_replacement(self):
        from dam.shared import Digest
        p=self.root/'file'
        p.write_bytes(b'ab')
        d=Digest()
        with mock.patch('hashlib.file_digest',wraps=__import__('hashlib').file_digest) as digest:
            old=d(p)
            self.assertEqual(old,d(p))
            self.assertEqual(digest.call_count,1)
            other=self.root/'swap'
            other.write_bytes(b'cd')
            other.replace(p)
            self.assertNotEqual(old,d(p))
            self.assertEqual(digest.call_count,2)

    def test_group_dispatch_only_enabled_changed_inputs(self):
        from dam import dispatch as d
        with mock.patch.object(d.health,'STATE',self.root), mock.patch.object(
                d,'inputs',return_value={'session':'a','fcitx':'b','cursor':'c'}), mock.patch.object(
                d.time,'sleep'), mock.patch.object(performance,'ctl',return_value=(
                'dam-policy@fcitx.path loaded active running\n'
                'dam-policy@session.path loaded active waiting')), mock.patch('dam.policy.maintain') as run:
            d.remember('session','a')
            d.dispatch('session')
            d.dispatch('session')
            run.assert_called_once_with('fcitx')
            self.assertFalse((self.root/'events/cursor').exists())

    def test_scan_burst_change_during_scan_followup_and_no_replay(self):
        from dam import dispatch as d
        state={'scan':'first'}
        scans=[]
        def quiet(_):
            if state['scan']=='first':
                state['scan']='second'
        def scan(*args):
            self.assertEqual(args,('start','dam-scan.service'))
            scans.append(state['scan'])
            state['scan']='last'
        with mock.patch.object(d.health,'STATE',self.root), mock.patch.object(
                d,'inputs',side_effect=lambda g:dict(state)), mock.patch.object(
                d.time,'sleep',side_effect=quiet), mock.patch.object(d,'installing',return_value=False), \
                mock.patch.object(d,'enabled',return_value={'scan'}), mock.patch.object(
                performance,'ctl',side_effect=scan):
            d.dispatch('scan')
            d.dispatch('scan')
            self.assertEqual(scans,['second','last'])

    def test_batch_timer_and_path_coalesce_per_policy(self):
        from dam import dispatch as d
        state = {'fonts':'a', 'theme':'b'}
        with mock.patch.object(d.health,'STATE',self.root), \
                mock.patch.object(d,'inputs',side_effect=lambda _: dict(state)), \
                mock.patch.object(d.time,'sleep'), mock.patch.object(d.time,'time',return_value=1000) as now, \
                mock.patch.object(d,'enabled',return_value={'fonts'}), \
                mock.patch.object(performance,'active_timers',return_value=set(state)) as active, \
                mock.patch('dam.policy.maintain') as run:
            d.remember('theme','b')  # Seeding is not a successful check.
            d.dispatch('theme')
            d.dispatch('theme', periodic=True)
            self.assertEqual(run.call_args_list,[mock.call('fonts'), mock.call('theme')])
            run.reset_mock()
            state.update(fonts='new',theme='paused')
            active.return_value={'fonts'}
            d.dispatch('theme', periodic=True)
            d.dispatch('theme')
            run.assert_called_once_with('fonts')
            self.assertEqual((self.root/'events/theme').read_text(),'b')
            now.return_value += 120
            d.dispatch('theme', periodic=True)
            self.assertEqual(run.call_count,2)

    def test_batch_rechecks_after_failure_and_concurrent_edit(self):
        from dam import dispatch as d
        state = {'fonts':'a','theme':'b'}
        def edit(key):
            state[key] = 'edited'
        with mock.patch.object(d.health,'STATE',self.root), \
                mock.patch.object(d,'inputs',side_effect=lambda _: dict(state)), \
                mock.patch.object(d.time,'sleep'), mock.patch.object(d,'enabled',return_value={'fonts'}), \
                mock.patch.object(performance,'active_timers',return_value={'fonts'}), \
                mock.patch('dam.policy.maintain',side_effect=ValueError('retry')) as run:
            with self.assertRaises(ValueError):
                d.dispatch('theme', periodic=True)
            self.assertFalse((self.root/'events/fonts').exists())
            run.side_effect=edit
            d.dispatch('theme', periodic=True)
            d.dispatch('theme')
            self.assertEqual(run.call_count,3)
            self.assertEqual((self.root/'events/fonts').read_text(),'edited')

    def test_timer_survives_missing_path_unit(self):
        from dam import dispatch as d
        with mock.patch.object(d.health,'STATE',self.root), mock.patch.object(performance,'UNITS',self.root), \
                mock.patch.object(performance,'active_timers',return_value={'fonts'}), \
                mock.patch('dam.policy.maintain') as run:
            d.dispatch('theme',periodic=True)
            run.assert_called_once_with('fonts')

    def test_failed_scan_not_marked_complete(self):
        from dam import dispatch as d
        with mock.patch.object(d.health,'STATE',self.root), mock.patch.object(
                d,'inputs',return_value={'scan':'x'}), mock.patch.object(d.time,'sleep'), \
                mock.patch.object(d,'installing',return_value=False),mock.patch.object(
                d,'enabled',return_value={'scan'}), mock.patch.object(performance,'ctl',side_effect=ValueError):
            with self.assertRaises(ValueError):
                d.dispatch('scan')
            self.assertFalse((self.root/'events/scan').exists())

    def test_desktop_inplace_update_and_removal(self):
        from dam import dispatch as d
        watch=self.root/'dam-scan.path'
        apps=self.root/'applications'
        apps.mkdir()
        watch.write_text('PathChanged='+str(apps)+'\n')
        with mock.patch.object(performance,'UNITS',self.root):
            file=apps/'example.desktop'
            file.write_text('v1')
            a=d.inputs('scan')
            file.write_text('v2 with new icon')
            b=d.inputs('scan')
            self.assertNotEqual(a,b)
            file.unlink()
            self.assertNotEqual(b,d.inputs('scan'))

    def test_symlink_and_target_are_both_watched(self):
        from dam import dispatch as d
        target=self.root/'real'
        link=self.root/'launcher.desktop'
        target.write_text('1')
        link.symlink_to(target)
        original=d.metadata(link)
        target.write_text('two')
        edited=d.metadata(link)
        self.assertEqual(original[0],edited[0])
        self.assertNotEqual(original[1],edited[1])
        other=self.root/'replacement'
        other.symlink_to(target)
        other.replace(link)
        self.assertNotEqual(edited,d.metadata(link))

    def test_report_archive_once_and_late_result(self):
        from dam import dispatch as d
        pending=self.root/'report.pending'
        archive=self.root/'archive.pending'
        pending.touch()
        archive.touch()
        with mock.patch.object(d.health,'STATE',self.root), mock.patch.object(
                d.time,'sleep'),mock.patch.object(d.health,'report',side_effect=lambda periodic:pending.touch()) as r:
            d.pending_report()
            r.assert_called_once_with(periodic=True)
            self.assertTrue(pending.exists())
            self.assertFalse(archive.exists())
            r.side_effect=None
            d.pending_report()
            r.assert_called_with(periodic=False)
            self.assertFalse(pending.exists())

    def test_field_merge_idempotent_respects_pause(self):
        from dam import fcitx_config as f
        folder=self.root/'.config/systemd/user/default.target.wants'
        folder.mkdir(parents=True)
        data=b'[Hotkey]\n[Hotkey/TriggerKeys]\n0=Control+Shift_L\n[Behavior]\nActiveByDefault=True\nOther=foo\n'
        self.assertNotIn(b'Control+space',f.merged(self.root,data,'fcitx'))
        self.assertNotIn(b'ShareInputState',f.merged(self.root,data,'caps'))
        for name in ('dam-caps','dam-policy@fcitx'):
            (folder/(name+'.path')).symlink_to('../'+name+'.path')
        fixed=f.merged(self.root,data,'caps')
        self.assertEqual(fixed,f.merged(self.root,data,'fcitx'))
        self.assertEqual(fixed,f.merged(self.root,fixed,'caps'))
        for field in [b'Other=foo',b'Control+space',b'Control+Shift_L',b'ShareInputState=Program',b'ActiveByDefault=False']:
            self.assertIn(field,fixed)

    def test_icon_restore_only_missing(self):
        from dam.icon_resources import restore
        for name in ('Colloid','Colloid-Light','Colloid-Dark'):
            saved=self.root/'.local/state/desktop-appearance-manager/resources'/name
            dest=self.root/'.local/share/icons'/name
            for folder in (saved,dest):
                folder.mkdir(parents=True)
                (folder/'index.theme').write_text(folder.name)
            (saved/'test.svg').write_text('stock')
            if name!='Colloid-Light':
                (dest/'test.svg').write_text('local')
        self.assertEqual([p.name for p in restore(self.root)],['Colloid-Light'])
        self.assertEqual(list(restore(self.root)),[])
        self.assertEqual((dest/'test.svg').read_text(),'local')

    def test_timer_skips_only_recent_success(self):
        from dam import dispatch as d
        with mock.patch.object(d.health,'STATE',self.root), mock.patch.object(
                d,'inputs',return_value={'scan':'x'}), mock.patch.object(d.time,'sleep'), \
                mock.patch.object(d,'installing',return_value=False),mock.patch.object(
                d,'enabled',return_value={'scan'}), mock.patch.object(performance,'ctl') as scan:
            d.dispatch('scan')
            d.dispatch('catchup')
            scan.assert_called_once()
            with mock.patch.object(d.time,'time',return_value=d.time.time()+3600):
                d.dispatch('catchup')
            self.assertEqual(scan.call_count,2)

    def test_unchanged_periodic_check_and_failure_recovery(self):
        from dam import dispatch as d
        marker=self.root/'report.pending'
        with mock.patch.object(d.health,'STATE',self.root),mock.patch.object(
                d,'metadata',return_value=None):
            d.finish_policy('terminal','success')
            marker.unlink()
            d.finish_policy('terminal','success')
            self.assertFalse(marker.exists())
            d.finish_policy('terminal','exit-code')
            marker.unlink()
            d.finish_policy('terminal','success')
            self.assertTrue(marker.exists())
