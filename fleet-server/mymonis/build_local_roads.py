"""Precompute road links for MyBus. Rerun via BAT with an optional combined SQLite path."""
import gzip,json,sqlite3,sys,time,urllib.request,math
from pathlib import Path
from contextlib import closing
ROOT=Path(__file__).parent
def paths(db):
 with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True)) as c:
  coords={str(i):[round(x,6),round(y,6)] for i,x,y in c.execute('SELECT id,lon,lat FROM przystanki WHERE lat BETWEEN 49 AND 51 AND lon BETWEEN 20 AND 23')}
  for line,v,stops in c.execute("SELECT numer,war_trasy,trasa FROM kierunki WHERE trim(numer) IN ('MONIS','BĄK') AND war_trasy LIKE 'MONIS:%' ORDER BY war_trasy LIKE 'MONIS:D%',length(trasa) DESC"):
   ids=[i.strip() for i in stops.split(',') if i.strip() in coords]
   if len(ids)>1:yield v,ids,[coords[i] for i in ids]
def build(db):
 out=ROOT/'local-roads.json.gz'
 data=json.loads(gzip.decompress(out.read_bytes())) if out.exists() else {'source':'OSRM routing.openstreetmap.de | © OpenStreetMap contributors, ODbL https://www.openstreetmap.org/copyright | estimated, not GPS','links':{}}
 links=data['links']
 for variant,ids,points in paths(db):
  keys=[a+':'+b for a,b in zip(ids,ids[1:])]
  missing=[i for i,k in enumerate(keys) if k not in links or links[k][0]!=points[i] or links[k][-1]!=points[i+1]]
  if not missing:continue
  start,end=min(missing),max(missing)+1
  coords=';'.join(f'{x},{y}' for x,y in points[start:end+1])
  url='https://routing.openstreetmap.de/routed-car/route/v1/driving/'+coords+'?overview=false&steps=true&geometries=geojson&continue_straight=true'
  time.sleep(1.3)
  try:
   with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'MyBus-Debica-roads/1.0'}),timeout=15) as f:r=json.load(f)
  except OSError as e:
   print(variant,e,flush=True)
   if getattr(e,'code',0)==429:break
   continue
  legs=r['routes'][0]['legs']
  assert len(legs)==end-start
  for i in missing:
   leg=legs[i-start]
   if max(w['distance'] for w in r['waypoints'][i-start:i-start+2])>200:continue
   path=[points[i]]
   for step in leg['steps']:
    for p in step['geometry']['coordinates']:
     if p!=path[-1]:path.append(p)
   path.append(points[i+1])
   links[keys[i]]=path
  tmp=out.with_suffix('.tmp')
  tmp.write_bytes(gzip.compress(json.dumps(data,separators=(',',':')).encode(),mtime=0))
  tmp.replace(out)
  print(variant,len(links),flush=True)
if __name__=='__main__':
 folder=Path.home()/'Desktop/SRG_PANEL_GPS/dane/data-updates'
 db=Path(sys.argv[1]) if len(sys.argv)>1 else folder/'generations'/json.loads((folder/'active.json').read_bytes())['generation']/'data/mybus-combined.sqlite'
 build(db)
