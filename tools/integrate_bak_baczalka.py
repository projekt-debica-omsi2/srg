"""Install the user-requested six-trip duty; preserve other duties and route drafts."""
import json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
source=ROOT/'data/kursowki/Bak-Travel-Baczalka.json'
duty=json.loads(source.read_text(encoding='utf-8-sig'))
assert len(duty['trips'])==6
asset=ROOT/'app/src/main/assets/index.html'
h=asset.read_text(encoding='utf-8')
m=re.search(r'const MANUAL_DUTIES=(\[[\s\S]*?\n\]);',h)
assert m
duties=json.loads(m[1]);duties=[x for x in duties if x['id']!=duty['id']]+[duty]
h=h[:m.start()]+'const MANUAL_DUTIES='+json.dumps(duties,ensure_ascii=False,indent=2)+';'+h[m.end():]
asset.write_text(h,encoding='utf-8')
print('Installed BĄK BĄCZAŁKA: six sequential courses, original editor IDs retained.')
