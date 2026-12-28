"""Refresh the existing Everything profile in isolation; keep the old one on failure."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib,json,shutil,urllib.request,urllib.error,uuid

def refresh(updater):
 try:
  from .auto_updates import atomic_json,validate
  from .import_region_gtfs import trains,flixbus,import_region
  from .build_regional import build
  from .city_feeds import CITY_FEEDS,import_city
  from .kml_rt import ENDPOINTS as KML_ENDPOINTS
 except ImportError:
  from auto_updates import atomic_json,validate
  from import_region_gtfs import trains,flixbus,import_region
  from build_regional import build
  from city_feeds import CITY_FEEDS,import_city
  from kml_rt import ENDPOINTS as KML_ENDPOINTS
 pointer=updater.source/'wszystko-active.json'
 if not pointer.exists():return False  # Do not create a profile that was never enabled.
 state=updater.state.setdefault('wszystko',{})
 today=datetime.now(ZoneInfo('Europe/Warsaw')).date()
 base=updater.current()
 region_pointer=updater.source/'regional-active.json'
 region=updater.source/json.loads(region_pointer.read_text(encoding='utf-8'))['directory']
 if region.resolve().parent!=updater.source:raise ValueError('Invalid regional directory')
 inputs={}
 for name,p in [('monis',base/'data/schedules.json'),('boards',base/'data/original-departures.json'),('docs',base/'data/monis-dokumentacja.json'),('mks',base/'references/mks-current.sqlite'),('regional',region/'data/sources.json')]:
  if p.exists():inputs[name]=hashlib.sha256(p.read_bytes()).hexdigest()
 cache=updater.storage/'everything-feeds';cache.mkdir(exist_ok=True)
 feeds=[];hashes={};validators={}
 sources={
  'PKP':('https://mkuran.pl/gtfs/polish_trains.zip',trains),
  'FLIX':('https://gtfs.gis.flix.tech/gtfs_generic_eu.zip',flixbus),
  'KMLB':(KML_ENDPOINTS['GTFS.zip'],lambda p,today:import_region(p,'KMLB',500000,lambda t,r,a:a.get('agency_name') or 'KMŁ',lambda t,r,a:r.get('route_short_name') or 'KMŁ',today,bbox=None,coalesce=True,id_span=100000))}
 sources.update({name:(cfg['url'],lambda p,today,name=name:import_city(p,name,today)) for name,cfg in CITY_FEEDS.items()})
 for name,(url,importer) in sources.items():
  archive=cache/(name+'.zip');previous=state.get('validators',{}).get(name,{})
  headers={'User-Agent':'SRGMobile-timetable-updater/1.0'}
  if archive.exists():
   for k,h in [('etag','If-None-Match'),('modified','If-Modified-Since')]:
    if previous.get(k):headers[h]=previous[k]
  try:
   with urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=120) as response:
    data=response.read(250000001)
    if len(data)>250000000:raise ValueError(name+' archive exceeds 250 MB')
    temp=archive.with_suffix('.tmp');temp.write_bytes(data);temp.replace(archive)
    validators[name]={'etag':response.headers.get('ETag'),'modified':response.headers.get('Last-Modified')}
  except urllib.error.HTTPError as error:
   if error.code!=304 or not archive.exists():raise
   validators[name]=previous
  hashes[name]=hashlib.sha256(archive.read_bytes()).hexdigest()
 signature=dict(inputs=inputs,feeds=hashes,day=today.isoformat(),schema=4)
 if state.get('signature')==signature:return False
 # Re-import unchanged archives daily too: importers use a rolling date window.
 for name,(_,importer) in sources.items():
  feed=importer(cache/(name+'.zip'),today=today)
  if not feed.get('trips'):raise ValueError('Empty '+name+' feed; previous Everything retained')
  feeds.append(feed)
 stamp=datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:6]

 with updater.workspace('everything-input-') as tmp:
  prep=Path(tmp);(prep/'references').mkdir(parents=True)
  shutil.copytree(base/'data',prep/'data')
  for path in updater.source.glob('*.py'):shutil.copy2(path,prep/path.name)
  for name in ('mks-current.sqlite','mks-current.gz'):shutil.copy2(base/'references'/name,prep/'references'/name)
  # Regional schedules include MONIS. Copy only MPK/PKS feeds to avoid duplicates.
  regional_data=json.loads((region/'data/schedules.json').read_text(encoding='utf-8'))
  shapes=json.loads((region/'data/gtfs-shapes.json').read_text(encoding='utf-8'))
  metadata={s['source']:s for s in json.loads((region/'data/sources.json').read_text(encoding='utf-8'))}
  atomic_json(prep/'data/rzeszow-gtfs.json',{'feeds':[dict(metadata.get(source,{}),source=source,trips=[t for t in regional_data['trips'] if t.get('source')==source],shapes=shapes) for source in ('MPK','PKS')]})
  atomic_json(prep/'data/everything-extra.json',{'feeds':feeds})
  del feeds,regional_data,shapes
  import gc;gc.collect()
  output=updater.source/('wszystko-'+stamp)
  build(prep,output,extra=[prep/'data/everything-extra.json'],version_base=700000000,profile='Wszystko')
  validate(output)
 previous=json.loads(pointer.read_text(encoding='utf-8')) if pointer.exists() else None
 atomic_json(pointer,{'directory':output.name,'previous':previous})
 state.update(signature=signature,validators=validators,directory=output.name,integration='live Everything profile')
 return True
