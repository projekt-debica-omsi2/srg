import unittest
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path
import xml.etree.ElementTree as ET
import mks_plan

class CalendarBoundary(unittest.TestCase):
 def test_missing_day_uses_online_calendar(self):
  app=SimpleNamespace(root=Path(__file__).resolve().parents[1])
  q=dict(cDate='2027-01-01',nLat1='50.03229',nLng1='21.3796',nLat2='50.05492',nLng2='21.43527',nMaxTrans='3',cStartHour='09:00',nSearchMode='1')
  graph=SimpleNamespace(stops={i:dict(lat=float(q['nLat'+i]),lon=float(q['nLng'+i])) for i in '12'})
  with patch.object(Path,'exists',return_value=True),patch.object(Path,'stat',return_value=SimpleNamespace(st_mtime_ns=1)),patch.object(mks_plan,'graph',return_value=(graph,{'2026-12-31'})),patch.object(mks_plan.Combined,'connection',return_value=ET.fromstring('<CC><C/></CC>')) as remote:
   self.assertEqual(len(ET.fromstring(mks_plan.search(app,q))),1)
   self.assertEqual(remote.call_args.args[2],q)
   self.assertEqual(str(remote.call_args.args[3]),q['cDate'])
