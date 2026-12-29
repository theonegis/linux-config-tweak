from unittest import TestCase, mock
from pathlib import Path
import sqlite3
import tempfile
from dam import performance as p

class TestPerf(TestCase):
    def test_cost_controls(self):
        for command in p.BUILD.values():
            text=p.build_options(command,'/mnt/test.lock','1 2 3')
            self.assertIn('ExecStart=/usr/bin/flock --no-fork /mnt/test.lock '+command+'\n',text)
            self.assertIn('CPUQuota=250%',text)
            self.assertIn('IOSchedulingClass=idle',text)
    def test_batches(self):
        with mock.patch.object(p,'ctl',return_value='dam-policy@fonts.timer loaded active waiting\n'),mock.patch('dam.policy.maintain') as fn:
            p.run_batch('theme')
            fn.assert_called_once_with('fonts')
    def test_stagger(self):
        files=dict(p.configs())
        self.assertIn('15min',files['dam-keyboards.timer'])
        self.assertIn('dam-batch@theme.service',files['dam-policy@theme.timer'])
        self.assertEqual(files['dam-policy@fonts.timer'],files['dam-policy@theme.timer'])
        self.assertNotIn('dam-policy@terminal.service',[k for k in files if 'dam-batch' in files[k]])
        self.assertNotIn('dam-window.service',files)
    def test_skipped_current_greeter(self):
        from dam import system
        root='Id=dam-greeter-us.service\nLoadState=loaded\nActiveState=inactive\nResult=exec-condition\n\n'
        root+='Id=dam-greeter-us.timer\nActiveState=active\n\nId=dam-greeter-us.path\nActiveState=active'
        with mock.patch.object(system,'output',side_effect=['',root]):
            self.assertEqual(system.status()['greeter-us'],'已启用')
        with mock.patch.object(system,'output',side_effect=['',root.replace('exec-condition','exit-code')]):
            self.assertEqual(system.status()['greeter-us'],'失败')
    def test_panel_maintenance(self):
        from dam import system
        unit = 'cosmic-local-build@panel'
        self.assertEqual(system.TASKS['panel'][1], unit)
        self.assertEqual(system.triggers('panel'), [unit+'.timer', unit+'.path'])
        with tempfile.TemporaryDirectory() as td, mock.patch.object(p, 'UNITS', Path(td)):
            self.assertNotIn(unit+'.service', dict(p.configs()))
            auto = p.UNITS/(unit+'.service.d/auto.conf')
            auto.parent.mkdir()
            auto.touch()
            files = dict(p.configs())
            self.assertIn('maintain.py panel', files[unit+'.service'])
            self.assertIn('/usr/bin/flock', files[unit+'.service'])
            self.assertIn('OnUnitInactiveSec=6h', files[unit+'.timer'])
        with mock.patch.object(system, 'panel_installed', return_value=False):
            with self.assertRaises(ValueError):
                system.control('run','panel')
    def test_read_only(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.object(p,'HOME',Path(td)):
            root=p.HOME/'sync'
            (root/'target').mkdir(parents=True)
            db=p.HOME/'.SynologyDrive/data/db/sys.sqlite'
            db.parent.mkdir(parents=True)
            with sqlite3.connect(db) as c:
                c.execute('create table session_table(sync_folder)')
                c.execute('insert into session_table values (?)',(str(root),))
            orig=db.read_bytes()
            self.assertIn('target=1',p.sync_check())
            self.assertEqual(orig,db.read_bytes())
