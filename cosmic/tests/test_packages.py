import tempfile
from pathlib import Path
from unittest import TestCase, mock

from dam import packages as p, performance


class TestDispatch(TestCase):
    def test_shared_inputs(self):
        self.assertEqual(set(p.INPUTS), {k.split('@')[1] for k in performance.BUILD})
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            installed = {'cosmic-comp':'installed\t1', 'cosmic-files':'installed\t1'}
            p.publish(installed, 1, root)
            inode = (root/'files').stat().st_ino
            self.assertEqual(p.publish(dict(installed, unrelated='installed\t1'), 2, root), [])
            self.assertEqual((root/'files').stat().st_ino, inode)
            self.assertEqual((root/'general').read_text(), '2')
            installed['cosmic-comp'] = 'unpacked\t2'
            self.assertEqual(p.publish(installed, 3, root), [])
            installed['cosmic-comp'] = 'installed\t2'
            self.assertEqual(set(p.publish(installed, 4, root)), {'comp','drag','terminal'})
            del installed['cosmic-files']
            self.assertEqual(p.publish(installed, 5, root), ['files'])
            installed['fcitx5'] = 'installed\t1'
            self.assertEqual(p.publish(installed, 6, root), ['terminal'])

    def test_quiet_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(p,'STATE',Path(tmp)), \
                mock.patch.object(p,'generation',side_effect=[1,2,2,2,3,3,3,3,3]), \
                mock.patch.object(p.time,'sleep'), mock.patch.object(p,'snapshot',return_value={}), \
                mock.patch.object(p,'publish',return_value=[]) as update:
            p.schedule()
            update.assert_called_once_with({},3,Path(tmp))

    def test_single_user_package_watcher(self):
        base = Path(__file__).resolve().parents[1]
        paths = [f for root in ('units','maintenance/systemd') for f in (base/root).glob('*.path')]
        self.assertEqual([p.name for p in paths if '/var/lib/dpkg/status' in p.read_text()],
                         ['dam-packages.path'])
        for key in performance.BUILD:
            unit = base/'units'/(key+'.path')
            if not unit.exists():
                unit = base/'maintenance/systemd'/(key.split('@')[0]+'@.path')
            self.assertIn('packages/%i',unit.read_text())
