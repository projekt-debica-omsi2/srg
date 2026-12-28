import csv,io,json,tempfile,unittest,zipfile
from pathlib import Path
from datetime import date
from unittest.mock import patch
from import_region_gtfs import import_region,trains
from city_feeds import import_city
import rzeszow_rt
from datetime import datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo
from engine import Network
from mybus_compat import Compat
import xml.etree.ElementTree as ET

def archive(path):
 tables={
 'stops.txt':[dict(stop_id='1',stop_name='A',stop_lat=50,stop_lon=21),dict(stop_id='2',stop_name='B',stop_lat=52,stop_lon=20),dict(stop_id='3',stop_name='Terminal',stop_lat=54,stop_lon=18)],
 'routes.txt':[dict(route_id='r',route_short_name='10',route_type='3',agency_id='IC')],
 'agency.txt':[dict(agency_id='IC',agency_name='Operator')],
 'calendar_dates.txt':[dict(service_id='s',date='20261210',exception_type='1'),dict(service_id='s2',date='20261211',exception_type='1')],
 'trips.txt':[dict(trip_id='a',route_id='r',service_id='s',shape_id='x',trip_headsign='B',block_id='day1:09',block_short_name='09',brigade='10-09',plk_category_code='IC',plk_train_number='123',plk_train_name='TEST'),dict(trip_id='b',route_id='r',service_id='s2',shape_id='x',trip_headsign='B',block_id='day2:09',block_short_name='09',brigade='10-09',plk_category_code='IC',plk_train_number='123',plk_train_name='TEST')],
 'stop_times.txt':[dict(trip_id=t,stop_id=str(i+1),stop_sequence=i+1,arrival_time=f'10:{i*10:02}:00',departure_time=f'10:{i*10:02}:00') for t in ('a','b') for i in range(3)],
 'shapes.txt':[dict(shape_id='x',shape_pt_sequence=i,shape_pt_lat=lat,shape_pt_lon=lon) for i,(lat,lon) in enumerate([(50,21),(52,20),(54,18)])]}
 with zipfile.ZipFile(path,'w') as z:
  for name,rows in tables.items():
   out=io.StringIO();w=csv.DictWriter(out,fieldnames=rows[0]);w.writeheader();w.writerows(rows);z.writestr(name,out.getvalue())

