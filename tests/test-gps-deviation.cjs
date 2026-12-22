const assert=require('node:assert/strict'),vm=require('node:vm');
const assets=__dirname+'/../app/src/main/assets/';
const calc=require(assets+'schedule-deviation.js');
const html=require('node:fs').readFileSync(assets+'index.html','utf8');
const els={},ss=[{lat:50,lon:21},{lat:50.01,lon:21}];
const start=new Date(2026,11,22,12).getTime();
let times=['12:00','12:04'],pause=null;
const state={routeIndex:1,course:{startTime:times[0]},courseDepartureAt:start};
state.variant={stops:ss};
const ctx={state,window:{SRGScheduleDeviation:calc},stops:()=>ss,plannedTimeInfo:i=>({time:times[i]}),tripLayover:()=>pause,$:s=>els[s]??={style:{}}};
vm.runInNewContext(html.slice(html.indexOf('function updateDepartureUI('),html.indexOf("$('#courseStartedOverlay').addEventListener")),ctx);
function check(sec,frac,expected,extra={}){
 const now=start+sec*1000;
 state.gpsLast={lat:50+frac*.01,lon:21,acc:5,ts:now,...extra};
 ctx.updateDepartureUI(new Date(now));
 for(const id of ['#courseDelay','#camDelay'])assert.equal(els[id].textContent,expected);
}
check(120,.5,'0:00');check(120,.25,'-1:00');check(120,.75,'+1:00');
check(120,1,'+2:00');check(120,.5,'+2:00',{cached:true});
check(120,.5,'+2:00',{acc:125});check(120,.5,'+2:00',{ts:start});check(120,.5,'+2:00',{lon:22});
state.routeIndex=0;check(120,.5,'-2:00');state.routeIndex=1;
pause={from:start+240000,until:start+600000};
check(300,.5,'-3:00');pause=null;
times[0]=null;check(120,.5,'+2:00');times[1]=null;check(120,.5,'—');
times=['23:58','00:02'];state.course.startTime=times[0];check(120,.5,'0:00');
console.log('PASS GPS deviation: both screens, signs, endpoints, fallback, final approach, midnight');
