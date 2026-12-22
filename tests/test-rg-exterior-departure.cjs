const assert=require('node:assert/strict');
const {frames,exteriorDeparture}=require('../app/src/main/assets/rg-usb.js');
const now=Date.now();
const state={course:{},variant:{line:'11'},routeIndex:0,courseDepartureAt:now+60000};
for(const profile of ['etl-nul','etl-cr']){
 const sep=profile==='etl-nul'?'\0':'\r';
 for(const minutes of [1,9,10,99,100,999,1000]){
  const cycle={},s={...state,courseDepartureAt:now+minutes*60000-1};
  assert.equal(exteriorDeparture(s,now-10000,cycle),'');
  assert.equal(exteriorDeparture(s,now-1,cycle),'');
  const text=exteriorDeparture(s,now,cycle);
  assert.equal(exteriorDeparture(s,now+10000,cycle),'');
  assert.ok(exteriorDeparture(s,now+20000,cycle).startsWith('ODJAZD ZA/'));
  clearTimeout(cycle.timer);
  const packets=frames({profile,line:'11'},text).map(h=>Buffer.from(h.replaceAll(' ',''),'hex').toString('latin1'));
  assert.equal(packets.length,5);
  assert.ok(packets[1].includes('Linia'+sep+'11'+sep));
  assert.ok(packets[2].includes('KierL1'+sep+'ODJAZD ZA'+sep));
  assert.ok(packets[3].includes('KierL2'+sep+minutes+' MIN.'+sep));
 }
}
for(const change of [{course:null},{course:{extra:true}},{variant:null},{routeIndex:1},{courseDepartureAt:now},{courseDepartureAt:now-1},{courseDepartureAt:null}]){
 assert.equal(exteriorDeparture({...state,...change},now,{}),'');
}
console.log('ETL countdown OK');
