const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const h=fs.readFileSync('app/src/main/assets/index.html','utf8'),ctx={};
vm.runInNewContext(h.match(/const MANUAL_DUTIES=\[[\s\S]*?\n\];/)[0]+';this.duties=MANUAL_DUTIES',ctx);
const duty=ctx.duties.find(d=>d.id==='BAK-DEBICA-BACZALKA');
assert.equal(duty.label,'BĄK BĄCZAŁKA');
assert.deepEqual(Array.from(duty.trips,t=>t.startTime),['04:30','06:10','12:30','14:10','20:30','22:10']);
assert.deepEqual(Array.from(duty.trips,t=>t.tripNo),[1,2,3,4,5,6]);
const state={rj:{variants:[],referenceVariants:{}},course:null,variant:null};
const functions=h.slice(h.indexOf('function manualCourseEntries(){'),h.indexOf('function renderNoActiveCourse(){'));
vm.runInNewContext(functions+';this.entries=manualCourseEntries()',{...ctx,state,activeDuties:()=>[duty],hhmmToMinutes:()=>0});
for(const t of duty.trips){
 assert.equal(t.localStopTimes.length,t.routeStops.length);
 assert.equal(t.localStopTimes[0],t.startTime);assert.equal(t.localStopTimes.at(-1),t.endTime);
 assert(t.routeStops.every(s=>Number.isFinite(s.lat)&&Number.isFinite(s.lon)));
 assert.deepEqual(Array.from(t.serviceDays),[0,1,2,3,4,5,6]);
 const v=state.rj.variants.find(v=>v.srgDutyCourse==='manual-'+duty.id+'-'+t.tripNo);
 assert(v);assert.equal(v.stops.at(-1).name,t.routeStops.at(-1).name);
}
const f=h.slice(h.indexOf('function plannedTimeInfo('),h.indexOf('function plannedTimeAtStop('));
state.course=duty.trips[0];state.variant={stops:state.course.routeStops};
const idx=state.course.routeStops.findIndex(s=>s.id===142);
const timing={state,...ctx,window:{},BUILTIN_STOP_GPS:{}};
vm.runInNewContext(f+';this.result=plannedTimeInfo('+idx+',33)',timing);
assert.equal(timing.result.time,null);assert.equal(timing.result.estimated,false);
assert(state.course.preserveUnknownTimes&&state.course.localStopTimes[idx]===null);
console.log('PASS BĄK BĄCZAŁKA course order, GPS, custom variants, daily service, unknown times');
