import sys,unittest
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch
import xml.etree.ElementTree as ET
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import classic_vehicle_xml

class Equipment(unittest.TestCase):
 def test_source_features_replace_previous(self):
  app=SimpleNamespace()
  path='/mymonis/wszystko/SchedulesService.svc/GetVehicles'
  def fetch(features):
   body='<VL/>' if features is None else '<VL><V id="54" nb="54" ik="0" nnr="1" nop="BUDY" c="'+features+'"/></VL>'
   return ET.fromstring(classic_vehicle_xml(body,path=path,app=app))
  with patch('time.monotonic',side_effect=[1,2,3,4,26]):
   self.assertEqual(fetch('KN')[0].get('c'),'KN')
   self.assertEqual(fetch('N')[0].get('c'),'N')
   self.assertEqual(fetch('')[0].get('c'),'')
   self.assertEqual(fetch(None)[0].get('positionSource'),'lastKnown')
   self.assertEqual(len(fetch(None)),0)
