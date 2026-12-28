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
try:from .lazy_catalog import compact_trips,shape
except ImportError:from lazy_catalog import compact_trips,shape
LOCKS={profile:threading.Lock() for profile in ('regional','wszystko')}

def _profile_root(parent,profile):
 canonical=Path(getattr(parent,'regional_source_root',parent.root))
 root=canonical/profile
 pointer=canonical/(profile+'-active.json')
 if pointer.exists():
  name=json.loads(pointer.read_text(encoding='utf-8'))['directory'];root=canonical/name
  if root.resolve().parent!=canonical.resolve():raise ValueError('Invalid regional root')
 return root

def get_app(parent,profile='regional'):
 root=_profile_root(parent,profile)
 key=str(root.resolve())
 with LOCKS[profile]:
  attr='_regionalApp' if profile=='regional' else '_'+profile+'App';old=getattr(parent,attr,None)
  if old is not None and old._key==key:return old
  n=Network({'trips':compact_trips(root/'data/schedules.json')},share_routes=True);n.import_departures(json.loads((root/'data/original-departures.json').read_text(encoding='utf-8')))
  app=SimpleNamespace(root=root,network=n,now=parent.now,vehicle_provider=parent.vehicle_provider,controller_provider=getattr(parent,'controller_provider',None),_key=key)
  n.live_provider=lambda:app.vehicle_provider() if app.vehicle_provider else [];n.current_day=lambda:app.now().date()
  shapes=root/'data/gtfs-shapes.json';app.shape_cache={}
  app.pattern_trip={}
  for t in n.trips:app.pattern_trip.setdefault(t['_pattern'],t)
  def geometry(pattern,first,last):
   t=app.pattern_trip.get(pattern)
   if not t or not t.get('shapeId'):return None
   if not shapes.is_file():return None
   points=shape(shapes,shapes.stat().st_mtime_ns,t['shapeId'])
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
  # National APKs allow a longer request so a rail + city transfer search
  # can finish. Existing local profiles keep their short response budget.
  app.plan_timeout=20 if profile=='wszystko' else 3.5
  app.route_geometry=geometry
  # Build the expensive GPS indexes in the loader thread, before exposing
  # this generation to concurrent requests.
  try:from .regional_live import bus_index,rail_index
  except ImportError:from regional_live import bus_index,rail_index
  bus_index(n);rail_index(n)
  with _jobs_lock:
   board=parent.__dict__.get('_loadingBoards',{}).pop(profile,None)
   if board and board._key==key:
    for field in ('_compatInfo','_compatVehicleTrips','_combinedStops'):
     setattr(app,field,getattr(board,field))
   setattr(parent,attr,app)
  return app

_jobs_lock=threading.Lock()

def live_app(parent,profile='regional'):
 # An initial GPS request must not wait behind parsing a country-wide schedule.
 # Keep serving the last loaded data during an atomic profile switch.
 import logging,time
 attr='_regionalApp' if profile=='regional' else '_'+profile+'App'
 with _jobs_lock:
  jobs=parent.__dict__.setdefault('_profile_jobs',{})
  last,thread=jobs.get(profile,(-float('inf'),None))
  if (not thread or not thread.is_alive()) and time.monotonic()-last>30:
   def load():
    try:get_app(parent,profile)
    except Exception:logging.exception('Cannot refresh %s map profile',profile)
   thread=threading.Thread(target=load,name='mybus-'+profile,daemon=True)
   jobs[profile]=(time.monotonic(),thread)
   thread.start()
 return getattr(parent,attr,None) or parent

def request_app(parent,method,profile='regional'):
 if method not in ('GetVehicles','GetTimeTableReal','GetDepartureInfo'):
  return get_app(parent,profile)
 app=live_app(parent,profile)
 if app is not parent or method=='GetVehicles':return app
 # The phone's stop IDs refer to the requested generation. Read its
 # indexed timetable immediately, even while the GTFS graph is loading.
 # Only local controller matches are available until the graph is ready.
 root=_profile_root(parent,profile)
 key=str(root.resolve())
 with _jobs_lock:
  app=getattr(parent,'_'+profile+'App',None)
  if app is not None:return app
  boards=parent.__dict__.setdefault('_loadingBoards',{})
  board=boards.get(profile)
  if board is None or board._key!=key:
   board=boards[profile]=SimpleNamespace(root=root,network=parent.network,now=parent.now,
    vehicle_provider=parent.vehicle_provider,controller_provider=getattr(parent,'controller_provider',None),
    _key=key,_boardOnly=True,_compatInfo={},_compatVehicleTrips={},_combinedStops={})
  return board

def handle(parent,method,q):return Combined(request_app(parent,method)).handle(method,q)

# Piąty profil (użytkownik 2026-12-07): MONIS + MPK Rzeszów + PKS Rzeszów, bez MKS.
# To ta sama baza MONIS zbudowana w katalogu regionalnym (z kursami GTFS); wersja z samej bazy,
# żeby każda codzienna aktualizacja regionalna była widoczna dla klienta.
def handle_rzeszow(parent,method,q):
 try:from .mybus_compat import Compat
 except ImportError:from mybus_compat import Compat
 import sqlite3
 app=request_app(parent,method);compat=Compat(app)
 if method=='CompareScheduleFile':
  with sqlite3.connect('file:'+str(app.root/'data/mybus-monis.sqlite')+'?mode=ro',uri=True) as c:version=c.execute('SELECT id_wersja FROM wersje').fetchone()[0]
  return 'application/xml','<int>'+('1' if q.get('nIdWersja')==str(version) and q.get('nGeneracja','1')=='1' else '0')+'</int>'
 return compat.handle(method,q)

# Szósty profil (użytkownik 2026-12-07 23:34): wszystko razem — MKS, MONIS, MPK i PKS Rzeszów, pociągi
# (PolRegio, Intercity, Koleje Małopolskie…) i FlixBus, z przesiadkami. Katalog wg wszystko-active.json.
def handle_all(parent,method,q):
 if method=='GetVehicles':
  app=live_app(parent,'wszystko')
  # Regional vehicle IDs stay stable while the national profile is loading.
  if app is parent:app=live_app(parent,'regional')
 else:app=request_app(parent,method,'wszystko')
 return Combined(app).handle(method,q)
