import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'maintenance/scripts/cosmic-quickshot'


class QuickshotTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.env = dict(HOME=tmp.name, PATH=tmp.name + ':/usr/bin:/bin')

        def tool(name, source):
            path = self.home / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('#!/bin/sh\n' + source + '\n')
            path.chmod(0o700)

        tool('xdg-user-dir', 'echo "$HOME/My Pictures"')
        tool('gdbus', 'echo "$@" > "$HOME/notice"')
        tool('.local/lib/cosmic-quickshot/cosmic-quickshot',
             'printf "%s\\000image\\n" "$1" > "$2"')
        tool('wl-copy', '[ "$*" = "--type image/png" ] || exit 1\n'
             '[ -z "$COPY_FAIL" ] || exit 1\ncat > "$HOME/copied"')

    def run_shot(self, mode):
        subprocess.run(['sh', SCRIPT, mode], env=self.env, check=True, timeout=5)
        file, = (self.home / 'My Pictures/Screenshots').iterdir()
        self.assertEqual(file.suffix, '.png')
        self.assertEqual(file.read_bytes(), mode.encode() + b'\0image\n')
        return file

    def test_both_modes_copy_the_saved_bytes(self):
        for mode in ('screen', 'window'):
            with self.subTest(mode=mode):
                file = self.run_shot(mode)
                self.assertEqual((self.home / 'copied').read_bytes(), file.read_bytes())
                file.unlink()

    def test_clipboard_error_keeps_file_and_warns(self):
        self.env['COPY_FAIL'] = '1'
        self.run_shot('window')
        self.assertIn('复制失败', (self.home / 'notice').read_text())
