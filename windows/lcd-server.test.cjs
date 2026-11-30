const {test}=require('node:test'),assert=require('node:assert/strict'),path=require('path');
const {createLcdServer}=require('./lcd-server.cjs');
test('LAN LCD serves live state to multiple viewers and exposes no controller files',async()=>{
 let state={direction:'GRUDNA',index:1};const s=createLcdServer(path.join(__dirname,'../app/src/main/assets'),()=>state);await new Promise(r=>s.listen(0,'127.0.0.1',r));const base='http://127.0.0.1:'+s.address().port;
 try{assert.equal((await fetch(base+'/lcd.html')).status,200);assert.equal((await fetch(base+'/app.js')).status,200);let a=await Promise.all([fetch(base+'/api/state').then(r=>r.json()),fetch(base+'/api/state').then(r=>r.json())]);assert.deepEqual(a,[state,state]);state={direction:'DEBICA',index:2};assert.deepEqual(await fetch(base+'/api/state').then(r=>r.json()),state);for(const n of ['/index.html','/windows-settings.json','/main.cjs','/%2e%2e%2fmain.cjs'])assert.equal((await fetch(base+n)).status,404);assert.equal((await fetch(base+'/api/state',{method:'POST'})).status,405)}finally{await new Promise(r=>s.close(r))}
});
