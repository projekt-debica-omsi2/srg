import unittest
from estimated_times import estimate,leg_key

class Estimates(unittest.TestCase):
 def setUp(self):
  self.trip={'route':[{'lat':50,'lon':21+i*.01,'time':None} for i in range(4)]}
  self.cache={leg_key(a,b):w for a,b,w in zip(self.trip['route'],self.trip['route'][1:],[10,20,30])}
 def test_road_weights_interpolate_without_rewriting_timetable(self):
  original=[600,None,None,606];result=estimate(self.trip,original,self.cache)
  self.assertEqual(result,[600,601,603,606]);self.assertEqual(original,[600,None,None,606])
 def test_missing_road_data_does_not_invent_time(self):
  self.assertEqual(estimate(self.trip,[600,None,None,606],{}),[600,None,None,606])
 def test_midnight_and_identical_anchors(self):
  self.assertEqual(estimate(self.trip,[1438,None,None,1444],self.cache),[1438,1439,1441,1444])
  self.assertEqual(estimate(self.trip,[600,None,None,600],self.cache),[600,600,600,600])
 def test_invalid_weights_are_ignored(self):
  for value in [float('nan'),-1,0]:
   cache=dict(self.cache);cache[next(iter(cache))]=value
   self.assertEqual(estimate(self.trip,[600,None,None,606],cache),[600,None,None,606])
