from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import maintain as m


class Upgrade(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.enterContext(patch.object(m, 'LIB', self.root))
        self.enterContext(patch.object(m, 'OFFICE', self.root))
        (self.root/'wps').touch()
        self.inputs = self.enterContext(patch.object(m,'inputs',return_value={'version':'1'}))
        self.enterContext(patch.object(m,'check'))
        self.enterContext(patch.object(m, "qt_headers", return_value="/tmp/headers"))
        self.build = self.enterContext(patch.object(m.subprocess,'run',side_effect=self.fake))

    def fake(self, cmd, check, env):
        for f in m.OUTPUTS:
            (cmd[-1].parent/f).write_text('binary')

    def test_unchanged_upgrade_and_failure(self):
        (self.root/'cursor.so.disabled').touch()
        (self.root/'splash.so.disabled').touch()
        m.maintain()
        m.maintain()
        self.assertEqual(self.build.call_count, 3)
        self.inputs.return_value={'version':'2'}
        self.assertFalse(m.ready())
        with patch.object(m,'check',side_effect=ValueError), self.assertRaises(ValueError):
            m.maintain()
        self.assertFalse(m.ready())
        m.maintain()
        self.assertTrue(m.ready())
        self.assertTrue((self.root/'cursor.so.disabled').exists())
        self.assertTrue((self.root/'splash.so.disabled').exists())
        (self.root/'splash.so').write_bytes(b'')
        self.assertFalse(m.ready())
        m.maintain()
        (self.root/'options.so').write_bytes(b'')
        self.assertFalse(m.ready())

    def test_changed_during_build(self):
        self.inputs.side_effect = [{'v':1},{'v':2}]
        with self.assertRaises(ValueError):
            m.maintain()
        self.assertFalse((self.root/'ready.json').exists())

    def test_keep_custom_launcher(self):
        (self.root/'launch').write_text('custom')
        with self.assertRaises(ValueError):
            m.enroll()
        self.assertEqual((self.root/'launch').read_text(),'custom')
