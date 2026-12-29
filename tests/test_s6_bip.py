from pathlib import Path
import json,re,sys,zipfile
root=Path(__file__).resolve().parents[1]
html=(root/'app/src/main/assets/index.html').read_text(encoding='utf8')
if len(sys.argv)>1:
 packaged=zipfile.ZipFile(sys.argv[1]).read('assets/index.html').decode().replace('\r','')
 for key in ('MANUAL_DUTIES','MANUAL_STANDALONE_COURSES'):
  pattern=r'const '+key+r'=(.*?);\n'
  assert re.search(pattern,packaged,re.S)[1]==re.search(pattern,html,re.S)[1]
 html=packaged
duties=json.loads(re.search(r'const MANUAL_DUTIES=(\[.*?\n\]);',html,re.S)[1])
duty=next(d for d in duties if d['id']=='S-6')
data=(root/'data/kursowki/MONIS-PDF-2026-12-07-transkrypcja.txt').read_text(encoding='utf8')
for i,n in [(0,753),(1,738),(2,204),(5,746)]:
 t=duty['trips'][i]
 section=next(x for x in data.split('LINE 503 | ')[1:] if str(n)+':' in x.split('COURSES ')[1].splitlines()[0])
 ids=[int(x.split(':')[0]) for x in section.split('COURSES ')[1].splitlines()[0].split()]
 times=[]
 for line in section.split('COURSES ')[1].splitlines()[1:]:
  if ' | ' not in line:break
  name,row=line.split(' | ')
  if name=='Pilzno ul. Lwowska Rynek':continue # removed by operator request
  stamp=row.split()[ids.index(n)]
  if ':' in stamp:times.append(stamp)
 assert times==t['localStopTimes'] and len(times)==len(t['routeStops']), (n,times)
 assert (times[0],times[-1])==(t['startTime'],t['endTime'])
 print(n,len(times),times[0],times[-1])
for trip,stop_id,stamp in [(3,19,'14:24'),(4,51,'15:46'),(4,68,'16:28')]:
 t=duty['trips'][trip]
 pairs=list(zip(t['routeStops'],t['localStopTimes'],strict=True))
 assert [time for stop,time in pairs if stop['id']==stop_id]==[stamp]
 known=[time for _,time in pairs if time]
 assert known==sorted(known) and known[-1]==t['endTime']
assert duty['trips'][4]['ticketMachineCourseNo']==174

solo=json.loads(re.search(r'const MANUAL_STANDALONE_COURSES=(.*);',html)[1])
times={}
for t in solo:
 for stop,time in zip(t['routeStops'],t['localStopTimes'],strict=True):
  if stop['id'] in (19,51) and t.get('stopTimeSources',{}).get(str(stop['id'])):
   assert time
   times[t['id']]=time
assert len(times)==78
for d in duties:
 for t in d['trips']:
  if t.get('sourceCourseId') in times:
   i=next(i for i,s in enumerate(t['routeStops']) if s['id'] in (19,51))
   assert t['localStopTimes'][i]==times[t['sourceCourseId']]
print('Rynek-Ratusz OK',len(times))
from itertools import groupby
corridor = 'GŁOWACKIEGO|KRAKOWSKA|LATOSZYN|PODGRODZIE|PARKOSZ|PILZNO LWOWSKA|PILZNO ZAJEZDNIA|PILZNO BUJNOWSKIEGO|STRZEGOCICE|BIELOWY|JAWORZE GÓRNE|KAMIENICA DOLNA|PRZECZYCA|ZAWADKA BRZOSTECKA|BRZOSTEK'.split('|')
for idx,expected in [(5,corridor),(2,corridor[::-1])]:
 stops=duty['trips'][idx]['routeStops']
 assert [k for k,_ in groupby(s['street'] for s in stops)]==expected
 assert all('RYNEK' not in s['name'] for s in stops)
