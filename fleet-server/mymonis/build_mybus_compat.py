"""Experimental MONIS-only SQLite adapter; no third-party timetable data."""
from pathlib import Path
from datetime import date,timedelta
from collections import defaultdict
import sqlite3,gzip,json,os
from server import PassengerApp
from engine import minute,service
from transport_types import on_tracks
r=Path(__file__).parent;a=PassengerApp(build_mode=True);n=a.network;out=r/'data/mybus-monis.sqlite'
if out.exists():out.unlink()
c=sqlite3.connect(out)
c.executescript('''
CREATE TABLE wersje(id_wersja INTEGER,generacja INTEGER,wazna_od TEXT);
CREATE TABLE cfg(name TEXT,value TEXT);
CREATE TABLE przystanki(id INTEGER PRIMARY KEY,numer TEXT,nazwa TEXT,odjazdy TEXT,lon REAL,lat REAL,transport TEXT,linieA TEXT,linieT TEXT,linieR TEXT,sort INTEGER,id_ul INTEGER,kierunek TEXT);
CREATE TABLE ulice(id INTEGER,nazwa TEXT);
CREATE TABLE wezly(id INTEGER,nazwa TEXT,lon REAL,lat REAL);
CREATE TABLE kierunki(numer TEXT,war_trasy TEXT,kierunek TEXT,opis_tabl TEXT,trasa TEXT,transport TEXT,kod INTEGER,podstawowy TEXT,id_podm INTEGER);
CREATE TABLE dni(typ_dnia TEXT PRIMARY KEY,opis_dnia TEXT,kolej_wydr INTEGER);
CREATE TABLE kalendarz(dt_kal TEXT PRIMARY KEY,td_rj TEXT);
CREATE TABLE odjazdy(bus_stop_id INTEGER,typ_dnia TEXT,numer_lini TEXT,war_trasy TEXT,odjazdy TEXT,id_podm INTEGER);
CREATE TABLE uwagi(numer_lini TEXT,ozn_uwagi TEXT,tresc_uwag TEXT);
CREATE INDEX build_odjazdy ON odjazdy(bus_stop_id,typ_dnia,numer_lini,war_trasy);  -- tylko na czas budowy (profil Wszystko), usuwany na końcu
''')
c.execute('INSERT INTO wersje VALUES(50,1,?)',('2026-12-01 00:00:00',))
for key in ['lDispatcherMessages','lStreets','lUwzgledniajObjazdy','lVehicleNotes','lVehicleVariance']:
 c.execute('INSERT INTO cfg VALUES(?,?)',(key,'N'))
for key,value in [('lVehicleService','Y'),('lVehicleSideNumber','Y'),('lTripPlaner','Y'),('nTripPlanerVersion','2')]:c.execute('INSERT INTO cfg VALUES(?,?)',(key,value))
patterns={};short={'Dębica - Grudna':'MONIS','Dębica - Rzeszów':'MONIS','Brzeziny Berdechów - Ropczyce':'MONIS'};lines={l['id']:short.get(l['name'],l['name']) for l in n.lines.values()}
for p in n.patterns.values():
 line=lines[p['line']];variant=p['id'];patterns[(line,variant)]=p
 c.execute('INSERT INTO kierunki VALUES(?,?,?,?,?,?,?,?,?)',(line,variant,'T',p['direction'],','.join(map(str,p['stops'])),'A',len(patterns),'T',-1))
# Druga linia MONIS (polecenie użytkownika 2026-12-07): kopia linii MONIS + kursy z dokumentacji.
FULL='MONIS\u00a0'  # wyświetla się jako „MONIS”, osobna linia (twarda spacja na końcu)
docs_file=r/'data/monis-dokumentacja.json'
docs=json.loads(docs_file.read_text(encoding='utf-8'))['courses'] if docs_file.exists() else []
# Użytkownik 2026-12-07 22:12 (ostateczna zasada): do pierwszego MONIS wszystko, czego trasę znamy na ~100%:
# wszystkie Rzeszowy i Ropczyce na tej trasie (z Dworcem Lokalnym), Zwiernik w obie strony, wszystkie Grudne.
# Do drugiego reszta (trasa nieznana albo niepewna); nie scalać, chyba że godziny na przystankach się zgadzają.
# Pilzno–Zwiernik z dokumentacji to te same kursy co w rozkładzie (pierwsza linia) — pomijamy kopię.
KNOWN_DOC_LINES={'DR','RO','501'}
docs=[d for d in docs if d['id'].split('-')[1]!='PZ']
# Użytkownik 2026-12-07 21:56: „Klecie znamy trasę, to samo z Brzostkiem” — kursy z/do Klecia Szkoły i Brzostku też do pierwszej.
KNOWN_ENDS={'KLECIE SZKOŁA','BRZOSTEK','BĄCZAŁKA'}   # Bączałka: użytkownik 2026-12-07 21:58 „znamy trasę”
def known_doc(d):return d['id'].split('-')[1] in KNOWN_DOC_LINES or d['direction'].upper() in KNOWN_ENDS or d['route'][0]['name'].upper() in KNOWN_ENDS
known_docs=[d for d in docs if known_doc(d)]
docs=[d for d in docs if not known_doc(d)]
import hashlib
doc_stops={}
for d in docs+known_docs:
 # Kierunek w kluczu: ta sama lista przystanków z GPS może należeć do kursów o różnych celach
 # (np. Klecie Szkoła i Brzostek — Klecie bez GPS), inaczej kursy do Brzostku dostawały opis „KLECIE SZKOŁA”.
 d['_pattern']='D'+hashlib.sha1((d['direction'].upper()+'|'+','.join(str(s['id']) for s in d['route'])).encode()).hexdigest()[:11]
 for s in d['route']:
  if s['id'] not in n.stops:doc_stops.setdefault(s['id'],s)
