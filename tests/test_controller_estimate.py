import unittest,sys
from pathlib import Path
from datetime import datetime
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'fleet-server'))
from simulations import controller_estimate,WARSAW

class ControllerEstimate(unittest.TestCase):
 def test_uses_reported_delay_and_respects_consent_and_real_gps(self):
  now=datetime(2026,11,30,12,10,tzinfo=WARSAW);stamp=now.timestamp()*1000
  v={'number':'test','sharing':True,'gpsFresh':False,'payload':{'capturedAt':stamp-10000,'delay':'+2:00','route':[{'name':'A','lat':50,'lon':21,'plannedAt':stamp-600000},{'name':'B','lat':50,'lon':21.1,'plannedAt':stamp+600000}]}}
  e=controller_estimate(v,now);self.assertTrue(e['estimated']);self.assertAlmostEqual(e['payload']['lon'],21.04);self.assertEqual(e['payload']['nextStop'],'B')
  self.assertIsNone(controller_estimate(dict(v,sharing=False),now));self.assertIsNone(controller_estimate(dict(v,gpsFresh=True),now))
  self.assertIsNone(controller_estimate(dict(v,payload=dict(v['payload'],delay='—')),now))
  self.assertIsNone(controller_estimate(dict(v,payload=dict(v['payload'],capturedAt=stamp-13*3600000)),now))
if __name__=='__main__':unittest.main()
