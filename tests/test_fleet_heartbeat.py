import importlib.util,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'fleet-server'))
spec=importlib.util.spec_from_file_location('fleet_heartbeat_server',ROOT/'fleet-server/server.py');server=importlib.util.module_from_spec(spec);spec.loader.exec_module(server)
class HeartbeatTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.fleet=server.Fleet(self.tmp.name)
  self.identity={'device':'test-device-123456789','secret':'s'*40};self.fleet.reserve(dict(self.identity,number='777'))
 def test_metadata_does_not_invent_new_gps(self):
  self.fleet.telemetry(dict(self.identity,payload={'lat':50.0,'lon':21.4,'accuracy':4,'ageMs':0,'capturedAt':123,'direction':'Old'}));before=self.fleet.vehicles()[0]
  self.fleet.heartbeat(dict(self.identity,payload={'direction':'Rzeszów','currentStop':'Dębica DA','nextStop':'ZURT','lat':0,'lon':0,'capturedAt':999}))
  after=self.fleet.vehicles()[0];self.assertEqual(after['payload']['direction'],'Rzeszów');self.assertEqual(after['payload']['lat'],50.0);self.assertEqual(after['payload']['capturedAt'],123);self.assertEqual(after['gpsSeen'],before['gpsSeen'])
 def test_course_can_arrive_before_first_gps(self):
  self.fleet.heartbeat(dict(self.identity,payload={'duty':'S-24','direction':'Rzeszów'}));v=self.fleet.vehicles()[0]
  self.assertTrue(v['online']);self.assertFalse(v['gpsFresh']);self.assertNotIn('lat',v['payload']);self.assertEqual(v['payload']['duty'],'S-24')
 def test_legacy_heartbeat_and_invalid_data(self):
  self.fleet.heartbeat(self.identity);self.assertIsNone(self.fleet.vehicles()[0]['payload'])
  with self.assertRaises(ValueError):self.fleet.heartbeat(dict(self.identity,payload=[]))
if __name__=='__main__':unittest.main()
