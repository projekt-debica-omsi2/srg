const assert=require('node:assert/strict');
const {frames,exteriorRoute,exteriorDeparture}=require('../app/src/main/assets/rg-usb.js');
const course={},at=1000000, stops=['Dębica','Pilzno','Rynek','Most','Jasna','Rzeszów Dworzec Lokalny'].map(name=>({name}));
const s={course,variant:{stops},routeIndex:0,courseDepartureAt:at};
const route=(ms,clock={})=>exteriorRoute(s,'RZESZÓW\\DWORZEC LOKALNY',at+ms,{line:'11'},clock);
assert.equal(route(-60001),null);
const timer={};
for(let i=0;i<6;i++){
 const ms=-60000+i*10000;
 assert.equal(!!route(ms),i%2===0);
 assert.equal(!!exteriorDeparture(s,at+ms,timer),i%2===1);
}
clearTimeout(timer.timer);
assert.ok(route(-60000).includes('/TRASA: DĘBICA - PILZNO'));
assert.ok(route(-11000).endsWith('LOKALNY'));
assert.equal(route(-60000).split('/')[0],route(-51000).split('/')[0]);
const origin={};
assert.ok(route(0,origin).includes('/TRASA: DĘBICA'));
const finish=origin.wakeAt-at;
assert.ok(route(finish-1,origin).endsWith('LOKALNY'));
assert.equal(route(finish,origin),null);
assert.equal(route(finish+59999,origin),null);
assert.ok(route(finish+60000,origin));
s.gpsLast={ts:at+finish+60001,speed:5};
assert.equal(route(finish+60001,origin),null);
s.gpsLast.ts+=2000;
assert.equal(route(finish+62001,origin),null);
s.gpsLast=null;
assert.equal(route(finish+62002,origin),null);
s.routeIndex=1;
assert.equal(route(1000),null);
s.rgArrival={course,index:1,at};
const clock={},first=route(0,clock),end=clock.wakeAt-at;
assert.ok(first.includes('/TRASA: PILZNO - RYNEK - MOST'));
assert.ok(route(end-1).endsWith('LOKALNY'));
assert.equal(route(end),null);
assert.equal(route(end+59999),null);
assert.equal(route(end+60000),first);
for(const profile of ['etl-nul','etl-cr']){
 const packets=frames({profile,line:'11',routeOnly:true},first).map(h=>Buffer.from(h.replaceAll(' ',''),'hex'));
 const commit=packets.pop();
 assert.equal(commit.subarray(2,8).toString(),'7F0208');
 assert.deepEqual(packets.map(p=>parseInt(p.subarray(2,4).toString(),16)),[17,17,17,18,18,18]);
 for(const p of packets){
  assert.equal(p.at(-1),0);
  assert.equal(p.at(-2),3);
  assert.equal(parseInt(p.subarray(4,6).toString(),16),p.length-10);
  assert.equal(parseInt(p.subarray(-4,-2).toString(),16),p.subarray(2,-4).reduce((a,b)=>a+b,0)&255);
 }
}
const city={course,routeIndex:0,courseDepartureAt:at,variant:{stops:[
 {name:'Dębica 01',street:'Krakowska'},{name:'Dębica 02',street:'Krakowska'},
 {name:'Dębica 03',street:'Rynek'},{name:'Pilzno'}]}};
assert.equal(exteriorRoute(city,'Pilzno',at,{}),'PILZNO/TRASA: KRAKOWSKA - RYNEK - PILZNO');
city.variant.stops=['RZESZÓW KRAKOWSKA SZPITAL','RZESZÓW KRAKOWSKA GALERIA','ŚWILCZA 75','DĘBICA RZESZOWSKA MKS','DĘBICA RZESZOWSKA RAJ'].map(name=>({name,street:'PARKOSZ'}));
assert.equal(exteriorRoute(city,'Dębica',at,{}),'DĘBICA/TRASA: RZESZÓW KRAKOWSKA - ŚWILCZA - DĘBICA RZESZOWSKA');
s.pendingStop=2;assert.equal(route(1),null);
s.pendingStop=null;s.routeIndex=2;assert.equal(route(1),null);
s.course={extra:true};assert.equal(route(1),null);
console.log('PASS ETL 17/18 route, departure, current/next and 60 s');
