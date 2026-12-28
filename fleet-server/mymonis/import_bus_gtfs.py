"""Read public bus GTFS without merging or changing any source stop identity."""
from pathlib import Path
from datetime import date,timedelta
import csv,io,zipfile,json,hashlib

def import_feed(path,source,base,today=None):
 today=today or date.today();cutoff=(today-timedelta(days=1)).strftime('%Y%m%d')
 with zipfile.ZipFile(path) as z:
  def rows(name):
   if name not in z.namelist():return []
   return list(csv.DictReader(io.TextIOWrapper(z.open(name),encoding='utf-8-sig',newline='')))
  dates={}
  for c in rows('calendar.txt'):
   day=date.fromisoformat(c['start_date'][:4]+'-'+c['start_date'][4:6]+'-'+c['start_date'][6:]);end=date.fromisoformat(c['end_date'][:4]+'-'+c['end_date'][4:6]+'-'+c['end_date'][6:]);active=dates.setdefault(c['service_id'],set())
   while day<=end:
    if c[['monday','tuesday','wednesday','thursday','friday','saturday','sunday'][day.weekday()]]=='1':active.add(day.strftime('%Y%m%d'))
    day+=timedelta(days=1)
  for c in rows('calendar_dates.txt'):
   active=dates.setdefault(c['service_id'],set())
   if c['exception_type']=='1':active.add(c['date'])
   else:active.discard(c['date'])
  dates={sid:sorted(d for d in ds if d>=cutoff) for sid,ds in dates.items()};dates={sid:ds for sid,ds in dates.items() if ds}
  trips={t['trip_id']:t for t in rows('trips.txt') if t['service_id'] in dates};times={t:[] for t in trips}
  for s in rows('stop_times.txt'):
   if s['trip_id'] in times:times[s['trip_id']].append(s)
  stops={s['stop_id']:s for s in rows('stops.txt')};routes={r['route_id']:r for r in rows('routes.txt')};shapes={}
  needed={t.get('shape_id') for t in trips.values()}
  for p in rows('shapes.txt'):
   if p['shape_id'] in needed:shapes.setdefault(source+':'+p['shape_id'],[]).append([int(p['shape_pt_sequence']),float(p['shape_pt_lat']),float(p['shape_pt_lon'])])
  shapes={k:[p[1:] for p in sorted(ps)] for k,ps in shapes.items()}
  used={s['stop_id'] for ss in times.values() for s in ss};mapping={sid:base+(int(sid) if sid.isdigit() and int(sid)<900000 else 900000+int(hashlib.sha256(sid.encode()).hexdigest()[:8],16)%100000) for sid in used}
  if len(set(mapping.values()))!=len(mapping):raise ValueError('Stable stop ID collision')
  def minutes(s):
   h,m,sec=map(int,s.split(':'))
   if h<0 or not 0<=m<60 or not 0<=sec<60:raise ValueError('Bad GTFS time')
   return h*60+m+sec/60
  out=[]
  for tid,t in trips.items():
   rr=routes[t['route_id']];route=[]
   for s in sorted(times[tid],key=lambda s:int(s['stop_sequence'])):
    stop=stops[s['stop_id']];dep=minutes(s['departure_time']);arr=minutes(s['arrival_time'])
    route.append({'id':mapping[s['stop_id']],'sourceStopId':s['stop_id'],'source':source,'name':stop['stop_name'],'lat':float(stop['stop_lat']),'lon':float(stop['stop_lon']),'time':'%02d:%02d'%(int(dep)//60%24,int(dep)%60),'departureMinutes':dep,'arrivalMinutes':arr,'pickup':s.get('pickup_type','0'),'dropOff':s.get('drop_off_type','0'),'seq':int(s['stop_sequence'])})
   if len(route)<2:continue
   service=source+':'+t['service_id'];ds=[d[:4]+'-'+d[4:6]+'-'+d[6:] for d in dates[t['service_id']]]
   out.append({'id':source+':'+tid,'source':source,'sourceTripId':tid,'lineId':source+':'+t['route_id'],'lineNumber':source+' '+rr['route_short_name'],'operator':source+' Rzeszów','direction':t.get('trip_headsign') or route[-1]['name'],'departure':route[0]['time'],'arrival':'%02d:%02d'%(int(route[-1]['arrivalMinutes'])//60%24,int(route[-1]['arrivalMinutes'])%60),'serviceCode':service,'serviceDates':ds,'route':route,'shapeId':source+':'+t.get('shape_id',''),'aliases':[],'duty':t.get('brigade') or t.get('block_short_name') or t.get('block_id') or '', 'blockId':t.get('block_id','')})
  return {'source':source,'sha256':hashlib.sha256(Path(path).read_bytes()).hexdigest(),'trips':out,'shapes':shapes,'feed':rows('feed_info.txt'),'attributions':rows('attributions.txt'),'agencies':rows('agency.txt'),'routes':len(routes),'stops':len(used),'importDate':today.isoformat()}
if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser();p.add_argument('--output',required=True);a=p.parse_args();root=Path(__file__).parent
 feeds=[import_feed(root/'references/ztm-rzeszow.zip','MPK',2000000),import_feed(root/'references/pks-rzeszow.zip','PKS',5000000)]
 Path(a.output).write_text(json.dumps({'feeds':feeds},ensure_ascii=False,separators=(',',':')),encoding='utf-8');print([(f['source'],len(f['trips']),f['stops']) for f in feeds])
