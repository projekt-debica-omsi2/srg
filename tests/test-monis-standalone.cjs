// Osobne kursy MONIS z PDF: poza kursówkami, z kompletem godzin i bez zmiany MANUAL_DUTIES.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const h=fs.readFileSync('app/src/main/assets/index.html','utf8'),ctx={};
vm.runInNewContext(h.match(/const MANUAL_DUTIES=\[[\s\S]*?\n\];/)[0]+h.match(/const MANUAL_STANDALONE_COURSES=\[.*?\];/)[0]+';this.duties=MANUAL_DUTIES;this.standalone=MANUAL_STANDALONE_COURSES',ctx);
const data=JSON.parse(fs.readFileSync('data/kursowki/MONIS-PDF-2026-12-07.json','utf8'));
assert.equal(ctx.standalone.length,data.courses.length);
assert.equal(ctx.standalone.length,111);
// Żaden kurs MONIS nie trafił do kursówek.
assert.deepEqual(Array.from(ctx.duties,d=>d.id),['S-24!','S-24','S-25','S-27','B','BAK-DEBICA-BACZALKA']);
assert(!ctx.duties.some(d=>d.trips.some(t=>String(t.id||'').startsWith('MONIS-'))));
const toMin=t=>{const [a,b]=t.split(':').map(Number);return a*60+b};
for(const c of ctx.standalone){
 assert.equal(c.localStopTimes.length,c.routeStops.length,c.id);
 assert.equal(c.localStopTimes[0],c.startTime);assert.equal(c.localStopTimes.at(-1),c.endTime);
 const m=c.localStopTimes.map(toMin);assert(m.every((x,i)=>i===0||x>=m[i-1]),c.id);
 assert(c.routeStops.every(s=>Number.isInteger(s.id)&&(s.lat===null||Number.isFinite(s.lat))),c.id);
 assert(c.routeStops.every(s=>s.gpsVerified===false),c.id);
 assert.deepEqual(Array.from(c.gpsMissingStopIds),[...new Set(c.routeStops.filter(s=>s.lat===null).map(s=>s.id))].sort((a,b)=>a-b));
}
// Wybrane godziny z PDF.
const byId=id=>ctx.standalone.find(c=>c.id===id);
assert.equal(byId('MONIS-503-T-741').startTime,'13:21');assert.equal(byId('MONIS-503-T-741').endTime,'14:33');
assert.equal(byId('MONIS-500-P-708').startTime,'04:30');assert.equal(byId('MONIS-500-P-708').endTime,'05:25');
assert.equal(byId('MONIS-30-T-2029').endTime,'17:15');assert.equal(byId('MONIS-3-P-335').routeStops.length,28);
// Kursy pojawiają się w liście pojedynczych kursów jako „Bez kursówki”, każdy z własnym wariantem.
const state={rj:{variants:[],referenceVariants:{}},course:null,variant:null};
const functions=h.slice(h.indexOf('function manualCourseEntries(){'),h.indexOf('function renderNoActiveCourse(){'));
const run={...ctx,MANUAL_STANDALONE_COURSES:ctx.standalone,state,activeDuties:()=>ctx.duties,hhmmToMinutes:()=>0};
vm.runInNewContext(functions+';this.entries=manualCourseEntries()',run);
const mine=run.entries.filter(e=>String(e.index).startsWith('standalone-MONIS-'));
assert.equal(mine.length,111);
assert(mine.every(e=>e.standalone&&e.task==='Bez kursówki'&&e.manualDuty));
assert.equal(new Set(mine.map(e=>e.variantIndex)).size,111);
const v=state.rj.variants.find(v=>v.srgDutyCourse==='standalone-MONIS-503-T-741');
assert.equal(v.line,'503');assert.equal(v.stops.length,37);
console.log('PASS MONIS: 111 osobne kursy poza kursówkami, godziny rosnące, warianty i GPS null-safe');
