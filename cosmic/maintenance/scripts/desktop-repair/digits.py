from fontTools.ttLib import TTFont
from pathlib import Path
import sys
font=TTFont(sys.argv[1],recalcTimestamp=False)
digits={k:v for k,v in font.getBestCmap().items() if 48<=k<=57}
assert len(digits)==10
for table in font['cmap'].tables:
    if table.format==14:
        assert 0xfe0f in table.uvsDict
        table.uvsDict[0xfe0f]=[(k,digits.get(k,v)) for k,v in table.uvsDict[0xfe0f]]
    else:
        for k in digits:table.cmap.pop(k,None)
family='Chat Color Emoji'
for n in font['name'].names:
    if n.nameID in (1,3,4,6,16):
        n.string=(family if n.nameID!=6 else 'ChatColorEmoji').encode(n.getEncoding())
font.save(sys.argv[2])

check=TTFont(sys.argv[2])
assert not set(digits).intersection(check.getBestCmap())
assert 0x1f600 in check.getBestCmap()
assert 'Chat Color Emoji'==check['name'].getDebugName(1)
