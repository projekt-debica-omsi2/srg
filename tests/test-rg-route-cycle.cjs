const assert=require('node:assert/strict');
const fs=require('node:fs');
const src=fs.readFileSync(__dirname+'/../app/src/main/assets/rg-usb.js','utf8');
const segment=(a,b)=>src.slice(src.indexOf(a),src.indexOf(b,src.indexOf(a)+1));
const body=segment('function syncDisplay(){','function finishKrg(');
const send=segment('function sendDisplayPackets(','function sleep(');
const defs=segment("const polish =", "if(typeof module!=='undefined')");
for(const showRoute of [undefined,true,false])for(const countdown of [undefined,true,false])for(const profile of ['etl-nul','etl-cr']){
 const at=1000000, sent=[],tasks=new Map();
 let time=at-80000,serial=0;
 const schedule=(fn,ms)=>{tasks.set(++serial,{fn,time:time+ms});return serial;};
 const root={__srg:{state:{course:{},routeIndex:0,courseDepartureAt:at,variant:{line:'11',stops:['Rynek','Most','Dworzec','Szpital','Koniec'].map(name=>({name}))}},boardDirection:()=> 'MIASTO/DWORZEC'}};
 const start=new Function('root','profile','bridge','setTimeout','clearTimeout','Date',defs+`
 const exteriorCycle={sync:syncDisplay},lastDisplay=new Map(),saved={ExteriorRoute:${showRoute},ExteriorCountdown:${countdown}};
 let lcdState=null,stopWanted=0,stopUntil=0,connected=true,busUntil=0,krgPending=null,krgScan=null,krgReadTimer=null,captureRunning=false,replayRunning=false,diagRunning=false;
 const config=()=>({profile,showLine:true,data:8,baud:9600,stop:1}),$=()=>({checked:true}),log=m=>{throw Error(m)};
 ${send}
 ${body}
 return syncDisplay;`);
 const tick=start(root,profile,{send:hex=>sent.push({time:time-at,b:Buffer.from(hex.replaceAll(' ',''),'hex').toString('latin1')})},schedule,id=>tasks.delete(id),{now:()=>time});
 function heartbeat(){tick();schedule(heartbeat,2000);}
 heartbeat();
 while(tasks.size){
  const [id,t]=[...tasks].sort((a,b)=>a[1].time-b[1].time)[0];
  if(t.time>at+80000)break;
  tasks.delete(id);time=t.time;t.fn();
 }
 const screen=ms=>sent.filter(p=>p.time<=ms).at(-1).b;
 for(const p of sent){
  assert.ok(p.b.includes('7F020A')&&p.b.includes('7F0208'));
  assert.equal(p.b.split('ÿ\x027E').length,4);
 }
 assert.equal(sent.some(p=>p.b.includes('ODJAZD ZA')),countdown!==false);
 assert.equal(sent.some(p=>p.b.includes('RYNEK')),showRoute===true);
 assert.ok(screen(-59000).includes('MIASTO'));
 if(!showRoute){
  for(let t=-80000;t<80000;t+=1000){
   const departure=countdown!==false&&t<0&&(t+80000)%20000>=10000;
   assert.ok(screen(t).includes(departure?'ODJAZD ZA':'MIASTO'),profile+' '+t);
   assert.ok(!screen(t).includes('TRASA:'));
  }
  continue;
 }
 assert.equal(sent.filter(p=>p.time>=0&&p.time<10000&&p.b.includes('RYNEK')).length,1);
 assert.ok(screen(1000).includes('RYNEK - MOST - DWORZEC - SZPITAL - KONIEC'));
 for(const ms of [-59000,-39000,-19000,1000])assert.ok(screen(ms).includes('RYNEK')||screen(ms).includes('MOST')||screen(ms).includes('SZPITAL'),ms);
 if(countdown)for(const ms of [-49000,-29000,-9000])assert.ok(screen(ms).includes('ODJAZD ZA'),ms);
 assert.ok(!screen(25000).includes('RYNEK'));
 assert.ok(screen(71000).includes('RYNEK'));
 console.log(profile,'PASS',sent.length,'ETL batches');
}

