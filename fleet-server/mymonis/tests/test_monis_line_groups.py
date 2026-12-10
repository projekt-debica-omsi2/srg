import sqlite3,unittest
from monis_line_groups import merge_monis_lines

class LineGroupTests(unittest.TestCase):
 def test_merge_keeps_times_route_variants_and_other_operators(self):
  db=sqlite3.connect(':memory:')
  db.executescript('''CREATE TABLE kierunki(numer,war_trasy,opis_tabl,trasa);
CREATE TABLE odjazdy(bus_stop_id,typ_dnia,numer_lini,war_trasy,odjazdy,id_podm);
CREATE TABLE przystanki(id,linieA);CREATE TABLE uwagi(numer_lini,ozn_uwagi,tresc_uwag);''')
  db.executemany('INSERT INTO kierunki VALUES(?,?,?,?)',[('MONIS','A','DĘBICA DWORZEC AUTOBUSOWY','111,134,1'),('MONIS\u00a0','B','DĘBICA DWORZEC AUTOBUSOWY','286,134,1'),('BĄK','C','DĘBICA POCZTA','193,134,194')])
  db.executemany('INSERT INTO odjazdy VALUES(?,?,?,?,?,?)',[(134,'M1','MONIS','A','100,,200,',-1),(134,'M1','MONIS\u00a0','B','100,,300,',-1),(134,'M1','BĄK','C','100,',-1)])
  db.execute('INSERT INTO przystanki VALUES(134,?)',('MONIS,MONIS\u00a0,BĄK',))
  before=db.execute('SELECT war_trasy,trasa FROM kierunki ORDER BY war_trasy').fetchall()
  merge_monis_lines(db,{'A':{'GRUDNA'},'B':{'ZWIERNIK'}})
  self.assertEqual(db.execute('SELECT war_trasy,trasa FROM kierunki ORDER BY war_trasy').fetchall(),before)
  self.assertEqual(db.execute('SELECT count(*) FROM odjazdy WHERE numer_lini=?',('MONIS',)).fetchone()[0],2)
  self.assertEqual(db.execute('SELECT linieA FROM przystanki').fetchone()[0],'MONIS,BĄK')
  self.assertEqual(db.execute('SELECT odjazdy FROM odjazdy WHERE numer_lini=?',('BĄK',)).fetchone()[0],'100,')
  self.assertEqual(db.execute('SELECT count(*) FROM SRG_COURSE_ORIGINS').fetchone()[0],2)
  merge_monis_lines(db);self.assertEqual(db.execute('SELECT count(*) FROM odjazdy').fetchone()[0],3)
  db.close()
