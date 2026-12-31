from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from dam import hub, widgets, system, policy


class Hub(TestCase):
    def setUp(self):
        d=TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home=Path(d.name)
        self.layout=self.home/'.config/cosmic/com.system76.CosmicPanel.Panel/v1'
        self.layout.mkdir(parents=True)
        self.wings=self.layout/'plugins_wings'
        self.center=self.layout/'plugins_center'
        self.wings.write_text('Some(([ "unknown", "local.cosmic.WorkspaceDots", ], [ "right", ]))')
        self.center.write_text('Some(["clock","local.Tabler.TopbarWeather", "other",])')
        self.apps=self.home/'.local/share/applications'
        self.apps.mkdir(parents=True)
        self.bin=self.home/'.local/bin'
        self.bin.mkdir(parents=True)
        self.cfg=self.home/'.config/desktop-appearance-manager'
        self.cfg.mkdir(parents=True)
        (self.cfg/'profile.toml').write_bytes((policy.DATA.parent/'profile.toml').read_bytes())

    def test_panel_slots(self):
        key='local.cosmic.Privacy'
        wings=self.wings.read_bytes()
        with patch.object(widgets,'applets',return_value={key:'privacy'}):
            widgets.Panel(self.home).edit(key,1)
            saved=self.center.read_bytes()
            widgets.Panel(self.home).edit(key,1)
            self.assertEqual(saved,self.center.read_bytes())
            self.assertEqual(widgets.Panel(self.home).zones[1],['clock','local.Tabler.TopbarWeather',key,'other'])
            widgets.Panel(self.home).edit(key,-1)
            self.assertEqual(widgets.Panel(self.home).zones[1],['clock','local.Tabler.TopbarWeather','other'])
            self.assertEqual(self.wings.read_bytes(),wings)
            self.center.write_text('None')
            widgets.Panel(self.home).edit(key,1)
            self.assertEqual(widgets.Panel(self.home).zones[1],[key])
        widgets.Panel(self.home).edit('local.cosmic.WorkspaceDots',-1)
        self.assertTrue(self.wings.read_text().endswith('[ "right", ]))'))

    def test_unknown_layout_and_competing_write(self):
        old=widgets.Panel(self.home)
        self.center.write_text('Some(["updated"])')
        with self.assertRaises(ValueError):
            old.edit('clock',-1)
        self.assertEqual(self.center.read_text(),'Some(["updated"])')
        with self.assertRaises(ValueError):
            widgets.Panel(self.home).edit('bad/name',1)
        self.wings.write_text('unsupported')
        with self.assertRaises(ValueError):
            widgets.Panel(self.home)

    def test_visibility(self):
        p=self.home/'.config/cosmic-desktop-widgets/visible.json'
        p.parent.mkdir()
        p.write_text('[false,true,true,false]')
        self.assertEqual(widgets.cards(self.home),dict(weather=False,calendar=True,monitor=True,status=False))
        with patch.object(widgets.subprocess,'run') as run:
            widgets.card(self.home,'status',False)
            run.assert_not_called()
            run.side_effect=lambda *a,**kw:p.write_text('[false,true,true,true]')
            widgets.card(self.home,'status',True)
            self.assertEqual(run.call_args.args[0][1:],['--add','status'])
        p.write_text('["false"]')
        with self.assertRaises(ValueError): widgets.cards(self.home)

    def test_safe_marker(self):
        p=self.home/hub.FLAGS['wps-options'][0]
        hub.marker(self.home,'wps-options',False)
        self.assertTrue(p.exists())
        hub.marker(self.home,'wps-options',True)
        self.assertFalse(p.exists())
        p.write_text('mine')
        with self.assertRaises(ValueError): hub.marker(self.home,'wps-options',True)
        self.assertEqual(p.read_text(),'mine')

    def test_selected_app_and_pause(self):
        p=policy.Policy(self.home)
        with patch.object(Path,'is_file',lambda path: str(path) in ('/usr/bin/chatgpt','/opt/QQ/qq') or path.exists()):
            hub.marker(self.home,'qq',False)
            p.app_profiles()
            self.assertTrue((self.apps/'chatgpt.desktop').exists())
            self.assertFalse((self.apps/'qq.desktop').exists())
            (self.apps/'chatgpt.desktop').write_text('protected')
            p.app_profiles('qq')
            self.assertEqual((self.apps/'chatgpt.desktop').read_text(),'protected')
            self.assertTrue((self.apps/'qq.desktop').exists())

    def test_all_tasks_and_service_selection(self):
        self.assertTrue(all(hub.category(k) in ('auto','live','patches') for k in system.TASKS))
        self.assertEqual(hub.category('privacy'),'auto')
        self.assertEqual(hub.category('monitor'),'live')
        self.assertEqual(system.triggers('cards'),['cosmic-desktop-widgets.service'])
        with patch.object(system,'output',return_value='') as call:
            self.assertEqual(system.status(keys={'cards'}),{'cards':'无法连接'})
            self.assertEqual(call.call_count,1)
            self.assertNotIn('dam-performance.service',call.call_args.args)

    def test_stopped_widgets_do_not_launch_an_unmanaged_process(self):
        with patch.object(system,'status',return_value={'cards':'已暂停'}), patch.object(widgets,'card') as card:
            service,*rows=hub.desktop(self.home)
            self.assertEqual(service['actions'][0]['args'],('enable','cards'))
            self.assertTrue(all(not row['actions'] for row in rows))
            with self.assertRaisesRegex(ValueError,'先启动'):
                hub.main(['card','weather','off'])
            card.assert_not_called()

    def test_trigger_status_is_read_only(self):
        from dam import shortcuts
        config=self.home/'.config/fcitx5/config'
        config.parent.mkdir()
        config.write_text('[Hotkey]\n[Hotkey/TriggerKeys]\n0=Control+space\n')
        def binding():
            return next(r for r in hub.keys(self.home) if r['title']=='Ctrl + Space')
        self.assertEqual(binding()['status'],'已启用')
        self.assertEqual(binding()['actions'],[])
        config.write_text('[Hotkey]\n')
        self.assertEqual(binding()['status'],'未设置')
        self.assertEqual(config.read_text(),'[Hotkey]\n')
        actual=self.home/'.config/cosmic'/shortcuts.ENTRY
        actual.parent.mkdir(parents=True)
        actual.write_text('{(modifiers:[Ctrl],key:"space"):Spawn("mine")}')
        self.assertEqual(binding()['status'],'快捷键冲突')
