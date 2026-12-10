import unittest
from server import PassengerApp
class GrudnaPathTests(unittest.TestCase):
 def test_departure_boards_follow_normal_1540_corridor(self):
  n=PassengerApp().network;route=n.original_departures[1]['routes'][2]
  self.assertEqual(route['destination'],'GRUDNA SKRZYŻOWANIE')
  trip=next(t for t in n.trips if t['departure']=='15:40' and t['direction']=='GRUDNA SKRZYŻOWANIE' and not t.get('activationOnly'))
  self.assertEqual(n.departure_path(1,route),[s['id'] for s in trip['route']])
  self.assertNotIn(149,n.departure_path(1,route));self.assertNotIn(150,n.departure_path(1,route))
  self.assertEqual(n.departure_path(163,route)[0],134);self.assertEqual(n.departure_path(163,route)[-1],185)
  self.assertEqual(n.departure_path(1,{'destination':'Brzeziny Grudna','via':'Berdechów'}),[1])
