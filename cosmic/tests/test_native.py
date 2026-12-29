from pathlib import Path
import json
import subprocess as sp
import sys
import tempfile
import unittest
from unittest.mock import Mock

from dam import native


class NativeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)

    def test_terminal_upgrade_and_regression(self):
        saved = self.home/'record'
        run = Mock(side_effect=['fail', 'pass', 'fail'])
        for key, expected in [('old','apply'), ('fixed','tested'), ('fixed','tested'), ('regression','apply')]:
            self.assertEqual(native.menu(saved, lambda: key, run), expected)
        self.assertEqual(run.call_count, 3)

    def test_unknown_does_not_retire_or_poison_cache(self):
        saved = self.home/'record'
        saved.write_text('[]')
        self.assertEqual(native.menu(saved, lambda:'id', lambda:'unknown'), 'unknown')
        self.assertEqual(native.menu(saved, lambda:'id', lambda:'pass'), 'tested')
        changed = Mock(side_effect=['next','during'])
        with self.assertRaises(ValueError):
            native.menu(saved, changed, lambda:'pass')
        self.assertEqual(json.loads(saved.read_text())['key'], 'id')

    def test_font_no_plain_digits_and_all_sequences(self):
        samples = native.SEQUENCES
        ok = '\n'.join(s+': 15' for s in samples)
        zeros = '0123456789:'+' 0'*10
        self.assertTrue(native.digit_free(zeros,ok))
        self.assertFalse(native.digit_free(zeros[:-1]+'3',ok))
        for bad in ['', ok[:-2]+'0',ok+' 2',ok.replace('15','0')]:
            self.assertFalse(native.digit_free(zeros,bad))

    def test_notification_mixed_then_native_then_regression(self):
        src = self.home/'cosmic-notifications-1'
        def write(path, data):
            p = src/path
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_text(data)
            return p
        app = write('src/app.rs','let rad_xs = t.radius_xs();\nrich_text(html_to_spans(&n.body)).font(cosmic::font::default()).size(12.0)')
        write('cosmic-notifications-util/src/markup.rs',
              'Color, Font,\nimpl Format {\nlet mut font = Font::default();\nbuffer.push(format.span(&bytes.as_utf8_str(), link_color));')
        write('vendor/libcosmic/src/theme/style/iced.rs','Button::Card => corner_radii.radius_s')
        card = write('vendor/libcosmic/src/widget/cards.rs','radius_xs')
        write('vendor/libcosmic/.cargo-checksum.json','{"files":{}}')
        cmd=[sys.executable, str(Path(__file__).resolve().parents[1]/'maintenance/scripts/desktop-repair/customize.py')]
        def probe():
            sp.run(cmd,cwd=self.home,check=True)
            return json.loads((self.home/'features.json').read_bytes())
        self.assertEqual(probe()['body'],'upstream')
        self.assertEqual(app.read_text().count('.font('),1)
        self.assertEqual(set(probe().values()),{'upstream'})
        card.write_text('radius_xs')
        self.assertEqual(probe()['cards'],'apply')
        self.assertEqual(card.read_text(),'radius_s')
        card.write_text('other')
        self.assertNotEqual(sp.run(cmd,cwd=self.home,stderr=sp.PIPE).returncode,0)
        self.assertFalse((self.home/'features.json').exists())

    def test_state_checks_ignore_damaged_records(self):
        d = self.home/'.local/state/desktop-appearance-manager/native'
        d.mkdir(parents=True)
        (d/'wechat.json').write_text('{"packages": []}')
        (d/'notifications.json').write_text('{"packages": "malformed"}')
        result = native.summary(self.home)
        self.assertEqual(result['微信 Emoji 字体'],'待核验')
        self.assertEqual(result['通知弹窗'],'待核验')

    def test_terminal_switch_keeps_font_and_resumes_overlay(self):
        from unittest.mock import patch
        from dam import policy
        p = Mock()
        p.h = self.home
        p.store = self.home
        p.lib = self.home/'lib'
        p.bin = self.home/'bin'
        p.cosmic = self.home/'cosmic'
        p.a = {'mono':'Maple Mono NF CN'}
        with patch.object(policy, 'out', return_value='123'), \
             patch.object(native,'terminal_key',return_value='id'), \
             patch.object(native,'menu',side_effect=['tested','apply']), \
             patch.object(policy,'terminal_overlay') as overlay, \
             patch.object(Path,'exists',return_value=True):
            policy.terminal(p)
            overlay.assert_not_called()
            self.assertNotIn('overlay', p.write.call_args_list[0].args[1])
            policy.terminal(p)
            overlay.assert_called_once()
            self.assertIn('overlay', p.write.call_args_list[2].args[1])
            self.assertEqual(p.write.call_args_list[1],p.write.call_args_list[3])
