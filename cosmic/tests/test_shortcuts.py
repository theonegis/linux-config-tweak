import tempfile
import unittest
from pathlib import Path

from dam.shortcuts import ENTRY, PROFILE, QUICKSHOT, check, maintain, merge, parse

POLICY = (Path(__file__).resolve().parents[1] / 'shortcuts.ron').read_text()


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
        self.assertEqual(check(self.home)[1:], ('27/27', '27/27'))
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
        self.assertIn('AppLibrary', bindings[frozenset(['Super']), 'space'][0])
        self.assertIn('Launcher', bindings[frozenset(['Alt']), 'space'][0])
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
        self.assertEqual(len(parse(updated)), 28)
        self.assertEqual(merge(updated, POLICY)[2], 0)

    def test_update_with_backup(self):
        maintain(self.home)
        wrong = self.dest.read_text().replace('Minimize,', 'Close,')
        self.dest.write_text(wrong)
        self.assertEqual(check(self.home)[1], '26/27')
        maintain(self.home)
        self.assertEqual(check(self.home)[1], '27/27')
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
