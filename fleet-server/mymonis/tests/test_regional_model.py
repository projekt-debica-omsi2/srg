import unittest
from datetime import date
from engine import Network
from calendar_rules import runs_on
class RegionalModelTests(unittest.TestCase):
 def trip(self):return {'id':'MPK:x','source':'MPK','lineId':'MPK:1','lineNumber':'MPK 1','operator':'MPK Rzeszów','direction':'Koniec','departure':'00:05','arrival':'00:20','serviceCode':'MPK:s','serviceDates':['2026-12-02'],'aliases':[],'route':[{'id':2000001,'name':'Początek','lat':50.,'lon':22.,'departureMinutes':1445,'arrivalMinutes':1444},{'id':2000002,'name':'Koniec','lat':50.02,'lon':22.02,'departureMinutes':1462,'arrivalMinutes':1460}]}
 def test_explicit_dates_and_previous_service_day(self):
  t=self.trip();n=Network({'trips':[t]});self.assertTrue(runs_on(t,date(2026,12,2)));self.assertFalse(runs_on(t,date(2026,12,3)))
  r=n.plan(2000001,2000002,date(2026,12,3),0,0,False);self.assertEqual((r[0]['departure'],r[0]['arrival']),(5,20))
  r=n.plan_arrive(2000001,2000002,date(2026,12,3),30,0,False);self.assertEqual((r[0]['departure'],r[0]['arrival']),(5,20))
 def test_pickup_and_dropoff_are_respected(self):
  t=self.trip();t['route'][0]['pickup']='1';self.assertFalse(Network({'trips':[t]}).plan(2000001,2000002,date(2026,12,3),0,0,False))
  t=self.trip();t['route'][1]['dropOff']='1';self.assertFalse(Network({'trips':[t]}).plan(2000001,2000002,date(2026,12,3),0,0,False))
 def test_operator_namespace_keeps_same_line_number_distinct(self):
  t=self.trip();other=self.trip();other.update(id='PKS:x',source='PKS',lineId='PKS:1',lineNumber='PKS 1');n=Network({'trips':[t,other]});self.assertEqual(len(n.lines),2);self.assertEqual(len(n.patterns),2)
if __name__=='__main__':unittest.main()
