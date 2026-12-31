import sys,unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server,monis_sync

class PassengerLabels(unittest.TestCase):
 def test_duty_and_line(self):
  raw='<Departures><D dd="MONIS:x" r="MONIS" vn="RJ · Kursówka: S-66 / WIELOPOLE-2" /><D dd="y" r="MONIS" vn="RJ · Kursówka: S-66" /></Departures>'
  a,b=ET.fromstring(server.merge_monis_departures(raw,lines={'x':{'S-66':'2'},'y':{'S-66':''}}))
  self.assertEqual((a.get('r'),a.get('vn'),b.get('r')),('2','RJ · Kursówka: S-66',''))
  self.assertEqual(monis_sync.lines([('A',dict(tripNo=2,routeLine='L3'))]),{('A',2):'3'})

 def test_idle(self):
  path='/mymonis/wszystko/SchedulesService.svc/GetVehicles?cRouteLst=MPK+1'
  raw='<VL><V id="53" nr="4" ik="0" s="7" nnr="4" op="Następny kurs: 4"/></VL>'
  with patch('combined_compat.MKS.start',return_value=None),patch('rzeszow_rt.vehicles',return_value=[dict(id=70000123,number=123,source='MPK',lon=22,lat=50,tripId='')]):
   a,b=ET.fromstring(server.classic_vehicle_xml(raw,path=path))
   self.assertEqual((a.get('nr'),a.get('nnr'),a.get('s'),b.get('nr')),('S','4','7','S'))
   self.assertEqual(list(server.idle_positions(path+'&cNbLst=53')),[])
