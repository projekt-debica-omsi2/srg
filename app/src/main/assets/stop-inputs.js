(function(root){
'use strict';
// Moduł SRG STOP USB (ESP32). Odbiór, CRC i ponawianie połączenia prowadzi natywny StopUsbLink.
// Podtrzymywanie i kasowanie żądania robi ESP32; tutaj stan jest tylko pokazywany.
function badgeView(hardware,test){
 // Skonfigurowany moduł zawsze wygrywa z symulacją.
 if(hardware.fresh)return hardware.requested?{text:'STOP',kind:'request'}:null;
 if(hardware.configured)return hardware.lost?{text:'STOP: BRAK DANYCH',kind:'lost'}:null;
 return test?.requested?{text:'TEST STOP',kind:'test'}:null;
}
function simulate(previous,lamp,door){
 let requested=previous.requested;
 if(door)requested=false;
 else if(lamp&&!previous.lamp)requested=true;
 return {lamp,door,requested};
}
function ageText(ms){
 if(ms==null)return '—';
 if(ms<10000)return (ms/1000).toFixed(1).replace('.',',')+' s';
 if(ms<120000)return Math.round(ms/1000)+' s';
 return Math.round(ms/60000)+' min';
}
if(typeof module!=='undefined')module.exports={badgeView,simulate,ageText};
if(!root.document)return;
const bridge=root.SRGStopUsb,$=id=>document.getElementById(id);
const TEST_MS=120000;
let ledPress=0;
let hardware={configured:false,fresh:false,lost:false,history:[]},test=null,testTimer=0;

function renderBadge(){
 const view=badgeView(hardware,test),badge=$('courseStopRequest');
 badge.hidden=!view;
 badge.textContent=view?.text||'STOP';
 badge.dataset.kind=view?.kind||'';
 badge.parentElement.classList.toggle('stopRequested',Boolean(view));
}
function renderPanel(){
 const known=hardware.number!=null,now=(on,off,value)=>!hardware.fresh?'brak aktualnych danych':value?on:off;
 const values={
  Connection:bridge?hardware.message||'Nie podłączono modułu.':'Dostępne w aplikacji Android.',
  Device:hardware.device||'—',
  Lamp:now('świeci','zgaszona',hardware.lamp),
  Door:now('otwarte','zamknięte',hardware.door),
  Request:now('TAK','NIE',hardware.requested),
  Number:known?String(hardware.number):'—',
  Valid:String(hardware.valid||0),
  BadCrc:String(hardware.badCrc||0),
  Missed:(hardware.missed||0)+' / '+(hardware.malformed||0),
  Age:ageText(hardware.ageMs)
 };
 for(const [key,value] of Object.entries(values))$('stopDiag'+key).textContent=value;
 $('stopDiagRequest').classList.toggle('active',hardware.fresh&&hardware.requested);
 $('stopInputForget').disabled=!hardware.configured;
 const rows=(hardware.history||[]).map(event=>{
  const row=document.createElement('li'),time=document.createElement('time');
  time.textContent=new Date(event.at).toLocaleTimeString('pl-PL');
  row.append(time,' '+event.text);
  return row;
 });
 if(!rows.length){const row=document.createElement('li');row.textContent='Brak zdarzeń.';rows.push(row);}
 $('stopDiagHistory').replaceChildren(...rows);
}
function accept(state){
 hardware=state;
 if(state.pressId!==ledPress){ledPress=state.pressId;if(state.justPressed)root.srgRgShowStop?.();}
 if(test&&hardware.fresh)endTest('Symulacja zakończona, bo działa prawdziwy moduł.');
 renderBadge();
 if($('stopInputs').classList.contains('active'))renderPanel();
}
function refresh(){if(bridge)accept(JSON.parse(bridge.state()));else{renderBadge();renderPanel();}}
function scan(){
 const list=$('stopInputDevice'),old=list.value;
 list.replaceChildren();
 for(const device of bridge?JSON.parse(bridge.devices()):[])list.add(new Option(device.name,device.id));
 if(!list.options.length)list.add(new Option('Brak adapterów USB',''));
 if(Array.from(list.options).some(option=>option.value===old))list.value=old;
}
root.stopUsbState=accept;

function endTest(message){
 clearTimeout(testTimer);test=null;
 $('stopTestStatus').textContent=message;
 renderBadge();
}
function runTest(step){
 if(hardware.fresh){$('stopTestStatus').textContent='Symulacja jest niedostępna, gdy moduł nadaje dane.';return;}
 test=step(test||{lamp:false,door:false,requested:false});
 clearTimeout(testTimer);testTimer=setTimeout(()=>endTest('Symulacja zakończona po 2 minutach.'),TEST_MS);
 $('stopTestStatus').textContent='SYMULACJA: lampka '+(test.lamp?'świeci':'zgaszona')+', drzwi '+(test.door?'otwarte':'zamknięte')+
  ', żądanie '+(test.requested?'TAK':'NIE')+'.'+(hardware.configured?' Ekran kursu pokazuje tylko dane skonfigurowanego modułu.':'');
 renderBadge();
}
$('stopTestPress').onclick=()=>runTest(now=>simulate(simulate(now,false,false),true,false));
$('stopTestOff').onclick=()=>runTest(now=>simulate(now,false,now.door));
$('stopTestDoor').onclick=()=>runTest(now=>simulate(now,now.lamp,true));
$('stopTestEnd').onclick=()=>endTest('Symulacja wyłączona.');
$('stopTestLed').onclick=()=>{
 if(!bridge){$('stopTestStatus').textContent='Dostępne w aplikacji Android.';return;}
 bridge.testLed();
 $('stopTestStatus').textContent='Wysłano duży STOP na podłączone tablice LED na 5 sekund.';
};
$('stopInputScan').onclick=()=>{scan();refresh();};
$('stopInputConnect').onclick=()=>{
 const id=$('stopInputDevice').value;
 if(!bridge||!id){$('stopDiagConnection').textContent='Podłącz moduł i wybierz go z listy.';return;}
 bridge.connect(Number(id));
};
$('stopInputDisconnect').onclick=()=>bridge?.disconnect();
$('stopInputForget').onclick=()=>bridge?.forget();
new MutationObserver(()=>{if($('stopInputs').classList.contains('active')){scan();refresh();}})
 .observe($('stopInputs'),{attributes:true,attributeFilter:['class']});
document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh();});
// Zmiany stanu przychodzą z Androida od razu; ten odczyt odświeża tylko liczniki otwartej diagnostyki.
setInterval(()=>{if(bridge&&!document.hidden&&$('stopInputs').classList.contains('active'))refresh();},500);
scan();refresh();
})(typeof window==='undefined'?globalThis:window);
