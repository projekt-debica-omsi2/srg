import unittest,sqlite3
from datetime import date
from kml_rt import matched
from city_groups import build_table
from types import SimpleNamespace
class KmlTests(unittest.TestCase):
 def test_no_guessing_train_number_day_or_endpoint(self):
  t={'trainNumber':'33366/7','serviceDates':['2026-12-10'],'route':[{'departureMinutes':600},{'lat':50.1,'lon':20.2}]}
  r={'block_id':'33366/7','minutes':600,'lat':50.1,'lon':20.2}
  self.assertTrue(matched(t,r,date(2026,12,10)))
  self.assertFalse(matched(t,r,date(2026,12,11)))
  self.assertFalse(matched(t,dict(r,block_id='33366'),date(2026,12,10)))
  self.assertFalse(matched(t,dict(r,lon=21.2),date(2026,12,10)))
 def test_kml_stop_prediction_is_not_one_delay_for_entire_train(self):
  import kml_rt
  from unittest.mock import patch
  from datetime import datetime
  from zoneinfo import ZoneInfo
  midnight=datetime(2026,12,11,tzinfo=ZoneInfo('Europe/Warsaw')).timestamp()
  trip={'trainNumber':'42','serviceDates':['2026-12-11'],'route':[{'departureMinutes':600,'lat':50.,'lon':20.},{'departureMinutes':620,'lat':50.1,'lon':20.1}]}
  record={'block_id':'42','minutes':600,'lat':50.1,'lon':20.1,'stopMinutes':{1:600,2:620},'stopCoords':{1:(50.,20.),2:(50.1,20.1)}}
  with patch.dict(kml_rt._catalog,{'live':record},clear=True),patch('kml_rt.request_catalog'),patch('rzeszow_rt.vehicles',return_value=[{'tripId':'live','predictions':{1:midnight+36060,2:midnight+37380}}]):
   self.assertEqual(kml_rt.delay(trip,date(2026,12,11),0),60)
   self.assertEqual(kml_rt.delay(trip,date(2026,12,11),1),180)
 def test_city_tabs_keep_duplicate_line_numbers_and_distinct_variants(self):
  c=sqlite3.connect(':memory:');c.execute('CREATE TABLE kierunki(numer,war_trasy)');c.executemany('INSERT INTO kierunki VALUES(?,?)',[('102','waw'),('102','krk')])
  n=SimpleNamespace(trips=[{'source':'WAW','_line':'WAW:r','_pattern':'waw'},{'source':'KRKA','_line':'KRKA:r','_pattern':'krk'}])
  build_table(c,n,{'WAW:r':'102','KRKA:r':'102'})
  self.assertEqual(c.execute('SELECT city,line,variant FROM SRG_CITY_ROUTES ORDER BY city').fetchall(),[('Kraków','102','krk'),('Warszawa','102','waw')])
  self.assertEqual(c.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='index' AND name NOT LIKE 'sqlite_%'").fetchone()[0],0)

class BusRtTests(unittest.TestCase):
 def test_rzeszow_departure_uses_real_prediction_and_correct_service_day(self):
  import tempfile,xml.etree.ElementTree as ET
  from pathlib import Path
  from datetime import datetime
  from zoneinfo import ZoneInfo
  from unittest.mock import patch
  from engine import Network
  from mybus_compat import Compat
  day='2026-12-10';now=datetime(2026,12,10,9,55,tzinfo=ZoneInfo('Europe/Warsaw'))
  trip={'id':'mpk','source':'MPK','sourceTripId':'2026-12-10_42','lineId':'MPK:102','lineNumber':'102','direction':'Terminal','departure':'10:00','arrival':'10:10','serviceDates':[day],'route':[{'id':1,'name':'Start','lat':50.,'lon':22.,'seq':1,'departureMinutes':600,'arrivalMinutes':600},{'id':2,'name':'Terminal','lat':50.1,'lon':22.,'seq':2,'departureMinutes':610,'arrivalMinutes':610}]}
  n=Network({'trips':[trip]});pattern=n.trips[0]['_pattern']
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);(root/'data').mkdir();c=sqlite3.connect(root/'data/mybus-monis.sqlite');c.executescript('CREATE TABLE kierunki(numer,war_trasy,opis_tabl);CREATE TABLE odjazdy(bus_stop_id,typ_dnia,numer_lini,war_trasy,odjazdy);CREATE TABLE kalendarz(td_rj,dt_kal);')
   c.execute('INSERT INTO kierunki VALUES(?,?,?)',('102',pattern,'Terminal'));c.execute('INSERT INTO odjazdy VALUES(?,?,?,?,?)',(1,'D','102',pattern,'36000,'));c.execute('INSERT INTO kalendarz VALUES(?,?)',('D',day+' 00:00:00'));c.commit();c.close()
   api=Compat(SimpleNamespace(network=n,root=root,now=lambda:now,vehicle_provider=lambda:[]))
   v={'source':'MPK','tripId':'42','number':56,'label':'56','delay':None,'predictions':{1:now.replace(hour=10,minute=2).timestamp()}}
   with patch('rzeszow_rt.vehicles',return_value=[v]):d=ET.fromstring(api.departures({'nBusStopId':'1'})).find('D')
   self.assertEqual((d.get('n'),d.get('m'),d.get('t')),('56','2','36120'))
   n.trips[0]['serviceDates']=['2026-12-11']
   with patch('rzeszow_rt.vehicles',return_value=[v]):d=ET.fromstring(api.departures({'nBusStopId':'1'})).find('D')
   self.assertEqual((d.get('n'),d.get('m'),d.get('t')),('0','0','36000'))

