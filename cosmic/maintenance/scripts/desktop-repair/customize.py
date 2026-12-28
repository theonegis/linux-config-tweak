from pathlib import Path
import json,hashlib
import sys
hist=sys.argv[1:]==['history']
root=next(Path('.').glob('cosmic-applets-*/' if hist else 'cosmic-notifications-*/'))
def change(name,changes):
 p=root/name
 s=p.read_text()
 saved=Path('original')/name
 saved.parent.mkdir(parents=True,exist_ok=True)
 if not saved.exists():saved.write_text(s)
 for a,b in changes:
  assert a in s,a
  s=s.replace(a,b)
 p.write_text(s)
 if name.startswith('vendor/'):
  vendor=root/'vendor'/Path(name).parts[1]
  idx=vendor/'.cargo-checksum.json'
  data=json.loads(idx.read_text())
  data['files'][str(p.relative_to(vendor))]=hashlib.sha256(p.read_bytes()).hexdigest()
  idx.write_text(json.dumps(data,separators=(',',':')))
if hist:
 change('cosmic-applet-notifications/src/lib.rs',[('rich_text(markup::html_to_spans(&n.body))','rich_text(markup::html_to_spans(&n.body)).font(cosmic::font::default())')])
else:
 change('src/app.rs',[('radius_xs()', 'radius_s()'),('rad_xs','rad_s'),('rich_text(html_to_spans(&n.body)).size(12.0)','rich_text(html_to_spans(&n.body)).font(cosmic::font::default()).size(12.0)')])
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
change(target,changes)
if hist: sys.exit(0)
change('vendor/libcosmic/src/theme/style/iced.rs',[('Button::Card => corner_radii.radius_xs','Button::Card => corner_radii.radius_s')])
change('vendor/libcosmic/src/widget/cards.rs',[('radius_xs','radius_s')])
