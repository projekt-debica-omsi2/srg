"""Low-latency MKS searches independent of the regional graph."""
from functools import lru_cache
from types import SimpleNamespace
from datetime import date
from xml.etree import ElementTree as ET
if __package__:
 from .mybus_compat import Compat
 from .mks_trips import load
 from .engine import Network,distance
 from .combined_compat import monis_xml,Combined
else:
 from mybus_compat import Compat
 from mks_trips import load
 from engine import Network,distance
 from combined_compat import monis_xml,Combined

@lru_cache(maxsize=2)
def graph(path,mtime):
 trips=load(path)
 return Network({'trips':trips}),frozenset(day for trip in trips for day in trip['serviceDates'])

class Local(Compat):
 def transfer_network(self,for_map=False):
  return self.app.network

def search(app,q):
 path=app.root/'references/mks-current.sqlite'
 if not path.exists():return
 points=[dict(lat=float(q['nLat'+i]),lon=float(q['nLng'+i])) for i in '12']
 if any(not (49.8<p['lat']<50.3 and 21.1<p['lon']<21.8) for p in points):return
 n,days=graph(path,path.stat().st_mtime_ns)
 if not all(any(s.get('lat') and s.get('lon') and distance(p,s)<=600 for s in n.stops.values()) for p in points):return
 day=date.fromisoformat(q['cDate']) if q.get('cDate') else app.now().date()
 if day.isoformat() not in days:
  # The downloadable calendar may end before the operator's online calendar.
  # Never let yesterday's last arrival mask today's online results.
  allowed=('nLat1','nLng1','nLat2','nLng2','cStartHour','nMaxTrans','nSearchMode','cPrefVehicleFlags','cSkipRoutes','nMaxMinutesChangeInterval')
  params={k:q[k] for k in allowed if k in q}
  params['cDate']=day.isoformat()
  try:root=Combined.connection(None,'MKS',params,day)
  except (OSError,ET.ParseError):return
 else:
  api=Local(SimpleNamespace(network=n,now=app.now))
  root=monis_xml(api.connections(q))
 if len(root):return ET.tostring(root,encoding='utf-8')
