import tempfile
import unittest
from pathlib import Path

from dam.shortcuts import GROUPS, SCREEN_GROUPS, APP_KEYS, configure, group_mode, group_policy, ENTRY, PROFILE, QUICKSHOT, check, maintain, merge, parse

POLICY = (Path(__file__).resolve().parents[1] / 'shortcuts.ron').read_text()
COUNT = len(parse(POLICY))
MATCH = f'{COUNT}/{COUNT}'


class ShortcutTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        profile = self.home / PROFILE
        profile.parent.mkdir(parents=True)
        profile.write_text(POLICY)
        self.dest = self.home / '.config/cosmic' / ENTRY

    def test_restore_deleted_file_and_idempotence(self):
        maintain(self.home)
        self.assertEqual(check(self.home)[1:], (MATCH, MATCH))
        data = self.dest.read_text()
        self.assertIn(str(self.home / '.local/bin/warp-terminal'), data)
        self.assertNotIn('System(Terminal)', data)
        self.assertEqual(data.count('cosmic-quickshot'), 2)
        before = self.dest.stat().st_mtime_ns
        maintain(self.home)
        self.assertEqual(self.dest.stat().st_mtime_ns, before)

    def test_launcher_bindings(self):
        bindings = parse(POLICY)
        for key in ('', 'slash'):
            self.assertEqual(bindings[frozenset(['Super']), key][0], ('Disable',))
        for mod, key, cmd in [
            ('Super', 'space', '@HOME@/.local/bin/cosmic-app-grid'),
            ('Alt', 'space', '@HOME@/.local/bin/cosmic-search-light'),
            ('Super', 'Return', '@HOME@/.local/bin/warp-terminal'),
            ('Super', 'e', 'bennu --show'), ('Super', 'b', 'google-chrome-stable'),
            ('Super', 'i', 'cosmic-settings'),
        ]:
            self.assertEqual(bindings[frozenset([mod]), key][0], ('Spawn', '(', f'"{cmd}"', ')'))
        self.assertNotIn((frozenset(['Ctrl']), 'space'), bindings)
        self.assertIn('WorkspaceOverview', bindings[frozenset(['Super']), 'a'][0])

    def test_replace_action_only(self):
        unrelated = '(modifiers: [Shift], key: "s"): Spawn("printf (x, y) // }")'
        original = '''{
        // keep this
        (key: "s", modifiers: [Ctrl,Super,]): System(Screenshot),
        ''' + unrelated + '}'
        updated, total, changed = merge(original, POLICY)
        self.assertEqual(total, changed)
        self.assertIn(unrelated, updated)
        self.assertIn('// keep this', updated)
        self.assertIn('cosmic-quickshot screen', updated)
        self.assertEqual(len(parse(updated)), COUNT+1)
        self.assertEqual(merge(updated, POLICY)[2], 0)

    def test_update_with_backup(self):
        maintain(self.home)
        wrong = self.dest.read_text().replace('Minimize,', 'Close,')
        self.dest.write_text(wrong)
        self.assertEqual(check(self.home)[1], f'{COUNT-1}/{COUNT}')
        maintain(self.home)
        self.assertEqual(check(self.home)[1], MATCH)
        backup = self.home / '.local/state/desktop-appearance-manager/backup/shortcuts.previous'
        self.assertEqual(backup.read_text(), wrong)

    def test_reject_incomplete_and_duplicate(self):
        for text in ('', '{', '{(x):Close}', '{(modifiers:[Super],key:"m"):Spawn("x"}',
                     '{(modifiers:[],key:"m"):Close,(modifiers:[],key:"m"):Close}'):
            with self.assertRaises(ValueError):
                merge(text, POLICY)

    def test_missing_helper_only(self):
        for rel in QUICKSHOT:
            saved = self.home / '.local/lib/desktop-appearance-manager/helpers' / rel
            saved.parent.mkdir(parents=True)
            saved.write_bytes(b'example')
        maintain(self.home)
        for rel in QUICKSHOT:
            self.assertEqual((self.home / rel).read_bytes(), b'example')
            (self.home / rel).write_bytes(b'upgraded')
        maintain(self.home)
        for rel in QUICKSHOT:
            self.assertEqual((self.home / rel).read_bytes(), b'upgraded')

    def test_output_and_number_actions(self):
        data = parse(POLICY)
        self.assertEqual(len(parse(group_policy('all','recommended'))), 22)
        for group, (_, mode, _) in GROUPS.items():
            self.assertEqual(group_mode(data, group), mode)
        for keys, action in [('Super Ctrl', 'SwitchOutput'), ('Super Alt', 'SendToOutput'),
                             ('Alt Ctrl', 'MoveToOutput')]:
            for direction in ('Left', 'Right', 'Up', 'Down'):
                self.assertEqual(data[frozenset(keys.split()), direction][0],
                                 (action, '(', direction, ')'))
        for i in range(10):
            self.assertEqual(data[frozenset(['Super']), str(i)][0],
                             ('Workspace', '(', str(i+1), ')'))

    def test_migrate_and_edit_one_group(self):
        local = '(modifiers:[Super], key:"0"): LastWorkspace,'
        other = '(modifiers:[Super], key:"Left"): Move(Left),'
        profile = self.home / PROFILE
        profile.write_text('{' + local + '}')
        self.dest.parent.mkdir(parents=True)
        self.dest.write_text('{' + local + other + '}')
        configure(self.home, 'all', 'recommended')
        self.assertIn(other, self.dest.read_text())
        self.assertNotIn(other, profile.read_text())
        self.assertEqual(len(parse(self.dest.read_text())), 23)
        before = self.dest.stat().st_mtime_ns
        configure(self.home, 'all', 'recommended')
        self.assertEqual(before, self.dest.stat().st_mtime_ns)
        for group, (_, _, modes) in SCREEN_GROUPS.items():
            for mode in modes:
                configure(self.home, group, mode)
                self.assertEqual(group_mode(parse(self.dest.read_text()), group), mode)
                self.assertEqual(group_mode(parse(profile.read_text()), group), mode)
                self.assertIn(other, self.dest.read_text())
                self.assertEqual(check(self.home)[1:], ('22/22','22/22'))

    def test_custom_action_is_not_overwritten(self):
        self.dest.parent.mkdir(parents=True)
        old = '{(modifiers:[Alt,Ctrl],key:"Up"):Spawn("custom")}'
        self.dest.write_text(old)
        for group,mode in [('all','recommended'),('ctrl-alt','SendToOutput'),
                           ('digits','MoveToOutput'),('bad','Disable'),('super-alt','Spawn')]:
            with self.assertRaises(ValueError):
                configure(self.home,group,mode)
        self.assertEqual((self.home / PROFILE).read_text(), POLICY)
        self.assertEqual(self.dest.read_text(), old)

    def test_app_overrides_and_screen_presets_are_independent(self):
        profile = self.home / PROFILE
        profile.write_text(POLICY.replace('Spawn("bennu --show")', 'Spawn("cosmic-files")')
                           .replace('Spawn("@HOME@/.local/bin/cosmic-app-grid")', 'System(AppLibrary)')
                           .replace('Spawn("@HOME@/.local/bin/cosmic-search-light")', 'System(Launcher)'))
        maintain(self.home)
        for group, (_, _, mode) in APP_KEYS.items():
            configure(self.home, group, mode)
            self.assertEqual(group_mode(parse(self.dest.read_text()), group, self.home), mode)
        self.assertEqual(profile.read_text(), POLICY)
        configure(self.home, 'terminal', 'Disable')
        configure(self.home, 'browser', 'warp')
        configure(self.home, 'all', 'recommended')
        self.assertEqual(group_mode(parse(self.dest.read_text()), 'browser', self.home), 'warp')
        self.assertEqual(group_mode(parse(self.dest.read_text()), 'terminal', self.home), 'Disable')
        self.assertNotIn('@HOME@', self.dest.read_text())
        self.assertEqual(check(self.home)[1:], (MATCH,MATCH))
