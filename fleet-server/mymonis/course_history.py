"""Deterministic per-course change detection. No AI, fuzzy identity matching or GPS."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib,json
ZONE=ZoneInfo('Europe/Warsaw')

def atomic(path,data):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);temp=path.with_suffix(path.suffix+'.tmp');temp.write_text(json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(',',':')),encoding='utf-8');temp.replace(path)

def read(path,default):
 try:return json.loads(Path(path).read_text(encoding='utf-8'))
 except FileNotFoundError:return default

def digest(value):return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def hashes(course):
 identity={k:course.get(k) for k in ('sourceTrainId','name','number','category','origin','destination')}
 fields={'timetable':('sequence','name','stationLat','stationLon','plannedArrival','plannedDeparture'),'delay':('reportedArrival','reportedDeparture','arrivalDelayMinutes','departureDelayMinutes'),'platform':('platform','track')}
 out={kind:digest({'identity':identity if kind=='timetable' else None,'stops':[{k:s.get(k) for k in columns} for s in course.get('stops',[])]}) for kind,columns in fields.items()}
 out['all']=digest(out);return out

def track_live(folder,course):
 folder=Path(folder);day=course['receivedAt'][:10];pid=course['sourceTrainId'];key=day+'/'+pid;now=course['receivedAt'];ledger_path=folder/'kontrola-kursow.json';ledger=read(ledger_path,{'schema':1,'courses':{}});entries=ledger['courses'];entry=entries.get(key);target=folder/'biezace'/day/(pid+'.json');history=folder/'historia-kursow'/day/pid;current=hashes(course)
 if entry is None:
  old=read(target,None)
  if old:
   old_hashes=hashes(old);entry={'firstSeenAt':old['receivedAt'],'lastChangedAt':old['receivedAt'],'hashes':old_hashes,'version':1,'timetableVersion':1,'checks':0};atomic(history/'000001.json',old)
  else:entry={'firstSeenAt':now,'lastChangedAt':now,'hashes':None,'version':0,'timetableVersion':0,'checks':0}
 changed=[kind for kind in ('timetable','delay','platform') if entry['hashes'] is None or entry['hashes'][kind]!=current[kind]]
 if changed:
  entry['version']+=1
  if 'timetable' in changed:entry['timetableVersion']+=1
  entry['lastChangedAt']=now;atomic(history/('%06d.json'%entry['version']),{**course,'changeKinds':changed,'hashes':current})
 entry.update(checks=entry.get('checks',0)+1,lastCheckedAt=now,hashes=current,displayLine=course.get('displayLine'),lastChangeKinds=changed,currentFile=target.relative_to(folder).as_posix());entries[key]=entry;ledger['updatedAt']=now
 course=dict(course,tracking={k:entry[k] for k in ('checks','lastCheckedAt','lastChangedAt','version','timetableVersion','lastChangeKinds')});atomic(target,course);atomic(ledger_path,ledger)
 return target

def track_catalog(folder,target,index,manifest):
 folder,target=Path(folder),Path(target);now=datetime.now(ZONE).isoformat();path=folder/'kontrola-rozkladow.json';old=read(path,{'schema':1,'courses':{}});entries=old['courses'];added=[];changed=[];removed=[];present=set()
 for item in index:
  identity=item['id'];present.add(identity);body=read(target/item['file'],None)
  if body is None:raise ValueError('Missing course '+identity)
  checksum=digest(body);previous=entries.get(identity)
  if previous is None:added.append(identity)
  elif previous['hash']!=checksum or not previous.get('present',True):changed.append(identity)
  entries[identity]={'hash':checksum,'displayLine':item['displayLine'],'present':True,'lastCheckedAt':now,'lastChangedAt':now if previous is None or previous['hash']!=checksum else previous.get('lastChangedAt',now),'version':1 if previous is None else previous['version']+int(previous['hash']!=checksum),'file':(target/item['file']).relative_to(folder).as_posix()}
 for identity,entry in entries.items():
  if identity not in present and entry.get('present',True):entry.update(present=False,removedAt=now,lastCheckedAt=now);removed.append(identity)
 report={'checkedAt':now,'catalog':target.name,'sourceSha256':manifest.get('sourceSha256'),'checkedCourses':len(index),'added':added,'changed':changed,'removed':removed}
 old.update(updatedAt=now,courses=entries,lastCheck={k:v for k,v in report.items() if k not in ('added','changed','removed')}|{'added':len(added),'changed':len(changed),'removed':len(removed)})
 atomic(path,old)
 if added or changed or removed:atomic(folder/'zmiany-rozkladow'/(now.replace(':','-')+'-'+digest(report)[:8]+'.json'),report)
 return report
