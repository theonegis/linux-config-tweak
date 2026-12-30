"""Generate private Fontconfig files. Never install these aliases globally."""
from pathlib import Path
from xml.sax.saxutils import escape

YAHEI = ('Microsoft YaHei','Microsoft YaHei UI','微软雅黑')
PING = ('PingFang SC','苹方','.PingFang SC')
SERIF = ('Liberation Serif','Times New Roman')
FAMILIES = {
    'qq': PING + SERIF + YAHEI,
    'wemeet': YAHEI,
    'wechat': YAHEI[:2] + PING[:1] + ('Hiragino Sans GB','Source Han Sans CN',
              'Noto Sans CJK SC','Arial','Liberation Sans') + SERIF + ('serif',),
}
REJECT = {'wechat': ('Noto Sans CJK SC','Arial','Liberation Serif')}
MARKER = '  <!-- DAM private aliases -->'


def render(app, template):
    if template.count(MARKER) != 1:
        raise ValueError('缺少字体模板标记 '+app)
    families = FAMILIES[app]
    matches = ''.join(f'''  <match target="pattern">
    <test name="family" compare="eq" qual="first"><string>{escape(name)}</string></test>
    <edit name="family" mode="prepend" binding="strong">
      <string>OPPO Sans</string>
    </edit>
  </match>
''' for name in families)
    reject = ''.join(f'    <pattern><patelt name="family"><string>{escape(name)}</string></patelt></pattern>\n'
                     for name in REJECT.get(app,families))
    return template.replace(MARKER, matches+'  <selectfont><rejectfont>\n'+reject+
                            '  </rejectfont></selectfont>')


if __name__ == '__main__':
    import sys
    src = Path(sys.argv[1])
    print(render(src.stem,src.read_text()), end='')
