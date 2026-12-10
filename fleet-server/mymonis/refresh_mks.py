"""Manual refresh of the public MKS timetable snapshot. Never changes the fleet SQL."""
from pathlib import Path
from datetime import datetime
import argparse,gzip,sqlite3,shutil,subprocess,sys,os,urllib.request,xml.etree.ElementTree as ET
try:from .archive_mks import archive_raw
except ImportError:from archive_mks import archive_raw
root=Path(__file__).parent
def refresh(build=False,archive=None):
 base='http://rj.mks.debica.pl/AndroidService/SchedulesService.svc/'
 def fetch(method,token,limit):
  req=urllib.request.Request(base+method,headers={'User-Agent':'myBusOnline','Age':str(token+sum(map(ord,'DEBIC')))})
  with urllib.request.urlopen(req,timeout=15) as response:
   data=response.read(limit+1)
   if len(data)>limit:raise ValueError('Przekroczony limit pobierania')
   return data
 token=int(ET.fromstring(fetch('PingService',60,10000)).text)
 compressed=fetch('GetScheduleFile',token,8000000);data=gzip.decompress(compressed)
 if not data.startswith(b'SQLite format 3\0') or len(data)>50000000:raise ValueError('Nieprawidłowa baza MKS')
 refs=root/'references';refs.mkdir(exist_ok=True);temp=refs/'mks-download.tmp';temp.write_bytes(data)
 db=sqlite3.connect(temp)
 try:
  if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('Uszkodzona baza')
  version=db.execute('SELECT id_wersja FROM wersje').fetchone()[0];last=db.execute('SELECT max(dt_kal) FROM kalendarz').fetchone()[0];stops=db.execute('SELECT count(*) FROM przystanki').fetchone()[0]
 finally:db.close()
 archive=Path(archive or os.environ.get('SRG_MKS_RAW_ARCHIVE',r'C:/Users/mateusz/Desktop/SRG_PANEL_GPS/dane/mks-surowe'))
 stored=archive_raw(archive,compressed,data,version,base+'GetScheduleFile');print('Surowe pliki:',stored)
 current=refs/'mks-current.sqlite'
 if current.exists():
  backup=refs/'kopie'/datetime.now().strftime('%Y%m%d-%H%M%S');backup.mkdir(parents=True,exist_ok=True);shutil.copy2(current,backup/current.name)
 temp.replace(current);(refs/'mks-current.gz').write_bytes(compressed)
 print('MKS:',version,'przystanków:',stops,'kalendarz do:',last)
 if build:
  for script in ('build_mybus_compat.py','build_combined.py'):subprocess.run([sys.executable,'-X','utf8',str(root/script)],cwd=root,check=True)
 print('Wdrożenie: skopiuj pliki mybus-*.sqlite/gz i mybus-combined-info.json z data do katalogu danych serwera mymonis, następnie zrestartuj serwer. Nie zastępuj bazy fleet.sqlite.')
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--build',action='store_true');parser.add_argument('--archive');args=parser.parse_args();refresh(args.build,args.archive)
