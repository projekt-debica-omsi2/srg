"""Explicit one-shot road-duration cache refresh; never called from a passenger request."""
import json,time,urllib.request
from pathlib import Path
from estimated_times import leg_key
root=Path(__file__).parent;target=root/'data/road-eta-weights.json'
try:legs=json.loads(target.read_text(encoding='utf-8'))['legs']
except (OSError,ValueError,KeyError):legs={}
seen=set()
for trip in json.loads((root/'data/schedules.json').read_text(encoding='utf-8-sig'))['trips']:
 route=trip['route']
 if not any(s.get('time') is None for s in route):continue
 points=[s for s in route if all(isinstance(s.get(k),(float,int)) for k in ('lat','lon'))]
 coords=';'.join(str(s['lon'])+','+str(s['lat']) for s in points)
 if coords in seen or len(points)<2:continue
 seen.add(coords)
 try:
  request=urllib.request.Request('https://router.project-osrm.org/route/v1/driving/'+coords+'?overview=false&steps=false&continue_straight=true',headers={'User-Agent':'SRGMobile-ETA/1.0'})
  with urllib.request.urlopen(request,timeout=12) as response:data=json.load(response)
  if data.get('code')!='Ok' or len(data['routes'][0]['legs'])!=len(points)-1:continue
  for i,leg in enumerate(data['routes'][0]['legs']):
   if data['waypoints'][i]['distance']<=250 and data['waypoints'][i+1]['distance']<=250 and leg['duration']>0:legs[leg_key(points[i],points[i+1])]=leg['duration']
 except Exception as error:print('Skipped route:',type(error).__name__)
 time.sleep(1.1)
temp=target.with_suffix('.tmp');temp.write_text(json.dumps({'source':'OSRM / OpenStreetMap driving; scaled to timetable anchors, not live traffic','updatedAt':int(time.time()),'legs':legs},ensure_ascii=False),encoding='utf-8');temp.replace(target)
print('Cached road durations:',len(legs))
