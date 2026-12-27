const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict');
const assets='app/src/main/assets/';
const ctx={window:{}};
vm.createContext(ctx);
const h=fs.readFileSync(assets+'index.html','utf8');
vm.runInContext([...h.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(x=>x[1]).find(x=>x.includes('root.RJParser=')),ctx);
for (const name of ['bundled-rj','reviewed-gps'])vm.runInContext(fs.readFileSync(assets+name+'.js','utf8'),ctx);
const {RJParser,SRGBundledRJ,SRGReviewedGPS}=ctx.window;
const rj=RJParser.parse(new Uint8Array(Buffer.from(SRGBundledRJ.base64,'base64')));
const stops=new Map(SRGReviewedGPS.map(s=>[s.id,s]));
const variants=rj.variants.map(v=>v.stops.map(s=>stops.get(s.id)));
const {create}=require('../'+assets+'road-route.js');
const little=[['primary','',[[50,21],[50,21.01],[50.01,21.01]]],['secondary','',[[50.01,21.01],[50.01,21.02]]]];
const small=create(little,{count:2,nodes:3,edges:[[0,1,0,1],[1,0,1,2]]});
assert(small.load());
const a=small.project({lat:50,lon:21.002}),b=small.project({lat:50.01,lon:21.018});
assert.equal(small.trace(a,b).length,4);
assert.equal(small.trace(b,a),null,'no reverse on one-way street');
assert.equal(small.project({lat:51,lon:22}),null);
assert.equal(small.trace(a,null),null);
global.window=global;
require('../'+assets+'offline-roads.js');require('../'+assets+'road-links.js');
const g=create(SRGOfflineMap.roads,SRGRoadLinks);
while(!g.load()){}
let total=0,matches=0,bends=0,missing=new Set();
for(const trip of variants){
 let prev=null;
 for(const s of trip){
  if(prev&&Number.isFinite(s.lat)&&Number.isFinite(s.lon)&&Number.isFinite(prev.lat)&&Number.isFinite(prev.lon)){
   total++;
   const p=g.trace(g.project(prev),g.project(s));
   if(p){
    matches++;
    if(p.length>2)bends++;
    assert(p.flat().every(Number.isFinite));
    for(let i=1;i<p.length;i++)assert(Math.hypot((p[i-1][0]-p[i][0])*111200,(p[i-1][1]-p[i][1])*71500)<3000);
   }else missing.add(prev.id+'-'+s.id);
  }
  prev=s;
 }
}
console.log({total,matches,bends,missing:Array.from(missing).slice(0,20)});
assert(total>300&&matches>.90*total&&bends>total*.85);

