import sys,json,unittest
from pathlib import Path
from datetime import date
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from engine import Network,minute
def stop(i,name,time,x):return {'id':i,'name':name,'time':time,'lat':50,'lon':21+x*.01}
def trip(i,route):return {'id':str(i),'duty':'S24','tripNo':i,'aliases':[{'duty':'S24','label':'S24','tripNo':i}],'route':route,'departure':route[0]['time'],'arrival':route[-1]['time'],'direction':route[-1]['name'],'serviceCode':'D'}
class EngineTests(unittest.TestCase):
 def setUp(self):self.net=Network({'trips':[trip(1,[stop(1,'A','08:00',0),stop(2,'B','08:10',1)]),trip(2,[stop(2,'B','08:15',1),stop(3,'C','08:25',2)])]})
 def test_transfer(self):
  r=self.net.plan(1,3,date(2026,11,30),minute('07:50'),1,False);self.assertTrue(r);self.assertEqual(r[0]['transfers'],1);self.assertEqual(r[0]['arrival'],minute('08:25'));self.assertFalse(self.net.plan(1,3,date(2026,11,30),minute('07:50'),0,False))
 def test_no_impossible_transfer(self):
  self.net.trips[1]['route'][0]['time']='08:11';self.net.trips[1]['departure']='08:11';self.assertFalse(self.net.plan(1,3,date(2026,11,30),minute('07:50'),1,False))
 def test_missing_time_not_fabricated(self):
  missing=stop(4,'Bez godziny',None,.5);self.net.trips[0]['route'].insert(1,missing);self.net.stops[4]=missing;row=self.net.departures(4,date(2026,11,30),0)[0];self.assertEqual(row['time'],'—');self.assertIsNone(row['minutes']);self.assertFalse(self.net.plan(4,2,date(2026,11,30),minute('07:50'),0,False))
 def test_midnight(self):
  t=trip(3,[stop(1,'A','23:50',0),stop(2,'B','00:20',1)]);n=Network({'trips':[t]});self.assertEqual(n.plan(1,2,date(2026,11,30),minute('23:40'),0,False)[0]['arrival'],1460)
 def test_two_physical_controllers_on_one_trip(self):
  rows=[{'number':str(i),'online':True,'gpsFresh':True,'display':'Nie publikuj nazwiska','payload':{'duty':'S24','tripNo':1,'departure':'08:00','direction':'B','lat':50,'lon':21,'nextStop':'B'}} for i in (998,999)]
  vehicles=self.net.vehicles(rows,'1');self.assertEqual([v['id'] for v in vehicles],['bus:998','bus:999']);self.assertNotIn('display',vehicles[0]);self.assertNotIn('duty',vehicles[0])
 def test_stale_gps_online_shows_last_known_position(self):
  result=self.net.vehicles([{'number':'999','online':True,'gpsFresh':False,'payload':{'direction':'B','lat':50,'lon':21}}])
  self.assertEqual(result[0]['positionStatus'],'lastKnown')
 def test_online_without_course_hidden_from_passenger_app(self):
  result=self.net.vehicles([{'number':'999','online':True,'gpsFresh':True,'payload':{'direction':'Bez kursu','lat':50,'lon':21}}])
  self.assertEqual(result,[])
 def test_offline_real_vehicle_is_never_visible(self):
  self.assertFalse(self.net.vehicles([{'number':'999','online':False,'gpsFresh':True,'payload':{'direction':'B','lat':50,'lon':21}}]))
 def test_online_without_position_has_waiting_status(self):
  self.assertFalse(self.net.vehicles([{'number':'999','online':True,'payload':None}]))
  result=self.net.vehicles([{'number':'999','online':True,'payload':{'direction':'B'}}]);self.assertEqual(result[0]['positionStatus'],'waiting');self.assertIsNone(result[0]['lat'])

 def test_no_official_line_number_invented(self):self.assertTrue(all(l['number'] is None for l in self.net.lines.values()))
 def test_real_weekend_run_keeps_delay_even_without_scheduled_service(self):
  from engine import service
  for day in (date(2026,11,28),date(2026,11,29)):
   self.assertFalse(service(self.net.trips[0],day))
   rows=[{'number':'998','online':True,'gpsFresh':True,'payload':{'duty':'S24','tripNo':1,'departure':'08:00','direction':'B','lat':50,'lon':21,'delay':'+02:10'}}]
   result=self.net.vehicles(rows,'1')
   self.assertEqual(len(result),1)
   self.assertFalse(result[0]['simulation'])
   self.assertEqual(result[0]['delay'],'+02:10')
 def test_name_search_without_polish_letters(self):
  from engine import key
  self.assertEqual(key('Łączki Kucharskie'),key('laczki kucharskie'))
 def test_departure_after_midnight_uses_previous_service_day(self):
  t=trip(3,[stop(1,'A','23:50',0),stop(2,'B','00:10',1),stop(3,'C','00:30',2)])
  n=Network({'trips':[t]});r=n.departures(2,date(2026,12,1),0)
  self.assertEqual(r[0]['time'],'00:10');self.assertEqual(r[0]['serviceDate'],'2026-11-30')
 def test_last_walk_to_destination(self):
  n=Network({'trips':[trip(1,[stop(1,'A','08:00',0),stop(2,'B','08:10',1)]),trip(2,[stop(3,'C','18:00',1.1),stop(4,'D','18:20',3)])]})
  result=n.plan(1,3,date(2026,11,30),470,0,True)
  self.assertEqual(result[0]['legs'][-1]['kind'],'walk');self.assertLess(result[0]['arrival'],500)
  self.assertFalse(n.plan(1,3,date(2026,11,30),470,0,False))
 def test_walking_only_connection(self):
  n=Network({'trips':[trip(1,[stop(1,'A','08:00',0),stop(2,'B','08:10',.1)])]})
  result=n.plan(1,2,date(2026,11,29),470,0,True)
  self.assertEqual(len(result[0]['legs']),1);self.assertEqual(result[0]['legs'][0]['kind'],'walk')
 def test_arrive_by_finds_transfer_before_deadline(self):
  result=self.net.plan_arrive(1,3,date(2026,11,30),510,1,False)
  self.assertTrue(result);self.assertEqual(result[0]['departure'],480);self.assertEqual(result[0]['arrival'],505)
  self.assertFalse(self.net.plan_arrive(1,3,date(2026,11,30),500,1,False))
 def test_arrive_by_transfer_buffer(self):
  self.net.trips[1]['departure']='08:11';self.net.trips[1]['route'][0]['time']='08:11'
  self.assertFalse(self.net.plan_arrive(1,3,date(2026,11,30),510,1,False))
 def test_arrive_by_midnight(self):
  n=Network({'trips':[trip(3,[stop(1,'A','23:50',0),stop(2,'B','00:20',1)])]})
  result=n.plan_arrive(1,2,date(2026,12,1),30,0,False)
  self.assertEqual(result[0]['departure'],-10);self.assertEqual(result[0]['arrival'],20)
if __name__=='__main__':unittest.main()