class NationalTransfersTests(unittest.TestCase):
 def test_native_planner_respects_four_transfers_between_networks(self):
  from datetime import datetime
  from engine import Network
  from mybus_compat import Compat
  from unittest.mock import patch
  import xml.etree.ElementTree as ET
  trips=[]
  for i,source in enumerate(['MONIS','PKP','WAW','KRKT','MPK']):
   dep=600+i*5
   trips.append({'id':str(i),'source':source if source!='MONIS' else 'MKS','lineId':source+':1','lineNumber':source,'departure':'10:00','arrival':'10:30','direction':str(i+2),'serviceDates':['2026-12-11'],'route':[{'id':i+1,'name':str(i+1),'lat':50+i*.1,'lon':21.,'arrivalMinutes':dep,'departureMinutes':dep},{'id':i+2,'name':str(i+2),'lat':50+(i+1)*.1,'lon':21.,'arrivalMinutes':dep+2,'departureMinutes':dep+2}]})
  n=Network({'trips':trips});api=Compat(SimpleNamespace(network=n,now=lambda:datetime(2026,12,11,9,0),plan_timeout=20,vehicle_provider=lambda:[]))
  q=dict(nLat1='50',nLng1='21',nLat2='50.5',nLng2='21',cDate='2026-12-11',cStartHour='09:55',nMaxTrans='4',nSearchMode='0')
  with patch.object(api,'transfer_network',return_value=n):root=ET.fromstring(api.connections(q))
  self.assertGreater(len(root),0);self.assertEqual(len(root[0].findall("S[@t='1']")),5)

class StationWalkTests(unittest.TestCase):
 def test_station_interchanges_can_cross_450m_without_merging_stops(self):
  from engine import Network
  def t(source,ids,lats):return {'id':source,'source':source,'departure':'10:00','arrival':'10:10','route':[{'id':i,'name':str(i),'lat':lat,'lon':21.,'time':'10:00'} for i,lat in zip(ids,lats)]}
  n=Network({'trips':[t('PKP',[1,2],[50.,50.1]),t('MPK',[3,5],[50.008,50.016])]})
  self.assertIn(3,dict(n.walks[1]));self.assertIn(1,dict(n.walks[3]));self.assertNotIn(5,dict(n.walks[3]));self.assertEqual(len(n.stops),4)

class TransportTests(unittest.TestCase):
 def test_extended_krakow_tram_type_is_not_a_bus(self):
  from transport_types import on_tracks,rail_station
  self.assertTrue(on_tracks({'routeType':'900'}));self.assertTrue(on_tracks({'routeType':'0'}));self.assertTrue(on_tracks({'routeType':'100'}));self.assertFalse(on_tracks({'routeType':'700'}));self.assertFalse(rail_station({'routeType':'900'}))
