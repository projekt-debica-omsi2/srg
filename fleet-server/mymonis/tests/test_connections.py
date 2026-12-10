import unittest,xml.etree.ElementTree as ET
from server import PassengerApp
from mybus_compat import Compat

class ConnectionsTests(unittest.TestCase):
 def setUp(self):
  self.app=PassengerApp();self.api=Compat(self.app);t=self.app.network.trips[0]
  self.q={'cDate':'2026-12-02','cStartHour':'05:00','nMaxTrans':'1','nSearchMode':'0'}
  for i,s in enumerate([t['route'][0],t['route'][-1]],1):self.q.update({'nLat'+str(i):str(s['lat']),'nLng'+str(i):str(s['lon'])})
 def result(self,**changes):return ET.fromstring(self.api.connections(dict(self.q,**changes)))
 def test_direct_trip(self):
  c=self.result().find('C');self.assertIsNotNone(c);self.assertEqual(c.get('gs'),str(86400+28800));self.assertEqual(c.get('ge'),str(86400+32700));self.assertGreaterEqual(int(c.get('ss')),0);board=c.find("S[@t='1']");self.assertIsNotNone(board);self.assertGreaterEqual(len(board.find('G')),2);self.assertEqual(board.get('g'),str(86400+28800));self.assertEqual(c[0].get('w'),'1');self.assertEqual(c[-1].get('w'),'1');self.assertGreater(len(c),20)
 def test_arrival(self):
  c=self.result(nSearchMode='1',cStartHour='09:05').find('C');self.assertIsNotNone(c);self.assertLessEqual(int(c.get('ge')),86400+32700)
 def test_weekend_no_invented_school_trip(self):self.assertEqual(len(self.result(cDate='2026-12-06')),0)
 def test_unknown_accessibility(self):self.assertEqual(len(self.result(cPrefVehicleFlags='N;')),0)
 def test_outside_network(self):self.assertEqual(len(self.result(nLat1='0',nLng1='0')),0)
 def test_skip_line(self):self.assertEqual(len(self.result(cSkipRoutes=self.api.line(self.app.network.trips[0]))),0)
 def test_invalid_point(self):
  with self.assertRaises(ValueError):self.result(nLat1='NaN')
if __name__=='__main__':unittest.main()
