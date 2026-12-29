"""MONIS Rynek-Ratusz, 11932.jpg, waĹĽny od 01.03.2026. Tylko dopasowane kursy."""
import json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
TIMES={}
for direction,entries in {
'T':"""0445-Dn-z14=0501 0505-Dn=0544 0510-Sx-z14=0526 0545-Dn=0624 0555-Dn-z14=0611
0600-6n=0636 0605-Sx=0644 0630-Dn=0709 0640-Sx-z14=0656 0715-Dn=0759 0725-Sx-z14=0742
0815-Dn=0854 0815-Dn-z14=0831 0830-6n=0906 0900-Sx=0939 0945-Dn=1024 1030-Sx-z14=1046
1035-Dn=1114 1115-Dn=1154 1145-Dn=1224 1200-6n-z14=1212 1220-Sx=1259 1245-Dn=1324
1315-6n=1351 1325-Sx-z14=1341 1340-Dn=1424 1345-Sx-z14=1401 1405-Sx=1449 1430-Dn=1514
1505-6n=1544 1530-Dn-z14=1546 1600-Dn=1639 1645-Sx=1724 1715-Hnp-z14=1726
1750-Sx-z14=1806 1805-6n-z14=1817 1815-Dn=1854 1945-Dn=2023 2025-6n=2101""",
'P':"""0530-Sx=0611 0545-Hnp=0626 0600-Sx=0639 0630-Dn=0709 0655-Dn=0735 0715-6n-z41=0749
0730-Dn=0809 0750-Sx=0831 0820-Dn=0859 0845-Sx=0924 0905-Sx=0946 0935-Dn=1016 1010-Dn=1049
1045-Dn=1124 1100-6n-z41=1132 1110-Sx=1149 1140-Sx=1219 1200-Dn=1241 1230-Sx=1311 1250-Dn=1329
1315-6n-z41=1347 1330-Dn=1413 1400-Dn=1441 1420-Dn=1501 1445-Sx=1529 1505-Dn=1546
1515-6n-z41=1547 1525-Sx=1604 1550-Dn=1629 1615-Dn=1654 1650-Sx=1731 1705-6n-z41=1740
1720-Dn=1759 1815-Dn=1854 1915-Sx=1954 1920-6n-z41=1952 2015-Dn=2054 2130-Dn=2209 2130-6n-z41=2200"""
}.items():
 for pair in entries.split():
  key,time=pair.split('=')
  prefix='RO' if direction=='P' and key in '0530-Sx 0545-Hnp 0750-Sx 0905-Sx 0935-Dn 1200-Dn 1230-Sx 1330-Dn 1445-Sx 1650-Sx 1705-6n-z41'.split() else 'DR'
  TIMES['MONIS-'+prefix+'-'+direction+'-'+key]=(19 if direction=='T' else 51,time[:2]+':'+time[2:])

def apply(courses):
 count=0
 for c in courses:
  key=c.get('sourceCourseId') or c.get('id')
  if key not in TIMES:continue
  stop,stamp=TIMES[key]
  i=next(i for i,s in enumerate(c['routeStops']) if s['id']==stop)
  times=c['localStopTimes']
  if times[i] not in (None,stamp):raise ValueError(key)
  times[i]=stamp
  known=list(filter(None,times))
  if sorted(known)!=known:raise ValueError((key,known))
  c.setdefault('stopTimeSources',{})[str(stop)]='11932.jpg MONIS Rynek-Ratusz 01.03.2026'
  count+=1
 return count

if __name__=='__main__':
 p=ROOT/'data/kursowki/MONIS-PDF-2026-12-07.json'
 d=json.loads(p.read_bytes())
 a=ROOT/'app/src/main/assets/index.html'
 h=a.read_bytes().decode()
 def block(m):
  items=json.loads(m[1])
  print('standalone',apply(items))
  return 'const MANUAL_STANDALONE_COURSES='+json.dumps(items,ensure_ascii=False,separators=(',',':'))+';'
 def duty(m):
  c=json.loads(m[0])
  if not apply([c]):return m[0]
  return json.dumps(c,ensure_ascii=False,indent=2).replace('\n','\n    ')
 print('data',apply(d['courses']),len(TIMES))
 h=re.sub(r'const MANUAL_STANDALONE_COURSES=(\[.*\]);',block,h)
 h=re.sub(r'(?m)(?<=^    )\{\n      "id": "S-(?:5|6|9):\d+".*?^    \}',duty,h,flags=re.S)
 p.write_bytes((json.dumps(d,ensure_ascii=False,indent=1)+'\n').encode())
 a.write_bytes(h.encode())
