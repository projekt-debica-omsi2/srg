"""Offline train/station catalog and separately timestamped PLK delay captures."""
from pathlib import Path
from datetime import datetime,date,timedelta
from zoneinfo import ZoneInfo
import json,hashlib,argparse,math
ZONE=ZoneInfo('Europe/Warsaw')
try:from .course_history import track_live,track_catalog
except ImportError:from course_history import track_live,track_catalog

def atomic(path,data):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);temp=path.with_suffix(path.suffix+'.tmp');temp.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')),encoding='utf-8');temp.replace(path)

def clock(s):
 h,m,sec=map(int,s.split(':'));return {'time':'%02d:%02d'%(h%24,m),'seconds':h*3600+m*60+sec,'dayOffset':h//24}

def export_catalog(source,folder):
 data=json.loads(Path(source).read_text(encoding='utf-8'));folder=Path(folder);digest=hashlib.sha256(Path(source).read_bytes()).hexdigest();target=folder/('rozklad-'+digest[:16]);index=[];stations={}
 if (target/'manifest.json').exists():
  manifest=json.loads((target/'manifest.json').read_text(encoding='utf-8'));index=json.loads((target/'indeks.json').read_text(encoding='utf-8'));track_catalog(folder,target,index,manifest);atomic(folder/'aktualny.json',manifest);return target
 for t in data['trips']:
  code=' '.join(str(t.get(k) or '').strip() for k in ['category','number','name']).strip();filename=hashlib.sha256(t['id'].encode()).hexdigest()[:24]+'.json';calls=[]
  for sequence,s in enumerate(t['route']):
   call={'sequence':sequence+1,'stationId':s['stationId'],'platformStopId':s['gtfsStopId'],'name':s['name'],'lat':s['lat'],'lon':s['lon'],'plannedArrival':clock(s['arrival']),'plannedDeparture':clock(s['departure']),'platform':s.get('platform'),'track':s.get('track'),'boardingAllowed':s.get('pickup')!='1','alightingAllowed':s.get('dropOff')!='1','arrivalDelayMinutes':None,'departureDelayMinutes':None};calls.append(call)
   station=stations.setdefault(s['stationId'],{'id':s['stationId'],'name':s['name'],'lat':s['lat'],'lon':s['lon'],'visits':[]});station['visits'].append({'courseId':t['id'],'displayLine':code,'direction':t['direction'],'serviceDates':t['serviceDates'],**{k:call[k] for k in ['sequence','platformStopId','plannedArrival','plannedDeparture','platform','track','boardingAllowed','alightingAllowed']}})
  course={'id':t['id'],'gtfsTripId':t['gtfsTripId'],'displayLine':code,'operator':t['operator'],'category':t['category'],'number':t['number'],'name':t['name'],'direction':t['direction'],'serviceDates':t['serviceDates'],'shapeId':t.get('shapeId'),'stops':calls,'source':'GTFS MKuran / PKP PLK','realtime':None};atomic(target/'kursy'/filename,course);index.append({k:course[k] for k in ['id','displayLine','operator','number','name','direction','serviceDates']}|{'file':'kursy/'+filename})
 for sid,s in stations.items():atomic(target/'stacje'/(sid+'.json'),s)
 atomic(target/'trasy.json',data.get('shapes',{}));atomic(target/'indeks.json',index)
 manifest={'schema':1,'directory':target.name,'courses':len(index),'stations':len(stations),'feed':data['feed'],'sourceSha256':data.get('archiveSha256'),'attributions':data.get('attributions',[]),'builtAt':datetime.now(ZONE).isoformat(),'note':'Planowe przyjazdy i odjazdy pozostaja oddzielne od opoznien. Dane GPS nie sa dolaczone.'};atomic(target/'manifest.json',manifest);track_catalog(folder,target,index,manifest);atomic(folder/'aktualny.json',manifest);return target

def normalize_capture(capture,folder):
 capture=json.loads(Path(capture).read_text(encoding='utf-8'));body=capture['body'];body=json.loads(body) if isinstance(body,str) else body;when=datetime.fromisoformat(capture['receivedAt'].replace('Z','+00:00')).astimezone(ZONE);results=[]
 for leg in body.get('a',[]):
  t=leg.get('t',{});pid=str(t.get('l',''))
  if not pid.isdigit():continue
  rows=[];previous=-1;day_offset=0
  for seq,s in enumerate(leg.get('s',[])):
   def planned(value):
    nonlocal previous,day_offset
    try:h,m=map(int,value.split(':'));at=h*60+m
    except (ValueError,AttributeError):return None
    if not(0<=h<24 and 0<=m<60):return None
    while at+day_offset*1440<previous:day_offset+=1
    at+=day_offset*1440;previous=at
    return datetime.combine(when.date()+timedelta(days=at//1440),datetime.min.time(),ZONE).replace(hour=at%1440//60,minute=at%60)
   arr=planned(s.get('c'));dep=planned(s.get('f'))
   def delay(value):return value if isinstance(value,(int,float)) and math.isfinite(value) else None
   da,dd=delay(s.get('e')),delay(s.get('h'))
   row={'sequence':seq+1,'name':s.get('a'),'stationLat':s.get('k'),'stationLon':s.get('l'),'plannedArrival':s.get('c'),'plannedDeparture':s.get('f'),'reportedArrival':s.get('d'),'reportedDeparture':s.get('g'),'arrivalDelayMinutes':da,'departureDelayMinutes':dd,'arrivalDelayLabel':('%+g min'%da if da else '0 min') if da is not None else None,'departureDelayLabel':('%+g min'%dd if dd else '0 min') if dd is not None else None,'plannedArrivalDateTime':arr.isoformat() if arr else None,'plannedDepartureDateTime':dep.isoformat() if dep else None,'predictedArrivalDateTime':(arr+timedelta(minutes=da)).isoformat() if arr and da is not None else None,'predictedDepartureDateTime':(dep+timedelta(minutes=dd)).isoformat() if dep and dd is not None else None,'platform':s.get('i'),'track':s.get('j')};rows.append(row)
  result={'source':'Portal Pasazera / PLK public map','sourceTrainId':pid,'receivedAt':when.isoformat(),'serviceDateAssumption':when.date().isoformat(),'dateNote':'Publiczna mapa nie podaje daty kursu; data zapisu jako zalozenie, bez automatycznego laczenia z GTFS.','name':t.get('a'),'number':t.get('b'),'category':t.get('c'),'displayLine':' '.join(str(t.get(k) or '').strip() for k in ['c','b','a']).strip(),'origin':t.get('d'),'destination':t.get('f'),'stops':rows,'position':None}
  target=track_live(folder,result);results.append(target)
 return results
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--input');p.add_argument('--folder',required=True);p.add_argument('--capture');a=p.parse_args()
 if a.capture:print([str(p) for p in normalize_capture(a.capture,a.folder)])
 else:print(export_catalog(a.input,a.folder))
