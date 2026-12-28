from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import json
from dam import caps


class CapsTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.config = self.home / caps.CONFIG
        self.preset = self.home / caps.PRESET
        self.preset.parent.mkdir(parents=True)
        self.config.write_text('{"version":"2.2.1","autoload":{"Other":"Game"}}')
        self.extra = {'input_combination': [{'type': 1, 'code': 59}], 'output_symbol': 'KEY_A'}
        self.preset.write_text(json.dumps([self.extra]))
        active = patch.object(caps, 'active_session', return_value=True)
        self.active = active.start()
        self.addCleanup(active.stop)

    @patch('dam.caps.state', return_value='RUNNING')
    @patch('dam.caps.subprocess.run')
    def test_preserve_and_idle(self, run, state):
        run.return_value.returncode = 0
        run.return_value.stdout = 'b true'
        caps.maintain(self.home)
        self.assertEqual(run.call_count, 2)
        args = run.call_args.args[0]
        self.assertEqual(args[-4:], ['start_injecting', 'ss', caps.DEVICE, caps.NAME])
        old, rule = json.loads(self.preset.read_text())
        self.assertEqual(old, self.extra)
        self.assertEqual(rule['output_symbol'], 'if_tap(modify(KEY_LEFTCTRL,key(KEY_SPACE)),key(KEY_CAPSLOCK),300)')
        self.assertEqual(json.loads(self.config.read_text())['autoload'], {'Other':'Game',caps.DEVICE:caps.NAME})
        self.assertTrue((self.home / caps.BACKUP / caps.PRESET).is_file())
        caps.maintain(self.home)
        self.assertEqual(run.call_count, 2)
        rule['output_symbol'] = 'KEY_ESC'
        self.preset.write_text(json.dumps([old, rule]))
        self.assertEqual(set(caps.changes(self.home)), {caps.PRESET})

    @patch('dam.caps.state', side_effect=['STOPPED', 'RUNNING'])
    @patch('dam.caps.subprocess.run')
    def test_stopped(self, run, state):
        for path, (_, new) in caps.changes(self.home).items():
            (self.home / path).write_bytes(new)
        run.return_value.returncode = 0
        run.return_value.stdout = 'b true'
        caps.maintain(self.home)
        self.assertEqual(run.call_count, 2)
        self.assertIn('start_injecting', run.call_args.args[0])

    def test_session_and_invalid_config(self):
        self.active.return_value = False
        before = self.config.read_bytes()
        caps.maintain(self.home)
        self.assertEqual(self.config.read_bytes(), before)
        self.active.return_value = True
        self.preset.write_text('[')
        with self.assertRaises(ValueError):
            caps.maintain(self.home)
        self.assertEqual(self.config.read_bytes(), before)

    def test_missing_and_conflict(self):
        self.preset.unlink()
        self.config.unlink()
        edits = caps.changes(self.home)
        self.assertEqual(set(edits), {caps.PRESET, caps.CONFIG})
        rule = json.loads(edits[caps.PRESET][1])[0]
        self.preset.write_text(json.dumps([rule,rule]))
        with self.assertRaises(ValueError):
            caps.changes(self.home)

    def test_trigger(self):
        data = b'[Hotkey]\n[Hotkey/TriggerKeys]\n0=Hangul\n[Other]\n0=Alt_L\n'
        out = caps.trigger(data)
        self.assertIn(b'1=Control+space',out)
        self.assertIn(b'0=Hangul',out)
        self.assertEqual(out,caps.trigger(out))
        self.assertTrue(out.endswith(b'[Other]\n0=Alt_L\n'))

    def test_window_keys_only_when_bound(self):
        profile = self.home / caps.shortcuts.PROFILE
        profile.parent.mkdir(parents=True)
        profile.write_bytes((Path(__file__).resolve().parents[1] / 'shortcuts.ron').read_bytes())
        self.assertEqual(len(json.loads(caps.changes(self.home)[caps.PRESET][1])), 2)
        caps.shortcuts.maintain(self.home)
        for path, (_, new) in caps.changes(self.home).items():
            (self.home / path).write_bytes(new)
        old, rule, alt, sup, hold = json.loads(self.preset.read_text())
        self.assertEqual(hold['output_symbol'], caps.SUPER_HOLD)
        self.assertEqual([c['code'] for c in hold['input_combination']], [125])
        self.assertEqual(old, self.extra)
        self.assertEqual(rule['output_symbol'], caps.MACRO)
        for entry, code, key in [(alt, 56, 'KEY_F17'), (sup, 125, caps.SUPER_TAB)]:
            self.assertEqual([k['code'] for k in entry['input_combination']], [code, 15])
            self.assertFalse(entry['release_combination_keys'])
            self.assertEqual(entry['output_symbol'], key)
        self.assertEqual(caps.changes(self.home), {})
        self.preset.write_text(json.dumps([old,rule,alt,alt]))
        with self.assertRaises(ValueError):
            caps.changes(self.home)

    @patch('dam.caps.state', return_value='RUNNING')
    @patch('dam.caps.subprocess.run')
    def test_retry_after_failure_with_old_injector(self, run, state):
        run.return_value.returncode = 0
        run.return_value.stdout = 'b false'
        with self.assertRaises(ValueError):
            caps.maintain(self.home)
        self.assertTrue((self.home / caps.RELOAD).is_file())
        self.assertEqual(caps.changes(self.home), {})
        run.return_value.stdout = 'b true'
        caps.maintain(self.home)
        self.assertEqual(run.call_count, 4)
        self.assertFalse((self.home / caps.RELOAD).exists())

    def test_no_super_macro_before_picker_binding_is_ready(self):
        profile = self.home / caps.shortcuts.PROFILE
        profile.parent.mkdir(parents=True)
        profile.write_bytes((Path(__file__).resolve().parents[1] / 'shortcuts.ron').read_bytes())
        caps.shortcuts.maintain(self.home)
        live = self.home / '.config/cosmic' / caps.shortcuts.ENTRY
        live.write_text(live.read_text().replace('XF86Launch7','XF86Launch6'))
        edits = json.loads(caps.changes(self.home)[caps.PRESET][1])
        self.assertNotIn(caps.SUPER_HOLD, [r['output_symbol'] for r in edits])
        self.assertNotIn(caps.SUPER_TAB, [r['output_symbol'] for r in edits])
        self.assertIn('KEY_F17',[r['output_symbol'] for r in edits])
