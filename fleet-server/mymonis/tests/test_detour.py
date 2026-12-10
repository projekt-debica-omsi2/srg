import unittest,xml.etree.ElementTree as ET
from datetime import datetime
from zoneinfo import ZoneInfo
from server import PassengerApp
from mybus_compat import Compat

class DetourTests(unittest.TestCase):
 def setUp(self):
  self.app=PassengerApp(now=lambda:datetime(2026,12,1,5,0,tzinfo=ZoneInfo('Europe/Warsaw')));self.app.vehicle_provider=lambda:[];self.n=self.app.network;self.api=Compat(self.app)
 def vehicle(self,duty='S-24!',online=True):return {'number':'998','online':online,'gpsFresh':False,'payload':{'duty':duty,'tripNo':4,'departure':'15:40','direction':'GRUDNA SKRZYŻOWANIE'}}
 def test_outbound_detour_hidden_without_controller(self):
  for sid in (149,150):self.assertEqual(self.n.departures(sid,self.app.now().date()),[]);self.assertEqual(len(ET.fromstring(self.api.departures({'nBusStopId':str(sid)})).findall('D')),0)
 def test_online_detour_visible_without_faking_gps(self):
  self.app.vehicle_provider=lambda:[self.vehicle()]
  for sid in (149,150):
   self.assertEqual(self.n.departures(sid,self.app.now().date())[0]['time'],'—');root=ET.fromstring(self.api.departures({'nBusStopId':str(sid)}));self.assertIn('S-24!',root.findtext('N'));self.assertEqual(len(root.findall('D')),0)
 def test_regular_or_offline_controller_does_not_activate_detour(self):
  for v in (self.vehicle('S-24'),self.vehicle(online=False),dict(self.vehicle(),simulation=True)):
   self.app.vehicle_provider=lambda:[v];self.assertEqual(self.n.departures(149,self.app.now().date()),[])
 def test_inbound_estates_unchanged(self):
  for sid in (146,147):self.assertTrue(self.n.departures(sid,self.app.now().date()))
 def test_shared_stop_one_departure_and_same_line(self):
  for rows in ([],[self.vehicle()]):
   self.app.vehicle_provider=lambda:rows;deps=[d for d in self.n.departures(1,self.app.now().date(),limit=500) if d['time']=='15:40' and d['direction']=='GRUDNA SKRZYŻOWANIE'];self.assertEqual(len(deps),1)
if __name__=='__main__':unittest.main()
