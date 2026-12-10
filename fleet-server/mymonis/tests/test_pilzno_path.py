import unittest,xml.etree.ElementTree as ET
from server import PassengerApp
from mybus_compat import Compat
class PilznoPathTests(unittest.TestCase):
 def test_confirmed_corridor_ends_at_depot(self):
  app=PassengerApp();n=app.network;route=next(r for r in n.original_departures[1]['routes'] if r['destination']=='Pilzno' and not r.get('via'));path=n.departure_path(1,route)
  self.assertEqual(path,[1,151,152,153,154,155,156,157,158,159,161,162,134])
  self.assertEqual(n.departure_path(100091,route),[100091]);self.assertEqual(n.departure_path(1,dict(route,via='Zwiernik')),[1])
  index=n.original_departures[1]['routes'].index(route);root=ET.fromstring(Compat(app).route({'cRoute':'MONIS','cRouteVariant':'O1-'+str(index)}));self.assertEqual(root[-1].get('i2'),'134');self.assertEqual(len(root),len(path))
