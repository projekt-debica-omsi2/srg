const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {badgeView,simulate,ageText}=require('../app/src/main/assets/stop-inputs.js');
const requested={requested:true};
assert.equal(badgeView({},null),null,'Bez modułu brak ostrzeżeń');
assert.equal(badgeView({configured:true,fresh:true,requested:true}).text,'STOP');
assert.equal(badgeView({configured:true,fresh:true,requested:false},requested),null,'Prawdziwe dane wygrywają z symulacją');
assert.equal(badgeView({configured:true,fresh:false,lost:true,requested:true}).text,'STOP: BRAK DANYCH');
assert.equal(badgeView({configured:true,fresh:false,lost:false,requested:true},requested),null);
assert.equal(badgeView({},requested).text,'TEST STOP');
let test=simulate({lamp:false,door:false,requested:false},true,false);
assert.equal(test.requested,true);
test=simulate(test,false,false);assert.equal(test.requested,true);
test=simulate(test,false,true);assert.equal(test.requested,false);
assert.equal(ageText(200),'0,2 s');assert.equal(ageText(undefined),'—');

// Wszystkie elementy używane przez skrypt istnieją w index.html.
const assets=path.join(__dirname,'../app/src/main/assets'),html=fs.readFileSync(path.join(assets,'index.html'),'utf8');
const script=fs.readFileSync(path.join(assets,'stop-inputs.js'),'utf8');
const ids=new Set([...script.matchAll(/\$\('([A-Za-z]+)'\)/g)].map(match=>match[1]));
for(const key of ['Connection','Device','Lamp','Door','Request','Number','Valid','BadCrc','Missed','Age'])ids.add('stopDiag'+key);
for(const id of ids)assert.equal(html.split('id="'+id+'"').length,2,'Element '+id);
assert.ok(!/modbus|\.send\(/i.test(script));
assert.ok(!html.includes('stopInputAddress'));

// R&G nie otwiera samo adaptera, który może być modułem STOP.
const rg=fs.readFileSync(path.join(assets,'rg-usb.js'),'utf8'),body=rg.slice(rg.indexOf('function autoConnect(){'),rg.indexOf('function syncDisplay(){'));
function opened(options){
 const select={options:options.map(([value,maybeStop])=>({value,dataset:maybeStop?{maybeStop:'1'}:{}})),value:options[0]?.[0]};
 const calls=[];
 new Function('bridge','paused','$','connected','isAutomatic','config','retryAt','usbAttempt','denied','openUsb',body+'autoConnect();')(
  {},false,id=>id==='Device'?select:{checked:true},false,()=>true,()=>({device:select.value,profile:'etl-nul'}),0,'','',c=>calls.push(c.device));
 return calls;
}
assert.deepEqual(opened([['5',false]]),['5']);
assert.deepEqual(opened([['5',true]]),[]);
assert.deepEqual(opened([['5',true],['6',false]]),['6']);
assert.deepEqual(opened([['5',false],['6',false]]),[]);
console.log('PASS: STOP badge, simulation, markup, R&G port separation');
