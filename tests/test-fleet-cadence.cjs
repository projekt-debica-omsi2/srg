const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict');let now=Date.now(),tick,enabled=true,sent=[];
const element=()=>({textContent:'',value:'',checked:false,disabled:false,append(){},prepend(){},querySelector(){return this;}}),els=new Map();
const api={state:{course:{task:'S-24',tripNo:2,startTime:'12:20',endTime:'13:40'},variant:{stops:[{name:'DĘBICA DA',lat:50,lon:21},{name:'ZURT',lat:50.1,lon:21.1}]},routeIndex:0},getAutoGpsEnabled:()=>true};
class Clock extends Date{static now(){return now;}}
const native={config:()=>JSON.stringify({enabled,number:'777'}),setStopMode(){},publish:p=>sent.push(JSON.parse(p))};
const ctx={Date:Clock,window:{__srg:api,SRGFleetNative:native},document:{getElementById:id=>{if(!els.has(id))els.set(id,element());return els.get(id)},createElement:element,querySelector:element,head:element()},setInterval:fn=>tick=fn};
vm.runInNewContext(fs.readFileSync('app/src/main/assets/fleet-client.js','utf8'),ctx);
tick();assert.equal(sent.length,1);assert.equal(sent[0].lat,null);assert.equal(sent[0].duty,'S-24');assert.equal(sent[0].currentStop,'DĘBICA DA');assert.equal(sent[0].nextStop,'ZURT');
now+=4000;tick();assert.equal(sent.length,1);now+=1000;tick();assert.equal(sent.length,2);
api.state.gpsLast={lat:50,lon:21,acc:4,ts:now-60000,cached:true};now+=5000;tick();assert.equal(sent.length,3);assert.equal(sent[2].cached,true);assert.ok(sent[2].ageMs>30000);
enabled=false;now+=5000;tick();assert.equal(sent.length,3);
console.log('PASS 5-second course snapshots without GPS, stale GPS preserved, consent off stops publishing');
