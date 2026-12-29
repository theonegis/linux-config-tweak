import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from dam import caps, keyboards, shortcuts


class AltRelease(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.profile = self.home / shortcuts.PROFILE
        self.profile.parent.mkdir(parents=True)
        self.original = (Path(__file__).resolve().parents[1] / 'shortcuts.ron').read_text()
        self.preset = self.home / caps.PRESET
        self.preset.parent.mkdir(parents=True)
        rows = []
        for mods in ('', 'Alt', 'Shift', 'Alt, Shift'):
            step = 'mapped-windows-prev' if 'Shift' in mods else 'mapped-windows'
            for sym, arg in [('XF86Launch8', step), ('XF86Launch6', 'windows-commit')]:
                rows.append(f'(modifiers: [{mods}], key: "{sym}"): Spawn("@HOME@/.local/bin/dam-window-picker {arg}"),')
        self.profile.write_text(shortcuts.merge(self.original, '{' + ''.join(rows) + '}')[0])
        shortcuts.maintain(self.home)

    def test_left_alt_commits_only_after_tab_and_rolls_back(self):
        rules = json.loads(caps.changes(self.home)[caps.PRESET][1])
        by_keys = {tuple(k['code'] for k in r['input_combination']): r for r in rules}
        self.assertIn((56, 15), by_keys)
        self.assertEqual(by_keys[56, 15]['output_symbol'], 'set(damalt,1).hold(KEY_F17)')
        self.assertEqual(by_keys[56,]['output_symbol'],
                         'set(damalt,0).hold(KEY_LEFTALT).if_eq($damalt,1,key(KEY_F15))')
        self.assertFalse(by_keys[56, 15]['release_combination_keys'])
        self.assertNotIn((100,), by_keys)
        self.preset.write_text(json.dumps(rules))
        self.assertNotIn(caps.PRESET, caps.changes(self.home))
        self.profile.write_text(self.original)
        shortcuts.maintain(self.home)
        old = json.loads(caps.changes(self.home)[caps.PRESET][1])
        self.assertIn('KEY_F17', [r['output_symbol'] for r in old])
        self.assertNotIn(by_keys[56,], old)

    def test_external_keyboard_isolated(self):
        board = keyboards.Keyboard('USB', 'USB', 'abc', (), 'node', (56,))
        _, _, data = keyboards.plan(self.home, board, {})
        self.assertEqual(len(json.loads(data)), 2)
        step, hold = json.loads(data)
        self.assertIn('KEY_F15', hold['output_symbol'])
        self.assertIn('KEY_F17', step['output_symbol'])
        self.assertIn(keyboards.ident(board), hold['output_symbol'])

    def test_incomplete_commit_bindings_do_not_arm(self):
        live = self.home / '.config/cosmic' / shortcuts.ENTRY
        live.write_text(live.read_text().replace('windows-commit','unbound'))
        rules = json.loads(caps.changes(self.home)[caps.PRESET][1])
        self.assertFalse(any('KEY_F15' in r['output_symbol'] for r in rules))
