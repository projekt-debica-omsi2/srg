import unittest,sys,json,tempfile,threading,http.client
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import PassengerApp,ROOT
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
class WebTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.temp=tempfile.TemporaryDirectory();p=Path(cls.temp.name)/'feed.json'
  p.write_text(json.dumps({'vehicles':[{'number':'999','online':True,'gpsFresh':True,'payload':{'direction':'DĘBICA','lat':50,'lon':21}}, {'number':'SIM-test','simulation':True,'payload':{'direction':'DĘBICA','lat':50,'lon':21}}]}),encoding='utf8')
  app=PassengerApp(ROOT,base='/mymonis',feed=p.as_uri());cls.app=app
  class Handler(BaseHTTPRequestHandler):
   def do_GET(self):app.handle(self)
   def log_message(self,*args):pass
  cls.server=ThreadingHTTPServer(('127.0.0.1',0),Handler);cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
 def setUp(self):self.app.now=lambda:datetime(2026,11,30,7,0,tzinfo=ZoneInfo('Europe/Warsaw'))
 @classmethod
 def tearDownClass(cls):cls.server.shutdown();cls.server.server_close();cls.temp.cleanup()
 def request(self,path,cookie=''):
  c=http.client.HTTPConnection('127.0.0.1',self.server.server_port);c.request('GET','/mymonis'+path,headers={'Cookie':cookie});r=c.getresponse();data=r.read();out=(r.status,dict(r.getheaders()),data);c.close();return out
 def test_simulation_can_be_hidden_without_hiding_real(self):
  data=json.loads(self.request('/api/vehicles','mymonis_sim=0')[2]);self.assertEqual([v['id'] for v in data['vehicles']],['bus:999'])
  self.assertEqual(len(json.loads(self.request('/api/vehicles','mymonis_sim=1')[2])['vehicles']),2)
 def test_settings_persists_selection(self):
  status,headers,_=self.request('/?screen=settings&simulations=0');self.assertEqual(status,200);self.assertIn('mymonis_sim=0',headers['Set-Cookie'])
 def test_lite_respects_simulation_setting(self):
  page=self.request('/lite?screen=map','mymonis_sim=0')[2].decode();self.assertIn('Autobus 999',page);self.assertNotIn('<b>Symulacja</b>',page)
 def test_favorite_action_redirects_to_stable_page(self):
  status,headers,_=self.request('/?screen=stop&id=1&favorite=1');self.assertEqual(status,303);self.assertNotIn('favorite=',headers['Location']);self.assertIn('mymonis_fav=1',headers['Set-Cookie'])
 def test_weekend_departures_not_shown(self):
  self.app.now=lambda:datetime(2026,11,29,7,0,tzinfo=ZoneInfo('Europe/Warsaw'))
  page=self.request('/?screen=stop&id=1&view=day&date=2026-11-28&time=00:00')[2].decode();self.assertNotIn('screen=trip',page)
 def test_stops_endpoint_no_need_to_send_user_location(self):
  data=json.loads(self.request('/api/stops')[2]);self.assertTrue(data);self.assertIn('lat',data[0])
 def test_known_journey(self):
  page=self.request('/?screen=plan&origin=111&destination=68&date=2026-11-30&time=07:00&changes=1&walk=1')[2].decode();self.assertIn('08:00 - 09:05',page)
 def test_route_endpoint_keeps_stop_ids_and_coordinates(self):
  app=PassengerApp(ROOT);pattern=next(iter(app.network.patterns))
  status,_,body=self.request('/api/route?id='+pattern);self.assertEqual(status,200)
  self.assertEqual([x['id'] for x in json.loads(body)['stops']],app.network.patterns[pattern]['stops'])
 def test_unknown_route_is_404(self):self.assertEqual(self.request('/api/route?id=missing')[0],404)
 def test_pattern_has_map_link(self):
  app=PassengerApp(ROOT);pattern=next(iter(app.network.patterns))
  self.assertIn('Pokaż trasę na mapie',self.request('/?screen=pattern&id='+pattern)[2].decode())
 def test_line_favorites_persist_and_filter(self):
  app=PassengerApp(ROOT);lid=next(iter(app.network.lines));status,headers,_=self.request('/?screen=lines&favoriteLine='+lid)
  self.assertEqual(status,303);self.assertIn(lid,headers['Set-Cookie'])
  page=self.request('/?screen=lines&tab=favorite','mymonis_lines='+lid)[2].decode()
  self.assertIn(app.network.lines[lid]['name'],page)
 def test_next_departures_only_today_and_no_date_picker(self):
  self.app.now=lambda:datetime(2026,11,29,7,0,tzinfo=ZoneInfo('Europe/Warsaw'))
  page=self.request('/?screen=stop&id=1&view=next&date=2026-11-30&time=00:00')[2].decode()
  self.assertNotIn('departureRow',page);self.assertNotIn('pickDateTime',page);self.assertNotIn('name="date"',page)
 def test_stop_query_cannot_move_today_into_the_past(self):
  page=self.request('/?screen=stop&id=1&date=2026-11-28&time=23:59')[2].decode()
  self.assertIn('departureRow',page);self.assertNotIn('name="time"',page)
 def test_planner_has_single_date_time_control(self):
  page=self.request('/?screen=plan')[2].decode();self.assertIn('id="pickDateTime"',page);self.assertNotIn('type="date"',page)
 def test_map_contains_modes_without_show_all_control(self):
  page=self.request('/?screen=map')[2].decode();self.assertIn('Wokół wybranego punktu',page);self.assertNotIn('id="showStops"',page)
 def test_hourly_view_and_tabs(self):
  page=self.request('/?screen=stop&id=1&view=hours&date=2026-11-30&time=00:00')[2].decode()
  self.assertIn('hourTable',page);self.assertIn('Rozkład godzinowy',page)
 def test_simulations_disabled_by_default(self):
  rows=json.loads(self.request('/api/vehicles')[2])['vehicles'];self.assertEqual([v['number'] for v in rows],['999'])
if __name__=='__main__':unittest.main()
