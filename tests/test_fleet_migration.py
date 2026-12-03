import importlib.util
import sys
import tempfile
import json
import threading
import urllib.request
import urllib.error
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'fleet-server'))
spec=importlib.util.spec_from_file_location('migration_server',Path(__file__).resolve().parents[1]/'fleet-server/server.py')
server=importlib.util.module_from_spec(spec);spec.loader.exec_module(server)

class Migration(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.fleet=server.Fleet(self.tmp.name)
  self.old={'device':'old-device-123456789','secret':'o'*40}
  self.new={'device':'new-device-123456789','secret':'n'*40}
  self.fleet.reserve(dict(self.old,number='998',display='Kierowca'))
 def code(self):return self.fleet.migration_create(self.old)['migrationToken']
 def claim(self,token,device=None):return self.fleet.migration_claim(dict(device or self.new,migrationToken=token))
 def test_transfer_is_single_use_preserves_number_and_revokes_old(self):
  token=self.code();result=self.claim(token)
  self.assertEqual(result['number'],'998');self.assertEqual(result['display'],'Kierowca')
  with self.assertRaises(PermissionError):self.fleet.heartbeat(self.old)
  self.assertEqual(self.claim(token)['number'],'998') # lost HTTP response can be retried safely
  with self.assertRaises(ValueError):self.claim(token,dict(self.new,device='another-device-1234567'))
  self.fleet.heartbeat(self.new);v=self.fleet.vehicles()[0]
  self.assertEqual(len(self.fleet.vehicles()),1);self.assertIsNone(v['payload']);self.assertFalse(v['gpsFresh'])
 def test_expiry_and_rotation(self):
  with patch.object(server.time,'time',return_value=1000):
   old=self.code();new=self.code()
  with patch.object(server.time,'time',return_value=1001):
   with self.assertRaises(ValueError):self.claim(old)
  with patch.object(server.time,'time',return_value=87400):
   with self.assertRaises(ValueError):self.claim(new)
  self.assertEqual(self.fleet.vehicles()[0]['number'],'998')
 def test_invalid_claim_never_overwrites_existing_reservation(self):
  self.fleet.reserve(dict(self.new,number='999'))
  with self.assertRaises(ValueError):self.claim(self.code())
  self.assertEqual({v['number'] for v in self.fleet.vehicles()},{'998','999'})
 def test_wrong_identity_cannot_create_code_and_self_scan_fails(self):
  with self.assertRaises(ValueError):self.fleet.migration_create(dict(self.old,secret='bad'))
  with self.assertRaises(ValueError):self.claim(self.code(),self.old)
 def test_concurrent_claim_has_exactly_one_winner(self):
  token=self.code()
  def claim(index):
   try:self.claim(token,dict(self.new,device='new-device-123456789-'+str(index)));return True
   except ValueError:return False
  with ThreadPoolExecutor(max_workers=2) as pool:self.assertEqual(sum(pool.map(claim,range(2))),1)
 def test_http_routes_and_old_controller_revocation(self):
  http=server.serve(self.tmp.name,self.tmp.name,port=0)
  thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
  self.addCleanup(http.server_close);self.addCleanup(http.shutdown)
  def post(path,data):
   request=urllib.request.Request('http://127.0.0.1:'+str(http.server_port)+path,
    data=json.dumps(data).encode(),headers={'Content-Type':'application/json'})
   with urllib.request.urlopen(request) as response:return json.load(response)
  code=post('/api/migration/create',self.old)['migrationToken']
  self.assertEqual(post('/api/migration/claim',dict(self.new,migrationToken=code))['number'],'998')
  with self.assertRaises(urllib.error.HTTPError) as error:post('/api/heartbeat',self.old)
  self.assertEqual(error.exception.code,410)
  self.assertTrue(json.load(error.exception)['migrated'])

if __name__=='__main__':unittest.main()
