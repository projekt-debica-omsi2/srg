"""Kursy MKS Dębica odtworzone z bazy rozkładu MKS (references/mks-current.sqlite) — tylko do planera przesiadek.

Użytkownik 2026-12-08 09:22: „przesiadki pomiędzy MKS/MPK/pociągami/PKS i MONIS-em, z dojściem na piechotę”.
Baza MKS ma odjazdy per przystanek i wariant; kurs to i-ty odjazd wariantu na kolejnych przystankach trasy
(przy równej liczbie odjazdów), w innym wypadku najbliższy późniejszy odjazd (≤ 60 min). Przystanki MKS mają
w sieci identyfikatory 9000000+id (combined_compat zamienia je z powrotem na id MKS). Godziny tylko z rozkładu.
"""
import re,sqlite3
from datetime import date
BASE=9000000
MONTHS=['STYCZNIA','LUTEGO','MARCA','KWIETNIA','MAJA','CZERWCA','LIPCA','SIERPNIA','WRZEŚNIA','PAŹDZIERNIKA','LISTOPADA','GRUDNIA']

def load(path):
 c=sqlite3.connect('file:'+str(path).replace('\\','/')+'?mode=ro',uri=True)
 try:
  stops={r[0]:{'name':r[1],'lon':r[2],'lat':r[3]} for r in c.execute('SELECT id,nazwa,lon,lat FROM PRZYSTANKI')}
  days={}
  for typ,dt in c.execute('SELECT td_rj,dt_kal FROM KALENDARZ'):days.setdefault(typ.strip(),[]).append(dt[:10])
  notes={}
  for line,mark,text in c.execute('SELECT numer_lini,ozn_uwagi,tresc_uwag FROM UWAGI'):notes[(line.strip(),mark.strip())]=(text or '').upper()
  rows={}
  for sid,typ,line,var,deps in c.execute('SELECT bus_stop_id,typ_dnia,numer_lini,war_trasy,odjazdy FROM ODJAZDY'):
   parts=(deps or '').split(',');rows[(line,var,typ.strip(),sid)]=[(int(a),m) for a,m in zip(parts[::2],parts[1::2]) if a.isdigit()]
  variants=list(c.execute('SELECT numer,war_trasy,opis_tabl,trasa FROM KIERUNKI'))
 finally:c.close()
 def skipped(line,marks,day):
  d=date.fromisoformat(day);text=' '.join(notes.get((line,m),'') for m in marks)
  return ('NIE KURSUJE %d %s'%(d.day,MONTHS[d.month-1])) in text
 trips=[]
 for line,var,direction,trasa in variants:
  seq=[int(x) for x in (trasa or '').split(',') if x.strip().isdigit()]
  seq=[s for s in seq if s in stops]
  if len(seq)<2:continue
  name=line.strip()
  for typ,dates in days.items():
   lists=[sorted(rows.get((line,var,typ,s),[])) for s in seq]
   if not lists[0]:continue
   chains=[]
   if all(len(l)==len(lists[0]) for l in lists) and all(all(lists[k][i][0]<=lists[k+1][i][0] for k in range(len(seq)-1)) for i in range(len(lists[0]))):
    chains=[[l[i] for l in lists] for i in range(len(lists[0]))]
   else:
    used=[set() for _ in seq]
    for first in lists[0]:
     chain=[first]
     for k in range(1,len(seq)):
      prev=chain[-1][0];pick=None
      for j,(t,m) in enumerate(lists[k]):
       if j not in used[k] and prev<=t<=prev+3600:pick=j;break
      if pick is None:break
      used[k].add(pick);chain.append(lists[k][pick])
     if len(chain)>=2:chains.append(chain)
   for i,chain in enumerate(chains):
    marks=[ch for ch in chain[0][1]]
    service=[d for d in dates if not skipped(name,marks,d)]
    if not service:continue
    route=[]
    for s,(t,m) in zip(seq,chain):
     st=stops[s];minutes=t//60
     route.append({'id':BASE+s,'sourceStopId':s,'source':'MKS','name':st['name'],'lat':st['lat'],'lon':st['lon'],'time':'%02d:%02d'%(minutes//60%24,minutes%60),'departureMinutes':minutes,'arrivalMinutes':minutes})
    trips.append({'id':'MKS:%s:%s:%s:%d'%(name,var,typ,i),'source':'MKS','sourceTripId':'%s/%s/%s/%d'%(name,var,typ,i),'lineId':'MKS:'+name,'lineNumber':name,'operator':'MKS Dębica',
     'direction':(direction or route[-1]['name']).strip(),'departure':route[0]['time'],'arrival':route[-1]['time'],'serviceCode':'MKS:'+typ,'serviceDates':service,'route':route,'shapeId':'','aliases':[]})
 return trips
