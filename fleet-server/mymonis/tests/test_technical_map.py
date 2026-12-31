import json,tempfile,unittest
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch
import xml.etree.ElementTree as ET
from server import classic_vehicle_xml
from combined_compat import map_mks

class TechnicalMap(unittest.TestCase):
 path='/mymonis/wszystko/SchedulesService.svc/GetVehicles'
 live='<V id="57" nb="57" nr="S" op="DOJAZD NA PĘTLĘ" wt="0" ik="419" x="21.4" y="50.05" c="KN"/>'
 regular='<V id="57" nr="2" op="STOBIERNA" ik="657" wt="6" nnr="_" nwt="0" nk="419"/>'
 def setUp(self):
  tmp=tempfile.TemporaryDirectory()
  self.addCleanup(tmp.cleanup)
  folder=Path(tmp.name)/'dane/data-updates'
  folder.mkdir(parents=True)
  (folder/'mks-technical.json').write_text(json.dumps([dict(trip='419',variant='0')]))
  self.app=SimpleNamespace(regional_source_root=Path(tmp.name)/'mymonis')
 def get(self,row='',query=''):
  return ET.fromstring(classic_vehicle_xml('<VL>'+row+'</VL>',path=self.path+query,app=self.app))
 def test_filter(self):
  v=list(map_mks([ET.fromstring(self.live)],{'_'}))[0]
  self.assertEqual(v.get('nr'),'_')
  self.assertFalse(list(map_mks([ET.fromstring(self.regular)],{'_'})))
  self.assertEqual(self.get(self.live)[0].get('wt'),'MKS-419')
  r=self.get(self.regular)[0]
  self.assertEqual((r.get('nr'),r.get('wt'),r.get('nwt')),('2','6','MKS-419'))
 def test_partial_gap(self):
  other='<V id="54" nr="1" ik="16"/>'
  with patch('time.monotonic',return_value=10) as clock:
   self.get(self.live)
   clock.return_value=40
   self.assertEqual(self.get(other)[1].get('positionSource'),'lastKnown')
   self.assertEqual(len(self.get('','?cNbLst=54')),0)
   clock.return_value=56
   self.assertEqual(len(self.get(other)),1)
   self.get(self.live)
   self.get(self.regular)
   self.assertEqual(len(self.get(other)),1)
 def test_filtered_node(self):
  with patch('combined_compat.MKS.start') as job,patch('server.local_buses',return_value=[]):
   job.return_value.result.return_value='<VL>'+self.live+'</VL>'
   self.assertEqual(len(self.get('','?cRouteLst=2')),0)
   self.assertEqual(self.get('','?cRouteLst=_')[0].get('wt'),'MKS-419')
   self.assertEqual(len(self.get(self.live,'?cRouteLst=_')),1)
 def test_only_technical(self):
  with patch('combined_compat.MKS.start',return_value=None):
   self.assertEqual(len(self.get(self.regular,'?cRouteLst=_')),0)
 def test_rate_limit(self):
  from combined_compat import MksService
  from urllib.error import HTTPError
  api=MksService()
  with patch('urllib.request.urlopen',side_effect=HTTPError('test',429,'limit',{'Retry-After':'30'},None)) as http:
   for _ in range(2):
    with self.assertRaises(OSError):api.get('GetVehicles',{})
   self.assertEqual(http.call_count,1)