# Jeden wiersz na linię i kierunek na przystanku: odjazdy przypisane do najdłuższego wariantu z tym przystankiem.
# Scalamy tylko warianty o tej samej dalszej trasie od przystanku (użytkownik 2026-12-07: kurs 15:20 z Dębicy
# do Bączałki nie jedzie przez Klecie, a był pokazywany na trasie kursu przez Klecie).
def extends(own,cand,sid):
 if own is None:return True
 own=[int(x) for x in own];cand=[int(x) for x in cand]
 # Użytkownik 2026-12-07 21:59: „trasy nie wyświetlaj takiej, jakiej nie powinno” — kurs łączymy w jeden
 # wiersz tylko z kursami o identycznej trasie (bez doklejania do dłuższego wariantu, który zaczyna się gdzie indziej).
 return own==cand
def dest_key(name):   # ponownie zdefiniowane niżej razem z SAME_DEST
 u=' '.join(name.upper().split());return {'DĘBICA':'DĘBICA DWORZEC AUTOBUSOWY','RZESZÓW':'RZESZÓW DWORZEC AUTOBUSOWY','ROPCZYCE UL. MICKIEWICZA':'ROPCZYCE MICKIEWICZA','PILZNO ZAJEZDNIA 1':'PILZNO ZAJEZDNIA','GRUDNA SKL':'GRUDNA SKRZYŻOWANIE'}.get(u,u)
for d in known_docs:
 if ('MONIS',d['_pattern']) not in patterns:
  patterns[('MONIS',d['_pattern'])]={'direction':d['direction'],'stops':[s['id'] for s in d['route']]}
  c.execute('INSERT INTO kierunki VALUES(?,?,?,?,?,?,?,?,?)',('MONIS',d['_pattern'],'T',d['direction'],','.join(str(s['id']) for s in d['route']),'A',len(patterns),'T',-1))
# Pilzno Zajezdnia -> Zwiernik zaczyna na zajezdni (użytkownik 2026-12-07 22:15): własny wiersz i trasa,
# bez doklejania do kursu Dębica -> Zwiernik (inaczej wyglądało jak kurs ok. 5:00 z Dębicy).
NOMERGE={t['_pattern'] for t in n.trips if t.get('source') or t.get('lineId')=='monis-pilzno-zwiernik'}
# Native export repeatedly visits each stop on every calendar pattern.
_original_timed=n.timed;_times_cache={}
def _cached_timed(t,offset=0):
 k=id(t)
 if k not in _times_cache:_times_cache[k]=_original_timed(t)
 values=_times_cache[k]
 return [None if v is None else v+offset for v in values] if offset else values
n.timed=_cached_timed
_by_line={'n':-1,'by':{}}
def canonical(line,direction,sid,own=None):
 # indeks wzorców wg linii (profil „Wszystko” ma tysiące wzorców pociągów/autobusów — pełny skan był zbyt wolny)
 if _by_line['n']!=len(patterns):
  by=defaultdict(list)
  for (l,v),p in patterns.items():by[l].append((l,v,p))
  _by_line.update(n=len(patterns),by=by)
 best=None
 for l,v,p in _by_line['by'].get(line,()):
  if v not in NOMERGE and l==line and p['direction'].upper()==direction.upper() and sid in p['stops'][:-1] and extends(own,p['stops'],sid):
   if best is None or (len(p['stops']),v)>(len(patterns[(l,best)]['stops']),best):best=v
 return best
doc_serving={s['id'] for d in docs for s in d['route']}
known_serving={s['id'] for d in known_docs for s in d['route']}
stop_lines=defaultdict(set);stop_dirs=defaultdict(set)
for p in n.patterns.values():
 for x in p['stops']:stop_lines[x].add(lines[p['line']])
 for x in p['stops'][:-1]:stop_dirs[x].add(p['direction'])
for d in docs+known_docs:
 for x in d['route'][:-1]:stop_dirs[x['id']].add(d['direction'])
