from pathlib import Path
import json, hashlib, difflib
p,=Path('vendor').glob('libcosmic*/src/widget/responsive_menu_bar.rs')
data=p.read_text()
needle='.on_surface_action(action_message.clone())\n                    .window_id_maybe(core.main_window_id())'
assert data.count(needle)==2, p
new=data.replace('                    '+needle+',','                    /* Keep the menu in this window while the IME owns the keyboard grab. */,')
new=new.replace('.spacing(self.spacing)\n                    /* Keep the menu in this window while the IME owns the keyboard grab. */,','.spacing(self.spacing), // Use the existing in-window menu with Fcitx.')
patch=''.join(difflib.unified_diff(data.splitlines(True),new.splitlines(True),fromfile='a/'+str(p),tofile='b/'+str(p)))
print(patch)
Path('../menu.patch').write_text(patch)
ck=p.parents[2]/'.cargo-checksum.json'
checks=json.loads(ck.read_text())
key=str(p.relative_to(ck.parent))
assert hashlib.sha256(p.read_bytes()).hexdigest()==checks['files'][key]
p.write_text(new)
checks['files'][key]=hashlib.sha256(p.read_bytes()).hexdigest()
ck.write_text(json.dumps(checks))
