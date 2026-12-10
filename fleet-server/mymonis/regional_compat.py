"""Fourth profile: base MKS/MONIS plus separately namespaced Rzeszow GTFS."""
from pathlib import Path
from types import SimpleNamespace
import json,threading,math
try:
 from .engine import Network,distance
 from .combined_compat import Combined
except ImportError:
 from engine import Network,distance
 from combined_compat import Combined
LOCK=threading.Lock()

def get_app(parent,profile='regional'):
 canonical=Path(getattr(parent,'regional_source_root',parent.root))
 root=canonical/profile
 pointer=canonical/(profile+'-active.json')
 if pointer.exists():
  name=json.loads(pointer.read_text(encoding='utf-8'))['directory'];root=canonical/name
  if root.resolve().parent!=canonical.resolve():raise ValueError('Invalid regional root')
 key=str(root.resolve())
 with LOCK:
  attr='_regionalApp' if profile=='regional' else '_'+profile+'App';old=getattr(parent,attr,None)
  if old is not None and old._key==key:return old
  data=json.loads((root/'data/schedules.json').read_text(encoding='utf-8'));n=Network(data,share_routes=True);n.import_departures(json.loads((root/'data/original-departures.json').read_text(encoding='utf-8')))
  app=SimpleNamespace(root=root,network=n,now=parent.now,vehicle_provider=parent.vehicle_provider,controller_provider=getattr(parent,'controller_provider',None),_key=key)
  n.live_provider=lambda:app.vehicle_provider() if app.vehicle_provider else [];n.current_day=lambda:app.now().date()
  app.shapes=json.loads((root/'data/gtfs-shapes.json').read_text(encoding='utf-8'));app.shape_cache={}
  app.pattern_trip={}
  for t in n.trips:app.pattern_trip.setdefault(t['_pattern'],t)
  def geometry(pattern,first,last):
   t=app.pattern_trip.get(pattern)
   if not t or not t.get('shapeId'):return None
   points=app.shapes.get(t['shapeId'],[])
   if len(points)<2:return None
   if pattern not in app.shape_cache:
    indexes=[];cursor=0
    for stop in t['route']:
     idx=min(range(cursor,len(points)),key=lambda i:(points[i][0]-stop['lat'])**2+((points[i][1]-stop['lon'])*.64)**2)
     if distance(stop,dict(lat=points[idx][0],lon=points[idx][1]))>500:app.shape_cache[pattern]=None;break
     indexes.append(idx);cursor=idx
    else:app.shape_cache[pattern]=indexes
   indexes=app.shape_cache[pattern]
   if indexes is None:return None
   return [n.stops[t['route'][first]['id']]]+[dict(lat=lat,lon=lon) for lat,lon in points[indexes[first]:indexes[last]+1]]+[n.stops[t['route'][last]['id']]]
  # Duże sieci (pociągi, MPK/PKS): planer potrzebuje kilku-kilkunastu sekund (zmierzone 8–11 s dla profilu wszystko).
  # 2026-12-08: myBus ma na stałe 5 s timeoutu odczytu (g4/c.b: 0x1388) — dłuższa odpowiedź = „brak wyników”.
  # Całe GetConnections musi zmieścić się w ~4 s, więc planer dostaje 3,5 s.
  app.plan_timeout=3.5
  app.route_geometry=geometry;setattr(parent,attr,app);return app

def handle(parent,method,q):return Combined(get_app(parent)).handle(method,q)

# Piąty profil (użytkownik 2026-12-07): MONIS + MPK Rzeszów + PKS Rzeszów, bez MKS.
# To ta sama baza MONIS zbudowana w katalogu regionalnym (z kursami GTFS); wersja z samej bazy,
# żeby każda codzienna aktualizacja regionalna była widoczna dla klienta.
def handle_rzeszow(parent,method,q):
 try:from .mybus_compat import Compat
 except ImportError:from mybus_compat import Compat
 import sqlite3
 app=get_app(parent);compat=Compat(app)
 if method=='CompareScheduleFile':
  with sqlite3.connect('file:'+str(app.root/'data/mybus-monis.sqlite')+'?mode=ro',uri=True) as c:version=c.execute('SELECT id_wersja FROM wersje').fetchone()[0]
  return 'application/xml','<int>'+('1' if q.get('nIdWersja')==str(version) and q.get('nGeneracja')=='1' else '0')+'</int>'
 return compat.handle(method,q)

# Szósty profil (użytkownik 2026-12-07 23:34): wszystko razem — MKS, MONIS, MPK i PKS Rzeszów, pociągi
# (PolRegio, Intercity, Koleje Małopolskie…) i FlixBus, z przesiadkami. Katalog wg wszystko-active.json.
def handle_all(parent,method,q):return Combined(get_app(parent,'wszystko')).handle(method,q)
