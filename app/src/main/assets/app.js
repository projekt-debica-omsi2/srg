'use strict';
/* SRG LCD v4.1: transfers until actual next-stop announcement after departure; then ads. */
const el = id => document.getElementById(id);
let currentState=null, ads=[], adsSignature='', adTimer=null, adNumber=-1, routeSignature='', pollInFlight=false;
let lastMode='', transferSignature='', stopSignature='';
let transferPageKey='',transferPageStarted=0;
const previewParams=new URLSearchParams(location.search);
const forcedPreview=previewParams.get('preview');
const weekFormat=new Intl.DateTimeFormat('pl-PL',{weekday:'long'});
const dateFormat=new Intl.DateTimeFormat('pl-PL',{day:'numeric',month:'long',year:'numeric'});
function tickClock(){
 const d=new Date();el('time').textContent=typeof currentState?.clock==='string'&&/^([01]\d|2[0-3]):[0-5]\d:[0-5]\d$/.test(currentState.clock)?currentState.clock.slice(0,5):`${d.getHours()}:${String(d.getMinutes()).padStart(2,'0')}`;
 el('weekday').textContent=weekFormat.format(d);
 el('longDate').textContent=dateFormat.format(d);
}
function isActive(d){return Boolean(d && d.kursAktywny===true && d.kursId && Array.isArray(d.przystanki) && (d.przystanki.length||d.additional===true))}
function show(panel){if(lastMode===panel)return;lastMode=panel;el('clockPanel').hidden=panel!=='clock';el('routePanel').hidden=panel!=='route';el('stopPanel').hidden=panel!=='stop'}
function routeText(stops){return stops.map(x=>String(x.ulica||x.nazwa||'').trim()).filter((street,i,list)=>street&&street!==list[i-1]).join('  –  ')}
function setRoute(d){
 const key=JSON.stringify([d.kursId,d.linia,d.kierunek,d.aktualnyIndeks,d.przystanki.map(x=>[x.nazwa,x.ulica])]);
 if(key===routeSignature)return;routeSignature=key;
 // Nazwy ulic i kolejność przystanków pochodzą z aktywnego wariantu wczytanego z pliku RJ.
 const line=String(d.linia||'').trim();el('routeLine').textContent=line;el('routeLine').hidden=!line;el('routePanel').classList.toggle('no-line',!line);el('routePanel').classList.toggle('four-digit-line',Array.from(line).length>3);
 el('routeDirection').textContent=(d.kierunek||d.przystanki.at(-1)?.nazwa||'—').toLocaleUpperCase('pl-PL');
 el('routeText').textContent=(d.additional?((d.linia?d.linia+' → ':'')+d.kierunek):routeText(d.przystanki.slice(Math.max(0,d.aktualnyIndeks||0)))).toLocaleUpperCase('pl-PL');
 const r=el('routeText');setTimeout(()=>fitMarquee(r,r.parentElement,'route'),0);
}
function setStop(label,name,note){
 const n=String(name||'—').toLocaleUpperCase('pl-PL');
 const sig=JSON.stringify([label,n,note||'']);
 if(sig===stopSignature)return;stopSignature=sig;el('stopLabel').textContent=label;el('stopName').textContent=n;
 el('stopName').classList.toggle('small',n.length>23);el('stopName').classList.toggle('tiny',n.length>31);
 el('stopNote').textContent=note||'';el('stopPanel').classList.toggle('next-mode',label.startsWith('NASTĘPNY'));setTimeout(()=>fitMarquee(el('stopName'),el('stopPanel'),'stop'),0);
}
function fitMarquee(node,holder,type){
 if(!node||!holder)return;
 const available=type==='route'?holder.clientWidth:holder.clientWidth*0.96;
 node.classList.remove('scrolling');holder.classList.remove('moving');node.style.removeProperty('--start-x');node.style.removeProperty('--end-x');
 if(currentState?.lcdConfig?.scrollEnabled===false)return;
 if(type!=='route' && node.scrollWidth<=available+4)return;
 const start=type==='stop'?(node.scrollWidth+32):holder.clientWidth;
 const distance=type==='stop'?(node.scrollWidth+holder.clientWidth+64):(node.scrollWidth+holder.clientWidth+64);
 node.style.setProperty('--start-x',start+'px');node.style.setProperty('--end-x',(start-distance)+'px');
 node.style.setProperty(type==='route'?'--marquee-duration':'--stop-duration',(distance/(currentState?.lcdConfig?.scrollSpeed||48))+'s');
 if(type==='route')holder.classList.add('moving');else node.classList.add('scrolling');
}
const configuredCycle=window.SRGLcdCycle.create();
let configuredMode='',manualScreenSignature='';
function paintConfigured(d){
 const now=Date.now(),manual=d.lcdManual,validManual=isActive(d)&&manual&&(manual.anchorIndex==null||manual.anchorIndex===d.aktualnyIndeks)&&(manual.courseKey==null||manual.courseKey===d.kursId)&&Number.isFinite(manual.expiresAt)&&manual.expiresAt>now&&['next','current'].includes(manual.type);
 if(validManual){
  const sig=JSON.stringify([manual.id,manual.type,manual.index,manual.name,manual.expiresAt]);
  if(sig!==manualScreenSignature){manualScreenSignature=sig;configuredCycle.reset()}
  configuredMode=manual.type;show('stop');
  const label=manual.type==='next'?'NASTĘPNY PRZYSTANEK:':'PRZYSTANEK:';
  const terminal=manual.type==='next'?manual.index>=d.przystanki.length-1:manual.index>=d.przystanki.length-1;
  setStop(label,manual.name||'—',terminal?'PRZYSTANEK KOŃCOWY':manual.naZadanie?'NA ŻĄDANIE':'');paintLower();return;
 }
 manualScreenSignature='';
 const step=configuredCycle.pick(d.lcdConfig,d,now);configuredMode=step.type;
 if(step.type==='route'){show('route');setRoute(d)}
 else if(step.type==='next'||step.type==='current'){
  const next=step.type==='next',st=next?d.nastepny:d.aktualny;
  const terminal=next?d.koncowyNastepny:d.koniecKursu;
  show('stop');setStop(next?'NASTĘPNY PRZYSTANEK:':'PRZYSTANEK:',st?.nazwa||'—',terminal?'PRZYSTANEK KOŃCOWY':st?.naZadanie?'NA ŻĄDANIE':'');
 }else if(['advert','namedays','year'].includes(step.type)){
  const cal=window.SRGCalendar.get(now);show('stop');
  setStop(step.type==='advert'?'REKLAMA:':step.type==='namedays'?'IMIENINY:':'',step.type==='advert'?(d.ledAds?.texts?.[Math.floor(now/10000)%(d.ledAds?.texts?.length||1)]||'Życzymy miłej podróży'):step.type==='namedays'?cal.names.join('  ·  '):cal.text,'');
 }else show('clock');
 paintLower();
}
// Pokazujemy aktualny przystanek tylko w czasie dojazdu/postoju.
// Zmiana indeksu ręcznie lub przez GPS natychmiast zmienia nazwę.
let lastStopIndex=-1, stopVisibleUntil=0, lastCourse='';
function paint(){
 const d=currentState;
 // Tylko aktualny, potwierdzony stan z ESP32; przy braku danych pas znika.
 el('stopRequest').hidden=!(d?.stopRequest?.fresh===true&&d.stopRequest.requested===true);
 const scrollKey=JSON.stringify([d?.lcdConfig?.scrollEnabled,d?.lcdConfig?.scrollSpeed]);if(window.srgScrollKey!==scrollKey){window.srgScrollKey=scrollKey;routeSignature='';stopSignature='';transferSignature='';}window.srgScrollConfig=d?.lcdConfig;
 if(!isActive(d)){configuredCycle.reset();configuredMode='';manualScreenSignature='';lastStopIndex=-1;lastCourse='';show('clock');paintLower();return}
 if(d.additional){show('route');setRoute(d);paintLower();return;}
 if(d.lcdConfig&&!forcedPreview){paintConfigured(d);return;}
 configuredMode='';
 const now=Date.now(), idx=Number(d.aktualnyIndeks)||0;
 if(d.kursId!==lastCourse){lastCourse=d.kursId;lastStopIndex=-1;stopVisibleUntil=0}
 if(idx!==lastStopIndex){lastStopIndex=idx;stopVisibleUntil=now+14000;routeSignature=''}
 // GPS 50 m przed przystankiem: sterownik może przekazać odległość do następnego.
 const nearNext=Number.isFinite(Number(d.odlegloscDoNastepnegoM)) && d.odlegloscDoNastepnegoM!==null && Number(d.odlegloscDoNastepnegoM)<=50 && Number(d.odlegloscDoNastepnegoM)>=0;
 const arrived=d.phase==='ARRIVAL' && now<=Number(d.phaseUntil||0);
 const onStop=arrived || now<stopVisibleUntil;
 const requested=forcedPreview;
 if(requested==='clock'){show('clock');paintLower();return}
 if(requested==='route'){show('route');setRoute(d);paintLower();return}
 if(requested==='next' || (!onStop&&nearNext)){
  const st=d.nastepny;
  setStop('NASTĘPNY PRZYSTANEK:',st?.nazwa||(d.koniecKursu?'====================':'—'),d.koncowyNastepny?'PRZYSTANEK KOŃCOWY':(st?.naZadanie?'NA ŻĄDANIE':''));show('stop');paintLower();return;
 }
 if(requested==='current' || onStop){
  const st=d.aktualny;
  setStop('PRZYSTANEK:',st?.nazwa||'—',d.koniecKursu?'PRZYSTANEK KOŃCOWY':(st?.naZadanie?'NA ŻĄDANIE':''));show('stop');paintLower();return;
 }
 // W czasie jazdy: zegar i stale przesuwająca się trasa.
 if(Math.floor(now/9000)%2===0){show('route');setRoute(d)}else show('clock');
 paintLower();
}
function setTransfer(data){
 const box=el('transferCarriers');box.replaceChildren();
 el('transferStop').textContent=String(data.przystanek||'').toLocaleUpperCase('pl-PL');
 for(const name of (data.przewoznicy||[])){
  const chip=document.createElement('span');chip.className='transfer-carrier';chip.textContent=name;box.append(chip);
 }
}
// Ask only while the LCD transfer step is on screen. Discard replies for
// another stop, even if they arrive after a manual move or a course change.
let lookupState=null, lastTransferKey='', transferVisit=0;
function transferRows(reply,d){
 if(reply?.stop!==d.aktualny?.nazwa||reply.course!==d.kursId||reply.index!==d.aktualnyIndeks||!Array.isArray(reply.departures))return [];
 const clock=t=>typeof t==='string'&&/^([01]\d|2[0-3]):[0-5]\d$/.test(t);
 return reply.departures.slice(0,24).filter(r=>r&&clock(r.departure)&&typeof r.direction==='string'&&r.direction.trim()).map(r=>({
  carrier:String(r.line||'').trim().slice(0,32),direction:r.direction.trim().slice(0,160),
  arrival:clock(r.arrival)?r.arrival:'—',time:r.departure,realtime:r.realtime===true,
  tomorrow:r.dayOffset===1,arrivalTomorrow:r.arrivalDayOffset===1
 }));
}
function transferData(d){
 const plan=d?.przesiadka;
 const visible=plan?.online&&isActive(d)&&!d.additional&&!forcedPreview&&!document.hidden&&
    (d.lcdConfig?configuredMode==='transfers':d.reklamyPoZapowiedzi!==true);
 if(!visible){lookupState=null;return plan?.onlineOnly?null:plan}
 const now=Date.now(),key=JSON.stringify([d.kursId,d.aktualnyIndeks,d.aktualny?.nazwa]);
 if(key!==lastTransferKey){lastTransferKey=key;transferVisit=0}
 if(!lookupState||key!==lookupState.key){
  lookupState={key,visit:transferVisit++,retry:0,expires:0,rows:[],pending:false};
 }
 const entry=lookupState;
 if(!entry.pending&&now>=entry.retry){
  entry.pending=true;entry.retry=now+20000;
  fetch('/api/transfers',{cache:'no-store'}).then(response=>{
   if(!response.ok)throw Error('offline');
   return response.json();
  }).then(reply=>{
   if(entry!==lookupState)return;
   if(reply.pending){entry.retry=Date.now()+1000;return}
   entry.rows=transferRows(reply,d);
   entry.expires=Date.now()+20000;
   entry.partial=reply.partial===true;
  }).catch(()=>{entry.rows=[]}).finally(()=>{entry.pending=false});
 }
 if(!entry.rows.length||now>=entry.expires)return plan.onlineOnly?null:plan;
 const size=8,offset=entry.visit%Math.ceil(entry.rows.length/size)*size;
 return {rows:entry.rows.slice(offset,offset+size),rowsPerPage:size,stop:d.aktualny.nazwa,
  time:el('time').textContent,onlineTable:true,partial:entry.partial};
}
function paintLower(){
 const live=transferData(currentState);
 if(window.SRGTransferDraft&&(!currentState?.lcdConfig||window.SRGLcdCycle.duration(currentState.lcdConfig,'transfers')>0)&&isActive(currentState)&&(Array.isArray(live?.pages)&&live.pages.length||Array.isArray(live?.rows)&&live.rows.length)){
  const now=Date.now(),key=JSON.stringify([currentState.kursId,currentState.aktualnyIndeks]);
  if(key!==transferPageKey||now<transferPageStarted){transferPageKey=key;transferPageStarted=now;}
  const size=live.rowsPerPage===8?8:4,seconds=currentState.lcdConfig?window.SRGLcdCycle.duration(currentState.lcdConfig,'transfers'):8;
  const visible=Array.isArray(live.pages)&&live.pages.length?{...live,...live.pages[Math.floor((now-transferPageStarted)/(Math.max(1,seconds)*1000))%live.pages.length]}:{...live,rows:live.rows.slice((Math.floor(now/8000)%Math.ceil(live.rows.length/size))*size,(Math.floor(now/8000)%Math.ceil(live.rows.length/size))*size+size)};const sig=JSON.stringify([currentState.kursId,currentState.aktualnyIndeks,visible]);if(sig!==transferSignature){transferSignature=sig;window.SRGTransferDraft.render(visible)}
  el('transfer').hidden=true;el('adMedia').style.visibility='hidden';return;
 }
 transferPageKey='';
 window.SRGTransferDraft?.hide();
 const d=currentState, useCycle=!!d?.lcdConfig&&!forcedPreview;
 const data=isActive(d)&&(useCycle?configuredMode==='transfers':d.reklamyPoZapowiedzi!==true)?live:null;
 const sig=data?JSON.stringify([d.kursId,d.aktualnyIndeks,data]):'';
 if(sig!==transferSignature){transferSignature=sig;if(data)setTransfer(data)}
 // Przesiadki az do rzeczywistej zapowiedzi nastepnego przystanku po odjezdzie.
 // Pozniejsze cykliczne widoki 'next' NIE sa wyzwalaczem; sterownik przesyla nextStopAnnounced.
 // Nowy przystanek zeruje znacznik i moze ponownie pokazac przesiadki.
 const showTransfer=Boolean(data);
 el('transfer').hidden=!showTransfer;
 el('adMedia').style.visibility=showTransfer?'hidden':'visible';
}
async function pollState(){
 if(pollInFlight)return;pollInFlight=true;
 // Zawieszone połączenie z panelem nie może zatrzymać odpytywania ani zostawić starego STOP.
 const controller=typeof AbortController==='function'?new AbortController():null;
 const timeout=controller&&setTimeout(()=>controller.abort(),2000);
 try{const r=await fetch('/api/state',{cache:'no-store',signal:controller?.signal});if(!r.ok)throw Error(String(r.status));currentState=await r.json()}
 catch(e){currentState={kursAktywny:false}}
 finally{if(controller)clearTimeout(timeout);pollInFlight=false;paint()}
}
function chooseAd(){if(ads.length<2)return 0;let k=Math.floor(Math.random()*(ads.length-1));if(k>=adNumber)k++;return k}
function nextAd(){
 if(adTimer)clearTimeout(adTimer);const box=el('adMedia');box.replaceChildren();if(!ads.length){adNumber=-1;return}
 adNumber=chooseAd();const entry=ads[adNumber],isVideo=entry.typ==='video';
 if(entry.typ==='greeting'){
  const item=document.createElement('div');item.className='aditem greeting-ad';
  for(const text of ['ŻYCZYMY','MIŁEJ PODRÓŻY']){const line=document.createElement('div');line.textContent=text;item.append(line)}
  box.append(item);if(ads.length>1)adTimer=setTimeout(nextAd,5000);return;
 }
 const item=document.createElement(isVideo?'video':'img');item.className='aditem';item.src=entry.url;
 if(isVideo){item.muted=true;item.autoplay=true;item.playsInline=true;item.addEventListener('ended',nextAd,{once:true});item.addEventListener('error',nextAd,{once:true});box.append(item);adTimer=setTimeout(nextAd,60000);item.play().catch(()=>{clearTimeout(adTimer);adTimer=setTimeout(nextAd,1500)})}
 else{item.alt='';item.addEventListener('error',nextAd,{once:true});box.append(item);if(ads.length>1)adTimer=setTimeout(nextAd,5000)}
}
async function pollAds(){try{const r=await fetch('/api/reklamy',{cache:'no-store'});if(!r.ok)throw Error(String(r.status));const a=await r.json();if(!Array.isArray(a))throw Error('bad list');const list=[{typ:'greeting'},...a];const sig=JSON.stringify(list);if(sig!==adsSignature){adsSignature=sig;ads=list;nextAd()}}catch(e){}}
tickClock();show('clock');pollState();pollAds();
setInterval(tickClock,1000);setInterval(pollState,750);setInterval(paint,500);setInterval(pollAds,8000);
window.SRGLcdPreview={paint,tickClock,show,setState(d){currentState=d;paint()}};

window.addEventListener('resize',()=>{routeSignature='';stopSignature='';paint()});
