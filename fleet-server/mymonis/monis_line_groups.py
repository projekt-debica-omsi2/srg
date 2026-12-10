"""Merge MONIS line identities without replacing route variants or departure times."""
def merge_monis_lines(db,origins=None):
 db.execute('CREATE INDEX _srg_line_merge_departures ON odjazdy(bus_stop_id,typ_dnia,numer_lini,war_trasy)')
 db.execute('CREATE INDEX _srg_line_merge_routes ON kierunki(numer,war_trasy)')
 db.execute('CREATE TABLE IF NOT EXISTS SRG_COURSE_ORIGINS(line TEXT,variant TEXT,origin TEXT,PRIMARY KEY(line,variant,origin))')
 for rowid,variant,path in db.execute('SELECT rowid,war_trasy,trasa FROM kierunki WHERE numer=?',('MONIS\u00a0',)).fetchall():
  old=db.execute('SELECT trasa FROM kierunki WHERE numer=? AND war_trasy=?',('MONIS',variant)).fetchone()
  if old and old[0]!=path:raise ValueError('Different MONIS routes share a variant: '+variant)
  if old:db.execute('DELETE FROM kierunki WHERE rowid=?',(rowid,))
  else:db.execute('UPDATE kierunki SET numer=? WHERE rowid=?',('MONIS',rowid))
 for rowid,sid,day,variant,times,sub in db.execute('SELECT rowid,bus_stop_id,typ_dnia,war_trasy,odjazdy,id_podm FROM odjazdy WHERE numer_lini=?',('MONIS\u00a0',)).fetchall():
  old=db.execute('SELECT odjazdy FROM odjazdy WHERE bus_stop_id=? AND typ_dnia=? AND numer_lini=? AND war_trasy=?',(sid,day,'MONIS',variant)).fetchall()
  if not old:db.execute('UPDATE odjazdy SET numer_lini=? WHERE rowid=?',('MONIS',rowid));continue
  pairs={}
  for text in [times]+[r[0] for r in old]:
   parts=text.split(',')
   for second,mark in zip(parts[::2],parts[1::2]):
    if second:pairs.setdefault(int(second),set()).add(mark)
  joined=','.join(str(sec)+','+''.join(sorted(pairs[sec])) for sec in sorted(pairs))
  db.execute('DELETE FROM odjazdy WHERE bus_stop_id=? AND typ_dnia=? AND numer_lini IN (?,?) AND war_trasy=?',(sid,day,'MONIS','MONIS\u00a0',variant))
  db.execute('INSERT INTO odjazdy VALUES(?,?,?,?,?,?)',(sid,day,'MONIS',variant,joined,sub))
 for sid,text in db.execute('SELECT id,linieA FROM przystanki').fetchall():
  lines=list(dict.fromkeys('MONIS' if x=='MONIS\u00a0' else x for x in (text or '').split(',')))
  db.execute('UPDATE przystanki SET linieA=? WHERE id=?',(','.join(lines),sid))
 db.execute('UPDATE uwagi SET numer_lini=? WHERE numer_lini=?',('MONIS','MONIS\u00a0'))
 for variant,names in (origins or {}).items():
  for name in names:db.execute('INSERT OR IGNORE INTO SRG_COURSE_ORIGINS VALUES(?,?,?)',('MONIS',variant,name))
 db.execute('DROP INDEX _srg_line_merge_departures')
 db.execute('DROP INDEX _srg_line_merge_routes')

def course_origins(network,docs):
 result={}
 for trip in network.trips:
  if network.lines[trip['_line']]['name'] not in ('Dębica - Grudna','Dębica - Rzeszów','Brzeziny Berdechów - Ropczyce','MONIS'):continue
  result.setdefault(trip['_pattern'],set()).add(trip.get('origin') or trip['route'][0]['name'])
 for trip in docs:result.setdefault(trip['_pattern'],set()).add(trip.get('origin') or trip['route'][0]['name'])
 return result
