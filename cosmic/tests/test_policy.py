import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from dam.policy import Policy, DATA, field, fcitx_order
from dam import audit, system

class TestPolicy(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        cfg=self.home/'.config/desktop-appearance-manager'
        cfg.mkdir(parents=True)
        (cfg/'profile.toml').write_bytes((DATA.parent/'profile.toml').read_bytes())
        self.p=Policy(self.home)

    def test_wemeet_wayland(self):
        desktop=self.home/'.local/share/applications/wemeetapp.desktop'
        desktop.parent.mkdir(parents=True)
        desktop.write_text('[Desktop Entry]\nIcon=custom-meeting\nExec=old %u\n')
        wrapper=self.p.bin/'wemeet-wayland'
        is_file=Path.is_file
        def installed(path):
            if path.is_relative_to(self.home):
                return is_file(path)
            return str(path)=='/opt/wemeet/wemeetapp.sh'
        with patch.object(Path,'is_file',installed):
            self.p.app_profiles()
            self.assertIn('Icon=custom-meeting\n',desktop.read_text())
            self.assertIn(f'XCURSOR_SIZE=24 QT_IM_MODULE=fcitx {wrapper} %u\n',desktop.read_text())
            wrapper.write_text('old')
            wrapper.chmod(0o644)
            self.p.app_profiles()
            self.assertEqual(wrapper.read_bytes(),(DATA/'wemeet-wayland').read_bytes())
            self.assertEqual(wrapper.stat().st_mode & 0o777,0o755)
            self.p.edits.clear()
            self.p.app_profiles()
            self.assertFalse(self.p.edits)

    def test_cursor_preserves_local_compositor(self):
        launcher = self.p.bin/'cosmic-comp'
        launcher.parent.mkdir(parents=True, exist_ok=True)
        block = '# BEGIN blur-app-shell\n# local version check\n# END blur-app-shell\n'
        fallback = 'exec /usr/bin/cosmic-comp "$@"'
        launcher.write_text(block + fallback)
        with patch.object(self.p, 'gtk'):
            self.p.cursor()
            self.p.cursor()
        self.assertEqual(launcher.read_text().count(block), 1)
        self.assertIn(block + fallback, launcher.read_text())
        self.assertLess(launcher.read_text().index('cosmic-stock-core'), launcher.read_text().index('export LD_PRELOAD'))

    def test_fcitx_launch_owner(self):
        auto=self.p.cfg/'autostart/org.fcitx.Fcitx5.desktop'
        service=self.home/'.local/share/dbus-1/services/org.fcitx.Fcitx5.service'
        wrapper=self.p.lib/'wps-fcitx5/fcitx5-wps'
        wrapper.parent.mkdir(parents=True)
        wrapper.touch(mode=0o755)
        service.parent.mkdir(parents=True)
        self.p.fcitx_autostart()
        stock=auto.read_text()
        self.assertIn('Exec=/usr/bin/fcitx5\n',stock)
        service.write_text(f'[D-BUS Service]\nName=org.fcitx.Fcitx5\nExec={wrapper}\n')
        self.p.fcitx_autostart()
        self.assertIn(f'Exec={wrapper}\n',auto.read_text())
        self.p.edits.clear()
        self.p.fcitx_autostart()
        self.assertEqual(self.p.edits,[])
        wrapper.chmod(0o644)
        self.p.fcitx_autostart()
        self.assertEqual(auto.read_text(),stock)
        wrapper.chmod(0o755)
        service.write_text('Exec=/tmp/unrelated\n')
        self.p.fcitx_autostart()
        self.assertEqual(auto.read_text(),stock)
        own=stock.replace('/usr/bin/fcitx5','my-custom-command')+'[Desktop Action extra]\nExec=/usr/bin/fcitx5\n'
        auto.write_text(own)
        self.p.fcitx_autostart()
        self.assertEqual(auto.read_text(),own)

    def test_picker_respects_switcher(self):
        from dam import policy
        wrapper=self.p.bin/'dam-window-picker'
        wrapper.parent.mkdir(parents=True)
        wrapper.write_text('busctl --user call local.cosmic.Switcher\n')
        with patch.object(policy,'out') as query:
            policy.picker(self.p)
            query.assert_not_called()
        self.assertEqual(self.p.edits,[])

    def test_profile(self):
        more='\n[Groups/0/Items/2]\nName=Extra\nLayout=\n'
        orig=(DATA/'profile').read_text()+more
        wrong=orig.replace('Name=keyboard-us','Name=wowtype').replace('Name=wowtype','Name=keyboard-us',1)
        self.assertEqual(fcitx_order(wrong),orig)
        missing=orig.replace('Name=keyboard-us','Name=Extra2')
        result=fcitx_order(missing)
        self.assertIn('Name=Extra2',result)
        self.assertIn('Name=keyboard-us',result)
        self.assertEqual(fcitx_order(result),result)

    def test_flatpak(self):
        file=self.home/'.local/share/flatpak/overrides/global'
        file.parent.mkdir(parents=True)
        file.write_text('[Context]\nfilesystems=xdg-download;\n[Environment]\nTEST=x\n')
        self.p.flatpak()
        self.assertIn('xdg-download;',file.read_text())
        self.assertIn('TEST=x',file.read_text())
        self.p.edits.clear()
        self.p.flatpak()
        self.assertFalse(self.p.edits)

    def test_launchers(self):
        s='[Desktop Entry]\nExec=old\nName=Hello\n[Desktop Action Extra]\nExec=extra\n'
        self.assertEqual(field(s,'Desktop Entry','Exec','new'),s.replace('old','new'))

    def test_no_automatic_fix(self):
        for name in audit.P2:
            with patch('dam.audit.inspect',return_value=['test']), patch('dam.audit.run') as notify, patch('dam.audit.repair') as repair:
                audit.report(name,self.home)
                audit.report(name,self.home)
                repair.assert_not_called()
                notify.assert_called_once()
                self.assertIn('Notify',notify.call_args.args)
                self.assertNotIn('pkexec',notify.call_args.args)
            self.assertIn(name,system.TASKS)

    def test_mirror_and_boot_drift(self):
        source=self.home/'system.sources'
        source.write_text((DATA/'system.sources').read_text().replace('mirrors.aliyun.com','example.test'))
        self.assertEqual(audit.mirrors(source),['uris'])
        self.assertEqual(len(audit.boot(self.home)),2)

    def test_ron(self):
        from dam.shortcuts import parse
        entries=parse((DATA.parent/'shortcuts.ron').read_text())
        self.assertNotIn((frozenset(['Ctrl']),'Tab'),entries)
        for mods, key in [(['Super'], 'Tab'), (['Super'], 'XF86Launch9'), ([], 'XF86Launch9')]:
            suffix = ' mapped-next' if key == 'XF86Launch9' else ''
            self.assertIn(f'"@HOME@/.local/bin/dam-window-picker{suffix}"', entries[(frozenset(mods),key)][0])
        self.assertIn('USR1',str(entries[(frozenset(['Alt']),'Tab')][0]))

    @patch('dam.policy.out', return_value='test_version')
    @patch('dam.policy.run')
    def test_picker_cache_and_recovery(self, run, out):
        from dam import policy
        import hashlib
        blob = b'\x7fELFtest'
        p = self.p
        binary = p.lib/'desktop-appearance-manager/window-picker'
        p.assets.mkdir(parents=True)
        saved = p.assets/'window-picker'
        saved.write_bytes(blob)
        stamp = p.store/'picker-version'
        stamp.write_text(policy.picker_key('test_version')+' '+hashlib.sha256(blob).hexdigest())
        policy.picker(p)
        self.assertEqual(binary.read_bytes(),blob)
        self.assertTrue(binary.stat().st_mode & 0o100)
        run.assert_called_once_with('systemctl','--user','try-restart','dam-picker.service')
        p.edits.clear()
        policy.picker(p)
        self.assertEqual(p.edits, [])
        self.assertEqual(run.call_count, 1)
        out.return_value = 'new_version'
        run.side_effect = ValueError('build failed')
        with self.assertRaises(ValueError):
            policy.picker(p)
        self.assertEqual(binary.read_bytes(),blob)
        self.assertTrue(stamp.read_text().startswith('test_version '))

    def test_reverse_bindings(self):
        from dam.shortcuts import parse
        entries=parse((DATA.parent/'shortcuts.ron').read_text())
        for key in ('Tab','XF86Launch9'):
            suffix = 'mapped-prev' if key == 'XF86Launch9' else 'reverse'
            self.assertIn(f'"@HOME@/.local/bin/dam-window-picker {suffix}"',
                          entries[frozenset(['Super','Shift']),key][0])
        self.assertIn('Launcher',entries[frozenset(['Super']),'space'][0])

    def test_oppo_family(self):
        from dam.engine import fonts
        from xml.etree import ElementTree as ET
        self.assertEqual((self.p.a['latin'],self.p.a['han']),('OPPO Sans','OPPO Sans'))
        files = [DATA/'51-inter-display-oppo.conf', DATA/'flatpak.conf',
                 DATA/'qq.conf', DATA/'wemeet.conf',
                 DATA.parent/'maintenance/scripts/desktop-repair/wechat.conf']
        from dam.app_fonts import render
        import hashlib
        original = {'qq': 'a5243f234ddb757703de831eb6724a089967e19d852f2efc069241332ff01296', 'wemeet': '1e6faf51b15f6fe2af28d6bb7ca71de41556d53a647d1b2c21b3aeb78ca0d4ea', 'wechat': '932abebd9fc98526bf8beb038519fdfe6589b9631ad51dcfc96a8bb8deda4255'}
        rendered = [render(f.stem,f.read_text()).encode() for f in files[2:]]
        for f,data in zip(files[2:],rendered):
            self.assertEqual(hashlib.sha256(data).hexdigest(),original[f.stem])
        for xml in [fonts(self.p.a)] + [f.read_bytes() for f in files[:2]] + rendered:
            doc=ET.fromstring(xml)
            names = [e.text for e in doc.iter() if e.tag in ('family','string')]
            self.assertIn('OPPO Sans',names)
            self.assertNotIn('Inter Display',names)
            self.assertNotIn('OPPO Sans 4.0',names)
            for preferred in doc.iter('prefer'):
                values=[n.text for n in preferred]
                self.assertEqual(len(values),len(set(values)))
