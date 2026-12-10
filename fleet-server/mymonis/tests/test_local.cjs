const assert=require('node:assert/strict'),{spawnSync}=require('node:child_process'),path=require('node:path');
const C=require('../www/local-core.js');
const run=spawnSync('python',[path.join(__dirname,'local_fixture.py')],{encoding:'utf8',env:{...process.env,PYTHONIOENCODING:'utf-8'},maxBuffer:10e6});assert.equal(run.status,0,run.stderr);
const f=JSON.parse(run.stdout),m=new C.Model(f.dataset);
for(const c of f.calendar)assert.equal(C.active({serviceCode:c.code},c.date),c.expected,JSON.stringify(c));
for(const c of f.plans){const actual=m.plan(c.origin,c.destination,'2026-11-30',c.start,2,c.walk,c.arrive).map(j=>({departure:j.departure,arrival:j.arrival,transfers:j.transfers}));assert.deepEqual(actual,c.expected,JSON.stringify(c));}
const trip=f.dataset.trips.find(t=>t.aliases.length),alias=trip.aliases[0];
const live={number:'998',online:true,payload:{duty:alias.duty,tripNo:alias.tripNo,departure:trip.departure,direction:trip.direction}};
assert.equal(m.vehicles([live],trip._line,false).length,1);
assert.equal(m.vehicles([live],null,false).length,0);
assert.equal(m.vehicles([{...live,payload:{direction:'Bez kursu'}}],trip._line,false).length,0);
assert.equal(m.vehicles([{...live,online:false}],trip._line,false).length,0);
assert.equal(m.vehicles([{...live,simulation:true,online:false}],trip._line,false).length,0);
assert.equal(m.vehicles([{...live,simulation:true,online:false}],trip._line,true).length,1);
console.log(`PASS ${f.calendar.length} calendar cases, ${f.plans.length} planner cases, selected-line and vehicle visibility`);
