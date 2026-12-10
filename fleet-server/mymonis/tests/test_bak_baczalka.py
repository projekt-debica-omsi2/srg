import sqlite3,unittest
from contextlib import closing
from datetime import date
from server import PassengerApp
from engine import service

class BakTimetableTests(unittest.TestCase):
 def test_all_six_departures_and_unknown_times(self):
  app=PassengerApp();trips=[t for t in app.network.trips if t.get('lineId')=='bak-debica-baczalka']
  self.assertEqual({(t['departure'],t['arrival']) for t in trips},{('06:10','07:00'),('14:10','15:00'),('22:10','23:00'),('04:30','05:26'),('12:30','13:26'),('20:30','21:26')})
  for t in trips:
   self.assertTrue(service(t,date(2026,12,6)))
   self.assertEqual(t['direction'],t['route'][-1]['name'])
   if t['departure'].endswith(':30'):
    self.assertEqual([s['id'] for s in t['route'] if s['time'] is None],[222,142])
 def test_sunday_departures_in_native_database(self):
  app=PassengerApp()
  with closing(sqlite3.connect(app.root/'data/mybus-monis.sqlite')) as db:
   for day in ('2026-12-04','2026-12-05','2026-12-06','2026-12-25'):
    typ=db.execute('SELECT td_rj FROM kalendarz WHERE dt_kal=?',(day+' 00:00:00',)).fetchone()[0]
    rows=db.execute("SELECT odjazdy FROM odjazdy WHERE bus_stop_id=193 AND typ_dnia=? AND numer_lini='BĄK'",(typ,)).fetchall()
    values={int(v) for row in rows for v in row[0].split(',') if v}
    self.assertEqual(values,{(6*60+10)*60,(14*60+10)*60,(22*60+10)*60})
   self.assertIsNone(db.execute('SELECT id FROM przystanki WHERE id=163').fetchone())
   lines=set(db.execute('SELECT numer_lini FROM odjazdy WHERE bus_stop_id=134').fetchone() or [])
   lines={r[0] for r in db.execute('SELECT DISTINCT numer_lini FROM odjazdy WHERE bus_stop_id=134')}
   self.assertTrue({'MONIS','BĄK'}<=lines)
