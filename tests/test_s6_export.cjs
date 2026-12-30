const fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {execFileSync}=require('node:child_process'),assert=require('node:assert/strict');
const out=path.join(fs.mkdtempSync(path.join(os.tmpdir(),'srg-export-')),'schedules.json');
try {
  execFileSync(process.execPath,[path.join(__dirname,'../tools/build_fleet_schedules.cjs'),out]);
  const {trips}=JSON.parse(fs.readFileSync(out,'utf8'));
  const selected=trips.filter(t=>t.aliases.some(a=>a.duty==='S-6'));
  assert.equal(selected.length,6);
  for(const [i,t] of selected.entries()){
    assert.equal(t.route.length,[31,23,24,34,34,23][i]);
    assert.deepEqual(t.route.filter(s=>s.time).length,[31,23,24,16,16,23][i]);
    assert.ok(t.route.every(s=>Number.isFinite(s.lat)&&Number.isFinite(s.lon)));
    assert.equal(t.route[0].time,t.departure);
    assert.equal(t.route.at(-1).time,t.arrival);
  }
} finally {
  if(fs.existsSync(out))fs.unlinkSync(out);
  fs.rmdirSync(path.dirname(out));
}
