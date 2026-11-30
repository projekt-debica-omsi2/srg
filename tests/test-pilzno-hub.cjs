const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict');
const root={SRGRopczyce:{calendar:()=>({work:true})}};
vm.runInNewContext(fs.readFileSync('app/src/main/assets/monis-transfers.js','utf8'),{window:root,Intl,Date});
const feed={verified:true,reviewAfter:'2027-01-01',stops:[
 {ids:[10],name:'PILZNO ZAJEZDNIA',departures:[{time:'12:00',direction:'DĘBICA',carrier:'Test',code:'Dn'}]},
 {ids:[20],name:'PILZNO ZAJEZDNIA 01',departures:[{time:'13:00',direction:'GRUDNA',carrier:'Test',code:'Dn'}]}
]};
for(const stop of [{id:10,name:'PILZNO ZAJEZDNIA'},{id:20,name:'PILZNO ZAJEZDNIA 01'}]){
 const result=root.SRGMonisTransfers.forStop(stop,Date.parse('2026-11-30T09:00:00Z'),feed);
 assert.deepEqual(Array.from(result.rows,r=>r.time),['12:00','13:00']);
}
assert.equal(root.SRGMonisTransfers.forStop({id:30,name:'PILZNO LWOWSKA'},Date.parse('2026-11-30T09:00:00Z'),feed),null);
console.log('PASS Pilzno: one transfer hub, separate stop IDs, unrelated stops unchanged');
