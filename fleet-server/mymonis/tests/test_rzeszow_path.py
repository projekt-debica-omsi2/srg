import unittest
from server import PassengerApp
class RzeszowPathTests(unittest.TestCase):
 def test_full_and_suffix_routes_without_new_times(self):
  n=PassengerApp().network;route={'destination':'Rzeszów','via':''};base=n.departure_path(1,route)
  self.assertEqual(base,list(range(1,35)))
  self.assertEqual(n.departure_path(14,route),list(range(14,35)))
  self.assertEqual(n.departure_path(61,route),[61]+list(range(10,35)))
  self.assertEqual(n.departure_path(100386,route),[100386]+list(range(16,35)))
  self.assertEqual(n.departure_path(1,dict(route,via='SOBOTA')),base[:-1])
  self.assertEqual(n.departure_path(1,dict(route,via='autostrada')),[1])
  self.assertEqual(n.departure_path(100622,route),[100622])

 def test_short_routes_end_at_ropczyce_da(self):
  n=PassengerApp().network;route={'destination':'ROPCZYCE DWORZEC AUTOBUSOWY','via':''}
  self.assertEqual(n.departure_path(1,route),list(range(1,15)))
  self.assertEqual(n.departure_path(61,route),[61,10,11,12,13,14])
  self.assertEqual(n.departure_path(100322,route)[-1],14)
  self.assertEqual(n.departure_path(100322,route)[0],100322)
  self.assertEqual(n.departure_path(1,dict(route,via='Mała,Niedźwiada')),[1])

 def test_saturday_destination_is_local_station(self):
  n=PassengerApp().network;route=n.original_departures[1]['routes'][8]
  self.assertEqual(route['destination'],'RZESZÓW DWORZEC LOKALNY')
  self.assertTrue(all(d['code']=='6n' for d in route['departures']))
  self.assertEqual(n.departure_path(1,route),list(range(1,34)))
  self.assertEqual(n.original_departures[1]['routes'][9]['destination'],'RZESZÓW DWORZEC AUTOBUSOWY')
  self.assertEqual(n.departure_path(14,{'destination':'RZESZÓW DWORZEC LOKALNY','via':'SOBOTA'}),list(range(14,34)))
