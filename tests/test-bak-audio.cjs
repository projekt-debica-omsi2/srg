const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const root='app/src/main/assets/',ctx={};ctx.window=ctx;
for(const f of ['grg-audio-data.js','bak-audio-data.js','grg-audio.js'])vm.runInNewContext(fs.readFileSync(root+f,'utf8'),ctx);
const duty=JSON.parse(fs.readFileSync('data/kursowki/Bak-Travel-Baczalka.json','utf8'));
for(const t of duty.trips){
 for(const s of t.routeStops){const file=ctx.SRGGRGAudio.stopFile(s);assert(file,'Missing voice: '+s.id+' '+s.name);assert(fs.statSync(root+'audio/grg/'+file).size>1000);}
 assert(ctx.SRGGRGAudio.startFile({stops:t.routeStops}),'Missing direction');
}
const plan=JSON.parse(fs.readFileSync('data/kursowki/Bak-Travel-Baczalka-audio.json','utf8'));
for(const j of plan.jobs)assert.equal(crypto.createHash('sha256').update(fs.readFileSync(root+'audio/grg/'+j.file)).digest('hex'),j.sha256);
let actual;ctx.SRGNativeAudio={announceGRG:(...args)=>actual=args};
ctx.SRGGRGAudio.playStart({stops:duty.trips[0].routeStops},()=>assert.fail(),()=> 'chime.mp3');
assert.deepEqual(actual,['K7F01.mp3','start',false]);
console.log('PASS all BĄK stop/direction audio, MP3 checksums and native playback');
