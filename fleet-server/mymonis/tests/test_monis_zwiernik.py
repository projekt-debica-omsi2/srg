import sqlite3,unittest
from contextlib import closing
from datetime import date
from server import PassengerApp
from engine import service

class ZwiernikTimetableTests(unittest.TestCase):
 def test_three_trips_with_gps_and_times(self):
  app=PassengerApp();trips=[t for t in app.network.trips if t.get('lineId')=='monis-debica-zwiernik']
  self.assertEqual({(t['departure'],t['arrival']) for t in trips},{('06:35','07:20'),('07:55','08:38'),('15:15','15:56')})
  for t in trips:
   self.assertTrue(all(s['lat'] is not None and s['time'] for s in t['route']))
   self.assertFalse(any('RYNEK' in s['name'] or s['id'] in (2,3,39,67) for s in t['route']))
  monday=date(2026,12,7)
  self.assertTrue(all(service(t,monday) for t in trips))
  self.assertFalse(any(service(t,date(2026,12,6)) for t in trips))
 def test_native_database_departures(self):
  app=PassengerApp()
  with closing(sqlite3.connect(app.root/'data/mybus-monis.sqlite')) as db:
   typ=db.execute('SELECT td_rj FROM kalendarz WHERE dt_kal=?',('2026-12-07 00:00:00',)).fetchone()[0]
   rows=db.execute('SELECT odjazdy FROM odjazdy WHERE bus_stop_id=286 AND typ_dnia=?',(typ,)).fetchall()
   self.assertEqual({int(v) for row in rows for v in row[0].split(',') if v},{(6*60+35)*60,(7*60+55)*60})
   self.assertIsNotNone(db.execute("SELECT id FROM przystanki WHERE id=286 AND nazwa='ZWIERNIK'").fetchone())
   # Dwie linie MONIS: druga tylko z odjazdami spoza pierwszej.
   first={int(v) for r in db.execute("SELECT odjazdy FROM odjazdy WHERE bus_stop_id=143 AND typ_dnia=? AND numer_lini='MONIS'",(typ,)) for v in r[0].split(',') if v}
   second={int(v) for r in db.execute("SELECT odjazdy FROM odjazdy WHERE bus_stop_id=143 AND typ_dnia=? AND numer_lini='MONIS\u00a0'",(typ,)) for v in r[0].split(',') if v}
   self.assertTrue({(7*60+11)*60,(8*60+31)*60}<=first)
   self.assertEqual(first&second,set())  # znana trasa (Zwiernik) tylko w pierwszej linii (użytkownik 2026-12-07 22:12)
   self.assertEqual(db.execute("SELECT count(DISTINCT numer) FROM kierunki WHERE numer LIKE 'MONIS%'").fetchone()[0],1)

if __name__=='__main__':unittest.main()
