import unittest,xml.etree.ElementTree as ET
from datetime import datetime
from zoneinfo import ZoneInfo
from engine import vehicle_state
from server import PassengerApp
from combined_compat import Combined,OFFSET
from mybus_compat import Compat

class VehicleStateTests(unittest.TestCase):
 def setUp(self):
  self.app=PassengerApp(now=lambda:datetime(2026,12,1,7,0,tzinfo=ZoneInfo('Europe/Warsaw')));self.trip=self.app.network.trips[0];a=self.trip['aliases'][0]
  self.v={'number':'998','online':True,'gpsFresh':True,'payload':{'duty':a['duty'],'tripNo':a['tripNo'],'departure':self.trip['departure'],'direction':self.trip['direction'],'route':self.trip['route'],'nextStop':self.trip['route'][0]['name'],'delay':'-02:00','lat':50.0,'lon':21.4}}
  self.app.vehicle_provider=lambda:[self.v]
 def test_legacy_selected_stop_is_not_labeled_next(self):
  state=vehicle_state(self.v['payload'],self.trip);self.assertEqual(state['currentStop'],self.trip['route'][0]['name']);self.assertEqual(state['nextStop'],self.trip['route'][1]['name']);self.assertEqual(state['index'],0);self.assertEqual(state['signed'],-120);self.assertEqual(state['shift'],120)
 def test_new_contract_respects_explicit_stop(self):
  p=dict(self.v['payload'],currentStopIndex=1,currentStop=self.trip['route'][1]['name'],nextStop=self.trip['route'][2]['name']);state=vehicle_state(p,self.trip);self.assertFalse(state['legacy']);self.assertEqual(state['index'],1);self.assertEqual(state['nextStop'],p['nextStop'])
 def test_marker_has_actual_variance_and_bus_type(self):
  node=ET.fromstring(Compat(self.app).vehicles({'cNbLst':'998'}))[0];self.assertEqual(node.get('o'),'-120');self.assertEqual(node.get('vt'),'A');self.assertEqual(node.get('lp'),'1');self.assertEqual(node.get('op'),self.trip['direction']);self.assertEqual(node.get('kr'),'T')
 def test_click_with_zero_course_id_routes_to_controller(self):
  root=ET.fromstring(Combined(self.app).handle('GetVehicleTimeTable',{'nIdKursu':'0','nNb':'998'})[1]);self.assertEqual(root.tag,'Schedules');self.assertTrue(root.get('nr'));self.assertEqual(root.get('o'),self.trip['direction']);self.assertTrue(len(root));self.assertEqual(root[0].get('id'),str(OFFSET+self.trip['route'][0]['id']));self.assertEqual(int(root[0].get('s')),62*60)
 def test_vehicle_direction_and_route_resolve_same_variant(self):
  import sqlite3
  t=next(t for t in self.app.network.trips if t['direction']=='RZESZÓW DWORZEC AUTOBUSOWY');a=t['aliases'][0]
  self.v['payload'].update(duty=a['duty'],tripNo=a['tripNo'],departure=t['departure'],direction=t['direction'],route=t['route'],nextStop=t['route'][0]['name'])
  api=Combined(self.app);v=ET.fromstring(api.handle('GetVehicles',{'cNbLst':'998'})[1])[0]
  self.assertEqual(v.get('op'),t['direction']);self.assertEqual(v.get('kr'),'T')
  route=ET.fromstring(api.handle('GetRouteVariantWithTransitPoints',{'nIdKursu':v.get('ik'),'cRoute':v.get('nr'),'cRouteVariant':v.get('wt')})[1])
  self.assertEqual(route.get('t'),v.get('wt'));self.assertEqual(len(route),len(t['route']))
  with sqlite3.connect(self.app.root/'data/mybus-combined.sqlite') as db:
   row=db.execute('SELECT opis_tabl FROM kierunki WHERE numer=? AND war_trasy=?',(v.get('nr'),route.get('t'))).fetchone()
  self.assertEqual(row[0],t['direction'])
 def test_controller_provider_keeps_last_measured_position(self):
  real=dict(self.v,gpsFresh=False);estimated=dict(real,estimated=True,payload=dict(real['payload'],lat=51.0))
  self.app.vehicle_provider=lambda:[estimated];self.app.controller_provider=lambda:[real]
  node=ET.fromstring(Compat(self.app).vehicles({'cNbLst':'998'}))[0]
  self.assertEqual(float(node.get('y')),50.0)
 def test_idle_controller_is_visible_without_fake_line_or_course(self):
  self.v['payload']={'direction':'Bez kursu','duty':None,'tripNo':None,'route':[],'lat':50.0,'lon':21.4}
  for query in ({},{'cRouteLst':'MONIS'},{'cRouteLst':'1'}):
   root=ET.fromstring(Compat(self.app).vehicles(query));self.assertEqual(len(root),1)
   self.assertEqual(root[0].get('nb'),'998');self.assertEqual(root[0].get('nr'),'');self.assertEqual(root[0].get('ik'),'0')
   # The supplied native XML parser aborts the whole vehicle list on an empty number.
   for field in ('id','nb','ik','lp','dp','dw','o','s','nk','is','nap'):int(root[0].get(field))
  self.assertEqual(len(ET.fromstring(Compat(self.app).vehicles({'cNbLst':'999'}))),0)
  self.v['online']=False;self.assertEqual(len(ET.fromstring(Compat(self.app).vehicles({}))),0)
 def test_idle_without_real_coordinates_and_simulation_stay_hidden(self):
  self.v['payload']={'direction':'Bez kursu','lat':None,'lon':None}
  self.assertEqual(len(ET.fromstring(Compat(self.app).vehicles({}))),0)
  self.v['payload'].update(lat=50,lon=21);self.v['simulation']=True
  self.assertEqual(len(ET.fromstring(Compat(self.app).vehicles({}))),0)
 def test_online_driver_deviation_is_used_even_without_fresh_gps(self):
  self.v['gpsFresh']=False;root=ET.fromstring(Combined(self.app).handle('GetVehicleTimeTable',{'nIdKursu':'0','nNb':'998'})[1]);self.assertGreater(len(root),0);self.assertEqual(int(root[0].get('s')),62*60);self.assertEqual(root.get('o'),self.trip['direction']);self.assertNotIn('świeżego',root.get('o'))
 def test_far_from_first_stop_does_not_override_driver_ahead_time(self):
  self.v.update(gpsFresh=False);self.v['payload'].update(delay='+03:15',lat=51.0,lon=23.0)
  root=ET.fromstring(Compat(self.app).handle('GetVehicleTimeTable',{'nIdKursu':'0','nNb':'998'})[1])
  self.assertEqual(int(root[0].get('s')),60*60-195)
 def test_departure_board_uses_driver_delay_without_fresh_gps(self):
  self.v['gpsFresh']=False;sid=self.trip['route'][0]['id'];at=self.app.network.timed(self.trip)[0]*60
  rows=ET.fromstring(Compat(self.app).departures({'nBusStopId':str(sid)}))
  live=[r for r in rows if r.get('n')=='998']
  self.assertTrue(live);self.assertIn(str(int(at+120)),[r.get('t') for r in live])
 def test_all_remaining_stops_in_both_rzeszow_directions_include_untimed(self):
  trips=[t for t in self.app.network.trips if any('ŚWILCZA' in s['name'] for s in t['route'])]
  self.assertTrue(trips)
  directions=set()
  for trip in trips:
   directions.add(trip['direction']);a=trip['aliases'][0]
   self.v['payload'].update(duty=a['duty'],tripNo=a['tripNo'],departure=trip['departure'],route=trip['route'],currentStopIndex=0,currentStop=trip['route'][0]['name'],nextStop=trip['route'][1]['name'])
   self.app.now=lambda:datetime(2026,12,1,23,59,tzinfo=ZoneInfo('Europe/Warsaw'))
   root=ET.fromstring(Compat(self.app).handle('GetVehicleTimeTable',{'nIdKursu':'0','nNb':'998'})[1])
   self.assertEqual([int(s.get('id')) for s in root],[s['id'] for s in trip['route']])
   times=self.app.network.timed(trip)
   for i,s in enumerate(root):self.assertEqual(int(s.get('s'))<0,times[i] is None)
  self.assertIn('RZESZÓW DWORZEC AUTOBUSOWY',directions);self.assertIn('DĘBICA DWORZEC AUTOBUSOWY',directions)
if __name__=='__main__':unittest.main()
