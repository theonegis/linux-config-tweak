import configparser
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

import theme
import normalize
from PIL import Image


class ThemeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.icons = Path(tmp.name) / 'icons'
        self.icons.mkdir()
        self.target = self.icons / theme.NAME

    def test_refresh_restores_only_owned_theme(self):
        stamp = self.icons/'inputs'
        theme.refresh(self.target, [], set(), stamp)
        self.assertFalse(self.target.exists())
        theme.install(self.target, [])
        theme.refresh(self.target, [], set(), stamp)
        path = self.target/'index.theme'
        with patch.object(theme,'build') as build:
            theme.refresh(self.target, [], set(), stamp)
            build.assert_not_called()
        path.unlink()
        theme.refresh(self.target, [], set(), stamp)
        theme.validate(self.target)
        path.write_text('custom')
        with self.assertRaises(ValueError):
            theme.refresh(self.target, [], {'new'}, stamp)
        self.assertEqual(path.read_text(), 'custom')

    def test_real_theme_and_variants(self):
        theme.install(self.target, [])
        lookup = theme.lookup(theme.NAME, [self.icons])
        for key in ('aurora-dict', 'aurora-pdf', 'aurora-tex', 'BiliMusic',
                    'battery-level-30-charging-symbolic', 'edit-find-symbolic',
                    'network-wireless-signal-excellent-symbolic', 'folder-symbolic'):
            path = theme.find(lookup, key)
            self.assertTrue(path and path.is_relative_to(self.target), key)
        self.assertIn('Inherits=Colloid,Adwaita,hicolor', (self.target/'index.theme').read_text())
        index = configparser.ConfigParser(interpolation=None)
        index.read(self.target/'index.theme')
        for section, name, data in theme.symbolic():
            path = theme.find(lookup, name+'-symbolic')
            svg = self.target/section/'symbolic'/(name+'-symbolic.svg')
            self.assertEqual(svg.read_bytes(), data)
            self.assertEqual(path, svg.with_suffix('.symbolic.png'))
            with Image.open(path) as mask:
                # GTK 3 scales symbolic PNGs by requested size / directory Size.
                directory = index[section+'/symbolic']
                self.assertEqual(directory['Type'], 'Scalable')
                self.assertEqual(mask.size, (directory.getint('Size'),)*2, name)
                self.assertEqual(mask.getchannel('A').getextrema(), (0, 255), name)
                self.assertEqual(mask.convert('RGB').getbbox(), None, name)
        for f in self.target.rglob('*.svg'):
            ElementTree.parse(f)
        self.assertEqual(len({x.read_bytes() for x in self.target.glob('status/symbolic/battery-level-*.svg')}), 33)

    def test_paired_icons(self):
        theme.install(self.target, [])
        apps = self.target/'apps'
        pairs = list((apps/'scalable').glob('colloid-*-color.svg'))
        self.assertEqual(len(pairs), 29)
        self.assertEqual(len(list((apps/'symbolic').glob('*.svg'))) -
                         len(list((apps/'symbolic').glob('*-symbolic.svg'))), 8)
        for path in pairs:
            key = path.name.removeprefix('colloid-').removesuffix('-color.svg')
            svg = path.read_bytes()
            self.assertIn(b'linearGradient', svg)
            plain = apps/'symbolic'/f'{key}.svg'
            if not plain.exists():
                plain, = self.target.glob(f'*/symbolic/{key}-symbolic.svg')
            self.assertNotIn(b'linearGradient', plain.read_bytes())
            self.assertTrue(normalize.vector_alpha(plain.read_bytes()).getbbox())

    def test_only_grayscale_parent_apps_get_color_alternatives(self):
        folder = self.icons/'Colloid/apps/scalable'
        folder.mkdir(parents=True)
        for name in ('gray', 'red'):
            (folder/f'{name}.svg').write_text(
                f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
                f'<circle fill="{name}" cx="12" cy="12" r="10"/></svg>')
        theme.install(self.target, [], ['gray', 'red', 'absent', '../unsafe'])
        variants = list((self.target/'apps/scalable').glob('*-color.png'))
        self.assertEqual([p.name for p in variants], ['colloid-gray-color.png'])
        with Image.open(variants[0]) as image:
            r, g, b, a = image.getpixel((image.width//2, image.height//2))
            self.assertTrue(b > r and a == 255)
            self.assertEqual(image.getpixel((0, 0))[3], 0)

    def test_privacy_outlines(self):
        icons = {name: data for _, name, data in theme.symbolic()}
        names = ("microphone-sensitivity-high", "camera-web", "video-display", "screenshot",
                 "input-mouse", "audio-speakers", "security-high")
        self.assertEqual(len({icons[name] for name in names}), len(names))
        for name in names:
            self.assertIn(b'stroke="currentColor"', icons[name])

    def test_app_size_and_center(self):
        padded = self.icons/'padded.png'
        im = Image.new('RGBA', (80, 120))
        im.paste('red', (4, 6, 44, 86))
        im.save(padded)
        theme.install(self.target, [('test-rectangle', padded)])
        for path in (self.target/'apps/scalable').iterdir():
            if path.suffix == '.svg':
                self.assertNotIn(b'<image', path.read_bytes())
                alpha = normalize.vector_alpha(normalize.static_svg(path.read_bytes()))
            else:
                with Image.open(path) as image:
                    alpha = image.getchannel('A')
            self.assertEqual(alpha.size, (512, 512))
            x, y, r, b = alpha.point(lambda v: 255 if v >= 128 else 0).getbbox()
            self.assertAlmostEqual(max(r-x, b-y), 448, delta=1, msg=path.name)
            self.assertAlmostEqual((x+r)/2, 256, delta=1, msg=path.name)
            self.assertAlmostEqual((y+b)/2, 256, delta=1, msg=path.name)
            if path.stem == 'test-rectangle':
                self.assertAlmostEqual((r-x)/(b-y), 0.5, places=2)

    def test_drawings_and_unite_aliases(self):
        keys = theme.artwork()
        self.assertEqual(len(keys), 32)
        self.assertNotIn(b'<image', keys['view-app-grid'])
        self.assertIn(('actions', 'view-app-grid'), [(a,b) for a,b,_ in theme.symbolic()])
        self.assertTrue({'jp.ne.ibis.ibisOffice', 'input-remapper', 'ai.storyteller.wordcraft'} <= keys.keys())
        entries = [('jp.ne.ibis.ibisOffice', 'libreoffice'),
                   ('input-remapper-gtk', 'org.kde.plasma.manage-inputmethod'),
                   ('ai.storyteller.wordcraft', 'unite-app-icons-example')]
        extra, report = theme.plan(entries, None, None)
        self.assertEqual(extra, [('unite-app-icons-example', 'ai.storyteller.wordcraft')])
        self.assertEqual(sum('建议改用' in status for key, status in report), 2)
        theme.install(self.target, extra)
        folder = self.target/'apps/scalable'
        self.assertEqual((folder/'unite-app-icons-example.svg').read_bytes(), keys['ai.storyteller.wordcraft'])
        self.assertFalse((folder/'libreoffice.svg').exists())
        lookup = theme.lookup(theme.NAME, [self.icons])
        for name in keys:
            self.assertEqual(theme.find(lookup, name), folder/(name+'.svg'))

    def test_owned_update_and_uninstall(self):
        missing = theme.SRC / 'apps/aurora-pdf.svg'
        theme.install(self.target, [('my-app', missing)])
        self.assertTrue((self.target/'apps/scalable/my-app.svg').exists())
        theme.install(self.target, [])
        self.assertFalse((self.target/'apps/scalable/my-app.svg').exists())
        theme.uninstall(self.target)
        self.assertFalse(self.target.exists())

    def test_no_overwrite(self):
        self.target.mkdir()
        with self.assertRaises(ValueError):
            theme.install(self.target, [])
        self.target.rmdir()
        theme.install(self.target, [])
        (self.target/'apps/scalable/aurora-dict.svg').write_text('changed')
        with self.assertRaises(ValueError):
            theme.uninstall(self.target)
        with self.assertRaises(ValueError):
            theme.install(self.target, [])

    def test_bad_names_and_links(self):
        for s in ('..', '../evil', '/etc/test', 'x/y', 'x\n', '', 'a'*300):
            self.assertFalse(theme.safe(s))
        self.target.symlink_to(self.icons)
        with self.assertRaises(ValueError):
            theme.install(self.target, [])

    def test_failure_preserves_previous_theme(self):
        theme.install(self.target, [])
        with patch.object(theme, 'build', side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                theme.install(self.target, [])
        self.assertTrue((self.target/'index.theme').is_file())
        theme.uninstall(self.target)

    def test_bind_and_restore_user_and_system(self):
        import launchers
        state = self.icons/'state'
        folder = self.icons/'user'
        folder.mkdir()
        old = '[Desktop Entry]\r\nName=测试\r\nIcon=libreoffice\r\nExec=example %F\r\n[Desktop Action Foo]\r\nIcon=old'
        user = folder/'test.desktop'
        user.write_bytes(old.encode())
        system = self.icons/'other.desktop'
        system.write_text('[Desktop Entry]\nName=Example\n')
        launchers.bind(folder, state, user.name, user, 'jp.ne.ibis.ibisOffice')
        launchers.bind(folder, state, system.name, system, 'prerex')
        self.assertEqual(user.read_bytes(), old.replace('libreoffice', 'jp.ne.ibis.ibisOffice').encode())
        self.assertIn('Icon=prerex', (folder/system.name).read_text())
        self.assertNotIn('Icon=', system.read_text())
        launchers.unbind(folder, state)
        self.assertEqual(user.read_bytes(), old.encode())
        self.assertFalse((folder/system.name).exists())

    def test_edited_launcher_is_preserved(self):
        import launchers
        user = self.icons/'a.desktop'
        state = self.icons/'state'
        user.write_text('[Desktop Entry]\nName=A\n')
        launchers.bind(self.icons, state, user.name, user, 'a')
        user.write_text('manual edit')
        with self.assertRaises(ValueError):
            launchers.unbind(self.icons, state)
        self.assertEqual(user.read_text(), 'manual edit')
