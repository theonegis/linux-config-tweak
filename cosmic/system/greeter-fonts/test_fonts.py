"""Tests in a temporary home, independent of the real login process."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

import install


class FontProfileTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / 'login directory'
        install.install(self.root)
        self.selector = (self.root / 'select.sh').read_text()

    def run_selector(self, login=True, override=''):
        selector = self.selector.replace('/usr/bin/id -un', 'echo cosmic-greeter' if login else 'echo desktop')
        return subprocess.check_output(
            ['/bin/sh', '-ec', selector + 'printf "%s" "${FONTCONFIG_FILE:-}"'],
            text=True, env={'FONTCONFIG_FILE': override},
        )

    def test_fontconfig(self):
        install.preflight()
        doc = ET.parse(self.root / 'fonts.conf')
        self.assertEqual([e.text for e in doc.findall('dir')], [str(self.root / 'fonts')])
        self.assertFalse(doc.findall('include'))
        self.assertNotIn('OPPO Sans 4.0.ttf', [p.name for p in install.FONTS])
        self.assertTrue(all(p.is_file() and p.stat().st_mode & 0o004 for p in install.FONTS))

    @unittest.skipUnless(os.getenv('TEST_FONTDB') == '1', 'optional offline Rust check')
    def test_fontdb(self):
        folder = self.root.parent
        (folder / 'Cargo.toml').write_text("""[package]
name = "greeter-fonts-probe"
version = "0.1.0"
edition = "2021"
[dependencies]
fontdb = "=0.23.0"
ttf-parser = "=0.25.1"
""")
        (folder / 'src').mkdir()
        shutil.copyfile(Path(__file__).with_name('probe.rs'), folder / 'src/main.rs')
        subprocess.run(['cargo', 'build', '--offline', '--quiet', '--release', '-j2'],
                       cwd=folder, check=True, env=dict(os.environ, CARGO_TARGET_DIR=str(folder / 'target')))
        subprocess.run([folder / 'target/release/greeter-fonts-probe', *install.FONTS],
                       check=True, env=dict(os.environ, FONTCONFIG_FILE=str(self.root / 'fonts.conf')))

    def test_only_login(self):
        self.assertEqual(self.run_selector(), str(self.root / 'fonts.conf'))
        self.assertEqual(self.run_selector(login=False), '')
        self.assertEqual(self.run_selector(override='/etc/fonts/fonts.conf'), '/etc/fonts/fonts.conf')
        (self.root / 'fonts/NotoColorEmoji.ttf').unlink()
        self.assertEqual(self.run_selector(), '')

    def test_restore(self):
        install.install(self.root)
        install.restore(self.root)
        install.restore(self.root)
        self.assertFalse(self.root.exists())
        self.assertTrue(all(p.is_file() for p in install.FONTS))

    def test_preserve_unrecognized_files(self):
        candidate = self.root / 'select.sh'
        candidate.write_text('original')
        for action in (install.install, install.restore):
            with self.assertRaises(ValueError):
                action(self.root)
            self.assertEqual(candidate.read_text(), 'original')
        candidate.write_text(self.selector)
        path = self.root / 'fonts/DejaVuSans.ttf'
        path.unlink()
        path.symlink_to('/dev/null')
        with self.assertRaises(ValueError):
            install.restore(self.root)
        self.assertEqual(path.readlink(), Path('/dev/null'))

    def test_directory_permissions(self):
        self.root.chmod(0o777)
        with self.assertRaises(ValueError):
            install.verify(self.root)

    def test_profile_symlink(self):
        link = self.root.parent / 'redirect'
        link.symlink_to(self.root)
        with self.assertRaises(ValueError):
            install.install(link)
        with self.assertRaises(ValueError):
            install.restore(link)
        install.verify(self.root)


if __name__ == '__main__':
    unittest.main()
