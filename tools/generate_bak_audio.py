"""Generate missing Bąk recordings with the existing Marek voice; reuse shared audio."""
import asyncio,hashlib,json,re,shutil,unicodedata
from pathlib import Path
import edge_tts
ROOT=Path(__file__).resolve().parents[1]
ASSETS=ROOT/'app/src/main/assets'
VOICE='pl-PL-MarekNeural';RATE='-4%'
def key(s):return re.sub(r'[^\w]+',' ',s.upper()).strip()
async def main():
 duty=json.loads((ROOT/'data/kursowki/Bak-Travel-Baczalka.json').read_text(encoding='utf-8'))
 old=json.loads((ROOT/'PLAN_GRG.json').read_text(encoding='utf-8'))
 assert (old['voice'],old['rate'])==(VOICE,RATE)
 byid={j['id']:j for j in old['jobs']};byname={key(j['name']):j for j in old['jobs']}
 stops={s['id']:s for t in duty['trips'] for s in t['routeStops']}
 overrides={193:'Dębica, Głowackiego poczta.',194:'Te ce, Dębica, brama.',195:'Pilzno, Bujnowskiego.',196:'Strzegocice, ce pe en.',199:'Jaworze Górne dwa.',202:'Zawadka Brzostecka jeden.',203:'Zawadka Brzostecka dwa, Przeczyca.',205:'Nawsie Brzosteckie jeden, klub.',210:'Kamienica Górna, klub.',220:'Zawadka Brzostecka jeden.',221:'Zawadka Brzostecka dwa, Przeczyca.',223:'Jaworze Górne dwa.',226:'Strzegocice, ce pe en.',227:'Pilzno, Bujnowskiego.'}
 overrides.update({194:'Te. Ce. Dębica, brama.',196:'Strzegocice. Ce. Pe. En.',226:'Strzegocice. Ce. Pe. En.',204:'Bżostek.',219:'Bżostek.'})
 plan={'voice':VOICE,'rate':RATE,'stops':{},'starts':{},'jobs':[]}
 for sid,s in sorted(stops.items()):
  prior=byid.get(sid) or byname.get(key(s['name']))
  if prior:
   filename=prior['file'];text=prior['text']
  else:
   filename=f'P{sid:04X}.mp3';text=overrides.get(sid,s['name'].capitalize().replace('/ ', ', ').replace('/',', ')+'.')
  if sid==218 and not prior:text='Nawsie Brzosteckie jeden, klub.'
  plan['stops'][str(sid)]={'name':s['name'],'file':filename,'containsOnRequest':bool(prior and prior.get('onRequest'))}
  plan['jobs'].append({'file':filename,'text':text,'reuse':bool(prior)})
 for first,last,file,text in [(193,211,'K7F00.mp3','Kierunek Bączałka, skrzyżowanie.'),(212,193,'K7F01.mp3','Kierunek Dębica, Głowackiego poczta.')]:
  plan['starts'][key(stops[first]['name'])+'|'+key(stops[last]['name'])]=file
  plan['jobs'].append({'file':file,'text':text,'reuse':False})
 cache=Path(r'C:\srg mobile\diagnostyka-omsi\bak-baczalka\voice-cache');cache.mkdir(parents=True,exist_ok=True)
 output=ASSETS/'audio/grg';jobs={}
 for job in plan['jobs']:
  if job['reuse']:continue
  digest=hashlib.sha256((VOICE+'|'+RATE+'|'+job['text']).encode()).hexdigest()
  jobs[digest]=job['text']
 sem=asyncio.Semaphore(3)
 async def generate(digest,text):
  p=cache/(digest+'.mp3')
  if p.exists() and p.stat().st_size>1000:return
  async with sem:
   for attempt in range(3):
    try:
     temp=p.with_suffix('.tmp.mp3');await edge_tts.Communicate(text,VOICE,rate=RATE).save(str(temp))
     assert temp.stat().st_size>1000;temp.replace(p);print('Generated:',text,flush=True);return
    except Exception:
     if attempt==2:raise
     await asyncio.sleep(2*(attempt+1))
 await asyncio.gather(*(generate(k,v) for k,v in jobs.items()))
 for job in plan['jobs']:
  if not job['reuse']:
   digest=hashlib.sha256((VOICE+'|'+RATE+'|'+job['text']).encode()).hexdigest()
   shutil.copy2(cache/(digest+'.mp3'),output/job['file'])
  raw=(output/job['file']).read_bytes();assert len(raw)>1000 and (raw.startswith(b'ID3') or raw[0]==255)
  job['sha256']=hashlib.sha256(raw).hexdigest()
 (ROOT/'data/kursowki/Bak-Travel-Baczalka-audio.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 data={k:plan[k] for k in ('stops','starts')}
 (ASSETS/'bak-audio-data.js').write_text('window.SRGBakAudioData='+json.dumps(data,ensure_ascii=False)+';\n',encoding='utf-8')
 print('Ready:',len(plan['stops']),'stop mappings and two directions; unique new texts:',len(jobs))
if __name__=='__main__':asyncio.run(main())
