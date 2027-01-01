"""Keep the official MKS IDs unchanged; MONIS gets a disjoint namespace in this profile only."""
from pathlib import Path
import sqlite3,shutil,gzip,json,hashlib,os
root=Path(__file__).parent
OFFSET=10000000
def local_terminal_path(c,line,title,raw):
 # Use the full Dębica corridor, retaining the actual origin of shorter runs.
 if line.strip()!='MONIS' or title.strip()!='RZESZÓW DWORZEC LOKALNY':return raw
 stops=raw.strip(',').split(',')
 for (path,) in c.execute("SELECT trasa FROM kierunki WHERE trim(numer)='MONIS' AND opis_tabl='RZESZÓW DWORZEC AUTOBUSOWY' ORDER BY length(trasa) DESC"):
  full=path.strip(',').split(',')
  if len(full)<3 or full[-2]!=stops[-1] or stops[0] not in full[:-2]:continue
  prefix=full[full.index(stops[0]):-1]
  remaining=iter(prefix)
  if all(s in remaining for s in stops):return ','.join(prefix)
 return raw

def add_n1(c):
 # MKS-N-1.json, shifts 1 and 2. Times at the destination are arrivals only.
 days=[r[0] for r in c.execute("SELECT typ_dnia FROM dni WHERE lower(substr(opis_dnia,1,9))='niedziele'")]
 stops={r[0]:r[1] for r in c.execute("SELECT id,nazwa FROM przystanki WHERE id IN (116,119,189,236,284,706)")}
 for variant,start,end,seconds,ident in [('1',119,236,18000,790001),('2',706,284,75300,790021),('3',116 if 116 in stops else 189,119,81300,790024)]:
  if not days or start not in stops or end not in stops:continue
  title={'1':'DOJAZD NA PĘTLĘ','2':'PRZEJAZD TECHNICZNY','3':'ZJAZD DO ZAJEZDNI'}[variant]
  variant='N1-'+variant
  if c.execute("SELECT 1 FROM kierunki WHERE id_krn=?",(ident,)).fetchone():continue
  c.execute("INSERT INTO kierunki VALUES('_    ',?,?,'T','T','A',?,1001,?,?,0,0)",(variant,title,f'{start},{end}',ident,title))
  c.execute("INSERT INTO SRG_CITY_ROUTES VALUES('Dębica','_    ',?)",(variant,))
  c.executemany("INSERT INTO odjazdy VALUES(?,?,'_    ',?,?,?,1,0)",[(start,day,variant,str(seconds)+',',ident) for day in days])
  for sid in (start,end):
   names=set((c.execute('SELECT linieA FROM przystanki WHERE id=?',(sid,)).fetchone()[0] or '').split(','))-{''}
   c.execute('UPDATE przystanki SET linieA=? WHERE id=?',(','.join(sorted(names|{'_'})),sid))

def observed(c,rows):
 for r in rows:
  ids=r['stops']
  if not all(c.execute('SELECT 1 FROM przystanki WHERE id=?',(i,)).fetchone() for i in ids):continue
  v='MKS-'+r['trip']
  ident=800000+int(r['trip'])
  title=r['label']
  if not c.execute("SELECT 1 FROM kierunki WHERE numer='_    ' AND war_trasy=?",(v,)).fetchone():
   c.execute("INSERT INTO kierunki VALUES('_    ',?,?,'T','T','A',?,1001,?,?,0,0)",(v,title,','.join(map(str,ids)),ident,title))
   c.execute("INSERT OR IGNORE INTO SRG_CITY_ROUTES VALUES('Dębica','_    ',?)",(v,))
   for sid in ids:
    names=set((c.execute('SELECT linieA FROM przystanki WHERE id=?',(sid,)).fetchone()[0] or '').split(','))-{''}
    c.execute('UPDATE przystanki SET linieA=? WHERE id=?',(','.join(sorted(names|{'_'})),sid))
  day=c.execute('SELECT td_rj FROM kalendarz WHERE dt_kal=?',(r['day']+' 00:00:00',)).fetchone()
  if not day or c.execute('SELECT count(*) FROM kalendarz WHERE td_rj=?',(day[0],)).fetchone()[0]!=1:continue
  h,m=map(int,r['at'].split(':'))
  if not c.execute("SELECT 1 FROM odjazdy WHERE typ_dnia=? AND id_krn=?",(day[0],ident)).fetchone():
   c.execute("INSERT INTO odjazdy VALUES(?,?,'_    ',?,?,?,1,0)",(ids[0],day[0],v,str(h*3600+m*60)+',',ident))

