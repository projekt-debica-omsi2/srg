"""Road geometry for confirmed local stop sequences in the combined MyBus profiles."""
from functools import lru_cache
from pathlib import Path
from contextlib import closing
from xml.etree import ElementTree as ET
import sqlite3,gzip,json
if __package__:from .build_combined import local_terminal_path
else:from build_combined import local_terminal_path

ROADS=Path(__file__).with_name('local-roads.json.gz')

@lru_cache(maxsize=1)
def links(stamp):
 return json.loads(gzip.decompress(ROADS.read_bytes()))['links']

def geometry():
 try:return links(ROADS.stat().st_mtime_ns)
 except (OSError,ValueError,EOFError):return {}

def close(p,q):
 return max(abs(float(a)-float(b)) for a,b in zip(p,q))<0.0001

def add_points(segment,points):
 for x,y in points:ET.SubElement(segment,'P',x=str(x),y=str(y))

def route(app,q):
 variant=q.get('cRouteVariant','').strip()
 if not variant.startswith('MONIS:') or q.get('nIdKursu','') not in ('','0','-1'):return
 db=app.root/'data/mybus-combined.sqlite'
 if not db.is_file():return
 with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True)) as c:
  row=c.execute("SELECT numer,opis_tabl,trasa FROM kierunki WHERE war_trasy=? AND trim(numer) IN ('MONIS','BĄK')",(variant,)).fetchone()
  if not row:return
  line,title,raw=row
  raw=local_terminal_path(c,line,title,raw)
  ids=[x.strip() for x in raw.split(',') if x.strip().isdigit()]
  coords={str(i):(x,y) for i,x,y in c.execute('SELECT id,lon,lat FROM przystanki WHERE id IN ('+','.join('?'*len(ids))+') AND lat BETWEEN 49 AND 51 AND lon BETWEEN 20 AND 23',ids)}
 ids=[i for i in ids if i in coords]
 if len(ids)<2:return
 roads=geometry()
 root=ET.Element('R',r=q.get('cRoute') or line.strip(),t=variant,op=title)
 for a,b in zip(ids,ids[1:]):
  points=roads.get(a+':'+b)
  if not points or not close(points[0],coords[a]) or not close(points[-1],coords[b]):return
  add_points(ET.SubElement(root,'S',i1=a,i2=b),points)
 ET.SubElement(root,'S',i1=ids[-1],i2=ids[-1])
 root.set('geometrySource','OSRM / OpenStreetMap (estimated)')
 return ET.tostring(root,encoding='utf-8')

def expand(body):
 # Online departure taps may supply only a course ID. Preserve authoritative
 # stop IDs, the terminal segment and any existing detailed geometry.
 root=ET.fromstring(body)
 if root.get('geometrySource') or not root.get('t','').startswith('MONIS:'):return body
 roads=geometry()
 changed=False
 for seg in root.findall('S'):
  points=roads.get(seg.get('i1','')+':'+seg.get('i2',''))
  if not points or len(seg)!=2 or any(p.tag!='P' for p in seg):continue
  if not all(close(p,(node.get('x'),node.get('y'))) for p,node in zip((points[0],points[-1]),seg)):continue
  seg[:]=[]
  add_points(seg,points)
  changed=True
 if not changed:return body
 root.set('geometrySource','OSRM / OpenStreetMap (estimated)')
 return ET.tostring(root,encoding='utf-8')
