import unittest,xml.etree.ElementTree as ET
from server import PassengerApp
from mybus_compat import Compat
class PlannerGeometryTests(unittest.TestCase):
 def test_each_outgoing_shape_ends_at_its_next_stop(self):
  app=PassengerApp();n=app.network;start=n.stops[40];end=n.stops[185]
  q={'nLat1':str(start['lat']),'nLng1':str(start['lon']),'nLat2':str(end['lat']),'nLng2':str(end['lon']),'cDate':'2026-12-03','cStartHour':'06:00','nMaxTrans':'1','nSearchMode':'0'}
  root=ET.fromstring(Compat(app).connections(q));self.assertTrue(len(root));segments=0
  for journey in root:
   for node,next_node in zip(journey,list(journey)[1:]):
    shape=node.findall('G/P')
    if not shape:continue
    segments+=1
    self.assertEqual((float(shape[0].get('x')),float(shape[0].get('y'))),(float(node.get('x')),float(node.get('y'))))
    self.assertEqual((float(shape[-1].get('x')),float(shape[-1].get('y'))),(float(next_node.get('x')),float(next_node.get('y'))))
   self.assertEqual(journey[0].get('i'),journey[1].get('i'))
   self.assertEqual(journey[-1].get('i'),journey[-2].get('i'))
  self.assertGreater(segments,10)
 def test_actual_access_walk_is_preserved(self):
  app=PassengerApp();n=app.network;start=n.stops[111];end=n.stops[1]
  q={'nLat1':str(start['lat']+.0005),'nLng1':str(start['lon']),'nLat2':str(end['lat']),'nLng2':str(end['lon']),'cDate':'2026-12-03','cStartHour':'07:00','nMaxTrans':'1','nSearchMode':'0'}
  root=ET.fromstring(Compat(app).connections(q));self.assertTrue(len(root))
  walking=[node for c in root for node in c if node.get('w')=='1' and int(node.get('cw','0'))>0]
  self.assertTrue(walking);self.assertEqual(walking[0].get('i'),'-1');self.assertEqual(len(walking[0].findall('G/P')),2)