class CityRailTests(unittest.TestCase):
 def test_planner_cache_tracks_course_not_each_gps_fix(self):
  trip={'id':'one','source':'WAW','direction':'B','departure':'10:00','arrival':'10:20','serviceDates':['2026-12-10','2026-12-11'],'route':[{'id':1,'name':'A','lat':50.,'lon':21.,'departureMinutes':600,'arrivalMinutes':600},{'id':2,'name':'B','lat':50.1,'lon':21.,'departureMinutes':620,'arrivalMinutes':620}]}
  n=Network({'trips':[trip]});fleet=[{'number':777,'online':True,'payload':{'duty':'S-24','tripNo':1,'lat':50.}}];n.live_provider=lambda:fleet
  first=n._occurrences(date(2026,12,10),(0,));n._occurrences(date(2026,12,11),(0,));fleet[0]['payload']['lat']=50.001
  self.assertIs(first,n._occurrences(date(2026,12,10),(0,)))
  fleet[0]['payload']['tripNo']=2;self.assertIsNot(first,n._occurrences(date(2026,12,10),(0,)))
 def test_destination_pruning_keeps_faster_transfer(self):
  def trip(identity,stops):return {'id':identity,'direction':str(stops[-1][0]),'departure':stops[0][1],'arrival':stops[-1][1],'serviceCode':'','serviceDays':[3],'route':[{'id':sid,'name':str(sid),'lat':50+sid,'lon':21.,'time':at} for sid,at in stops]}
  n=Network({'trips':[trip('direct',[(1,'10:00'),(2,'10:30'),(3,'13:00')]),trip('change',[(1,'10:00'),(4,'10:02')]),trip('fast',[(4,'10:05'),(2,'10:10')])]})
  baseline=n._plan_rounds(1,date(2026,12,10),600,1,False)
  pruned=n._plan_rounds(1,date(2026,12,10),600,1,False,targets={2:0})
  self.assertEqual([labels[2][0] for labels in baseline],[630,610]);self.assertEqual([labels[2][0] for labels in pruned],[630,610])
 def test_new_gtfs_cities_do_not_scan_controller_activation(self):
  class NoScan(list):
   def __iter__(self):raise AssertionError('GTFS must not scan all controller trips')
  n=Network({'trips':[]});n.trips=NoScan();n.live_provider=lambda:(_ for _ in ()).throw(AssertionError('No fleet lookup'))
  for source in ('TARNOW','KRKA','KRKM','KRKT','WAW','NOVA','PLUS'):
   self.assertTrue(n.enabled({'source':source},date(2026,12,10)))
   t={'source':source,'route':[{'departureMinutes':1450,'arrivalMinutes':1449},{'departureMinutes':1500,'arrivalMinutes':1498}]}
   self.assertEqual(n.timed(t),[1450,1498])
 def test_shared_transfer_routes_do_not_mutate_input_aliases(self):
  original={'id':'one','departure':'10:00','arrival':'10:20','route':[{'id':68,'name':'A','lat':50.,'lon':21.,'time':'10:00'},{'id':2,'name':'B','lat':50.,'lon':21.1,'time':'10:20'}]}
  n=Network({'trips':[original]},share_routes=True)
  self.assertEqual(original['route'][0]['id'],68);self.assertEqual(n.trips[0]['route'][0]['id'],1);self.assertNotIn('_pattern',original)
  self.assertIs(n.trips[0]['route'][1],original['route'][1])
 def test_raj_aliases_keep_platforms_distinct_and_waiting_keeps_gps(self):
  from stop_names import key
  self.assertEqual(key('Rzeszowska Raj.'),key('Dębica / CPN'))
  self.assertNotEqual(key('Dębica CPN'),key('Smarżowa CPN'))
  trip={'id':'one','lineId':'one','lineNumber':'MONIS','direction':'End','aliases':[{'duty':'S-24','label':'S-24','tripNo':1}],'departure':'10:00','arrival':'10:20','route':[{'id':4,'name':'DĘBICA RZESZOWSKA RAJ','lat':50.,'lon':21.,'time':'10:00'},{'id':2,'name':'End','lat':50.1,'lon':21.,'time':'10:20'}]}
  payload={'duty':'S-24','tripNo':1,'lat':50.002,'lon':21.004,'currentStop':'Dębica CPN'}
  app=SimpleNamespace(network=Network({'trips':[trip]}),now=lambda:datetime(2026,12,10,9,55),vehicle_provider=lambda:[{'number':777,'online':True,'gpsFresh':True,'payload':payload}]);api=Compat(app)
  with patch.object(api,'rzeszow_vehicles',return_value=[]),patch.object(api,'train_vehicles',return_value=[]):node=ET.fromstring(api.vehicles({'cRouteLst':'MONIS'}))[0]
  self.assertEqual(node.get('ik'),'0');self.assertEqual(float(node.get('x')),payload['lon']);self.assertEqual(float(node.get('y')),payload['lat']);self.assertEqual(node.get('lp'),'1')
 def test_duty_uses_native_kwi_not_vehicle_features(self):
  trip={'id':'one','lineId':'one','lineNumber':'MONIS','direction':'End','aliases':[{'duty':'S-24','label':'S-24','tripNo':1}],'departure':'10:00','route':[{'id':1,'name':'Start','lat':50.,'lon':21.,'time':'10:00'},{'id':2,'name':'End','lat':50.1,'lon':21.,'time':'10:20'}]}
  v={'number':777,'online':True,'payload':{'duty':'S-24','tripNo':1,'lat':50.,'lon':21.}}
  app=SimpleNamespace(network=Network({'trips':[trip]}),now=lambda:datetime(2026,12,10,10,5),vehicle_provider=lambda:[v]);api=Compat(app)
  with patch.object(api,'rzeszow_vehicles',return_value=[]),patch.object(api,'train_vehicles',return_value=[]):node=ET.fromstring(api.vehicles({'cRouteLst':'MONIS'}))[0]
  self.assertEqual(node.get('kwi'),'S-24');self.assertEqual(node.get('c'),'')
 def test_native_train_label_line_and_complete_route(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td)/'feed.zip';archive(p);n=Network({'trips':trains(p,date(2026,12,10))['trips'][:1]});t=n.trips[0]
   app=SimpleNamespace(network=n,now=lambda:datetime(2026,12,10,10,5,tzinfo=ZoneInfo('Europe/Warsaw')),vehicle_provider=lambda:[])
   api=Compat(app)
   with patch('rzeszow_rt.train_delay',return_value=60):rows=api.train_vehicles({'IC 123'},set(),set(),[])
   self.assertEqual(len(rows),1);self.assertEqual(rows[0]['nr'],'IC 123');self.assertEqual(rows[0]['op'],'TEST Terminal');self.assertEqual(rows[0]['positionSource'],'estimated')
   root=ET.fromstring(api.route({'cRoute':'IC 123','cRouteVariant':t['_pattern']}));self.assertEqual(root[-1].get('i1'),str(t['route'][-1]['id']));self.assertEqual(root[-1].get('i1'),root[-1].get('i2'))
 def test_all_train_stations_category_number_and_shape(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td)/'feed.zip';archive(p);f=trains(p,date(2026,12,10));t=f['trips'][0]
   self.assertEqual(len(t['route']),3);self.assertEqual(t['direction'],'Terminal');self.assertEqual(t['lineNumber'],'IC 123');self.assertEqual(t['trainName'],'TEST');self.assertEqual(len(f['shapes'][t['shapeId']]),3)
 def test_city_duty_coalesces_only_identical_calendar_copies(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td)/'feed.zip';archive(p);f=import_city(p,'WAW',date(2026,12,10));self.assertEqual(len(f['trips']),1);t=f['trips'][0]
   self.assertEqual(t['duty'],'10-09');self.assertEqual(t['sourceTripIds'],['a','b']);self.assertEqual(t['serviceDates'],['2026-12-10','2026-12-11']);self.assertEqual(len(t['route']),3)
 def test_failed_train_source_does_not_repeat_per_train_or_retain_stale(self):
  with patch.dict(rzeszow_rt._cache,{},clear=True),patch('rzeszow_rt.urllib.request.urlopen',side_effect=OSError('offline')) as http:
   for _ in range(20):self.assertEqual(rzeszow_rt.train_updates(),{})
   rzeszow_rt._pending['PKP'].result(timeout=3)
   self.assertEqual(http.call_count,1)
  with patch.dict(rzeszow_rt._cache,{'PKP':(0,{'old':1}),'PKP-retry':(10**12,None)},clear=True):self.assertEqual(rzeszow_rt.train_updates(),{})
