from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import os
import subprocess
from dam.engine import Manager,parse
from dam.ui import fit

class ScanTests(unittest.TestCase):
    def setUp(self):
        t=TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.home=Path(t.name)
        self.src=self.home/'system'
        self.src.mkdir()
        self.m=Manager(self.home,[self.src])
        self.m.apps.mkdir(parents=True)
        self.example('Old')
        self.m.scan()

    def example(self,key,cmd='electron /opt/app %U',extra='',folder=None):
        p=(folder or self.src)/(key+'.desktop')
        p.write_text('[Desktop Entry]\nType=Application\nName=Demo\nExec='+cmd+'\nIcon=demo\n'+extra)
        return p

    def test_baseline_and_auto(self):
        self.assertFalse(self.m.target('Old').exists())
        self.example('New')
        self.m.scan()
        out=self.m.target('New')
        self.assertIn('FONTCONFIG_FILE=',out.read_text())
        self.assertIn('XCURSOR_SIZE=24',out.read_text())
        self.assertIn('electron /opt/app %U',out.read_text())
        stamp=out.stat().st_mtime_ns
        self.m.scan()
        self.assertEqual(stamp,out.stat().st_mtime_ns)
        self.m.change('New','undo')
        self.m.scan()
        self.assertFalse(out.exists())
        self.assertIn('New',self.m.data['skip'])

    def test_resume(self):
        self.example('Resume')
        self.m.scan()
        self.m.change('Resume', 'ignore')
        self.m.scan()
        self.assertFalse(self.m.target('Resume').exists())
        self.m.change('Resume', 'resume')
        self.m.scan()
        self.assertTrue(self.m.target('Resume').exists())

    def test_late_executable(self):
        binary = self.home / 'demo'
        self.example('Late', str(binary))
        self.m.scan()
        self.assertIn('Late', self.m.data['pending'])
        binary.write_bytes(b'\x7fELF...GPUI_X11_SCALE_FACTOR')
        self.m.scan()
        self.assertNotIn('Late', self.m.data['pending'])
        self.assertIn('GPUI_X11_SCALE_FACTOR=2', self.m.target('Late').read_text())

    def test_update_uninstall(self):
        p=self.example('App')
        self.m.scan()
        self.example('App','electron /opt/update %F')
        self.m.scan()
        self.assertIn('/opt/update %F',self.m.target('App').read_text())
        p.unlink()
        self.m.scan()
        self.assertFalse(self.m.target('App').exists())

    def test_local_undo(self):
        p=self.example('Mine',folder=self.m.apps)
        old=p.read_bytes()
        self.m.scan()
        self.assertNotEqual(old,p.read_bytes())
        self.m.change('Mine','x11')
        self.assertIn('XCURSOR_SIZE=48',p.read_text())
        self.assertEqual(p.read_text().count('--ozone-platform=x11'),1)
        self.m.change('Mine','undo')
        self.assertEqual(p.read_bytes(),old)

    def test_external_change(self):
        self.example('B')
        self.m.scan()
        p=self.m.target('B')
        p.write_text(p.read_text()+'Comment=local\n')
        self.m.scan()
        with self.assertRaises(ValueError):self.m.change('B','undo')
        self.assertIn('Comment=local',p.read_text())

    def test_exceptions(self):
        self.example('wechat')
        self.example('DBus',extra='DBusActivatable=true\n')
        self.example('Special','electron --ozone-platform=wayland')
        self.example('Flat','/usr/bin/flatpak run org.demo.App')
        self.example('Unknown','/bin/true')
        self.example('Terminal',extra='Terminal=true\n')
        self.m.scan()
        self.assertFalse(self.m.data['owned'])
        self.assertEqual(self.m.data['pending'],['Unknown'])
        self.assertEqual(self.m.label('Flat'),'共享配置')

    def test_no_execution(self):
        exe=self.home/'sneaky'
        exe.write_text('#!/bin/sh\ntouch '+str(self.home/'ran'))
        exe.chmod(0o755)
        self.example('Untrusted',str(exe))
        self.m.scan()
        self.assertFalse((self.home/'ran').exists())

    def test_action_preserved(self):
        self.example('Actions',extra='Actions=Private;\n\n[Desktop Action Private]\nName=Private\nExec=electron --private %U\n')
        self.m.scan()
        out=self.m.target('Actions').read_text()
        self.assertEqual(out.count('FONTCONFIG_FILE'),1)
        self.assertIn('Exec=electron --private %U',out)

    def test_width(self):
        self.assertEqual(fit('中文 123',4),'中文')
        self.assertEqual(fit('中文',3),'中 ')
        self.assertNotIn('\x1b',fit('a\x1b[31m',8))

    def test_font(self):
        for query,want in [('sans-serif','OPPO Sans'),('sans-serif:charset=4e2d','OPPO Sans'),('system-ui:charset=0031','OPPO Sans'),('monospace','Maple Mono NF CN')]:
            env=dict(os.environ,FONTCONFIG_FILE=str(self.m.cfg/'fonts.conf'))
            text=subprocess.check_output(['fc-match','-f','%{family}',query],env=env,text=True)
            self.assertIn(want,text.split(","))

if __name__=='__main__':unittest.main()
