import contextlib
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1] / 'system'
SPEC = importlib.util.spec_from_file_location('greeter', ROOT / 'greeter.py')
greeter = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(greeter)
greeter.BASE = ROOT


class LoginIconTest(unittest.TestCase):
    def test_all_symbolic_states(self):
        expected = set('application-menu applications-accessibility input-keyboard system-users '
                       'system-suspend system-reboot system-shutdown object-select system-lock-screen '
                       'document-properties image-red-eye network-wired network-wired-disconnected'.split())
        expected.update('network-wireless-signal-' + level for level in ('weak', 'ok', 'good', 'excellent'))
        expected.update(f'cosmic-applet-battery-level-{level}{limited}{charging}'
                        for level in (0, 5, 10, 20, 35, 50, 80, 90, 100)
                        for limited in ('', '-limited') for charging in ('', '-charging'))
        assets = list((ROOT / 'greeter-icons').glob('*.svg'))
        self.assertEqual({p.stem for p in assets}, {i + '-symbolic' for i in expected})
        for icon in assets:
            svg = ET.parse(icon).getroot()
            self.assertEqual(svg.get('viewBox'), '0 0 24 24')
            self.assertEqual(svg.get('stroke-width'), '1.9')
            self.assertEqual(svg.get('stroke'), 'currentColor')

    def test_color_fallback_and_repair(self):
        stock = '[Icon Theme]\nInherits=hicolor,breeze\nDirectories=actions/16\n\n[actions/16]\nSize=16\n'
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            for name in greeter.ICONS:
                theme = Path(tmp) / name
                theme.mkdir()
                index = theme / 'index.theme'
                index.write_text(stock)
                greeter.login_icons(theme)
                updated = index.read_text()
                self.assertIn('Directories=dam-login,actions/16', updated)
                self.assertEqual('Inherits=Colloid-Light,' in updated, name != 'Colloid-Light')
                power = theme / 'dam-login/system-shutdown-symbolic.svg'
                power.write_text('broken')
                greeter.login_icons(theme)
                self.assertEqual(index.read_text(), updated)
                self.assertEqual((theme / 'index.theme.before-dam-login').read_text(), stock)
                self.assertEqual(power.read_bytes(), (ROOT / 'greeter-icons' / power.name).read_bytes())
