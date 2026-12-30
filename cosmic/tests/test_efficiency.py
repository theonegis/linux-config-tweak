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

    def test_unrelated_does_not_wake_policies(self):
        d = {'cosmic-comp':'installed\t1','fcitx5':'installed\t1'}
        packages.publish(d, 1, self.root)
        old = {p.name:p.read_bytes() for p in self.root.iterdir()}
        packages.publish(dict(d,unrelated='installed\t1'), 2, self.root)
        self.assertEqual(old, {p.name:p.read_bytes() for p in self.root.iterdir()})
        d['fcitx5']='installed\t2'
        packages.publish(d,3,self.root)
        changed={p.name for p in self.root.iterdir() if old.get(p.name)!=p.read_bytes()}
        self.assertTrue({'fcitx','terminal'}<=changed)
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
        self.assertEqual(len(performance.BUILD),13)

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
