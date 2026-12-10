"""Archive public MKS data without inventing whole-day duty assignments."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import csv,gzip,hashlib,json,re,sqlite3,sys,time,urllib.request,xml.etree.ElementTree as ET,zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from combined_compat import MKS
BASE='http://rj.mks.debica.pl/AndroidService/SchedulesService.svc/'
root=Path.home()/'Desktop'/'MKS_KURSOWKI'/datetime.now(ZoneInfo('Europe/Warsaw')).strftime('%Y-%m-%d_%H-%M-%S')
raw=root/'surowe';raw.mkdir(parents=True)
vehicles=MKS.get('GetVehicles',{});(raw/'GetVehicles.xml').write_bytes(vehicles)
req=urllib.request.Request(BASE+'GetScheduleFile',headers={'User-Agent':'myBusOnline','Age':str(MKS.token+sum(map(ord,'DEBIC')))})
with urllib.request.urlopen(req,timeout=20) as r:packed=r.read(8000001)
if len(packed)>8000000:raise ValueError('Too large')
data=gzip.decompress(packed)
if not data.startswith(b'SQLite format 3'):raise ValueError('Not SQLite')
(raw/'GetScheduleFile.bin').write_bytes(packed);dbpath=raw/'rozklad.sqlite';dbpath.write_bytes(data)
def save(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
def safe(s):return re.sub(r'[^A-Za-z0-9._-]','_',str(s)) or 'brak'
def clock(n):n=int(n);return '%02d:%02d:%02d'%(n//3600,n//60%60,n%60)
with sqlite3.connect(dbpath) as c:
 c.row_factory=sqlite3.Row
 if c.execute('pragma integrity_check').fetchone()[0]!='ok':raise ValueError('Invalid DB')
 version=dict(c.execute('select * from wersje').fetchone());stops={r['id']:dict(r) for r in c.execute('select * from przystanki')};streets={r['id']:r['nazwa'] for r in c.execute('select * from ulice')}
 variants=[dict(r) for r in c.execute('select * from kierunki')];departures=[dict(r) for r in c.execute('select * from odjazdy')];calendar=[dict(r) for r in c.execute('select * from kalendarz')];days=[dict(r) for r in c.execute('select * from dni')];notes=[dict(r) for r in c.execute('select * from uwagi')]
output=root/'ROZKLADY_LINII';output.mkdir();byvariant={};count=0
with (root/'WSZYSTKIE_ODJAZDY.csv').open('w',encoding='utf-8-sig',newline='') as f:
 writer=csv.writer(f,delimiter=';');writer.writerow(['linia','wariant','typ_dnia','lp_przystanku','id_przystanku','przystanek','ulica','godzina','oznaczenia','id_kierunku'])
 for d in departures:
  pairs=d['odjazdy'].split(',');parsed=[]
  for i in range(0,len(pairs)-1,2):
   if not pairs[i].isdigit():continue
   sec=int(pairs[i]);parsed.append({'seconds':sec,'time':clock(sec),'notes':pairs[i+1]});stop=stops.get(d['bus_stop_id'],{});writer.writerow([d['numer_lini'].strip(),d['war_trasy'],d['typ_dnia'],d['lp_przyst'],d['bus_stop_id'],stop.get('nazwa'),streets.get(stop.get('id_ul'),''),clock(sec),pairs[i+1],d['id_krn']]);count+=1
  byvariant.setdefault((d['numer_lini'].strip(),d['war_trasy']),[]).append(dict(d,departures=parsed))
for variant_no,v in enumerate(variants,1):
 route=[dict(stops.get(int(s),{'id':int(s)}),street=streets.get(stops.get(int(s),{}).get('id_ul'),'')) for s in v['trasa'].split(',') if s.isdigit()]
 save(output/(str(variant_no).zfill(3)+'_'+safe(v['numer'].strip())+'_'+safe(v['war_trasy'])+'_'+safe(v['kierunek'])+'.json'),{'variant':v,'stops':route,'stopDepartureTables':byvariant.get((v['numer'].strip(),v['war_trasy']),[]),'wholeDayDutyAssignment':None})
save(root/'KALENDARZ.json',{'days':days,'calendar':calendar,'notes':notes})
observed=[];folder=root/'KURSOWKI_OBSERWOWANE';folder.mkdir()
for v in ET.fromstring(vehicles):
 row=dict(v.attrib);nb=row.get('nb');duty=row.get('kwi','').strip()
 if not duty:continue
 record={'duty':duty,'vehicle':nb,'observedAt':datetime.now(ZoneInfo('Europe/Warsaw')).isoformat(),'completeWholeDayDuty':False,'currentVehicle':row}
 try:
  response=MKS.get('GetVehicleTimeTable',{'nNb':nb,'nIdKursu':row.get('ik','0')});(raw/('GetVehicleTimeTable-'+safe(nb)+'.xml')).write_bytes(response)
  tree=ET.fromstring(response);record['remainingCurrentTrip']={'header':dict(tree.attrib),'stops':[dict(s.attrib) for s in tree]}
 except Exception as e:record['remainingCurrentTripError']=type(e).__name__
 save(folder/(safe(duty)+'_autobus_'+safe(nb)+'.json'),record);observed.append(record);time.sleep(.35)
summary={'source':BASE,'version':version,'stops':len(stops),'routeVariants':len(variants),'departureTables':len(departures),'departureTimes':count,'observedDuties':len(observed),'wholeDayDutiesAvailable':False,'rawSha256':hashlib.sha256(packed).hexdigest()}
save(root/'PODSUMOWANIE.json',summary)
(root/'CZYTAJ.txt').write_text('Pobrano publiczny rozkład MKS: wszystkie warianty, przystanki i godziny.\nWSZYSTKIE_ODJAZDY.csv otwiera się w Excelu. ROZKLADY_LINII zawierają kolejność przystanków i pełne tablice godzin dla typów dni.\nKURSOWKI_OBSERWOWANE to wyłącznie nazwy zadań autobusów widocznych podczas pobrania i pozostałe przystanki ich bieżącego kursu. To NIE są kompletne całodzienne kursówki.\nPubliczna paczka nie zawiera powiązania wszystkich przejazdów z zadaniami R-xx. Nie odtwarzano go przez zgadywanie.\nNie zmieniono SRG, przystanków, serwera ani istniejących rozkładów.\n',encoding='utf-8')
archive=root.with_suffix('.zip')
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
 for path in root.rglob('*'):
  if path.is_file():z.write(path,path.relative_to(root))
print(json.dumps(dict(summary,folder=str(root),zip=str(archive)),ensure_ascii=False))
