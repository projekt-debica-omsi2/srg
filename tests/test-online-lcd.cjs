const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const dir='app/src/main/assets/';
const els={},requests=[],panels=[];
let now=1000;
const element=()=>({style:{setProperty(){},removeProperty(){}},classList:{add(){},remove(){},toggle(){}},append(){},replaceChildren(){}});
const ctx={window:{addEventListener(){}},document:{getElementById:id=>els[id]??=element(),createElement:element},
 Date:class extends Date{static now(){return now}},location:{search:''},URLSearchParams,Intl,
 setTimeout(){},clearTimeout(){},setInterval(){},fetch(url){return new Promise(resolve=>{if(url==='/api/transfers')requests.push(reply=>resolve({ok:true,json:async()=>reply}))})}};
vm.createContext(ctx);
for(const f of ['lcd-cycle.js','app.js'])vm.runInContext(fs.readFileSync(dir+f,'utf8'),ctx);
ctx.window.SRGTransferDraft={render:p=>panels.push(p),hide(){}};
const preview=ctx.window.SRGLcdPreview;
const plan={online:true,stop:'A',time:'10:00',rows:[{carrier:'MKS',direction:'B',time:'10:20'}]};
const state={kursAktywny:true,kursId:'s27',aktualnyIndeks:0,przystanki:[{nazwa:'A'},{nazwa:'B'}],aktualny:{nazwa:'A'},przesiadka:plan,lcdConfig:{steps:[{type:'route',seconds:2},{type:'transfers',seconds:5}]}};
const reply={stop:'A',index:0,course:'s27',departures:[{line:'1',direction:'Kępa',arrival:null,departure:'10:30',realtime:true},{line:'2',direction:'Szpital',arrival:'10:33',departure:'10:35',realtime:false},{line:'3',direction:'X',departure:'99:90'}]};
const tick=()=>new Promise(resolve=>setImmediate(resolve));
(async()=>{
 preview.setState(state);assert.equal(requests.length,0);
 assert.equal(els.stopRequest.hidden,true);
 preview.setState({...state,stopRequest:{fresh:true,requested:true}});assert.equal(els.stopRequest.hidden,false);
 preview.setState({...state,stopRequest:{fresh:false,requested:true}});assert.equal(els.stopRequest.hidden,true);
 preview.setState({...state,stopRequest:{fresh:true,requested:false}});assert.equal(els.stopRequest.hidden,true);
 now+=2500;preview.paint();preview.paint();assert.equal(requests.length,1);
 requests.shift()(reply);await tick();preview.paint();
 const page=panels.at(-1);assert.equal(page.onlineTable,true);assert.equal(page.rows.length,2);
 assert.equal(page.rows[0].arrival,'—');assert.equal(page.rows[1].arrival,'10:33');
 assert.equal(page.rows[0].realtime,true);assert.equal(page.rows[1].realtime,false);
 now+=5000;preview.paint();assert.equal(panels.at(-1).onlineTable,undefined);
 now+=2000;preview.paint();assert.equal(requests.length,1);
 preview.setState({...state,aktualnyIndeks:1,aktualny:{nazwa:'B'},przesiadka:{...plan,stop:'B'}});
 requests.shift()(reply);await tick();preview.paint();assert.equal(panels.at(-1).stop,'B');
 now+=2400;preview.paint();requests.shift()({});await tick();preview.paint();
 assert.equal(panels.at(-1).rows[0].time,'10:20');
 preview.setState({...state,przesiadka:{...plan,online:false}});now+=2400;preview.paint();
 assert.equal(requests.length,0);
 console.log('PASS transfer-only lookup, stale responses, invalid times, realtime vs schedule, offline');
})().catch(err=>{console.error(err);process.exitCode=1});
