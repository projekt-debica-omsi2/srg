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

 def test_unmatched_active_trip(self):
  raw='<VL><V id="-80000011" nr="" ik="-1" op="PKS · GPS bez dopasowania kursu"/></VL>'
  with patch('server.local_buses',return_value=[dict(id=80000010,tripId='123')]):
   self.assertEqual(ET.fromstring(server.classic_vehicle_xml(raw))[0].get('nr'),'')

 def test_waiting_54(self):
  for nr,op in [('',''),('1','Następny kurs: KOCHANÓWKA BUDY')]:
   raw=f'<VL><V id="54" nr="{nr}" op="{op}" ik="0" nk="527" nnr="1" nop="KOCHANÓWKA BUDY" nwt="6" nkr="P"/></VL>'
   v=ET.fromstring(server.classic_vehicle_xml(raw))[0]
   self.assertEqual([v.get(k) for k in ('nr','op','wt','kr','ik','nk')],['1','KOCHANÓWKA BUDY','6','P','0','527'])

 def test_technical(self):
  raw='<VL><V id="70" ik="34" nr="18" op="PUSTYNIA" nnr="_" nop="ZJAZD DO ZAJEZDNI"/><V id="51" ik="0" nr="_" op="Następny kurs: ZJAZD DO ZAJEZDNI" nnr="_" nop="ZJAZD DO ZAJEZDNI"/><V id="52" ik="0" nr="_" nnr="1" nop="BUDY"/><V id="60" ik="0" nnr="8" nop="ZAJEZDNIA MKS PRZEZ SŁONECZNĄ"/></VL>'
  rows=ET.fromstring(server.classic_vehicle_xml(raw))
  self.assertEqual([x.get('nr') for x in rows],['18','_','_','8'])
  self.assertEqual(rows[1].get('op'),'ZJAZD DO ZAJEZDNI')
