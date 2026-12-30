"""Build a MONIS passenger input from a fleet export in a fresh staging directory.

Run node tools/build_fleet_schedules.cjs export.json, then
python import_monis_duties.py CURRENT_DATA_DIR export.json NEW_INPUT_DIR.
Rebuild the SQLite profiles before activation. Existing times take precedence.
"""
from pathlib import Path
from copy import deepcopy
import json

def merge(data,documentation,fleet):
 d=deepcopy(data)
 docs=deepcopy(documentation)
 export=deepcopy(fleet)
 trips=export['trips']
 allowed={'S-24','S-25','S-27','B','S-5','S-6','S-9','S-66','WIELOPOLE-1','WIELOPOLE-2'}
 updated=d['trips']
 def ids(t):return [s['id'] for s in t['route']]
 def fill(t,u):
  times={s['id']:s['time'] for s in u['route'] if s['time']}
  for s in t['route'][1:-1]:
   if not s['time'] and times.get(s['id']):
    seq=[v['time'] if v is not s else times[s['id']] for v in t['route'] if v['time'] or v is s]
    if seq==sorted(seq):s['time']=times[s['id']]
 for t in trips:
  if t['duty'] not in allowed:continue
  prior=next((x for x in updated if any(a['duty']==t['duty'] and a['tripNo']==t['tripNo'] for a in x['aliases'])),None)
  if prior:
   if ids(prior)!=ids(t):raise ValueError('Different route for '+t['duty']+' '+str(t['tripNo']))
   for a in t['aliases']:
    if a not in prior['aliases']:prior['aliases'].append(a)
   fill(prior,t)
   continue
  if t['duty'] in ('S-5','S-9'):
   for x in docs['courses'][:]:
    if x['id'].startswith('MONIS-DR-') and x['route'][0]['time']==t['departure'] and x['direction']==t['direction'] and x['serviceCode']==t['serviceCode'] and set(ids(x))<=set(ids(t)):
     fill(t,x)
     if all(not s['time'] or any(v['id']==s['id'] and v['time']==s['time'] for v in t['route']) for s in x['route']):docs['courses'].remove(x)
  t.update(operator='MONIS',lineNumber='MONIS',source='SRGMobile '+t['duty'])
  updated.append(t)
 for t in updated:
  if not any(a['duty'] in allowed for a in t['aliases']):continue
  for u in updated:
   if t is not u and t['departure']==u['departure'] and t['direction']==u['direction'] and ids(t)==ids(u):fill(t,u)
 d['trips']=updated
 return d,docs

if __name__=='__main__':
 import sys
 base,export,out=map(Path,sys.argv[1:])
 schedules='schedules.json'
 docs='monis-dokumentacja.json'
 result=merge(json.loads((base/schedules).read_bytes()),json.loads((base/docs).read_bytes()),json.loads(export.read_bytes()))
 out.mkdir(parents=True,exist_ok=False)
 for name,value in zip((schedules,docs),result):
  (out/name).write_text(json.dumps(value,ensure_ascii=False,separators=(',',':')),encoding='utf8')