def split_technical(c):
 add_n1(c)
 c.execute("UPDATE kierunki SET podstawowy='T' WHERE id_podm=0")
 # Keep MKS variant identifiers, calendar, stop sequence and day restrictions.
 c.execute("CREATE TEMP TABLE technical_ids AS SELECT id_krn,war_trasy FROM kierunki WHERE id_podm=0 AND trim(numer)='BS' AND trim(opis_tabl) IN ('PRZEJAZD TECHNICZNY','ZJAZD DO ZAJEZDNI','WYJAZD Z ZAJEZDNI')")
 c.execute("DELETE FROM technical_ids WHERE id_krn NOT IN (SELECT DISTINCT id_krn FROM odjazdy WHERE id_krn IS NOT NULL AND trim(numer_lini)='BS' AND odjazdy GLOB '[0-9]*')")
 if not c.execute("SELECT 1 FROM technical_ids").fetchone():return
 c.execute("UPDATE kierunki SET numer='_    ',podstawowy='T' WHERE id_podm=0 AND id_krn IN (SELECT id_krn FROM technical_ids) AND trim(numer)='BS'")
 c.execute("UPDATE SRG_CITY_ROUTES SET line='_    ' WHERE city='Dębica' AND trim(line)='BS' AND variant IN (SELECT war_trasy FROM technical_ids)")
 c.execute("UPDATE odjazdy SET numer_lini='_    ' WHERE id_podm=0 AND trim(numer_lini)='BS' AND id_krn IN (SELECT id_krn FROM technical_ids)")
 c.execute("INSERT INTO uwagi SELECT '_',ozn_uwagi,tresc_uwag FROM uwagi WHERE trim(numer_lini)='BS'")
 for sid,lines in list(c.execute("SELECT id,linieA FROM przystanki WHERE id IN (SELECT bus_stop_id FROM odjazdy WHERE numer_lini='_    ')")):
  names=set((lines or '').split(','))- {''}
  names.add('_')
  c.execute("UPDATE przystanki SET linieA=? WHERE id=?",(','.join(sorted(names)),sid))

