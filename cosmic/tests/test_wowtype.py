from configparser import ConfigParser
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SOURCE = Path(__file__).resolve().parents[1] / 'maintenance/scripts/cosmic-wowtype-settings'


class TestWowtype(unittest.TestCase):
    def check_images(self, folder):
        config = ConfigParser()
        config.read(folder / 'theme.conf')
        for section in config.values():
            if 'Image' in section:
                self.assertTrue((folder / section['Image']).is_file(), section['Image'])
        self.assertEqual(config['InputPanel/Background']['Image'], 'panel.svg')
        self.assertEqual(config['InputPanel/Highlight']['Color'], '#0EAF76')
        return config

    def test_offline_install(self):
        with tempfile.TemporaryDirectory() as home:
            def install():
                return subprocess.check_output(
                    [sys.executable, SOURCE / 'maintain', '--offline'],
                    env=dict(os.environ, HOME=home), text=True)

            install()
            for theme in ('wowtype-svg', 'wowtype-svg-dark'):
                with self.subTest(theme=theme):
                    # The bundled theme must also work without any vendor images.
                    self.check_images(SOURCE / 'themes' / theme)
                    dest = Path(home) / '.local/share/fcitx5/themes' / theme
                    config = self.check_images(dest)
                    vendor = Path('/usr/share/fcitx5/themes') / theme.replace('-svg', '')
                    for section, asset in [('Highlight', 'highlight'), ('PrevPage', 'prev'), ('NextPage', 'next')]:
                        png = vendor / (asset + '.png')
                        selected = config['InputPanel/' + section]['Image']
                        if png.is_file():
                            self.assertEqual(selected, png.name)
                            self.assertEqual((dest / png.name).read_bytes(), png.read_bytes())
                        else:
                            self.assertEqual(selected, asset + '.svg')
            self.assertEqual(install().strip(), 'Updated: none')
