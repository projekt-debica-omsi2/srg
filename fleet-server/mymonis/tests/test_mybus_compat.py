import sys,unittest,sqlite3,xml.etree.ElementTree as ET
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import PassengerApp
from mybus_compat import Compat,VERSION
from engine import minute
class CompatTests(unittest.TestCase):
 def setUp(self):
  self.app=PassengerApp();self.app.now=lambda:datetime(2026,12,1,5,0,tzinfo=ZoneInfo('Europe/Warsaw'));self.app.vehicle_provider=lambda:[];self.api=Compat(self.app)
 def test_native_terminal_marker_matches_real_terminus(self):
  for variant in ['O1-7','O1-8','O1-9','O1-6',self.app.network.trips[0]['_pattern']]:
   root=ET.fromstring(self.api.route({'cRoute':'MONIS','cRouteVariant':variant}))
   self.assertGreater(len(root),1)
   self.assertEqual(root[-1].get('i1'),root[-1].get('i2'))
   self.assertEqual(root[-2].get('i2'),root[-1].get('i1'))
   self.assertEqual(len(root[-1]),0)
 def test_schedule_version_matches_database(self):
  with self.api.database() as c:self.assertEqual(c.execute('SELECT id_wersja FROM wersje').fetchone()[0],VERSION)
  self.assertEqual(self.api.handle('CompareScheduleFile',{'nIdWersja':str(VERSION),'nGeneracja':'1'})[1],'<int>1</int>')
 def test_next_departures_have_static_time_and_no_fake_vehicle(self):
  root=ET.fromstring(self.api.departures({'nBusStopId':'1'}));rows=root.findall('D');self.assertTrue(rows)
  for row in rows:
   self.assertEqual(row.get('n'),'0');self.assertEqual(row.get('m'),'0');self.assertEqual(row.get('v'),f"{int(row.get('t'))//3600%24:02}:{int(row.get('t'))//60%60:02}")
 def test_station_alias_and_calendar(self):
  self.assertEqual(self.api.departures({'nBusStopId':'1'}),self.api.departures({'nBusStopId':'68'}))
  self.app.now=lambda:datetime(2026,12,6,5,0,tzinfo=ZoneInfo('Europe/Warsaw'))
  rows=[d for d in ET.fromstring(self.api.departures({'nBusStopId':'1'})).findall('D') if int(d.get('t'))<86400]
  with self.api.database() as c:
   typ=c.execute('SELECT td_rj FROM kalendarz WHERE dt_kal=?',('2026-12-06 00:00:00',)).fetchone()[0]
   expected=c.execute('SELECT odjazdy FROM odjazdy WHERE bus_stop_id=1 AND typ_dnia=?',(typ,)).fetchall()
  self.assertEqual(bool(rows),bool(expected))
 def test_selected_line_and_online_required(self):
  t=self.app.network.trips[0];alias=t['aliases'][0];v={'number':'777','online':True,'gpsFresh':True,'payload':{'direction':t['direction'],'duty':alias['duty'],'tripNo':alias['tripNo'],'departure':t['departure'],'lat':50.0,'lon':21.4,'delay':'+02:00'}};self.app.vehicle_provider=lambda:[v]
  self.assertEqual(len(ET.fromstring(self.api.vehicles({}))),1)
  rows=ET.fromstring(self.api.vehicles({'cRouteLst':self.api.line(t)}));self.assertEqual(len(rows),1);self.assertEqual(rows[0].get('nb'),'777')
  table=ET.fromstring(self.api.handle('GetVehicleTimeTable',{'nIdKursu':rows[0].get('ik'),'nNb':'777'})[1]);self.assertEqual(table.tag,'Schedules');self.assertEqual(len(table),len(t['route']));self.assertGreater(int(table[0].get('s')),60);self.assertEqual(table[0].get('id'),str(t['route'][0]['id']))
  self.assertEqual(len(ET.fromstring(self.api.vehicles({'cDirLst':t['_pattern']}))),1)
  self.assertEqual(len(ET.fromstring(self.api.vehicles({'cIdLst':'777'}))),1)
  second=dict(v,number='998');self.app.vehicle_provider=lambda:[v,second]
  self.assertEqual(len(ET.fromstring(self.api.vehicles({'cRouteLst':self.api.line(t)}))),2)
  self.app.vehicle_provider=lambda:[v]
  self.assertEqual(len(ET.fromstring(self.api.vehicles({'cRouteLst':self.api.line(t),'cDirLst':'inne'}))),1)
  self.assertEqual(len(ET.fromstring(self.api.vehicles({'cRouteLst':'INNA','cDirLst':'inne'}))),0)
  v['gpsFresh']=False;self.assertEqual(len(ET.fromstring(self.api.vehicles({'cRouteLst':self.api.line(t)}))),1)
  v['online']=False;self.assertEqual(len(ET.fromstring(self.api.vehicles({'cRouteLst':self.api.line(t)}))),0)
  v['online']=True;v['estimated']=True;self.assertEqual(len(ET.fromstring(self.api.vehicles({'cRouteLst':self.api.line(t)}))),0)
 def test_route_geometry_uses_only_known_points(self):
  p=next(iter(self.app.network.patterns.values()));root=ET.fromstring(self.api.route({'cRouteVariant':p['id'],'cRoute':self.api.line(self.app.network.trips[0])}));self.assertEqual(root.get('t'),p['id']);self.assertTrue(len(root))
 def test_fresh_vehicle_delay_and_click_details(self):
  t=self.app.network.trips[0];alias=t['aliases'][0];sid=t['route'][0]['id'];v={'number':'777','online':True,'gpsFresh':True,'payload':{'direction':t['direction'],'duty':alias['duty'],'tripNo':alias['tripNo'],'departure':t['departure'],'lat':50.0,'lon':21.4,'delay':'+02:00'}};self.app.vehicle_provider=lambda:[v]
  rows=ET.fromstring(self.api.departures({'nBusStopId':str(sid)})).findall('D');row=next(r for r in rows if r.get('n')=='777')
  self.assertEqual(int(row.get('t')),minute(t['departure'])*60-120);self.assertEqual(row.get('m'),'2')
  content=self.api.handle('GetDepartureInfo',{'nBusStopId':str(sid),'nUqTripId':row.get('i')})[1];info=ET.fromstring(content)
  self.assertEqual(info.get('dd'),t['_pattern']);self.assertEqual(info.get('n'),'777')
  route=ET.fromstring(self.api.route({'nIdKursu':row.get('i')}));self.assertTrue(len(route));self.assertEqual(route.get('t'),t['_pattern'])
  buses=ET.fromstring(self.api.vehicles({'cKrsLst':row.get('i')}));self.assertEqual(len(buses),1)
  v['gpsFresh']=False;rows=ET.fromstring(self.api.departures({'nBusStopId':str(sid)})).findall('D');row=next(r for r in rows if r.get('n')=='777')
  self.assertEqual(row.get('m'),'2');self.assertEqual(int(row.get('t')),minute(t['departure'])*60-120);self.assertTrue(row.get('vn').startswith('Sterownik online 777'))
  v['online']=False;rows=ET.fromstring(self.api.departures({'nBusStopId':str(sid)})).findall('D');self.assertFalse(any(r.get('n')=='777' for r in rows))
 def test_departure_id_does_not_merge_different_destinations_at_same_hour(self):
  rows=ET.fromstring(self.api.departures({'nBusStopId':'1'})).findall('D');self.assertEqual(len({r.get('i') for r in rows}),len(rows))
if __name__=='__main__':unittest.main()
