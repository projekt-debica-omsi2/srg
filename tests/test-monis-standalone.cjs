// Osobne kursy MONIS: poza kursówkami, bez numerów linii i bez zmiany MANUAL_DUTIES.
// Dębica/Ropczyce – Rzeszów z aktualnych tablic pks-debica.pl (godziny tylko dla części przystanków).
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const h=fs.readFileSync('app/src/main/assets/index.html','utf8'),ctx={};
vm.runInNewContext(h.match(/const MANUAL_DUTIES=\[[\s\S]*?\n\];/)[0]+h.match(/const MANUAL_STANDALONE_COURSES=\[.*?\];/)[0]+';this.duties=MANUAL_DUTIES;this.standalone=MANUAL_STANDALONE_COURSES',ctx);
const data=JSON.parse(fs.readFileSync('data/kursowki/MONIS-PDF-2026-12-07.json','utf8'));
const N=data.courses.length;
assert.equal(ctx.standalone.length,N);
// Żaden kurs MONIS nie trafił do kursówek.
assert.deepEqual(Array.from(ctx.duties,d=>d.id),['S-24!','S-24','S-25','S-27','B','BAK-DEBICA-BACZALKA','N-1/1','N-1/2','PKS-GRUDNA-ROPCZYCE-RZESZOW','S-5','S-6','S-9']);
assert(!ctx.duties.some(d=>d.trips.some(t=>String(t.id||'').startsWith('MONIS-'))));
// Stary rozkład linii 30/50 z BIP zastąpiony.
assert(!ctx.standalone.some(c=>/^MONIS-(30|50)-/.test(c.id)));
function full(c){
 const stops=c.routeStops;
 return c.routeLine==='DR'&&stops&&['1:34','40:68'].includes(stops[0].id+':'+stops.at(-1).id);
}
const refs=JSON.parse(fs.readFileSync('route_data.json','utf8')).variants;
const reviewed={};vm.runInNewContext(fs.readFileSync('app/src/main/assets/reviewed-gps.js','utf8'),{window:reviewed});
const complete=[...ctx.duties.flatMap(d=>d.trips),...ctx.standalone].filter(full);
assert(complete.length>=52);
for(const c of complete){
 const ids=refs.find(v=>v.line==='1'&&v.variantNo===(c.routeStops[0].id===1?13:14)).stopIds;
 assert.deepEqual(Array.from(c.routeStops,s=>s.id),ids,c.id);
 assert.equal(c.localStopTimes.length,ids.length);
 for(const stop of c.routeStops){
  const gps=reviewed.SRGReviewedGPS.find(x=>x.id===stop.id);
  assert(stop.street&&stop.gpsVerified);
  for(const key of ['street','lat','lon','name'])assert.equal(stop[key],gps[key],c.id);
 }
}
const toMin=t=>{const [a,b]=t.split(':').map(Number);return a*60+b};
for(const c of ctx.standalone){
 assert.equal(c.localStopTimes.length,c.routeStops.length,c.id);
 const known=c.localStopTimes.filter(Boolean);
 assert.equal(c.localStopTimes[0],c.startTime,c.id);assert.equal(known.at(-1),c.endTime,c.id);
 const m=known.map(toMin);assert(m.every((x,i)=>i===0||x>=m[i-1]),c.id);
 assert(c.routeStops.every(s=>Number.isInteger(s.id)&&(s.lat===null||Number.isFinite(s.lat))),c.id);
 if(!full(c))assert(c.routeStops.every(s=>s.gpsVerified===false),c.id);
 assert.deepEqual(Array.from(c.gpsMissingStopIds),[...new Set(c.routeStops.filter(s=>s.lat===null).map(s=>s.id))].sort((a,b)=>a-b));
}
// Wybrane godziny z PDF.
const byId=id=>ctx.standalone.find(c=>c.id===id);
// Użytkownik 2026-12-07: wszystkie MONIS-y zaczynają/kończą się na dworcu; Czarna usunięta.
assert.equal(byId('MONIS-503-T-741').startTime,'13:25');assert.equal(byId('MONIS-503-T-741').routeStops[0].name,'DĘBICA DWORZEC AUTOBUSOWY');
assert(!ctx.standalone.some(c=>/CZARNA/i.test(c.routeStops.map(s=>s.name).join())));
assert(!ctx.standalone.some(c=>{const i=c.routeStops.findIndex(s=>s.id===1||s.id===68);return i>0&&i<c.routeStops.length-1;}));
assert.equal(byId('MONIS-503-T-741').endTime,'14:33');
assert.equal(byId('MONIS-500-P-708').startTime,'04:30');assert.equal(byId('MONIS-500-P-708').endTime,'05:25');
// Zwiernik: bez ZURT/Technikum/Placu Gryfitów — start i koniec na Dębica DA (polecenie użytkownika).
assert.equal(byId('MONIS-3-P-335').routeStops.length,26);assert.equal(byId('MONIS-3-P-335').endTime,'07:20');
assert.equal(byId('MONIS-3-T-352').routeStops[0].name,'DĘBICA DWORZEC AUTOBUSOWY');assert.equal(byId('MONIS-3-T-352').startTime,'15:15');
// Aktualny kurs 07:15 Dębica → Rzeszów (pks-debica.pl): godziny tylko z tablic, reszta pusta.
const k=byId('MONIS-DR-T-0715-Dn');
assert(k);assert.equal(k.startTime,'07:15');assert.equal(k.routeStops.length,34);
assert.equal(k.localStopTimes[k.routeStops.findIndex(s=>/Świlcza/.test(s.sourceName))],'08:22');
assert.equal(k.localStopTimes.at(-1),null);assert.equal(k.endTimeIsLastKnown,true);
assert.equal(ctx.standalone.filter(c=>c.id.startsWith('MONIS-DR-T-')&&c.from.includes('Głowackiego')&&c.serviceCode!=='6n').length,20);
assert.equal(ctx.standalone.filter(c=>c.id.startsWith('MONIS-DR-P-')&&c.from.includes('Grottgera')).length,22);
// Kursy pojawiają się w liście pojedynczych kursów jako „Bez kursówki”, każdy z własnym wariantem.
const state={rj:{variants:[],referenceVariants:{}},course:null,variant:null};
const functions=h.slice(h.indexOf('function manualCourseEntries(){'),h.indexOf('function renderNoActiveCourse(){'));
const run={...ctx,MANUAL_STANDALONE_COURSES:ctx.standalone,state,activeDuties:()=>ctx.duties,hhmmToMinutes:()=>0};
vm.runInNewContext(functions+';this.entries=manualCourseEntries()',run);
const mine=run.entries.filter(e=>String(e.index).startsWith('standalone-MONIS-'));
assert.equal(mine.length,N);
assert(mine.every(e=>e.standalone&&e.task==='Bez kursówki'&&e.manualDuty));
assert.equal(new Set(mine.map(e=>e.variantIndex)).size,N);
const v=state.rj.variants.find(v=>v.srgDutyCourse==='standalone-MONIS-503-T-741');
// Bez numeru linii (polecenie użytkownika).
assert.equal(v.line,'');assert.equal(v.stops.length,34); // bez nieistniejącego „Pilzno ul. Lwowska Rynek”
assert(!state.rj.variants.some(x=>x.stops.some(s=>/LWOWSKA RYNEK/i.test(s.name||''))));
assert(mine.every(e=>e.noLine===true&&e.line===''&&!/L\.\d/.test(e.courseLabel||'')));
assert(!h.includes("line:t.routeLine||'1'"));
console.log('PASS MONIS: '+N+' osobnych kursów poza kursówkami, bez numerów linii, Dębica–Rzeszów aktualny');
