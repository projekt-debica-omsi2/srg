"""Build the fourth native profile in its own directory; never replace the three existing ones."""
from pathlib import Path
import json,shutil,subprocess,sys,os
from datetime import datetime

def build(root=None,output=None,extra=None,version_base=500000000,profile='MKS + MONIS + MPK Rzeszów + PKS Rzeszów'):
 # extra: pliki z dodatkowymi feedami (import_region_gtfs) — profil „wszystko”: pociągi i FlixBus.
 root=Path(root or Path(__file__).parent);output=Path(output or root/'regional')
 if output.exists():raise ValueError('Use a new staging directory, existing output is preserved')
 (output/'data').mkdir(parents=True);(output/'references').mkdir()
 for p in root.glob('*.py'):shutil.copy2(p,output/p.name)
 for name in ['mks-current.sqlite','mks-current.gz']:shutil.copy2(root/'references'/name,output/'references'/name)
 base=json.loads((root/'data/schedules.json').read_text(encoding='utf-8-sig'));feeds=json.loads((root/'data/rzeszow-gtfs.json').read_text(encoding='utf-8'))['feeds']
 for x in extra or []:feeds+=json.loads(Path(x).read_text(encoding='utf-8'))['feeds']
 try:
  from .regional_live import debica_train
  from .transport_types import rail_station
 except ImportError:
  from regional_live import debica_train
  from transport_types import rail_station
 for f in feeds:
  f['trips']=[t for t in f['trips'] if not rail_station(t) or debica_train(t)]
  if f.get('source')=='PKP' and not f['trips']:raise ValueError('Missing Debica train services')
 trips=base['trips']+[t for f in feeds for t in f['trips']]
 (output/'data/schedules.json').write_text(json.dumps(dict(base,trips=trips),ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 (output/'data/gtfs-shapes.json').write_text(json.dumps({k:v for f in feeds for k,v in f['shapes'].items()},separators=(',',':')),encoding='utf-8')
 shutil.copy2(root/'data/original-departures.json',output/'data/original-departures.json')
 if (root/'data/monis-dokumentacja.json').exists():shutil.copy2(root/'data/monis-dokumentacja.json',output/'data/monis-dokumentacja.json')
 sources=[{k:v for k,v in f.items() if k not in ('trips','shapes')} for f in feeds]
 for f in sources:
  f['sourceUrl']=f.get('sourceUrl') or {'MPK':'https://mkuran.pl/gtfs/rzeszow.zip','PKS':'https://www.mpkrzeszow.pl/gtfs-pks/latest.zip','PKP':'https://mkuran.pl/gtfs/polish_trains.zip','FLIX':'https://gtfs.gis.flix.tech/gtfs_generic_eu.zip','KMLB':'https://files.girlc.at/gtfs/malopolskie_linie_dowozowe.zip'}.get(f['source'],'')
 (output/'data/sources.json').write_text(json.dumps(sources,ensure_ascii=False,indent=2),encoding='utf-8')
 trip_count=len(trips)
 del trips,feeds,base
 return finish(output,version_base,profile,sources,trip_count)

def finish(output,version_base,profile,sources,trip_count):
 import gc;gc.collect()
 for script in ['build_mybus_compat.py','build_combined.py']:
  subprocess.run([sys.executable,'-X','utf8',str(output/script)],cwd=output,check=True,timeout=3600,env=dict(os.environ,SRG_DEFER_GZIP="1"))
  if script=='build_mybus_compat.py':
   try:from .server_indexes import build as build_indexes
   except ImportError:from server_indexes import build as build_indexes
   build_indexes(output)
 # Distinct profile and cache version even if MKS/MONIS happen to be unchanged.
 import sqlite3,gzip,hashlib
 path=output/'data/mybus-combined.sqlite';digest=hashlib.sha256(path.read_bytes()).hexdigest();version=version_base+int(digest[:7],16)
 with sqlite3.connect(path) as db:db.execute('UPDATE wersje SET id_wersja=?',(version,));db.commit()
 (output/'data/mybus-combined.gz').write_bytes(gzip.compress(path.read_bytes(),compresslevel=6,mtime=0))
 # Profil MONIS + MPK + PKS bez MKS (/mymonis/rzeszow/) korzysta z mybus-monis.sqlite tego katalogu: własna wersja.
 mpath=output/'data/mybus-monis.sqlite';mversion=version_base+100000000+int(hashlib.sha256(mpath.read_bytes()).hexdigest()[:7],16)
 with sqlite3.connect(mpath) as db:db.execute('UPDATE wersje SET id_wersja=?',(mversion,));db.commit()
 (output/'data/mybus-monis.gz').write_bytes(gzip.compress(mpath.read_bytes(),compresslevel=6,mtime=0))
 p=output/'data/mybus-combined-info.json';info=json.loads(p.read_text());info.update(version=version,profile=profile,sources=sources);p.write_text(json.dumps(info,ensure_ascii=False),encoding='utf-8')
 try:from .server_indexes import build as build_indexes
 except ImportError:from server_indexes import build as build_indexes
 build_indexes(output)
 print(json.dumps({'profile':info['profile'],'version':version,'trips':trip_count,'stops':info['stops']},ensure_ascii=False))
 return output
if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser();p.add_argument('--output');a=p.parse_args();build(output=a.output)
