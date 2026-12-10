"""Preserve exact public MKS response bytes; never generate or rename them as .011."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib,json

def archive_raw(folder,compressed,decoded,version,source):
 folder=Path(folder);digest=hashlib.sha256(compressed).hexdigest();target=folder/('wersja-'+str(int(version))+'-'+digest[:16]);target.mkdir(parents=True,exist_ok=True)
 files={'GetScheduleFile.bin':compressed,'rozklad.sqlite.gz':compressed,'rozklad.sqlite':decoded}
 for name,body in files.items():
  path=target/name
  if path.exists():
   if path.read_bytes()!=body:raise ValueError('Niezgodne archiwum — nie nadpisuję pliku '+name)
  else:path.write_bytes(body)
 info={'source':source,'downloadedAt':datetime.now(ZoneInfo('Europe/Warsaw')).isoformat(),'version':int(version),'folder':target.name,'format':'gzip -> SQLite','files':{name:{'bytes':len(body),'sha256':hashlib.sha256(body).hexdigest()} for name,body in files.items()}}
 manifest=target/'manifest.json'
 if not manifest.exists():manifest.write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf-8')
 temp=folder/'ostatnia-paczka.tmp';temp.write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf-8');temp.replace(folder/'ostatnia-paczka.json')
 return target
