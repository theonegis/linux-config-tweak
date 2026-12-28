import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from dam import caps, keyboards as kb, shortcuts


class Keyboards(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.root = self.home/'input'
        self.board = kb.Keyboard('USB Keyboard','USB Keyboard','abc',(125,126),'node1')
        config = self.home / caps.CONFIG
        config.parent.mkdir(parents=True)
        config.write_text('{"autoload": {}}')
        profile = self.home / shortcuts.PROFILE
        profile.parent.mkdir(parents=True)
        profile.write_bytes((Path(__file__).resolve().parents[1]/'shortcuts.ron').read_bytes())
        shortcuts.maintain(self.home)

    def add(self, n, name='USB Keyboard', bus=3, phys='usb-1/input0', keys=(15,30,44,57,125)):
        d = self.root / f'event{n}' / 'device'
        (d/'capabilities').mkdir(parents=True)
        (d/'id').mkdir()
        mask = sum(1<<key for key in keys)
        for f, text in {'id/bustype':f'{bus:04x}', 'id/product':'0110','id/vendor':'0400',
                        'phys':phys, 'name':name, 'uniq':'', 'capabilities/ev':'3',
                        'capabilities/key':f'{mask>>64:x} {mask & ((1<<64)-1):x}'}.items():
            (d/f).write_text(text+'\n')

    def test_discovery(self):
        self.add(1)
        self.add(2,'USB Keyboard Media',keys=(115,116))
        self.add(3,bus=5,phys='bt',keys=(15,30,44,57,125,126))
        self.add(4,'input-remapper keyboard')
        self.add(5,phys='input-remapper/usb-1')
        self.add(6,caps.DEVICE,17)
        self.add(7,'Touchpad',phys='usb-3',keys=(15,30))
        self.add(8,'Yubico YubiKey',phys='usb-4')
        self.assertEqual([(b.key,b.supers) for b in kb.discover(self.root)],
                         [('USB Keyboard',(125,)),('USB Keyboard 2',(125,126))])

    def test_separate_side_and_keyboard(self):
        left, hold, right, hold_right = kb.rules(self.board,[])
        self.assertEqual([e['code'] for e in left['input_combination']],[125,15])
        self.assertEqual([e['code'] for e in right['input_combination']],[126,15])
        self.assertIn('KEY_RIGHTMETA', hold_right['output_symbol'])
        self.assertIn('KEY_LEFTMETA', hold['output_symbol'])
        self.assertIn('KEY_F16',hold['output_symbol'])
        self.assertIn('KEY_F18',right['output_symbol'])
        self.assertNotIn('dampicker',str(left))
        self.assertNotEqual(kb.ident(self.board), kb.ident(kb.Keyboard('BT','BT','abc',(125,),'x')))

    def test_preserve_original_and_conflicts(self):
        folder=self.home/kb.PRESETS/self.board.name
        folder.mkdir(parents=True)
        extra = {'input_combination':[{'type':1,'code':58}], 'output_symbol':'KEY_ESC'}
        preset=folder/'Work.json'
        preset.write_text(json.dumps([extra]))
        _, path, data = kb.plan(self.home,self.board,{self.board.key:'Work'})
        self.assertEqual(json.loads(data)[0],extra)
        self.assertNotEqual(path,preset)
        self.assertEqual(json.loads(preset.read_text()),[extra])
        for code in (15,125,126):
            with self.assertRaises(ValueError):
                kb.rules(self.board,[{'input_combination':[{'type':1,'code':code}]}])
        with self.assertRaises(ValueError):
            kb.plan(self.home,self.board,{self.board.key:'../other'})

    @patch.object(kb.time,'sleep')
    @patch.object(kb,'state')
    @patch.object(caps,'query',return_value='b true')
    def test_apply_idempotence_and_repair(self, query, state, _):
        state.side_effect=['UNKNOWN','RUNNING','RUNNING','RUNNING','RUNNING']
        kb.apply(self.home,self.board,{},'service')
        kb.apply(self.home,self.board,{},'service')
        self.assertEqual(query.call_count,2)
        _,path,data=kb.plan(self.home,self.board,{})
        path.unlink()
        kb.apply(self.home,self.board,{},'service')
        self.assertEqual(query.call_count,4)
        self.assertEqual(path.read_bytes(),data)
        self.assertFalse((self.home/caps.PRESET).exists())

    @patch.object(caps,'active_session',return_value=True)
    @patch.object(kb,'discover')
    def test_no_keyboard_or_missing_commit(self, discover, active):
        discover.return_value=[]
        self.assertIn('等待',kb.maintain(self.home))
        discover.return_value=[self.board]
        (self.home/'.config/cosmic'/shortcuts.ENTRY).unlink()
        with self.assertRaises(ValueError):
            kb.maintain(self.home)
        self.assertFalse((self.home/kb.PRESETS).exists())

    @patch.object(kb,'state',return_value='RUNNING')
    def test_no_override_unknown_manual_preset(self, state):
        with self.assertRaises(ValueError):
            kb.apply(self.home,self.board,{},'service')
        self.assertFalse((self.home/kb.PRESETS).exists())

    def test_caps_alt_without_super(self):
        self.add(1,keys=(15,30,44,57,56,58,100))
        board, = kb.discover(self.root)
        self.assertEqual(board.supers, ())
        self.assertEqual(board.extras, (56,58))
        new = kb.rules(board,[])
        expected = json.loads(caps.changes(self.home)[caps.PRESET][1])
        for entry in expected:
            for key in entry['input_combination']:
                key['origin_hash'] = board.origin
        self.assertEqual(new, expected[:2])
        self.assertEqual(new[1]['output_symbol'], 'KEY_F17')
        self.assertFalse(new[1]['release_combination_keys'])
        self.assertEqual(new[0]['output_symbol'],caps.MACRO)

    def test_copy_only_overrides_requested_keys(self):
        self.add(1,keys=(15,30,44,57,56,58,125,126))
        board, = kb.discover(self.root)
        old = [{'input_combination':[{'type':1,'code':c} for c in codes],
                'output_symbol':'KEY_ESC'} for codes in [(58,), (56,15), (56,30), (29,15)]]
        before = json.dumps(old)
        rules = kb.rules(board,old)
        self.assertEqual(len(rules),8)
        self.assertEqual(rules[:2],old[2:])
        self.assertEqual(json.dumps(old),before)
        self.assertEqual(set(kb.features([board])),{'Caps','Alt+Tab','Super+Tab'})
        self.assertEqual(kb.rules(board,old),rules)
        for codes in [(56,), (58,30)]:
            with self.assertRaises(ValueError):
                kb.rules(board,[{'input_combination':[{'type':1,'code':c} for c in codes]}])

    def test_old_super_profile_upgrade(self):
        old=kb.rules(self.board,[])
        board=kb.Keyboard('USB Keyboard','USB Keyboard','abc',(125,126),'node1',(56,58))
        current=kb.rules(board,[])
        self.assertEqual(current[2:],old)
        self.assertEqual([r['output_symbol'] for r in current[:2]],[caps.MACRO,caps.ALT_TAB])

    @patch.object(caps,'active_session',return_value=True)
    @patch.object(kb,'discover')
    def test_require_trigger_and_window_binding(self, discover, active):
        discover.return_value=[kb.Keyboard('USB','USB','abc',(125,),'node1',(56,58))]
        fcitx=self.home/caps.FCITX
        fcitx.parent.mkdir(parents=True)
        fcitx.write_text('[Hotkey]\n[Hotkey/TriggerKeys]\n0=Hangul\n')
        with self.assertRaisesRegex(ValueError,'Ctrl\\+Space'):
            kb.maintain(self.home)
        fcitx.write_bytes(caps.trigger(fcitx.read_bytes()))
        live=self.home/'.config/cosmic'/shortcuts.ENTRY
        live.write_text(live.read_text().replace('XF86Launch8','XF86Launch6'))
        with self.assertRaisesRegex(ValueError,'Alt\\+Tab'):
            kb.maintain(self.home)
