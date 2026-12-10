"""Import the six user-confirmed departures without replacing existing stops/trips."""
import copy,json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SOURCE=Path(r'C:\srg mobile\srg\data\kursowki\Bak-Travel-Debica-Baczalka.json')

def build():
 draft=json.loads(SOURCE.read_text(encoding='utf-8-sig'))
 target=ROOT/'data/schedules.json'
 data=json.loads(target.read_text(encoding='utf-8-sig'))
 existing={s['id']:s for t in data['trips'] for s in t['route']}
 imported=[]
 for t in draft['trips']:
  assert len(t['routeStops'])==len(t['localStopTimes'])
  route=[]
  for s,at in zip(t['routeStops'],t['localStopTimes']):
   # The passenger catalogue keeps the existing name/GPS for a shared ID.
   canonical=existing.get(s['id'],s)
   row={k:canonical.get(k) for k in ('id','name','lat','lon')}
   row['time']=at
   route.append(row)
  trip_no=t.get('srgTripNo',t['tripNo'])
  imported.append({'id':t['id'],'duty':draft['id'],'tripNo':trip_no,
   'aliases':[{'duty':draft['id'],'label':draft['label'],'tripNo':trip_no}],
   'departure':t['startTime'],'arrival':t['endTime'],'direction':route[-1]['name'],
   'serviceCode':'BAK_DAILY','serviceDays':list(range(7)),
   'lineId':'bak-debica-baczalka','lineNumber':'BĄK','operator':'Bąk Travel',
   'route':route,'source':'user-confirmed Bąk Travel timetable',
   'calendarNote':'Codziennie; wyjątki przewoźnika do późniejszego uzupełnienia.'})
 assert len(imported)==6
 data['trips']=[t for t in data['trips'] if t.get('lineId')!='bak-debica-baczalka']+imported
 target.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 for t in draft['trips']:
  t.update(calendarConfirmed=True,serviceDays=list(range(7)),serviceCode='BAK_DAILY')
 draft['calendarNote']='Użytkownik: codziennie; czasami nie kursuje, wyjątki poda później.'
 draft['status']='passenger_timetable_imported_pending_calendar_exceptions_and_platform_review'
 SOURCE.write_text(json.dumps(draft,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print('Imported six Bąk Travel trips; existing passenger stops preserved.')

if __name__=='__main__':build()