def build():
 out=root/'data/mybus-combined.sqlite';shutil.copy2(root/'references/mks-current.sqlite',out)
 c=sqlite3.connect(out);c.row_factory=sqlite3.Row;m=sqlite3.connect(root/('data/mybus-monis-server.sqlite' if (root/'data/mybus-monis-server.sqlite').exists() else 'data/mybus-monis.sqlite'));m.row_factory=sqlite3.Row
 mks_version=c.execute('SELECT id_wersja FROM wersje').fetchone()[0]
 fingerprint=hashlib.sha256((root/'references/mks-current.sqlite').read_bytes()+(root/'data/mybus-monis.sqlite').read_bytes()+b'combined-platforms-v20').hexdigest()
 version=200000000+int(fingerprint[:7],16)
 c.execute('UPDATE wersje SET id_wersja=?,generacja=1',(version,))
 c.execute("UPDATE cfg SET value='Y' WHERE name='lVehicleService'")
 c.execute('CREATE TABLE SRG_CITY_ROUTES(city TEXT,line TEXT,variant TEXT,PRIMARY KEY(city,line,variant))')
 c.execute("INSERT OR IGNORE INTO SRG_CITY_ROUTES SELECT 'Dębica',numer,war_trasy FROM kierunki")
 if m.execute("SELECT 1 FROM sqlite_master WHERE name='SRG_CITY_ROUTES'").fetchone():
  c.executemany('INSERT OR IGNORE INTO SRG_CITY_ROUTES VALUES(?,?,?)',[(r[0],r[1],'MONIS:'+r[2]) for r in m.execute('SELECT city,line,variant FROM SRG_CITY_ROUTES')])
 c.execute('CREATE TABLE SRG_SOURCE_IDS(source TEXT, source_id INTEGER, combined_id INTEGER, PRIMARY KEY(source,source_id))')
 c.execute("INSERT INTO SRG_SOURCE_IDS SELECT 'MKS',id,id FROM przystanki")
 c.execute('CREATE TABLE SRG_STOP_LINKS(monis_id INTEGER PRIMARY KEY,mks_id INTEGER)')
 reviewed={2:241,6:252,7:253,8:254,62:61,63:60,64:59,142:574,143:235,144:236,145:237,146:238,147:239,148:240,149:66,150:64,151:65,152:100,153:40,154:465,155:474}
 reviewed.update({4:244,66:87})  # Raj/CPN: direction-specific active MKS platforms.
 links=[]
 try:from .engine import key,distance
 except ImportError:from engine import key,distance
 import re
 def norm(text):return re.sub(r'[^a-z0-9]','',key(text).replace('debica','').replace('osiedle','os'))
 mks_stops=[dict(r) for r in c.execute("SELECT p.*,COALESCE(u.nazwa,'') AS street FROM przystanki p LEFT JOIN ulice u ON u.id=p.id_ul WHERE p.linieA<>''")]
 for s in m.execute('SELECT * FROM przystanki'):
  candidates=[] if s['id']>=1000000 else [r for r in mks_stops if norm(s['nazwa']) in {norm(r['nazwa']),norm(r['street']+' '+r['nazwa']),norm(r['nazwa']+' '+r['street'])} and distance(dict(s),r)<=40]
  matched=(next((r for r in mks_stops if r['id']==reviewed.get(s['id'])),None) or (candidates[0] if len(candidates)==1 else None)) if s['id']<1000000 else None
  display_name=matched['nazwa'] if matched else s['nazwa']

  c.execute('INSERT INTO przystanki(id,id_ul,nazwa,numer,odjazdy,lon,lat,transport,linieA,linieT,linieR,sort,kierunek,typ_tab) VALUES(?,0,?,?,?,?,?,?,?,?,?,?,?,0)',(s['id']+OFFSET,display_name,s['numer'],0,s['lon'],s['lat'],s['transport'],s['linieA'],s['linieT'],s['linieR'],s['sort']+10000,s['kierunek']))
  if matched:
   c.execute('UPDATE przystanki SET id_ul=? WHERE id=?',(matched['id_ul'],s['id']+OFFSET));links.append((s['id'],matched['id']));c.execute('INSERT INTO SRG_STOP_LINKS VALUES(?,?)',(s['id'],matched['id']))
  c.execute('INSERT INTO SRG_SOURCE_IDS VALUES(?,?,?)',('MONIS',s['id'],s['id']+OFFSET))
 canonical=dict(links)
 def variant(v):return 'MONIS:'+v
 for r in m.execute('SELECT * FROM kierunki'):
  path=','.join(str(canonical.get(int(x),int(x)+OFFSET)) for x in r['trasa'].split(',') if x)
  c.execute('INSERT INTO kierunki(numer,war_trasy,kierunek,opis_tabl,trasa,transport,kod,podstawowy,id_podm) VALUES(?,?,?,?,?,?,?,?,?)',(r['numer'],variant(r['war_trasy']),'T',r['opis_tabl'],path,r['transport'],r['kod']+10000,r['podstawowy'],-1))
 for v,line,title,raw in c.execute("SELECT war_trasy,numer,opis_tabl,trasa FROM kierunki WHERE opis_tabl='RZESZÓW DWORZEC LOKALNY' AND trim(numer)='MONIS'").fetchall():
  c.execute('UPDATE kierunki SET trasa=? WHERE war_trasy=? AND numer=?',(local_terminal_path(c,line,title,raw),v,line))
 mks_calendar=dict(c.execute('SELECT dt_kal,td_rj FROM kalendarz'));monis_calendar=dict(m.execute('SELECT dt_kal,td_rj FROM kalendarz'))
 mks_labels=dict(c.execute('SELECT typ_dnia,opis_dnia FROM dni'));monis_labels=dict(m.execute('SELECT typ_dnia,opis_dnia FROM dni'))
 c.execute('DELETE FROM kalendarz');c.execute('DELETE FROM dni');groups={}
 for day,monis_day in monis_calendar.items():
  pair=(mks_calendar.get(day),monis_day)
  if pair not in groups:
   groups[pair]='C'+str(len(groups)+1)
   label=mks_labels.get(pair[0]) or monis_labels.get(pair[1]) or 'Rozkład'
   c.execute('INSERT INTO dni VALUES(?,?,?)',(groups[pair],label,len(groups)))
  c.execute('INSERT INTO kalendarz VALUES(?,?)',(groups[pair],day))
 # Copy exact source timetable groups; no matching bus trips by guessed times.
 original=[dict(x) for x in c.execute('SELECT * FROM odjazdy')];c.execute('DELETE FROM odjazdy')
 for (mks_day,monis_day),combined_day in groups.items():
  for r in original:
   if r['typ_dnia']!=mks_day:continue
   r['typ_dnia']=combined_day;cols=list(r);c.execute('INSERT INTO odjazdy('+','.join(cols)+') VALUES('+','.join('?'*len(cols))+')',[r[x] for x in cols])
  for r in m.execute('SELECT * FROM odjazdy WHERE typ_dnia=?',(monis_day,)):
   c.execute('INSERT INTO odjazdy(bus_stop_id,typ_dnia,numer_lini,war_trasy,odjazdy,id_podm) VALUES(?,?,?,?,?,?)',(r['bus_stop_id']+OFFSET,combined_day,r['numer_lini'],variant(r['war_trasy']),r['odjazdy'],-1))
 for r in m.execute('SELECT * FROM uwagi'):c.execute('INSERT INTO uwagi VALUES(?,?,?)',tuple(r))
 c.execute('CREATE INDEX _build_platform_departures ON odjazdy(bus_stop_id)')
 groups_created=0
 # Only matched physical platforms share departures; no radius-based extra lines.
 for monis_id,mks_id in links:
  own_id=monis_id+OFFSET
  for field in ('linieA','linieT','linieR'):
   names=set()
   for record in c.execute('SELECT '+field+' FROM przystanki WHERE id IN (?,?)',(own_id,mks_id)):names.update((record[0] or '').split(','))
   c.execute('UPDATE przystanki SET '+field+'=? WHERE id IN (?,?)',(','.join(sorted(names-{''})),own_id,mks_id))
  first=[dict(r) for r in c.execute('SELECT * FROM odjazdy WHERE bus_stop_id=?',(own_id,))];second=[dict(r) for r in c.execute('SELECT * FROM odjazdy WHERE bus_stop_id=?',(mks_id,))]
  for rows,target in ((first,mks_id),(second,own_id)):
   for row in rows:
    row['bus_stop_id']=target;cols=list(row);c.execute('INSERT INTO odjazdy('+','.join(cols)+') VALUES('+','.join('?'*len(cols))+')',[row[k] for k in cols])
 for monis_id,mks_id in links:
  c.execute("UPDATE SRG_SOURCE_IDS SET combined_id=? WHERE source='MONIS' AND source_id=?",(mks_id,monis_id))
  c.execute('DELETE FROM odjazdy WHERE bus_stop_id=?',(monis_id+OFFSET,))
  c.execute('DELETE FROM przystanki WHERE id=?',(monis_id+OFFSET,))
 c.execute("INSERT INTO uwagi VALUES('MONIS','!','S-24! do Grudnej tylko po zgłoszeniu aktywnego sterownika; nieustalone godziny: —')")
 split_technical(c)
 c.execute('DROP INDEX _build_platform_departures')
 assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
 assert c.execute("SELECT count(*) FROM SRG_SOURCE_IDS WHERE source='MKS'").fetchone()[0]==len(list(sqlite3.connect(root/'references/mks-current.sqlite').execute('SELECT id FROM przystanki')))
 c.commit();count=c.execute('SELECT count(*) FROM przystanki WHERE id<20000000').fetchone()[0];c.close();m.close()
 if not os.environ.get('SRG_DEFER_GZIP'):(root/'data/mybus-combined.gz').write_bytes(gzip.compress(out.read_bytes(),compresslevel=6,mtime=0))
 info={'version':version,'generation':1,'monisOffset':OFFSET,'stops':count,'interchangeGroups':groups_created,'linkedPlatforms':len(links),'mksCalendarUntil':max(mks_calendar)[:10],'mksVersion':mks_version}
 (root/'data/mybus-combined-info.json').write_text(json.dumps(info),encoding='utf-8');print(info)
if __name__=='__main__':build()
