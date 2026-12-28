import tempfile
import unittest
from pathlib import Path
from dam import touchpad as dwt
from system import goodixtp as fw


class Maintenance(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.conf = self.home / 'fwupd.conf'
        self.backup = self.home / 'previous'
        self.user = self.home / '.config/cosmic' / dwt.ENTRY
        self.user.parent.mkdir(parents=True)

    def test_upgrade_and_existing_exclusions(self):
        before = '# header\n[fwupd]\nDisabledPlugins=foo;bar;\nIdleTimeout=60\n[other]\nDisabledPlugins=keep\n'
        self.conf.write_text(before)
        self.assertTrue(fw.maintain(self.conf, self.backup))
        self.assertEqual(self.conf.read_text(), before.replace('foo;bar;', 'foo;bar;goodixtp'))
        self.assertEqual(self.backup.read_text(), before)
        self.assertFalse(fw.maintain(self.conf, self.backup))
        self.conf.write_text('[fwupd]\n# factory settings\n')
        self.assertTrue(fw.maintain(self.conf, self.backup))
        self.assertEqual(fw.plugins(self.conf.read_text()), ['goodixtp'])

    def test_empty_and_missing(self):
        self.assertTrue(fw.maintain(self.conf, self.backup))
        for sample in ('[fwupd]', '# replacement', '[other]\nfoo=bar'):
            self.assertEqual(fw.plugins(fw.patched(sample)), ['goodixtp'])

    def test_safe_when_invalid(self):
        self.conf.write_text('not INI')
        with self.assertRaises(fw.configparser.Error):
            fw.maintain(self.conf, self.backup)
        self.assertEqual(self.conf.read_text(), 'not INI')
        self.user.symlink_to(self.conf)
        with self.assertRaises(ValueError):
            dwt.maintain(self.home)

    def test_default_and_user_override(self):
        self.conf.write_text('(state:Enabled,tap_config:Some((drag:true,enabled:true)))')
        self.assertTrue(dwt.maintain(self.home, self.conf))
        self.assertFalse(dwt.maintain(self.home, self.conf))
        for value in ['None','Some(false)','Some( false )']:
            orig = '(state: Enabled, disable_while_typing: '+value+', map_to_output:Some("a,b"),)'
            self.user.write_text(orig)
            self.assertTrue(dwt.maintain(self.home, self.conf))
            self.assertEqual(self.user.read_text(), orig.replace(value,'Some(true)'))
            self.assertFalse(dwt.maintain(self.home, self.conf))

    def test_broken_ron(self):
        for value in ('','(foo:(bar)', '(disable_while_typing:bad)', '(disable_while_typing:None,disable_while_typing:None)'):
            with self.assertRaises(ValueError):
                dwt.patched(value)