for sid,s in list(n.stops.items())+list(doc_stops.items()):
 serving=sorted(stop_lines[sid]|({'MONIS'} if sid in known_serving else set()))
 if sid in doc_serving:serving.append(FULL)
 directions=sorted(stop_dirs[sid])
 c.execute('INSERT INTO przystanki VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(sid,str(sid),s['name'],'T',s['lon'],s['lat'],'A',','.join(serving),'','',sid,None,' / '.join(directions)))
# Keep original departures as their own variants, without making up complete routes/GPS.
original_variants={};first_original={}
for sid,record in n.original_departures.items():
 for i,route in enumerate(record.get('routes',[])):
  known=next((t for t in n.trips if t['direction']==route['destination'] and any(s['id']==sid for s in t['route'][:-1])),None)
  line=lines[known['_line']] if known else 'MONIS';variant='O'+str(sid)+'-'+str(i);original_variants[(sid,i)]=(line,variant);first_original.setdefault((sid,line,route['destination'].upper()),variant)
  c.execute('INSERT INTO kierunki VALUES(?,?,?,?,?,?,?,?,?)',(line,variant,'T',route['destination'],','.join(map(str,n.departure_path(sid,route))),'A',len(patterns)+len(original_variants),'T',-1))
  shown=FULL if line=='MONIS' else line   # odjazdy MONIS z tablic są w drugiej linii
  if shown not in (c.execute('SELECT linieA FROM przystanki WHERE id=?',(sid,)).fetchone()[0] or '').split(','):c.execute('UPDATE przystanki SET linieA=linieA||? WHERE id=?',(','+shown,sid))
full_variants={}
for (line,variant),p in list(patterns.items()):
 if line=='MONIS':full_variants['F'+variant]={'direction':p['direction'],'stops':p['stops']}
for (sid,i),(line,variant) in original_variants.items():
 if line=='MONIS':
  route=n.original_departures[sid]['routes'][i];full_variants['F'+variant]={'direction':route['destination'],'stops':[int(x) for x in n.departure_path(sid,route)]}
for d in docs:full_variants.setdefault(d['_pattern'],{'direction':d['direction'],'stops':[s['id'] for s in d['route']]})
for v,p in full_variants.items():
 c.execute('INSERT INTO kierunki VALUES(?,?,?,?,?,?,?,?,?)',(FULL,v,'T',p['direction'],','.join(map(str,p['stops'])),'A',100000+len(patterns),'T',-1))
def canonical_full(direction,sid,own=None):
 best=None
 for v,p in full_variants.items():
  if p['direction'].upper()==direction.upper() and sid in p['stops'][:-1] and extends(own,p['stops'],sid):
   if best is None or (len(p['stops']),v)>(len(full_variants[best]['stops']),best):best=v
 return best
# Rzeszów (użytkownik 2026-12-07): w profilu MONIS także kursy MPK i PKS Rzeszów, ale tylko na przystankach
# w Rzeszowie, na których staje MONIS (Galeria, Szpital, Dworzec Lokalny, Dworzec Autobusowy). Trasa takiego kursu
# w myBusie = tylko te wspólne przystanki. Profil regionalny ma już całe MPK/PKS, więc tam tego nie dokładamy.
rz_trips=[];rz_variants={}
gfile=r/'data/rzeszow-gtfs.json'
if gfile.exists() and not any(str(t.get('id','')).startswith(('MPK:','PKS:')) for t in n.trips):
 import math
 monis_rz={sid:s for sid,s in list(n.stops.items())+list(doc_stops.items()) if s['name'].upper().startswith('RZESZÓW') and s.get('lat') is not None}
 terminal={sid for sid in monis_rz if any(p['stops'][-1]==sid for p in n.patterns.values())}   # przyjazd MONIS, odjazdy z drugiego stanowiska
 def _dist(a,b):return math.hypot((a['lat']-b['lat'])*111320,(a['lon']-b['lon'])*71600)
 gstop={}
 def match(s):
  if s['id'] not in gstop:
   best=min(monis_rz,key=lambda sid:_dist(monis_rz[sid],s)) if monis_rz else None
   if best is not None and _dist(monis_rz[best],s)<=100:
    if best in terminal:   # np. Rzeszów D.A. 34 (przyjazd) -> 40 (odjazdy) o tej samej nazwie
     alt=[x for x in monis_rz if x not in terminal and monis_rz[x]['name']==monis_rz[best]['name']]
     best=alt[0] if alt else best
   else:best=None
   gstop[s['id']]=best
  return gstop[s['id']]
 # Użytkownik 2026-12-07 23:32: linie MPK/PKS, które stają na przystankach MONIS, w całości (pełna trasa,
 # wszystkie przystanki) — pod przesiadki. Pozostałe linie Rzeszowa tylko w profilu regionalnym.
 feeds=json.loads(gfile.read_text(encoding='utf-8'))['feeds']
 touching={(t['source'],t['lineNumber']) for f in feeds for t in f['trips'] if any(match(s) is not None for s in t['route'])}
 extra_stops={};transfer_trips=[]
 for f in feeds:
  for t in f['trips']:
   if (t['source'],t['lineNumber']) not in touching:continue
   transfer_trips.append(t)
   seq=[];deps_=[]
   for i,s in enumerate(t['route']):
    sid=match(s)
    if sid is None:sid=s['id'];extra_stops.setdefault(sid,s)
    if not seq or seq[-1]!=sid:seq.append(sid)
    at=s.get('departureMinutes')
    if i<len(t['route'])-1 and s.get('pickup')!='1' and at is not None and at<1440 and not any(x==sid for x,_ in deps_):deps_.append((sid,at))
   if deps_:rz_trips.append({'id':t['id'],'line':t['lineNumber'],'direction':t['direction'],'seq':seq,'deps':deps_,'serviceCode':t['serviceCode'],'serviceDates':t['serviceDates']})
 for sid,s in extra_stops.items():
  c.execute('INSERT OR IGNORE INTO przystanki VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(sid,str(sid),s['name'],'T',s['lon'],s['lat'],'A','','','',sid,None,''))
 # Serwer dokłada te same kursy do wyszukiwarki połączeń profilu MONIS (przesiadki MONIS <-> MPK/PKS) i do GPS (warianty).
 by_dir=defaultdict(set)
 for t in rz_trips:by_dir[(t['line'],t['direction'])].add(tuple(t['seq']))
 for (line,direction),seqs in by_dir.items():
  for sq in seqs:
   v='R'+hashlib.sha1((line+'|'+direction+'|'+','.join(map(str,sq))).encode()).hexdigest()[:11];rz_variants[(line,direction,sq)]=v
   c.execute('INSERT INTO kierunki VALUES(?,?,?,?,?,?,?,?,?)',(line,v,'T',direction,','.join(map(str,sq)),'A',300000+len(rz_variants),'T',-1))
 (r/'data/rzeszow-transfer.json').write_text(json.dumps({'lines':sorted(map(list,touching)),'variants':{t['id']:rz_variants[(t['line'],t['direction'],tuple(t['seq']))] for t in rz_trips},'trips':transfer_trips},ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 def rz_variant(t,sid):   # najdłuższy wariant tego kierunku z tą samą dalszą trasą od przystanku — jeden wiersz na kierunek
  own=list(t['seq']);best=None
  for sq in by_dir[(t['line'],t['direction'])]:
   if sid in sq[:-1] or sid in sq:
    if extends(own,list(sq),sid) and (best is None or len(sq)>len(best)):best=sq
  return rz_variants[(t['line'],t['direction'],best or tuple(t['seq']))]
 for sid in {x for t in rz_trips for x,_ in t['deps']}:
  cur=(c.execute('SELECT linieA FROM przystanki WHERE id=?',(sid,)).fetchone() or [''])[0] or ''
  add=sorted({t['line'] for t in rz_trips if any(x==sid for x,_ in t['deps'])}-set(cur.split(',')))
  if add:c.execute('UPDATE przystanki SET linieA=? WHERE id=?',(','.join([x for x in cur.split(',') if x]+add),sid))
 print('Rzeszów MPK/PKS na wspólnych przystankach:',len(rz_trips),'kursów,',len(rz_variants),'wariantów,',len(touching),'linii,',len(extra_stops),'przystanków spoza MONIS')
codes=sorted({t.get('serviceCode','') for t in n.trips}|{d['serviceCode'] for d in docs+known_docs}|{t['serviceCode'] for t in rz_trips}|{d.get('code','') for s in n.original_departures.values() for route in s['routes'] for d in route['departures']})
gtfs_codes={t["serviceCode"]:t["serviceDates"] for t in n.trips+rz_trips if "serviceDates" in t}
explicit_days={t['serviceCode']:t['serviceDays'] for t in n.trips if t.get('serviceDays') is not None}
def active(code,day):
 if code in gtfs_codes:return day.isoformat() in gtfs_codes[code]
 if code in explicit_days:return service({'serviceCode':code,'serviceDays':explicit_days[code]},day)
 if code.startswith('6'):return service({'serviceCode':code,'serviceDays':[5]},day)
 if code.startswith('H'):return service({'serviceCode':'D'},day) and not service({'serviceCode':'S'},day)
 return service({'serviceCode':code},day)
groups={}
for offset in range(730):
 day=date(2026,1,1)+timedelta(days=offset);signature=tuple(code for code in codes if active(code,day))
 if signature not in groups:
  name='M'+str(len(groups)+1);groups[signature]=(name,day)
  label='Dni nauki szkolnej' if active('S',day) else 'Dni robocze poza nauką szkolną' if active('D',day) else 'Soboty' if day.weekday()==5 else 'Niedziele i święta'
  c.execute('INSERT INTO dni VALUES(?,?,?)',(name,label,len(groups)))
 c.execute('INSERT INTO kalendarz VALUES(?,?)',(day.isoformat()+' 00:00:00',groups[signature][0]))
for signature,(typ,day) in groups.items():
 deps=defaultdict(list)
 known_times=set()
 for t in n.trips:
  if not service(t,day) or t.get('activationOnly'):continue
  for i,s in enumerate(t['route'][:-1]):
   at=n.timed(t)[i]
   if s.get('pickup')=='1':continue
   if at is not None:
    line=lines[t['_line']];deps[(s['id'],line,t['_pattern'] if t['_pattern'] in NOMERGE else canonical(line,t['direction'],s['id'],[x['id'] for x in t['route']]) or t['_pattern'])].append(at);known_times.add((s['id'],line,t['direction'].upper(),at))
 # Godziny z dokumentacji (pełna trasa) mają pierwszeństwo przed tą samą godziną z tablicy przystankowej.
 doc_times=defaultdict(list)
 for d in docs:
  if active(d['serviceCode'],day):
   for s in d['route'][:-1]:
    at=minute(s['time']) if s.get('time') else None
    if at is not None:doc_times[s['id']].append((at,dest_key(d['direction'])))
 def in_docs(sid,dest,at):
  k=dest_key(dest);return any(abs(at-a)<=3 and (k==b or k.startswith(b) or b.startswith(k)) for a,b in doc_times[sid])
 for sid,record in n.original_departures.items():
  for i,route in enumerate(record.get('routes',[])):
   line,variant=original_variants[(sid,i)]
   for d in route['departures']:
    at=minute(d['time'])
    if at is None or not active(d.get('code',''),day) or (sid,line,route['destination'].upper(),at) in known_times:continue
    variant=canonical(line,route['destination'],sid) or first_original[(sid,line,route['destination'].upper())]
    # Użytkownik 2026-12-07: „to co znamy (GPS) — pierwszy MONIS, czego nie znamy — drugi MONIS”.
    # Odjazdy MONIS tylko z tablic przystankowych idą do drugiej linii.
    if line=='MONIS':
     # Użytkownik 2026-12-07 „wyjeb to co bez trasy”: odjazdy MONIS z samych tablic (bez trasy) nie trafiają do myBusa.
     continue
     if in_docs(sid,route['destination'],at):continue
     fv='F'+variant;deps[(sid,FULL,canonical_full(full_variants[fv]['direction'],sid) or fv)].append(at)
    else:deps[(sid,line,variant)].append(at)
 for d in docs:
  if not active(d['serviceCode'],day):continue
  for s in d['route'][:-1]:
   at=minute(s['time']) if s.get('time') else None
   # Druga linia: każdy kurs na własnej trasie, bez scalania (użytkownik 2026-12-07 22:12).
   if at is not None:deps[(s['id'],FULL,d['_pattern'])].append(at)
 # Znane trasy z dokumentacji (Rzeszów, Ropczyce, Grudna) do pierwszej linii; kurs z rozkładu o tej samej
 # godzinie (±1 min) na tym przystanku i w tę samą stronę to ten sam autobus — wtedy zostaje kurs z rozkładu.
 trip_at=defaultdict(list)
 for (sid_,line_,dir_,at_) in known_times:
  if line_=='MONIS':trip_at[sid_].append((at_,dest_key(dir_)))
 for d in known_docs:
  if not active(d['serviceCode'],day):continue
  k=dest_key(d['direction'])
  for s in d['route'][:-1]:
   at=minute(s['time']) if s.get('time') else None
   if at is None or any(abs(at-a)<=1 and (k==b or k.startswith(b) or b.startswith(k)) for a,b in trip_at[s['id']]):continue
   deps[(s['id'],'MONIS',canonical('MONIS',d['direction'],s['id'],[x['id'] for x in d['route']]) or d['_pattern'])].append(at)
 for t in rz_trips:
  if day.isoformat() in t['serviceDates']:
   for sid,at in t['deps']:deps[(sid,t['line'],rz_variant(t,sid))].append(at)
 for (sid,line,variant),times in deps.items():
  c.execute('INSERT INTO odjazdy VALUES(?,?,?,?,?,?)',(sid,typ,line,variant,','.join(str(int(at*60))+',' for at in sorted(set(times))),-1))
# Jeden wariant na kierunek (polecenie użytkownika 2026-12-07: było 448 wariantów MONIS, głównie jednoprzystankowe z tablic).
SAME_DEST={'DĘBICA':'DĘBICA DWORZEC AUTOBUSOWY','RZESZÓW':'RZESZÓW DWORZEC AUTOBUSOWY','ROPCZYCE UL. MICKIEWICZA':'ROPCZYCE MICKIEWICZA','PILZNO ZAJEZDNIA 1':'PILZNO ZAJEZDNIA','GRUDNA SKL':'GRUDNA SKRZYŻOWANIE'}
def dest_key(name):
 u=' '.join(name.upper().split());return SAME_DEST.get(u,u)
for line in ('MONIS',FULL):
 rows=c.execute('SELECT war_trasy,opis_tabl,trasa FROM kierunki WHERE numer=?',(line,)).fetchall()
 # Każdy odjazd do wariantu, którego trasa zawiera ten przystanek: najpierw najdłuższy z tym samym celem (audyt 2026-12-07: 386 odjazdów poza trasą).
 cands=defaultdict(list)
 for v,o,tr in rows:cands[dest_key(o)].append(((not v.startswith(('O','FO')),len(tr.split(',')),v),v,set(int(x) for x in tr.split(',') if x)))
 for k in cands:cands[k].sort(reverse=True)
 kdest={v:dest_key(o) for v,o,tr in rows};kpath={v:set(int(x) for x in tr.split(',') if x) for v,o,tr in rows}
 kseq={v:[int(x) for x in tr.split(',') if x] for v,o,tr in rows}
 def pick(sid,v):
  if v in NOMERGE or line==FULL:return v
  own=None if v.startswith(('O','FO')) else kseq[v]   # z tablic: trasa nieznana, scalamy jak dotąd
  for _,cv,path in cands[kdest[v]]:
   if cv not in NOMERGE and sid in path and extends(own,kseq[cv],sid):return cv
  return v
 merged=defaultdict(set)
 for sid,typ,v,times in c.execute('SELECT bus_stop_id,typ_dnia,war_trasy,odjazdy FROM odjazdy WHERE numer_lini=?',(line,)).fetchall():
  merged[(sid,typ,pick(sid,v) if sid in kpath[v] or True else v)].update(x for x in times.split(',') if x)
 c.execute('DELETE FROM odjazdy WHERE numer_lini=?',(line,))
 for (sid,typ,v),times in merged.items():
  c.execute('INSERT INTO odjazdy VALUES(?,?,?,?,?,?)',(sid,typ,line,v,','.join(x+',' for x in sorted(times,key=int)),-1))
 kept={v for (_,_,v) in merged}
 for v,o,tr in rows:
  # Warianty prawdziwych kursów MONIS zostają (pojazdy na żywo wskazują wt=_pattern); usuwamy kopie z tablic i dokumentacji.
  if v not in kept and (line==FULL or v.startswith('O')):c.execute('DELETE FROM kierunki WHERE numer=? AND war_trasy=?',(line,v))
  else:c.execute('UPDATE kierunki SET opis_tabl=? WHERE numer=? AND war_trasy=?',(dest_key(o),line,v))
# Dwie linie MONIS; druga pokazuje tylko odjazdy, których nie ma w pierwszej (bez podwójnego 8:02 na Grudnej Dolnej).
dest={(n_,v):dest_key(o) for n_,v,o in c.execute('SELECT numer,war_trasy,opis_tabl FROM kierunki')}
first_line=defaultdict(set)
for sid,typ,v,t_ in c.execute("SELECT bus_stop_id,typ_dnia,war_trasy,odjazdy FROM odjazdy WHERE numer_lini='MONIS'").fetchall():first_line[(sid,typ,dest[('MONIS',v)])].update(x for x in t_.split(',') if x)
# Zwiernik: użytkownik 2026-12-07 22:12 — znana trasa, więc tylko pierwszy MONIS (keep_both wyłączone).
keep_both={}
first_by=defaultdict(list)
for (s2,t2,d2),xs in first_line.items():first_by[(s2,t2)].append((d2,xs))
for signature,(typ,day) in ([] if True else groups.items()):
 for tr in n.trips:
  if tr.get('lineId')=='monis-debica-zwiernik' and service(tr,day):
   for i,s in enumerate(tr['route'][:-1]):
    at=n.timed(tr)[i]
    if at is not None:keep_both[(s['id'],typ,str(int(at*60)))]=tr['_pattern']
for sid,typ,v,t_ in c.execute('SELECT bus_stop_id,typ_dnia,war_trasy,odjazdy FROM odjazdy WHERE numer_lini=?',(FULL,)).fetchall():
 # Zwiernik idzie do własnego wariantu (pełna trasa Zwiernika), pozostałe tylko spoza pierwszej linii.
 # Użytkownik 2026-12-07 „jak się powtarzają, to z przystanków wyjeb”: ten sam kurs w pierwszej linii
 # (różnica do 3 min, cel ten sam albo jeden jest początkiem drugiego, np. KLECIE / KLECIE SZKOŁA) — usuwamy.
 # Ta sama minuta na tym samym przystanku w pierwszej linii = ten sam autobus, niezależnie od opisu celu
 # (użytkownik: „na Klecie jest 1 kurs” — 10:08/17:03 „KLECIE SZKOŁA” to kursy do Brzostku).
 dk=dest[(FULL,v)];near=set();same=set()
 for d2,xs in first_by.get((sid,typ),()):
  if True:
   same|={int(y) for y in xs}
   if d2==dk or d2.startswith(dk) or dk.startswith(d2):near|={int(y) for y in xs}
 extra={x for x in t_.split(',') if x and (sid,typ,x) not in keep_both and not any(abs(int(x)-y)<=60 for y in near)}
 # (Reguła „ta sama minuta, dowolny cel” usunięta: na Dębicy DA kasowała prawdziwe kursy, np. 15:20 do Bączałki;
 # błąd Klecia naprawia kierunek w kluczu wariantu D.)
 if extra:c.execute('UPDATE odjazdy SET odjazdy=? WHERE bus_stop_id=? AND typ_dnia=? AND numer_lini=? AND war_trasy=?',(','.join(x+',' for x in sorted(extra,key=int)),sid,typ,FULL,v))
 else:c.execute('DELETE FROM odjazdy WHERE bus_stop_id=? AND typ_dnia=? AND numer_lini=? AND war_trasy=?',(sid,typ,FULL,v))
zw_rows=defaultdict(set)
for (sid,typ,x),pid in keep_both.items():zw_rows[(sid,typ,'F'+pid)].add(x)
for pid in {pid for pid in keep_both.values()}:
 if not c.execute('SELECT 1 FROM kierunki WHERE numer=? AND war_trasy=?',(FULL,'F'+pid)).fetchone():
  pt=n.patterns[pid];c.execute('INSERT INTO kierunki VALUES(?,?,?,?,?,?,?,?,?)',(FULL,'F'+pid,'T',pt['direction'],','.join(map(str,pt['stops'])),'A',200000,'T',-1))
for (sid,typ,v),xs in zw_rows.items():
 old=c.execute('SELECT odjazdy FROM odjazdy WHERE bus_stop_id=? AND typ_dnia=? AND numer_lini=? AND war_trasy=?',(sid,typ,FULL,v)).fetchone()
 allx=xs|(set(y for y in old[0].split(',') if y) if old else set())
 c.execute('DELETE FROM odjazdy WHERE bus_stop_id=? AND typ_dnia=? AND numer_lini=? AND war_trasy=?',(sid,typ,FULL,v))
 c.execute('INSERT INTO odjazdy VALUES(?,?,?,?,?,?)',(sid,typ,FULL,v,','.join(y+',' for y in sorted(allx,key=int)),-1))
# Ten sam kierunek na przystanku = jeden wiersz (użytkownik 2026-12-07): wiersz wariantu o najdłuższej trasie z tym przystankiem.
# Tylko pierwsza linia — w drugiej nie scalamy (użytkownik 2026-12-07 22:12).
for line in ('MONIS',):
 info={v:(dest_key(o),[int(x) for x in tr.split(',') if x]) for v,o,tr in c.execute('SELECT war_trasy,opis_tabl,trasa FROM kierunki WHERE numer=?',(line,))}
 groups_=defaultdict(dict)
 for sid,typ,v,t_ in c.execute('SELECT bus_stop_id,typ_dnia,war_trasy,odjazdy FROM odjazdy WHERE numer_lini=?',(line,)).fetchall():groups_[(sid,typ,info[v][0])][v]=t_
 for (sid,typ,_),vs in groups_.items():
  if len(vs)<2:continue
  # Jeden wiersz na kierunek, ale tylko dla wariantów o tej samej dalszej trasie (Bączałka przez Klecie / bez Klecia osobno).
  reps={}
  for v in sorted(vs,key=lambda v:(sid in info[v][1],len(info[v][1]),v),reverse=True):
   own=None if v.startswith(('O','FO')) else info[v][1]
   rep=None if v in NOMERGE else next((q for q in reps if q not in NOMERGE and extends(own,info[q][1],sid)),None)
   if rep is None:reps[v]=set(x for x in vs[v].split(',') if x)
   else:reps[rep]|={x for x in vs[v].split(',') if x}
  for v in vs:c.execute('DELETE FROM odjazdy WHERE bus_stop_id=? AND typ_dnia=? AND numer_lini=? AND war_trasy=?',(sid,typ,line,v))
  for rep,allx in reps.items():c.execute('INSERT INTO odjazdy VALUES(?,?,?,?,?,?)',(sid,typ,line,rep,','.join(x+',' for x in sorted(allx,key=int)),-1))
# Powtórki w pierwszej linii (tablica i rozkład podają ten sam kurs z różnicą 1–2 min, np. 08:15/08:16):
# zostaje godzina prawdziwego kursu (śledzenie pojazdu), inaczej wcześniejsza.
real=set()
for tr in n.trips:
 for i,s in enumerate(tr['route'][:-1]):
  at=n.timed(tr)[i]
  if at is not None:real.add((s['id'],int(at*60)))
for sid,typ,v,t_ in c.execute("SELECT bus_stop_id,typ_dnia,war_trasy,odjazdy FROM odjazdy WHERE numer_lini='MONIS'").fetchall():
 kept=[]
 for x in sorted({int(y) for y in t_.split(',') if y}):
  if kept and x-kept[-1]<=120:
   if (sid,x) in real and (sid,kept[-1]) not in real:kept[-1]=x
   continue
  kept.append(x)
 c.execute("UPDATE odjazdy SET odjazdy=? WHERE bus_stop_id=? AND typ_dnia=? AND numer_lini='MONIS' AND war_trasy=?",(','.join(str(x)+',' for x in kept),sid,typ,v))
# Druga linia: tablica i dokumentacja opisują ten sam kurs (np. 05:00 i 05:01, JODŁOWA / JODŁOWA ZJAZD ZA GILOWĄ) — zostaje jeden,
# najpierw ten z dokumentacji (pełna trasa z godzinami).
fdest={v:dest_key(o) for v,o in c.execute('SELECT war_trasy,opis_tabl FROM kierunki WHERE numer=?',(FULL,))}
by_stop=defaultdict(list)
for sid,typ,v,t_ in c.execute('SELECT bus_stop_id,typ_dnia,war_trasy,odjazdy FROM odjazdy WHERE numer_lini=?',(FULL,)).fetchall():
 for x in t_.split(','):
  if x:by_stop[(sid,typ)].append((int(x),v))
for (sid,typ),items in by_stop.items():
 items.sort(key=lambda e:(not e[1].startswith('D'),e[0]));kept=[]
 for x,v in items:
  d1=fdest[v]
  if any((sid,typ,str(x)) not in keep_both and abs(x-y)<=60 and (d1==fdest[w] or d1.startswith(fdest[w]) or fdest[w].startswith(d1)) for y,w in kept):continue
  kept.append((x,v))
 c.execute('DELETE FROM odjazdy WHERE bus_stop_id=? AND typ_dnia=? AND numer_lini=?',(sid,typ,FULL))
 rows=defaultdict(list)
 for x,v in kept:rows[v].append(x)
 for v,xs in rows.items():c.execute('INSERT INTO odjazdy VALUES(?,?,?,?,?,?)',(sid,typ,FULL,v,','.join(str(x)+',' for x in sorted(xs)),-1))
for sid,lin in c.execute('SELECT id,linieA FROM przystanki').fetchall():
 for L in (FULL,):   # MONIS zostaje: kurs przejeżdża, choć bez godziny na tym przystanku
  if lin and L in lin.split(',') and not c.execute('SELECT 1 FROM odjazdy WHERE bus_stop_id=? AND numer_lini=?',(sid,L)).fetchone():
   lin=','.join(x for x in lin.split(',') if x!=L);c.execute('UPDATE przystanki SET linieA=? WHERE id=?',(lin,sid))
# Pociągi jako tramwaje (użytkownik 2026-12-08 07:43 „pociągi zrób jako tramwaje”): transport 'T' w kierunkach,
# linie kolejowe w kolumnie linieT przystanku — myBus pokazuje je w kategorii tramwajów.
c.execute('CREATE INDEX _build_transport ON kierunki(numer,war_trasy)')
TRAM_LINES=set();tram_stops=defaultdict(set);bus_stops=defaultdict(set)
for trip in n.trips:
 line=lines[trip['_line']];rail=on_tracks(trip)
 if rail:
  TRAM_LINES.add(line);c.execute("UPDATE kierunki SET transport='T' WHERE numer=? AND war_trasy=?",(line,trip['_pattern']))
 for stop in trip['route']:(tram_stops if rail else bus_stops)[stop['id']].add(line)
for sid,lin in c.execute('SELECT id,linieA FROM przystanki').fetchall():
 trams=tram_stops.get(sid,set());names=set((lin or '').split(','))-{''}
 if trams:
  buses=(names-trams)|bus_stops.get(sid,set())
  c.execute('UPDATE przystanki SET linieA=?,linieT=?,transport=? WHERE id=?',(','.join(sorted(buses)),','.join(sorted(trams)),'A' if buses else 'T',sid))
c.execute('DROP INDEX _build_transport')
# Indeksy tylko na czas budowy: z indeksami w bazie myBus przestał działać (2026-12-08 08:44, cofnięte).
from monis_line_groups import merge_monis_lines,course_origins
merge_monis_lines(c,course_origins(n,docs+known_docs))
from city_groups import build_table
build_table(c,n,lines)
c.execute('DROP INDEX build_odjazdy');c.commit();c.execute('VACUUM');assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
print('Compat SQLite:',len(n.stops),'stops,',c.execute('SELECT count(*) FROM odjazdy').fetchone()[0],'departure groups')
c.close()
if not os.environ.get('SRG_DEFER_GZIP'):(r/'data/mybus-monis.gz').write_bytes(gzip.compress(out.read_bytes(),compresslevel=6,mtime=0))
