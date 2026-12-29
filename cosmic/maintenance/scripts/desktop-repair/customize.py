from pathlib import Path
import json,hashlib
import sys
hist=sys.argv[1:]==['history']
root,=Path('.').glob('cosmic-applets-*/' if hist else 'cosmic-notifications-*/')
report=Path('features.json')
report.unlink(missing_ok=True)
marker=Path('all-native')
marker.unlink(missing_ok=True)
features={}
pending={}

def change(name,feature,changes):
 p=root/name
 before=pending.get(p,p.read_text())
 s=before
 for old,new in changes:
  # Protect completed sites, including replacements containing their old prefix.
  if new and new in s and new not in old:
   rest=s.replace(new,'')
   if old in rest: raise ValueError(f'{p}: mixed {feature} sites')
   continue
  if old not in s: raise ValueError(f'{p}: unknown {feature} source')
  s=s.replace(old,new)
 features[feature]='apply' if s!=before else 'upstream'
 if s!=before: pending[p]=s

body='rich_text('+('markup::' if hist else '')+'html_to_spans(&n.body))'
app='cosmic-applet-notifications/src/lib.rs' if hist else 'src/app.rs'
suffix='' if hist else '.size(12.0)'
if (root/app).read_text().count(body)!=1:
 raise ValueError('Unknown notification body')
change(app,'body',[(body+suffix,body+'.font(cosmic::font::default())'+suffix)])
if not hist:
 change(app,'popup',[('radius_xs()', 'radius_s()'),('rad_xs','rad_s')])
target=('vendor/' if hist else '')+'cosmic-notifications-util/src/markup.rs'
changes=[('Color, Font,','Color,'),('let mut font = Font::default();','''let mut font = cosmic::font::default();
        if content.chars().next().is_some_and(is_han) {
            font.family = cosmic::iced::font::Family::Name("OPPO Sans");
        }'''), ('impl Format {','''fn is_han(c: char) -> bool {
    matches!(c as u32, 0x3000..=0x303f | 0x3400..=0x4dbf | 0x4e00..=0x9fff | 0xf900..=0xfaff | 0xff01..=0xff60 | 0x20000..=0x323af)
}

impl Format {'''), ('buffer.push(format.span(&bytes.as_utf8_str(), link_color));','''let raw = bytes.as_utf8_str();
                    let mut start = 0;
                    let mut han = false;
                    for (i, ch) in raw.char_indices() {
                        if is_han(ch) != han {
                            if i > start { buffer.push(format.span(&raw[start..i], link_color)); }
                            start = i;
                            han = !han;
                        }
                    }
                    if start < raw.len() { buffer.push(format.span(&raw[start..], link_color)); }''')]
if 'fn sanitize_html(' in (root/target).read_text():
 changes[0]=('        Font,','')
 changes[2]=('fn sanitize_html(',changes[2][1].replace('impl Format {','fn sanitize_html('))
 changes[3]=('buffer.push(sanitize_html(tags, &bytes.as_utf8_str()));',changes[3][1].replace('format.span(', 'sanitize_html(tags, ').replace(', link_color)', ')'))
# The default text font can land independently of the user's Han fallback.
mark=(root/target).read_text()
old,new=changes[1]
font=new.splitlines()[0]
if old in mark:
 change(target,'font',[changes[0],(old,font)])
elif font in mark:
 features['font']='upstream'
else:
 raise ValueError('Unknown notification span font')
change(target,'han',[(font,new),*changes[2:]])
if not hist:
 change('vendor/libcosmic/src/theme/style/iced.rs','button',[('Button::Card => corner_radii.radius_xs','Button::Card => corner_radii.radius_s')])
 change('vendor/libcosmic/src/widget/cards.rs','cards',[('radius_xs','radius_s')])

# Validate every source shape before writing to the disposable build tree.
for p,s in pending.items():
 name=p.relative_to(root)
 saved=Path('original')/name
 saved.parent.mkdir(parents=True,exist_ok=True)
 if not saved.exists():saved.write_bytes(p.read_bytes())
 p.write_text(s)
 if name.parts[0]=='vendor':
  vendor=root/'vendor'/name.parts[1]
  idx=vendor/'.cargo-checksum.json'
  data=json.loads(idx.read_text())
  data['files'][str(p.relative_to(vendor))]=hashlib.sha256(p.read_bytes()).hexdigest()
  idx.write_text(json.dumps(data,separators=(',',':')))
report.write_text(json.dumps(features,sort_keys=True))
if not pending:marker.touch()
