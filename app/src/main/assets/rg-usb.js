(function(root){
'use strict';
const polish = 'ĄĆĘŁŃÓŚŹŻąćęłńóśźż';
const cp852 = [0xa4,0x8f,0xa8,0x9d,0xe3,0xe0,0x97,0x8d,0xbd,0xa5,0x86,0xa9,0x88,0xe4,0xa2,0x98,0xab,0xbe];
const mazovia = [0x8f,0x95,0x90,0x9c,0xa5,0xa3,0x98,0xa0,0xa1,0x86,0x8d,0x91,0x92,0xa4,0xa2,0x9e,0xa6,0xa7];
const rgLetters=codepage=>codepage==='mazovia'?mazovia:cp852;
const encodings = {
 'etl-nul': [0, cp852],
 'etl-cr': [13, cp852]
};
const isEtl = profile => Object.prototype.hasOwnProperty.call(encodings, profile);
const hexByte = byte => byte.toString(16).padStart(2,'0').toUpperCase();
const ascii = text => Array.from(text, ch => ch.charCodeAt(0));
const utf8Encoder = new TextEncoder();
const isInterior=profile=>profile==='etlc-interior';
const isAutomatic=profile=>isEtl(profile)||isInterior(profile);
function packet(body) {
 const checksum=body.reduce((sum,byte)=>sum+byte,0)&255;
 return [255,2,...body,...ascii(hexByte(checksum)),3].map(hexByte).join(' ');
}
function encodeRg(value,letters,utf8) {
 const text=value.normalize('NFC');
 if(utf8){
  if(/[\x00-\x1f\x7f]/.test(text))throw Error('Tekst UTF-8 zawiera znak sterujący.');
  return Array.from(utf8Encoder.encode(text));
 }
 return Array.from(text,ch=>{
  const code=ch.charCodeAt(0);
  if(code>=32&&code<=126)return code;
  const index=polish.indexOf(ch);
  if(index>=0)return letters[index];
  throw Error('Znak nieobsługiwany przez profil R&G: '+JSON.stringify(ch));
 });
}
function passengerLedText(value,utf8) {
 const text=String(value??'').normalize('NFC')
  .replace(/<\s*f\s*\d+\s*>|~#[0-9a-f]{2}/gi,'')
  .replace(/[\x00-\x1f\x7f_]/g,' ')
  .replace(/[‐‑‒–—−·]/g,'-').replace(/…/g,'...')
  .replace(/[‘’]/g,"'").replace(/[„“”]/g,'"');
 const supported=ch=>/^[\x20-\x7e]$/.test(ch)||polish.includes(ch);
 return (utf8?text:Array.from(text,ch=>{
  if(supported(ch))return ch;
  const plain=ch.normalize('NFD').replace(/[\u0300-\u036f]/g,'');
  return plain&&Array.from(plain).every(supported)?plain:' ';
 }).join('')).replace(/\s+/g,' ').trim();
}
const krgOpcodes={lock:'21',unlock:'20',clock:'01',print:'24'};
function krgFrame(address,action,payload=''){
 if(!Number.isInteger(address)||address<0||address>15)throw Error('Adres KRG-6 musi być od 0 do 15.');
 if(action==='status')return packet(ascii(hexByte(address)));
 const opcode=krgOpcodes[action];
 if(!Object.prototype.hasOwnProperty.call(krgOpcodes,action))throw Error('Nieznane polecenie KRG-6.');
 if(action==='clock'&&!/^\d{12}0$/.test(payload)||action==='print'&&!/^[A-Z0-9 ]{16}$/.test(payload))throw Error('Nieprawidłowe dane kasownika.');
 if(action==='lock'||action==='unlock')payload='';
 return packet(ascii(hexByte(address+3)+hexByte(payload.length+2)+opcode+payload));
}
function krgClock(date){
 const pad=n=>String(n).padStart(2,'0');
 return [date.getFullYear()%100,date.getMonth()+1,date.getDate(),date.getHours(),date.getMinutes(),date.getSeconds()].map(pad).join('')+'0';
}
function krgPrint(pattern,date,{stop,vehicle,line}={}){
 if(pattern.length!==16)throw Error('Wzór musi mieć dokładnie 16 znaków.');
 const clock=krgClock(date);
 const digits=(value,size)=>{
  const text=String(value??'');
  if(!/^\d+$/.test(text))throw Error('Brakuje liczbowego kodu przystanku, pojazdu lub linii.');
  return text.padStart(size,'0').slice(-size);
 };
 let output='';
 for(let offset=0;offset<pattern.length;){
  const token=pattern.slice(offset).match(/^(ggmm|dd|mm|rr|p{2,5}|n{2,3}|lll|[A-Z0-9 ])/);
  if(!token)throw Error('Nieznany znacznik wzoru na pozycji '+(offset+1)+'.');
  const part=token[0];
  if(part==='ggmm')output+=clock.slice(6,10);
  else if(part==='dd')output+=clock.slice(4,6);
  else if(part==='mm')output+=clock.slice(2,4);
  else if(part==='rr')output+=clock.slice(0,2);
  else if(part[0]==='p')output+=digits(stop,part.length);
  else if(part[0]==='n')output+=digits(vehicle,part.length);
  else if(part==='lll')output+=digits(line,part.length);
  else output+=part;
  offset+=part.length;
 }
 return output;
}
function krgResponse(frame,action){
 const body=frame.slice(0,-2);
 if(hexByte(ascii(body).reduce((sum,byte)=>sum+byte,0)&255)!==frame.slice(-2).toUpperCase())return null;
 if(action==='status')return /^00[0-9a-f]{4}/i.test(body)?body.slice(2,6).toUpperCase():null;
 if(!/^03[0-9a-f]{4}/i.test(body)||body.slice(4,6)!==krgOpcodes[action])return null;
 return Number.parseInt(body.slice(2,4),16)+4===body.length?'ACK':null;
}
function interiorAddresses(value){
 const addresses=String(value).trim().split(/[ ,;]+/);
 if(addresses.some(address=>!/^\d{1,3}$/.test(address)||Number(address)<1||Number(address)>252)){
  throw Error('Podaj adresy ETLC od 1 do 252, oddzielone przecinkami.');
 }
 const unique=[...new Set(addresses.map(Number))];
 if(unique.length>12)throw Error('Podaj maksymalnie 12 adresów ETLC.');
 return unique;
}
function interiorFrame(address,text,utf8,opcode='61',codepage) {
 if(!Number.isInteger(address)||address<1||address>252)throw Error('Podaj adres tablicy od 1 do 252.');
 // TabETLC TINF: address + 3, length includes the two ASCII opcode bytes.
 const payload=encodeRg(text,rgLetters(codepage),utf8&&codepage!=='mazovia');
 if(payload.length>253)throw Error('Tekst ETLC przekracza 253 bajty.');
 return packet([...ascii(hexByte(address+3)+hexByte(payload.length+2)+opcode),...payload]);
}
function interiorDepartureAt(state,now) {
 const layover=state.layover;
 const departure=layover&&now>=layover.from&&now<layover.until?layover.until:Number(state.courseDepartureAt);
 return state.kursAktywny&&departure>now?departure:null;
}
// Dwuwierszowa tablica ETLC, po 19 znaków w wierszu. Polecenie większej czcionki nie jest znane,
// więc STOP wypełnia oba wiersze.
function stopFrame(address){
 const row='STOP   STOP   STOP';
 return interiorFrame(address,row+'_'+row,false);
}
function scrollInteriorRow(value){
 return Array.from(value.normalize('NFC')).length>19&&!/^~#[0-9a-f]{2}/i.test(value)?'~#FF'+value:value;
}
// Feed the next copy in the same BUSI row. Never split a string or a UTF-8 character.
function loopRgRows(text,utf8){
 const rows=text.split('_'),original=rows.slice();
 const size=s=>utf8?utf8Encoder.encode(s).length:s.length;
 for(let pass=0;pass<3;pass++){
  for(let i=0;i<rows.length;i++){
   if(!original[i].startsWith('~#FF'))continue;
   const extra=' - '+original[i].slice(4);
   if(size(rows.join('_')+extra)<=253)rows[i]+=extra;
  }
 }
 return rows.join('_');
}
function interiorDisplayFrame(address,state,now,showLine,utf8,departureShownAt=now,codepage,loop=false) {
 utf8=utf8&&codepage!=='mazovia';
 const send=(text,opcode='61',useUtf8=utf8)=>interiorFrame(address,loop?loopRgRows(text,useUtf8):text,useUtf8,opcode,codepage);
 if(interiorDepartureAt(state,now)){
  const configured=root.SRGLcdCycle?.normalize(state.lcdConfig).steps||[];
  const screens=[{type:'clock',seconds:10},...configured.filter(step=>step.seconds>0&&
   (['route','namedays','year'].includes(step.type)||(step.type==='next'&&state.nastepny)||(step.type==='current'&&state.aktualny)))
   ];
  const total=screens.reduce((sum,step)=>sum+10000+step.seconds*1000,0);
  let elapsed=Math.max(0,now-departureShownAt)%total;
  for(const step of screens){
   if(elapsed<10000)break;
   elapsed-=10000;
   if(elapsed<step.seconds*1000){
    const screen=root.SRGLcdLed?.screen(state,step.type,now)||{type:'clock',text:''};
    state={...state,ledKind:screen.type,ledText:screen.text,courseDepartureAt:null,layover:null};
    break;
   }
   elapsed-=step.seconds*1000;
  }
 }
 const type=state.ledKind==='advert'?(state.kursAktywny?'route':'clock'):state.ledKind;
 const display={...state,ledKind:type,ledText:state.ledKind==='advert'?'':passengerLedText(state.ledText,utf8)};
 const text=interiorText(display,now,showLine,utf8);
 const original4000p=address===116||address===120;
 const limit=value=>interiorText({ledText:value},now,true,utf8);
 // TabETLC BUSI uses FF for automatic continuous scrolling above 19 characters.
 const scrollingRow=scrollInteriorRow;
 const twoRows=(top,bottom)=>send(limit(top+'_'+bottom));
 if(text.startsWith('ODJAZD ZA '))return twoRows('ODJAZD ZA',text.slice('ODJAZD ZA '.length));
 if(type==='clock'){
  const date=new Date(now);
  const timeZone='Europe/Warsaw';
  const time=date.toLocaleTimeString('pl-PL',{timeZone,hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
  const weekday=date.toLocaleDateString('pl-PL',{timeZone,weekday:'long'});
  const day=date.toLocaleDateString('pl-PL',{timeZone,day:'numeric',month:'long',year:'numeric'});
  // BUSI clock uses separate hour, weekday and date fields in the 4000P capture.
  return send(time+'_ '+weekday+'_'+day,'60',false);
 }
 if(type==='route'){
  const streets=(state.przystanki||[]).slice(Math.max(0,state.aktualnyIndeks||0))
   .map(stop=>passengerLedText(stop.ulica||stop.nazwa,utf8)).filter((street,i,list)=>street&&street!==list[i-1]);
  const line=showLine?passengerLedText(state.linia,utf8):'';
  const direction=passengerLedText(state.kierunek,utf8);
  const streetText=streets.join(' - ');
  if(original4000p)return send(limit(line+'_'+scrollingRow('->'+direction)+'_'+(streetText?scrollingRow('Trasa: '+streetText):'')),'60');
  return twoRows(scrollingRow([line,direction].filter(Boolean).join(' ')),scrollingRow(streetText));
 }
 if(type==='speed')return twoRows('PRĘDKOŚĆ',text);
 if(type==='namedays')return twoRows('IMIENINY:',scrollingRow(text.replace(/^IMIENINY:\s*/i,'')));
 if(type==='year')return twoRows('',scrollingRow(text||root.SRGCalendar?.get(now)?.text||''));
 if(type==='next'||type==='current'){
  const [label,...rest]=text.split(':');
  if(rest.length){
   const stop=rest.join(':').trim();
   if(original4000p)return send(limit('_'+label+':_'+scrollingRow(stop)),'60');
   return twoRows(label+':',scrollingRow(stop));
  }
 }
 return send(limit(scrollingRow(text)));
}
function interiorText(state,now,showLine,utf8=false) {
 const departure=interiorDepartureAt(state,now);
 if(departure!==null){
  const minutes=Math.ceil((departure-now)/60000);
  const last=minutes%10, lastTwo=minutes%100;
  const unit=minutes===1?'MINUTA':last>=2&&last<=4&&!(lastTwo>=12&&lastTwo<=14)?'MINUTY':'MINUT';
  return 'ODJAZD ZA '+minutes+' '+unit;
 }
 let text=state.ledText||'';
 if(state.ledKind==='clock'){
  const date=new Date(now);
  return date.toLocaleTimeString('pl-PL',{hour:'2-digit',minute:'2-digit'})+' '+date.toLocaleDateString('pl-PL',{weekday:'long',day:'numeric',month:'long',year:'numeric'});
 }
 if(!showLine&&state.ledKind==='route'&&state.linia&&text.startsWith(state.linia+' · '))text=text.slice(state.linia.length+3);
 const clean=text.replaceAll(String.fromCharCode(92),'/').replace(/ · | — /g,' - ').replace(/[—–]/g,'-').replace(/\s+/g,' ').trim();
 if(utf8){
  const normalized=clean.normalize('NFC').replace(/[\x00-\x1f\x7f]/g,' ');
  if(utf8Encoder.encode(normalized).length<=253)return normalized;
  let prefix='',bytes=0;
  for(const ch of normalized){
   bytes+=utf8Encoder.encode(ch).length;
   if(bytes>250)break;
   prefix+=ch;
  }
  return prefix+'...';
 }
 const supported=Array.from(clean.normalize('NFC'),ch=>/^[\x20-\x7e]$/.test(ch)||polish.includes(ch)?ch:'?').join('');
 return supported.length>253?supported.slice(0,250)+'...':supported;
}
function etlFrames(profile, number, direction, utf8,codepage,routeOnly=false) {
 const [separator] = encodings[profile];
 const letters=rgLetters(codepage);
 utf8=utf8&&codepage!=='mazovia';
 function field(key, value,address) {
  if(/[\x00-\x1f\x7f]/.test(value))throw Error('Pole R&G zawiera znak sterujący.');
  const encoded=encodeRg(passengerLedText(value,utf8),letters,utf8);
  const body = [...ascii(key),separator,...encoded,separator];
  if (body.length > 255) throw Error('Pole R&G przekracza 255 bajtów.');
  return packet([...ascii((address?hexByte(address):'7E')+hexByte(body.length)),...body])+(address?' 00':'');
 }
 // The controller database stores two rows as \FIRST\SECOND.
 const rows = direction.split(/[\\/]/);
 if (rows[0]==='' && rows.length>1) rows.shift();
 if (rows.length>2 || (rows.length===2 && rows.some(row=>!row.trim()))) throw Error('Podaj jeden albo dwa wiersze kierunku.');
 if(routeOnly&&rows.length===2)return [...[17,18].flatMap(address=>[
  field('Linia',number,address),field('KierL1',rows[0].trim(),address),field('KierL2',rows[1].trim(),address)
 ]),packet(ascii('7F0208'))];
 return [packet(ascii('7F020A')), field('Linia',number),
  ...(rows.length===2 ? [field('KierL1',rows[0].trim()),field('KierL2',rows[1].trim())] : [field('Kier',rows[0].trim())]),
  packet(ascii('7F0208'))];
}
function regionalCarrier(course,variant){
 if(course?.extra)return '';
 const label=[course?.operator,course?.routeLine,course?.task,variant?.line].filter(Boolean).join(' ').toUpperCase();
 if(/(?:BĄK|BAK)/.test(label))return 'bak';
 if(/MONIS/.test(label)||/^(?:S-24!?|S-25|S-27|B)$/.test(course?.task||''))return 'monis';
 return '';
}
// Address the text separately and latch both boards without blanking them between steps.
// Leave scrolling to the ETL firmware. A new KierL2 restarts its animation.
function routePages(names,utf8){
 const pages=[];
 const fits=text=>(utf8?utf8Encoder.encode(text).length:text.length)<=240;
 let row='';
 for(const name of names){
  const next=row?row+' - '+name:name;
  if(fits(next)){row=next;continue;}
  if(row)pages.push(row);
  row='';
  for(const ch of name){
   if(!fits(row+ch)){pages.push(row);row='';}
   row+=ch;
  }
 }
 if(row)pages.push(row);
 return pages;
}
function exteriorRoute(state,direction,now,options,clock={}){
 clock.wakeAt=0;
 const {course,variant,routeIndex:index,courseDepartureAt:at}=state;
 const stops=variant?.stops;
 if(!course||course.extra||!Array.isArray(stops)||stops.length<2||!direction)return null;
 if(Number.isInteger(state.pendingStop)||index<0||index>=stops.length-1)return null;
 let elapsed,duration=30000;
 const first=index===0;
 const pre=first&&Number.isFinite(at)&&at>now;
 if(first){
  const fix=state.gpsLast;
  if(fix&&!fix.cached&&now>=fix.ts&&now-fix.ts<5000&&fix.speed>=1.5){
   if(clock.motionSince==null)clock.motionSince=fix.ts;
   if(fix.ts-clock.motionSince>=2000)clock.departed=course;
   return null;
  }
  clock.motionSince=null;
  if(clock.departed===course)return null;
 }
 if(pre){
  if(at-now>60000){clock.wakeAt=at-60000;return null;}
  const phase=60000-(at-now);
  clock.wakeAt=now+10000-phase%10000;
  if(phase%20000>=10000)return null;
  // Resume the route after each ten-second countdown.
  elapsed=Math.floor(phase/20000)*10000+phase%20000;
 }else{
  if(first&&(clock.origin!==course||clock.departure!==at||clock.startAt>now)){
   clock.origin=course;clock.departure=at;clock.startAt=now;
  }
  const arrival=first?{course,index,at:clock.startAt}:state.rgArrival;
  if(!arrival||arrival.course!==course||arrival.index!==index||now<arrival.at)return null;
  elapsed=now-arrival.at;
 }
 const clean=s=>passengerLedText(String(s||'').replace(/[\\/]+/g,' '),options.utf8).toLocaleUpperCase('pl-PL');
 const corridor=stops.some(s=>/^DĘBICA RZESZOWSKA/i.test(s.name))&&stops.some(s=>/^RZESZÓW KRAKOWSKA/i.test(s.name));
 const names=stops.slice(index).map(stop=>{
  if(corridor){
   // Legacy RJ street pointers on this route can reference unrelated towns.
   const name=clean(stop.name);
   const area=name.match(/^(RZESZÓW|DĘBICA|ŚWILCZA|TRZCIANA|DĄBROWA|KLĘCZANY|OLCHOWA|SĘDZISZÓW MAŁOPOLSKI|ROPCZYCE|BRZEZÓWKA|LUBZINA|ZAWADA|NAGAWCZYNA)(?: |$)/);
   if(area){
    if(area[1]==='DĘBICA'||area[1]==='RZESZÓW'){
     const street=name.slice(area[0].length).match(/^(RZESZOWSKA|KRAKOWSKA|DWORZEC LOKALNY|DWORZEC AUTOBUSOWY)(?: |$)/);
     return street?area[1]+' '+street[1]:name;
    }
    return area[1];
   }
   return name;
  }
  const street=root.RJParser?.correctedStopStreet?.(stop?.name,stop?.street)??stop?.street;
  return clean(street||stop?.name);
 }).filter((street,i,list)=>street&&street!==list[i-1]);
 const head=clean(direction);
 if(!head||!names.length)return null;
 const width=options.line?16:19;
 const pages=routePages(names,options.utf8);
 const times=pages.map(page=>Math.max(10000,1500+Math.max(0,Array.from(page).length-width)*300));
 duration=times.reduce((a,b)=>a+b,0);
 if(!pre){
  elapsed%=duration+60000;
  if(elapsed>=duration){clock.wakeAt=now+duration+60000-elapsed;return null;}
 }else{
  // Keep the entire route together whenever it fits a single ETL field.
  const part=Math.floor(elapsed/10000);
  const from=Math.floor(part*pages.length/3);
  const count=Math.max(1,Math.floor((part+1)*pages.length/3)-from);
  const pos=Math.floor(elapsed%10000*count/10000);
  clock.wakeAt=now+Math.ceil((pos+1)*10000/count)-elapsed%10000;
  return head+'/TRASA: '+pages[from+pos];
 }
 let page=0;
 while(page<times.length-1&&elapsed>=times[page])elapsed-=times[page++];
 clock.wakeAt=now+times[page]-elapsed;
 return head+'/TRASA: '+pages[page];
}

function exteriorDeparture(state,now,cycle){
 const at=state.courseDepartureAt;
 if(!state.course||state.course.extra||!state.variant||Number.isInteger(state.pendingStop)||state.routeIndex!==0||!Number.isFinite(at)||at<=now){
  clearTimeout(cycle.timer);
  cycle.next=null;cycle.course=null;
  return '';
 }
 if(cycle.course!==state.course||cycle.at!==at||now<cycle.start){
  cycle.course=state.course;cycle.at=at;cycle.start=now;
 }
 const finalMinute=state.variant.stops?.length>1&&at-now<=60000;
 const elapsed=finalMinute?60000-(at-now):now-cycle.start;
 const next=Math.min(at,now+10000-elapsed%10000,at-now>60000?at-60000:at);
 if(cycle.next!==next){
  clearTimeout(cycle.timer);
  cycle.next=next;
  cycle.timer=setTimeout(()=>{cycle.next=null;cycle.sync();},next-now);
 }
 if(elapsed%20000<10000)return '';
 return 'ODJAZD ZA/'+Math.ceil((at-now)/60000)+' MIN.';
}
function exteriorDirection(direction,carrier){
 if(!carrier)return direction;
 const value=direction.trim().toLocaleUpperCase('pl-PL');
 const separator=String.fromCharCode(92);
 const plain=value.normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/Ł/g,'L');
 if(/^GRUDNA(?:\b|[\\/])/.test(plain))return 'GRUDNA';
 if(/^DEBICA\b/.test(plain))return carrier==='bak'&&/\bGLOWACKIEGO\s+POCZTA\b/.test(plain)?
  'DĘBICA'+separator+'GŁOWACKIEGO POCZTA':'DĘBICA';
 if(/^RZESZOW\b/.test(plain))return /\bLOKALNY\b/.test(plain)?'RZESZÓW'+separator+'DWORZEC LOKALNY':'RZESZÓW';
 if(/^BRZEZINY\b/.test(plain))return 'BRZEZINY';
 if(/^PILZNO\b/.test(plain))return 'PILZNO';
 if(/^ROPCZYCE\b/.test(plain)){
  if(/\bDWORZEC\b/.test(plain))return 'ROPCZYCE'+separator+'DWORZEC AUTOBUSOWY';
  return value.replace(/^ROPCZYCE\s+/, 'ROPCZYCE'+separator);
 }
 if(/^BACZALKA\b/.test(plain)){
  if(carrier==='bak'&&/\bSKRZYZOWANIE\b/.test(plain))return 'BĄCZAŁKA'+separator+'SKRZYŻOWANIE';
  return 'BĄCZAŁKA';
 }
 if(carrier==='bak'&&!/[\\/]/.test(value))return value.replace(/\s+(?=(?:DWORZEC|SKRZYŻOWANIE|SZKOŁA|PĘTLA|KOŚCIÓŁ|ZAJEZDNIA)\b)/,separator);
 return value;
}
function manualInteriorFrame(address,text,cfg){
 const rows=text.replaceAll(String.fromCharCode(92),'/').split('_').map(scrollInteriorRow).join('_');
 const utf8=cfg.utf8&&cfg.interiorCodepage!=='mazovia';
 return interiorFrame(address,rows,utf8,'61',cfg.interiorCodepage);
}
function frames(cfg,text){
 if(isInterior(cfg.profile))return interiorAddresses(cfg.address).map(address=>manualInteriorFrame(address,text,cfg));
 if(isEtl(cfg.profile)){
  const exterior=etlFrames(cfg.profile,cfg.showLine===false?'':(cfg.line||''),text,cfg.utf8,cfg.exteriorCodepage,cfg.routeOnly);
  return cfg.alsoInterior?[...exterior,...interiorAddresses(cfg.address).map(address=>manualInteriorFrame(address,text,cfg))]:exterior;
 }
 const template=String(cfg.frame||'').trim();if(!template)throw Error('Wpisz udokumentowaną ramkę HEX.');
 let bytes=[];const content=(cfg.font||'')+text;
 if(cfg.profile==='ascii'){if(/[^\x20-\x7e]/.test(content))throw Error('ASCII nie obsługuje polskich liter.');bytes=Array.from(content,c=>c.charCodeAt(0));}
 else bytes=Array.from(utf8Encoder.encode(content));
 if(cfg.profile!=='hex'&&(!template.includes('{addr}')||!template.includes('{text}')))throw Error('Ramka tekstowa wymaga {addr} i {text}.');
 if(cfg.profile==='hex'&&/[{}]/.test(template))throw Error('Surowe HEX nie przyjmuje znaczników.');
 const hex=bytes.map(x=>x.toString(16).padStart(2,'0')).join(' ');
 return (cfg.profile==='hex'?[null]:[17,18]).map(addr=>{const s=template.replaceAll('{addr}',addr===null?'':addr.toString(16)).replaceAll('{text}',hex).replace(/\s/g,'');if(!s||s.length%2||!/^[\da-f]+$/i.test(s)||s.length>8192)throw Error('Niepoprawna ramka HEX.');return s.match(/../g).join(' ').toUpperCase();});
}
// Kasowniki KRG-6 na magistrali. Po dwóch brakach odpowiedzi kasownik jest uznany za niedziałający.
function createKrgPool(){
 const misses=new Map();let turn=0,probe=0,quietUntil=0,poll=0,search=0,retry=0;
 const alive=()=>[...misses].filter(([,n])=>n<2).map(([address])=>address).sort((x,y)=>x-y);
 return {
  alive,known:()=>[...misses.keys()],
  active(preferred){const list=alive();return list.includes(preferred)?preferred:list[0]??null;},
  // Zwraca true, gdy kasownik właśnie się pojawił albo wrócił.
  result(address,ok){
   const before=misses.has(address)&&misses.get(address)<2;
   if(ok)misses.set(address,0);else if(misses.has(address))misses.set(address,misses.get(address)+1);
   return ok&&!before;
  },
  // Pierwsze przejście sprawdza wszystkie 16 adresów. Potem pytane są tylko znalezione,
  // a niedziałające i puste adresy rzadziej. Bez żadnego kasownika pełne szukanie wraca co 30 s.
  next(preferred,now){
   const order=krgOrder(preferred),list=alive();turn++;
   if(probe<16&&(!list.length||turn%2))return order[probe++];
   if(list.length){
    const dead=[...misses.keys()].filter(address=>!list.includes(address));
    if(dead.length&&turn%4===0)return dead[retry++%dead.length];
    if(probe>=16&&turn%4===2){
     const unseen=order.filter(address=>!misses.has(address));
     if(unseen.length)return unseen[search++%unseen.length];
    }
    return list[poll++%list.length];
   }
   if(now<quietUntil)return null;
   quietUntil=now+30000;probe=1;return order[0];
  },
  // Po rozłączeniu USB nic nie działa, ale znane adresy zostają.
  lost(){for(const address of misses.keys())misses.set(address,2);turn=0;probe=0;quietUntil=0;}
 };
}
const krgPool=createKrgPool();
function krgOrder(preferred){
 const addresses=Array.from({length:16},(_,i)=>(i+1)%16);
 return addresses.includes(preferred)?[preferred,...addresses.filter(n=>n!==preferred)]:addresses;
}
if(typeof module!=='undefined')module.exports={loopRgRows,createKrgPool,krgOrder,stopFrame,frames,interiorText,interiorAddresses,interiorDisplayFrame,krgFrame,krgResponse,krgClock,krgPrint,regionalCarrier,exteriorDirection,exteriorDeparture,exteriorRoute};if(!root.document)return;
const $=id=>document.getElementById('rg'+id),bridge=root.SRGRgUsb;
let lcdState=null,krgPending=null,krgVerified=null,krgReadOnConnect=false,krgReadTimer=null,krgScan=null;
let interiorDepartureKey='',interiorDepartureShownAt=0;

let usbAttempt='',denied='',paused=false,retryAt=0,busUntil=0;
const lastDisplay=new Map(),exteriorCycle={sync:syncDisplay};
const STOP_MS=5000;
let stopWanted=0,stopUntil=0;
function resetDisplay(){
 lastDisplay.clear();interiorDepartureKey='';exteriorCycle.tx=null;
 clearTimeout(exteriorCycle.timer);clearTimeout(exteriorCycle.scrollTimer);
 exteriorCycle.next=null;exteriorCycle.course=null;
}
let connected=false,verified='',saved={},replayToken=0,replayRunning=false,captureRunning=false,rawMode=false,diagToken=0,diagRunning=false,lastStats={};
const log=t=>{$('Log').textContent=($('Log').textContent+'\n'+new Date().toLocaleTimeString()+' '+t).slice(-30000);$('Log').scrollTop=$('Log').scrollHeight;};
function config(){
 const state=root.__srg?.state,carrier=regionalCarrier(state?.course,state?.variant);
 if(!saved.showLineExplicit)$('ShowLine').checked=carrier?false:saved.showLine!==false;
 if(!saved.utf8Explicit)$('Utf8').checked=isEtl($('Profile').value)?false:saved.utf8===true;
 return {profile:$('Profile').value,frame:$('Frame').value,font:$('Font').value,baud:+$('Baud').value,data:+$('Data').value,stop:+$('Stop').value,parity:+$('Parity').value,device:$('Device').value,address:$('Address').value,alsoInterior:$('AlsoInterior').checked,utf8:$('Utf8').checked,interiorCodepage:$('InteriorCodepage').value,exteriorCodepage:$('ExteriorCodepage').value,line:$('Line').value,showLine:$('ShowLine').checked,carrier};
}
function signature({line,showLine,...profile}){return JSON.stringify(profile);}
function guard(fn){return ()=>{try{fn();}catch(e){log('BŁĄD: '+e.message);}};}
function send(c,text){if(!connected||!bridge)throw Error('Najpierw połącz konwerter USB.');if(captureRunning||replayRunning||diagRunning)throw Error('Zakończ diagnostykę przed wysyłaniem na tablicę.');const packets=frames(c,text);
 if(isAutomatic(c.profile))sendDisplayPackets(c,packets);else packets.forEach(h=>bridge.send(h));
 log('Zlecono zapis USB.');}
function sendDisplayPackets(c,packets){
 let batch='',bytes=0;
 for(const hex of packets){
  const size=(hex.length+1)/3;
  if(batch.length+1+hex.length>12000){bridge.send(batch);batch='';}
  batch+=(batch?' ':'')+hex;
  bytes+=size;
 }
 if(batch)bridge.send(batch);
 busUntil=Math.max(busUntil,Date.now())+Math.ceil(bytes*(1+c.data+c.stop+(c.parity?1:0))*1000/c.baud)+25;
}
function sleep(ms){return new Promise(r=>setTimeout(r,ms));}
function captureList(){try{return JSON.parse(localStorage.getItem('srgCapturedExtraLines')||'[]');}catch(e){return [];}}

function renderCaptureList(){
 const box=$('CaptureList');if(!box)return;const list=captureList();box.innerHTML='';
 if(!list.length){box.textContent='Brak zapisanych przechwytów.';return;}
 for(const item of list.slice(0,15)){const d=document.createElement('div');d.style.cssText='padding:6px 0;border-bottom:1px solid #31533d;font-size:14px';d.textContent=(item.label||'BEZ NAZWY')+' · '+(item.bytes||0)+' B · '+(item.rxMode||'?')+' · DTR '+item.dtr+' RTS '+item.rts+' · '+(item.path||item.file||'');box.appendChild(d);}
}
function updateStats(raw){
 let s={};try{s=typeof raw==='string'?JSON.parse(raw):raw||{};}catch(e){}lastStats=s;
 if($('RxBytes'))$('RxBytes').textContent=String(s.bytes??0);
 if($('RxChunks'))$('RxChunks').textContent=String(s.chunks??0);
 if($('RxErrors'))$('RxErrors').textContent=String(s.errors??0);
 if($('RxLast'))$('RxLast').textContent=s.lastRxAt?new Date(s.lastRxAt).toLocaleTimeString():'—';
 if($('RxMode'))$('RxMode').textContent=s.raw?'RAW':'CALLBACK';
 if($('RxPort'))$('RxPort').textContent=s.connected?'OTWARTY':'ZAMKNIĘTY';
 if($('RxCtrl'))$('RxCtrl').textContent='DTR '+(s.dtr?'ON':'OFF')+' / RTS '+(s.rts?'ON':'OFF');
 if($('RxParams'))$('RxParams').textContent=(s.baud||'?')+'/'+(s.dataBits||'?')+'/'+(s.stopBits||'?')+' P'+(s.parity??'?');
 if($('RxCtrlErr'))$('RxCtrlErr').textContent=s.controlError||'—';
 rawMode=!!s.raw;
}
function getStats(){try{return JSON.parse(bridge.rxStats()||'{}');}catch(e){return {};}}
function setDiagRow(text,state){if(!$('DiagNow'))return;$('DiagNow').textContent=text;$('DiagNow').dataset.state=state||'';}
function addResult(text,ok){
 const box=$('DiagResults');if(!box)return;const d=document.createElement('div');d.style.cssText='padding:5px 0;border-bottom:1px solid #294737;font-size:14px';d.textContent=(ok?'✓ ':'– ')+text;box.prepend(d);
}

function buildPlan(){
 const extensive=$('DiagExtensive')?.checked;
 const plan=[];
 const bauds=extensive?[9600,4800,19200,38400]:[9600];
 const pars=extensive?[0,2,1]:[0];
 const stops=extensive?[1,2]:[1];
 const modes=[false,true];
 for(const baud of bauds)for(const parity of pars)for(const stop of stops)for(const raw of modes)for(const dtr of [false,true])for(const rts of [false,true]){
  plan.push({baud,data:8,stop,parity,dtr,rts,raw,purge:true});
 }
 return plan;
}
async function runAutoDiag(){
 if(diagRunning)throw Error('Automatyczna diagnostyka już trwa.');
 if(!bridge||!connected)throw Error('Najpierw połącz USB.');
 diagRunning=true;const token=++diagToken;
 $('DiagAuto').disabled=true;$('DiagStop').disabled=false;$('DiagResults').innerHTML='';
 const plan=buildPlan(), waitMs=Math.max(1200,Math.min(8000,+$('DiagSeconds').value*1000||3000));
 log('AUTO DIAG START · '+plan.length+' kombinacji · '+waitMs+' ms każda');
 for(let i=0;i<plan.length;i++){
  if(token!==diagToken)break;
  const p=plan[i],label=`${i+1}/${plan.length} · ${p.baud}/8/${p.stop} P${p.parity} · DTR ${p.dtr?'ON':'OFF'} · RTS ${p.rts?'ON':'OFF'} · ${p.raw?'RAW':'CALLBACK'}`;
  setDiagRow(label,'testing');bridge.diagnosticConfig(p.baud,p.data,p.stop,p.parity,p.dtr,p.rts,p.raw,p.purge);
  await sleep(650);let before=getStats().bytes||0;
  await sleep(waitMs);let after=getStats().bytes||0;
  const got=after>before;
  addResult(label+' · '+(after-before)+' B',got);
  if(got){
   setDiagRow('ZNALEZIONO ODBIÓR: '+label+' · '+(after-before)+' B','ok');
   log('AUTO DIAG SUKCES: '+label+' · '+(after-before)+' B');
   diagRunning=false;$('DiagAuto').disabled=false;$('DiagStop').disabled=true;
   return;
  }
 }
 if(token===diagToken){setDiagRow('Brak RX we wszystkich sprawdzonych kombinacjach.','fail');log('AUTO DIAG: brak RX w całym planie.');}
 diagRunning=false;$('DiagAuto').disabled=false;$('DiagStop').disabled=true;
}
function stopAutoDiag(){diagToken++;diagRunning=false;if($('DiagAuto'))$('DiagAuto').disabled=false;if($('DiagStop'))$('DiagStop').disabled=true;setDiagRow('Diagnostyka zatrzymana.','');}

function initCapture(){
 const replay=$('Diag');if(!replay||$('Capture'))return;
 const d=document.createElement('details');d.id='rgCapture';d.open=true;d.style.cssText='margin-top:12px;border:1px solid #50745a;padding:10px';
 d.innerHTML='<summary><b>Diagnostyka automatyczna RS-485 — 1.4.73</b></summary>'+
 '<div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin:10px 0">'+
 '<div>PORT<br><b id="rgRxPort">—</b></div><div>TRYB<br><b id="rgRxMode">—</b></div><div>BAJTY RX<br><b id="rgRxBytes">0</b></div>'+
 '<div>PORCJE<br><b id="rgRxChunks">0</b></div><div>BŁĘDY<br><b id="rgRxErrors">0</b></div><div>OSTATNI RX<br><b id="rgRxLast">—</b></div>'+
 '<div>RTS/DTR<br><b id="rgRxCtrl">—</b></div><div>PARAMETRY<br><b id="rgRxParams">—</b></div><div>BŁĄD CTRL<br><b id="rgRxCtrlErr">—</b></div></div>'+
 '<p><b>AUTO:</b> aplikacja sama przechodzi do następnej kombinacji, jeżeli nie widzi żadnych bajtów. Gdy wykryje RX, zatrzymuje się na działającym ustawieniu.</p>'+
 '<div style="display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin:8px 0"><label>Czas testu [s] <input id="rgDiagSeconds" type="number" min="1.2" max="8" step="0.5" value="3" style="width:90px"></label>'+
 '<label><input id="rgDiagExtensive" type="checkbox"> Rozszerzony test: także 4800/19200/38400, parity i 2 stop</label></div>'+
 '<div class="transButtons"><button id="rgDiagAuto" type="button">START AUTO DIAGNOZA</button><button id="rgDiagStop" type="button">STOP DIAGNOZY</button><button id="rgRxRefresh" type="button">ODŚWIEŻ</button></div>'+
 '<p id="rgDiagNow">Gotowe do testu.</p><div id="rgDiagResults" style="max-height:220px;overflow:auto;border-top:1px solid #31533d"></div>'+
 '<hr style="border-color:#31533d;margin:12px 0">'+
 '<div class="transButtons"><button id="rgRawStart" type="button">RĘCZNIE RAW RX</button><button id="rgRawStop" type="button">RĘCZNIE CALLBACK RX</button></div>'+
 '<label>Nazwa / kierunek<input id="rgCaptureName" value="" placeholder="np. DĘBICA" maxlength="120"></label>'+
 '<label>Folder w Pobrane<input id="rgCaptureFolder" value="SRG-Captures" maxlength="60"></label>'+
 '<div class="transButtons"><button id="rgCaptureStart" type="button">START — przechwyć</button><button id="rgCaptureStop" type="button">STOP i zapisz</button></div>'+
 '<p id="rgCaptureStatus">Oryginalny SRG ma być podłączony do magistrali podczas nasłuchu.</p>'+
 '<div><b>Zapisane przechwyty:</b><div id="rgCaptureList"></div></div>';
 replay.parentNode.insertBefore(d,replay);
 try{$('CaptureFolder').value=localStorage.getItem('srgCaptureFolder')||'SRG-Captures';}catch(e){}
 $('CaptureStop').disabled=true;$('DiagStop').disabled=true;
 $('DiagAuto').onclick=()=>runAutoDiag().catch(e=>{stopAutoDiag();log('AUTO DIAG BŁĄD: '+e.message);});
 $('DiagStop').onclick=stopAutoDiag;
 $('RawStart').onclick=guard(()=>bridge.startRawRx());
 $('RawStop').onclick=guard(()=>bridge.stopRawRx());
 $('RxRefresh').onclick=guard(()=>updateStats(bridge.rxStats()));
 $('CaptureStart').onclick=guard(()=>{
  if(!bridge||!connected)throw Error('Najpierw połącz USB.');
  const name=$('CaptureName').value.trim()||$('Text').value.trim()||'BEZ_NAZWY',folder=$('CaptureFolder').value.trim()||'SRG-Captures';
  localStorage.setItem('srgCaptureFolder',folder);captureRunning=true;$('CaptureStart').disabled=true;$('CaptureStop').disabled=false;$('CaptureStatus').textContent='Nasłuch trwa…';
  bridge.startCapture(name,folder);
 });
 $('CaptureStop').onclick=guard(()=>{if(!captureRunning)throw Error('Przechwytywanie nie jest uruchomione.');bridge.stopCapture();});
 renderCaptureList();if(bridge)updateStats(bridge.rxStats());
}
root.rgUsbCaptureSaved=item=>{
 if(item.label==='KRG-6 TEST'){
  $('KrgCapture').textContent='Zapisano TX/RX: '+(item.path||item.file);
  captureRunning=false;
  $('CaptureStart').disabled=false;
  $('CaptureStop').disabled=true;
  return;
 }
 const list=captureList();list.unshift(item);try{localStorage.setItem('srgCapturedExtraLines',JSON.stringify(list.slice(0,50)));}catch(e){}
 captureRunning=false;if($('CaptureStart'))$('CaptureStart').disabled=false;if($('CaptureStop'))$('CaptureStop').disabled=true;if($('CaptureStatus'))$('CaptureStatus').textContent='Zapisano: '+(item.path||item.file);renderCaptureList();
};

function initReplay(){
 const sel=$('ReplaySelect');if(!sel)return;sel.replaceChildren();
 for(const c of(root.SRGRgReplayCaptures||[])){const o=document.createElement('option');o.value=c.id;o.textContent=c.label;sel.appendChild(o);}
 $('ReplayStop').disabled=true;$('ReplayStart').onclick=()=>startReplay().catch(e=>{replayRunning=false;$('ReplayStart').disabled=false;$('ReplayStop').disabled=true;$('ReplayStatus').textContent='BŁĄD: '+e.message;log('REPLAY BŁĄD: '+e.message);});
 $('ReplayStop').onclick=()=>{replayToken++;replayRunning=false;$('ReplayStart').disabled=false;$('ReplayStop').disabled=true;$('ReplayStatus').textContent='Zatrzymano.';};
}
async function startReplay(){
 if(replayRunning)throw Error('Odtwarzanie już trwa.');if(!connected||!bridge)throw Error('Najpierw połącz USB.');if(!$('ReplaySafe').checked)throw Error('Potwierdź odłączenie oryginalnego sterownika.');
 const cap=(root.SRGRgReplayCaptures||[]).find(c=>c.id===$('ReplaySelect').value);if(!cap)throw Error('Brak danych przechwytu.');
 const token=++replayToken;replayRunning=true;$('ReplayStart').disabled=true;$('ReplayStop').disabled=false;
 for(let i=0;i<cap.chunks.length;i++){if(token!==replayToken)return;const[delay,hex]=cap.chunks[i];if(delay)await sleep(delay);if(token!==replayToken)return;bridge.send(hex);}
 if(token!==replayToken)return;replayRunning=false;$('ReplayStart').disabled=false;$('ReplayStop').disabled=true;$('ReplayStatus').textContent='Odtwarzanie zakończone.';
}
root.rgUsbEvent=(type,msg)=>{
 if(type==='connected'){
  krgVerified=null;connected=true;resetDisplay();busUntil=0;
  if(krgReadOnConnect){krgReadOnConnect=false;readKrgFromPanel();}
  else syncDisplay();
 }
 if(type==='attached'||type==='detached'){scan();if(!Array.from($('Device').options).some(o=>o.value===usbAttempt))usbAttempt='';if(!Array.from($('Device').options).some(o=>o.value===denied))denied='';autoConnect();}
 if(type==='permission_denied'){krgReadOnConnect=false;$('KrgStatus').textContent=msg;denied=usbAttempt;usbAttempt='';$('Status').textContent=msg;}
 if(['error','disconnected'].includes(type)){clearTimeout(krgReadTimer);krgReadTimer=null;captureRunning=false;$('KrgStatus').textContent=msg||'USB rozłączone';krgReadOnConnect=false;if(krgScan)endKrgScan(krgScan,'Połączenie USB przerwane.',false);connected=false;if(krgPending)finishKrg('Połączenie USB przerwane.');krgPool.lost();krgVerified=null;usbAttempt='';retryAt=Date.now()+3000;stopAutoDiag();}
 if(type==='capture_started'){captureRunning=true;if($('CaptureStatus'))$('CaptureStatus').textContent=msg;}
 if(type==='capture_saved'){captureRunning=false;if($('CaptureStart'))$('CaptureStart').disabled=false;if($('CaptureStop'))$('CaptureStop').disabled=true;if($('CaptureStatus'))$('CaptureStatus').textContent=msg;}
 if(type==='capture_error')captureRunning=false;
 if(type==='capture_error'&&$('CaptureStatus'))$('CaptureStatus').textContent='BŁĄD: '+msg;
 if(type==='rx'&&krgPending)readKrg(msg);
 if(type==='rx_stats')updateStats(msg);
 if(type==='diag_config')log('DIAG: '+msg);
 if(type==='diag_error')log('DIAG BŁĄD: '+msg);
 if(type==='raw_rx_status')log(msg);
 if(type==='raw_rx_error')log('RAW BŁĄD: '+msg);
 if(['connected','error','disconnected','info'].includes(type))$('Status').textContent=msg;
 log(type.toUpperCase()+': '+msg);
};
function scan(){const old=$('Device').value;$('Device').replaceChildren();if(!bridge){$('Status').textContent='Transport USB dostępny w APK.';return;}for(const d of JSON.parse(bridge.devices())){const o=document.createElement('option');o.value=d.id;o.textContent=d.name+(d.maybeStop?' · możliwy moduł STOP':'');if(d.maybeStop)o.dataset.maybeStop='1';$('Device').appendChild(o);}if([...$('Device').options].some(o=>o.value===old))$('Device').value=old;if(!$('Device').options.length)$('Status').textContent='Nie wykryto obsługiwanego konwertera USB.';}
try{saved=JSON.parse(localStorage.getItem('srgRgUsb')||'{}');}catch(e){}
if(!saved.profile)saved.profile='etl-nul';
// Include both ETLC targets confirmed on the 4000P capture (wire addresses 77 and 7B).
const previousInteriorDefaults=['29','26,27,28,29,30'];
const savedInteriorAddresses=String(saved.address??'29').replace(/\s/g,'');
if(!saved.addressIncludes4000pDefaults&&previousInteriorDefaults.includes(savedInteriorAddresses))saved.address='26,27,28,29,30,116,120';
$('ShowLine').checked=saved.showLine!==false;
$('Utf8').checked=saved.utf8===true;
$('AlsoInterior').checked=!saved.alsoInteriorExplicit||saved.alsoInterior!==false;
$('Auto').checked=saved.auto!==false&&isAutomatic(saved.profile);
for(const key of['profile','frame','font','baud','data','stop','parity','address','interiorCodepage','exteriorCodepage'])if(saved[key]!=null)$(key[0].toUpperCase()+key.slice(1)).value=saved[key];
$('Scan').onclick=guard(()=>{paused=false;denied='';scan();autoConnect();});$('Connect').onclick=guard(()=>{if(!bridge||!$('Device').value)throw Error('Brak konwertera USB.');paused=false;denied='';connected=false;openUsb(config());});
$('Disconnect').onclick=()=>{paused=true;usbAttempt='';stopAutoDiag();replayToken++;replayRunning=false;captureRunning=false;connected=false;if(bridge)bridge.disconnect();};
$('Course').onclick=guard(()=>{const a=root.__srg,c=config();if(!a?.state.variant)throw Error('Wybierz kurs.');const direction=a.finalDirection(a.state.variant);$('Text').value=isEtl(c.profile)?exteriorDirection((a.boardDirection||a.finalDirection)(a.state.variant),c.carrier):direction;$('Line').value=(!c.showLine||a.state.course?.noLine||(a.state.course?.extra&&!a.state.course.showLine))?'':(a.state.variant.line||a.state.course?.line||'1');if($('CaptureName'))$('CaptureName').value=$('Text').value;});
$('Preview').onclick=guard(()=>log('PODGLĄD:\n'+frames(config(),$('Text').value).join('\n')));$('Send').onclick=guard(()=>send(config(),$('Text').value));
function renderProfile(){
 const profile=$('Profile').value,etl=isEtl(profile),interior=isInterior(profile);
 $('AlsoInterior').parentElement.hidden=!etl;
 $('Address').parentElement.hidden=!(interior||etl&&$('AlsoInterior').checked);
 $('Utf8').parentElement.hidden=!isAutomatic(profile);
 $('ExteriorCodepage').parentElement.hidden=!etl;
 for(const id of ['ExteriorRoute','ExteriorCountdown'])if($(id))$(id).parentElement.hidden=!etl;
 if($('RouteTransport'))$('RouteTransport').parentElement.hidden=!etl;
 $('InteriorCodepage').parentElement.hidden=!(interior||etl&&$('AlsoInterior').checked);
 $('Line').parentElement.hidden=!etl;
 $('Line').disabled=!$('ShowLine').checked;
 $('Frame').parentElement.style.display=etl||interior?'none':'';
 $('Font').parentElement.style.display=etl||interior?'none':'';
 $('Send').textContent=etl||interior?'Wyślij na tablicę R&G':profile==='hex'?'Wyślij surowe HEX jeden raz':'Wyślij test na 17 i 18';
}
$('Profile').addEventListener('change',renderProfile);
renderProfile();
for(const id of ['ExteriorRoute','ExteriorCountdown']){
 const input=$(id);
 if(!input)continue;
 input.checked=id==='ExteriorRoute'?saved[id]===true:saved[id]!==false;
 input.onchange=()=>{
  saved={...saved,[id]:input.checked};
  localStorage.setItem('srgRgUsb',JSON.stringify(saved));
  resetDisplay();syncDisplay();
 };
}
if($('RouteTransport')){
 $('RouteTransport').value=saved.routeTransportV2==='direct'?'direct':'etl';
 $('RouteTransport').onchange=()=>{
  saved={...saved,routeTransportV2:$('RouteTransport').value};
  localStorage.setItem('srgRgUsb',JSON.stringify(saved));
  resetDisplay();syncDisplay();
 };
}
$('ShowLine').onchange=()=>{
 saved={...saved,showLine:$('ShowLine').checked,showLineExplicit:true};
 localStorage.setItem('srgRgUsb',JSON.stringify(saved));
 renderProfile();
 resetDisplay();
 syncDisplay();
};
$('AlsoInterior').onchange=()=>{
 saved={...saved,alsoInterior:$('AlsoInterior').checked,alsoInteriorExplicit:true};
 localStorage.setItem('srgRgUsb',JSON.stringify(saved));
 renderProfile();
 resetDisplay();
 syncDisplay();
};
for(const key of ['InteriorCodepage','ExteriorCodepage'])$(key).onchange=()=>{
 const setting=key[0].toLowerCase()+key.slice(1);
 saved={...saved,[setting]:$(key).value};
 localStorage.setItem('srgRgUsb',JSON.stringify(saved));
 resetDisplay();
 syncDisplay();
};
$('Utf8').onchange=()=>{
 saved={...saved,utf8:$('Utf8').checked,utf8Explicit:true};
 localStorage.setItem('srgRgUsb',JSON.stringify(saved));
 resetDisplay();
 syncDisplay();
};
$('Verified').onchange=()=>{verified=$('Verified').checked?signature(config()):'';};
for(const key of['Device','Profile','Frame','Font','Baud','Data','Stop','Parity','Address'])$(key).addEventListener('change',()=>{verified='';$('Verified').checked=false;if(!isAutomatic(config().profile))$('Auto').checked=false;if(['Device','Baud','Data','Stop','Parity'].includes(key)&&connected){connected=false;usbAttempt='';bridge.disconnect();}resetDisplay();});
$('Save').onclick=guard(()=>{
 const c=config();
 if(isInterior(c.profile)||(isEtl(c.profile)&&c.alsoInterior))interiorAddresses(c.address);
 if($('Auto').checked&&!isAutomatic(c.profile)&&(verified!==signature(c)||c.profile==='hex'))throw Error('Własna ramka wymaga potwierdzenia.');
 localStorage.setItem('srgRgUsb',JSON.stringify(saved={...saved,...c,addressIncludes4000pDefaults:true,alsoInteriorExplicit:true,auto:$('Auto').checked}));
 autoConnect();
 syncDisplay();
});
function openUsb(c){
 usbAttempt=c.device;
 bridge.connect(+c.device,c.baud,c.data,c.stop,c.parity);
}
function autoConnect(){
 if(!bridge||paused||!$('Auto').checked||connected||!isAutomatic(config().profile)||Date.now()<retryAt)return;
 // Adapter, który może być modułem STOP, otwiera tylko użytkownik.
 const options=Array.from($('Device').options).filter(o=>!o.dataset.maybeStop);
 if(options.length!==1)return;
 if($('Device').value!==options[0].value)$('Device').value=options[0].value;
 const c=config();
 if(!c.device||c.device===usbAttempt||c.device===denied)return;
 openUsb(c);
}
function syncDisplay(){
 const c=config(),now=Date.now();
 if(!connected||!$('Auto').checked||!isAutomatic(c.profile)||now<busUntil||krgPending||krgScan||krgReadTimer!==null||captureRunning||replayRunning||diagRunning){
  // Zajęta magistrala: naciśnięcie czeka na wolne miejsce, ale nie dłużej niż 5 s.
  if(now<stopWanted)setTimeout(syncDisplay,150);
  else if(connected&&$('Auto').checked&&isEtl(c.profile)&&now<busUntil&&exteriorCycle.routeClock){
   clearTimeout(exteriorCycle.scrollTimer);
   exteriorCycle.scrollTimer=setTimeout(syncDisplay,Math.max(30,busUntil-now+10));
  }
  return;
 }
 const a=root.__srg;
 if(!a)return;
 const interior=isInterior(c.profile)||c.alsoInterior;
 if(now<stopWanted&&interior){stopUntil=now+STOP_MS;setTimeout(syncDisplay,STOP_MS+20);}
 stopWanted=0;
 const course=a.state.course,variant=a.state.variant;
 if((course?.task==='S-66'||/^WIELOPOLE-[1-4]$/.test(course?.task)))c.showLine=!!(!course.noLine&&variant?.line);
 const targets=[];
 if(isEtl(c.profile)){
  const line=c.showLine&&variant&&!course?.noLine&&(!course?.extra||course.showLine)?(variant.line||course?.line||'1'):'';
  const countdown=saved.ExteriorCountdown!==false&&exteriorDeparture(a.state,now,exteriorCycle);
  const normal=variant?exteriorDirection((a.boardDirection||a.finalDirection)(variant),c.carrier):'';
  const clock=exteriorCycle.routeClock||(exteriorCycle.routeClock={});
  if(!course||course!==clock.lastCourse||a.state.routeIndex!==0){
   clock.departed=null;clock.motionSince=null;clock.origin=null;clock.lastCourse=course;
  }
  clock.wakeAt=0;
  const route=saved.ExteriorRoute===true&&variant&&!countdown&&exteriorRoute(a.state,normal,now,{...c,line},clock);
  clearTimeout(exteriorCycle.scrollTimer);
  if(clock.wakeAt)exteriorCycle.scrollTimer=setTimeout(syncDisplay,Math.max(1,clock.wakeAt-now));
  targets.push(['exterior',{...c,line,routeOnly:!!route&&saved.routeTransportV2==='direct',screen:countdown?'departure':route?'route':'direction',alsoInterior:false},countdown||route||normal]);
 }
 if(interior&&now<stopUntil)targets.push(['interior',c,interiorAddresses(c.address).map(stopFrame)]);
 else if(lcdState&&interior){
  const noLine=course?.noLine||(course?.extra&&!course.showLine);
  try{
   const departure=interiorDepartureAt(lcdState,now);
   const key=departure===null?'':JSON.stringify([lcdState.kursId,departure]);
   if(key!==interiorDepartureKey){interiorDepartureKey=key;interiorDepartureShownAt=now;}
   const state=lcdState;
   const packets=interiorAddresses(c.address).map(address=>interiorDisplayFrame(address,state,now,c.showLine&&!noLine,c.utf8,interiorDepartureShownAt,c.interiorCodepage,true));
   targets.push(['interior',c,packets]);
  }catch(error){
   if(lastDisplay.get('interior')?.error!==error.message)log('AUTO: '+error.message);
   lastDisplay.set('interior',{error:error.message});
  }
 }
 const packets=[];
 for(const [target,options,direction] of targets){
  const key=JSON.stringify([options.profile,options.address,options.utf8,options.exteriorCodepage,options.line,options.routeOnly,options.screen,direction]);
  const last=lastDisplay.get(target);
  if(last?.key===key&&!last.error&&(options.screen==='route'||now-last.at<30000))continue;
  try{
   packets.push(...(target==='interior'?direction:frames(options,direction)));
   if(target==='exterior'){
    const tx=exteriorCycle.tx||(exteriorCycle.tx={route:0,direction:0,departure:0});
    tx[options.screen]++;
    tx.mode=options.screen;tx.address=options.routeOnly?'17/18':'7E';tx.at=now;
   }
  }catch(e){if(last?.key!==key||!last.error)log('AUTO: '+e.message);lastDisplay.set(target,{key,error:true,at:now-28000});continue;}
  lastDisplay.set(target,{key,at:now});
 }
 if(packets.length)sendDisplayPackets(c,packets);
}
function finishKrg(message,result=null){
 const done=krgPending.done;
 clearTimeout(krgPending.timer);
 krgPending=null;
 $('KrgStatus').textContent=message;
 done?.(result);
}
function readKrg(hex){
 const bytes=hex.trim().split(/\s+/).map(value=>Number.parseInt(value,16));
 krgPending.rx=(krgPending.rx+String.fromCharCode(...bytes)).slice(-2048);
 for(const match of krgPending.rx.matchAll(/\x02([^\x02\x03]+)\x03/g)){
  const {action,address}=krgPending;
  const result=krgResponse(match[1],action);
  if(result==null)continue;
  if(action==='status'){krgVerified=address;if(!krgPending.done)krgPool.result(address,true);}
  else if(action==='lock'||action==='unlock')root.srgKrgLockChanged?.(action==='lock');
  const messages={lock:'Kasownik potwierdził blokadę.',unlock:'Kasownik potwierdził odblokowanie.',
   clock:'Kasownik potwierdził ustawienie daty i czasu.',print:'Kasownik potwierdził dane wydruku.'};
  finishKrg(action==='status'?'KRG-6 odpowiedział. Kod stanu: '+result:
   messages[action],result);
  return;
 }
 const end=krgPending.rx.lastIndexOf(String.fromCharCode(3));
 if(end>=0)krgPending.rx=krgPending.rx.slice(end+1);
}
function requestKrg(action,address=$('KrgAddress').valueAsNumber,done=null,payload=''){
 const hex=krgFrame(address,action,payload);
 if(!connected||!bridge)throw Error('Najpierw połącz konwerter USB.');
 if(Date.now()<busUntil||krgPending||krgScan&&!done||(captureRunning&&!(krgScan?.recording&&done&&action==='status'))||replayRunning||diagRunning)throw Error('Poczekaj na zakończenie trwającej transmisji.');
 if(action!=='status'&&krgVerified!==address)throw Error('Najpierw odczytaj stan kasownika na tym adresie.');
 if(action==='status')krgVerified=null;
 if(!done)localStorage.setItem('srgKrgAddress',String(address));
 $('KrgStatus').textContent='Czekam na odpowiedź kasownika '+address+'…';
 krgPending={
  action,address,rx:'',done,
  timer:setTimeout(()=>{krgVerified=null;finishKrg('Brak poprawnej odpowiedzi. Sprawdź adres i parametry portu.');},done?1000:2500)
 };
 bridge.send(hex);
}
function endKrgScan(state,message,save=true){
 if(krgScan!==state)return;
 krgScan=null;
 $('KrgCancelScan').disabled=true;
 if(krgPending?.done)finishKrg(message);
 if(save&&state.recording)bridge.stopCapture();
 for(const address of state.found)krgPool.result(address,true);
 krgVerified=state.found[0]??null;
 if(krgVerified!==null){$('KrgAddress').value=krgVerified;localStorage.setItem('srgKrgAddress',String(krgVerified));}
 $('KrgStatus').textContent=message;
}
function scanKrgAddresses(){
 if(krgScan||krgPending)return;
 if(!connected){root.srgOpenKrg();return;}
 if(Date.now()<busUntil||captureRunning||replayRunning||diagRunning){
  $('KrgStatus').textContent='Poczekaj na zakończenie transmisji.';
  return;
 }
 const state={codes:{},order:krgOrder($('KrgAddress').valueAsNumber),found:[],next:0,deadline:Date.now()+5*60000,recording:!bridge.isCapturing()};
 krgScan=state;
 $('KrgCancelScan').disabled=false;
 if(state.recording){$('KrgCapture').textContent='Zapisuję transmisję testową…';bridge.startCapture('KRG-6 TEST','SRG-KRG');}
 const step=()=>{
  if(krgScan!==state)return;
  if(!connected){endKrgScan(state,'Połączenie USB przerwane.',false);return;}
  if(Date.now()>=state.deadline){
   endKrgScan(state,state.found.length?'Wykryte adresy KRG-6: '+state.found.join(', '):'Brak odpowiedzi KRG-6 po pięciu minutach. Sprawdź podłączenie i parametry portu.');
   return;
  }
  if(state.next===16){
   if(state.found.length){
    endKrgScan(state,'Połączono z KRG-6 na adresie '+state.found[0]+'. Adres i stan: '+state.found.map(n=>n+' ['+state.codes[n]+']').join(', '));
    return;
   }
   state.next=0;
  }
  const address=state.order[state.next++];
  try{
   requestKrg('status',address,result=>{
    if(result===null){setTimeout(step,150);return;}
    setTimeout(()=>{
     if(krgScan!==state)return;
     if(Date.now()>=state.deadline){step();return;}
     try{requestKrg('status',address,confirmed=>{
      if(confirmed!==null){
       state.found.push(address);
       state.codes[address]=confirmed;
      }
      setTimeout(step,150);
     });}catch(error){abort(error);}
    },150);
   });
   $('KrgStatus').textContent='Skanowanie KRG-6 '+state.next+'/16 · pozostało '+Math.ceil((state.deadline-Date.now())/1000)+' s · wykryte: '+(state.found.join(', ')||'—');
  }catch(error){abort(error);}
 };
 const abort=error=>endKrgScan(state,error.message);
 step();
}
function readKrgFromPanel(){
 if(krgScan)return;
 const wait=krgPending?100:busUntil-Date.now();
 if(connected&&wait>0){
  if(krgReadTimer!==null)clearTimeout(krgReadTimer);
  krgReadTimer=setTimeout(()=>{krgReadTimer=null;readKrgFromPanel();},wait);
  return;
 }
 scanKrgAddresses();
}
// Ikona kasownika. Bez podłączonego kasownika zmienia się tylko ikona, a z podłączonym decyduje jego odpowiedź.
// Polecenie dostają wszystkie działające kasowniki.
root.srgKrgSetLock=(lock,report=()=>{},tries=15,targets=null,failed=[])=>{
 const address=$('KrgAddress').valueAsNumber;
 if(!connected||!bridge||!Number.isInteger(address)){
  if(targets)report('Połączenie z kasownikami zostało przerwane.');else root.srgKrgLockChanged?.(lock);
  return;
 }
 if(krgBusy()){
  if(tries>0)setTimeout(()=>root.srgKrgSetLock(lock,report,tries-1,targets,failed),200);else report('Magistrala jest zajęta. Spróbuj ponownie.');
  return;
 }
 try{
  if(!targets){
   if(krgPool.alive().length)targets=krgPool.alive();
   else{
    requestKrg('status',address,result=>{
     krgPool.result(address,result!==null);
     if(result===null){root.srgKrgLockChanged?.(lock);return;}
     setTimeout(()=>root.srgKrgSetLock(lock,report,tries-1),150);
    });
    return;
   }
  }
  const [target,...rest]=targets;
  krgVerified=target;
  requestKrg(lock?'lock':'unlock',target,result=>{
   if(result===null)failed=[...failed,target];
   useKrg();
   if(rest.length){setTimeout(()=>root.srgKrgSetLock(lock,report,15,rest,failed),150);return;}
   if(failed.length)report((lock?'Blokady nie potwierdził kasownik: ':'Odblokowania nie potwierdził kasownik: ')+failed.join(', '));
  });
 }catch(error){report(error.message);}
};
function krgBusy(){return krgPending||krgScan||krgReadTimer!==null||captureRunning||replayRunning||diagRunning||Date.now()<busUntil;}
// Ustawia używany kasownik: wybrany przez użytkownika, a gdy milczy, pierwszy działający.
function useKrg(){
 const active=krgPool.active(Number(localStorage.getItem('srgKrgAddress')||1));
 krgVerified=active;
 if(active!==null&&document.activeElement!==$('KrgAddress'))$('KrgAddress').value=active;
 return active;
}
function watchKrg(){
 if(!$('KrgMonitor').checked||!connected||krgBusy())return;
 const now=Date.now(),address=krgPool.next(Number(localStorage.getItem('srgKrgAddress')||1),now);
 if(address===null)return;
 try{
  requestKrg('status',address,result=>{
   const found=krgPool.result(address,result!==null),active=useKrg(),alive=krgPool.alive();
   $('KrgStatus').textContent=alive.length?'Działające kasowniki: '+alive.join(', ')+'. Używany: '+active+'.':
    krgPool.known().length?'Kasownik nie odpowiada. Szukam innego.':'Szukam kasowników na magistrali.';
   // Kasownik znaleziony w czasie kontroli też ma być zablokowany. Odblokowuje zawsze tylko kierowca.
   if(found&&root.srgStatusSource?.read().validatorLocked)setTimeout(()=>root.srgKrgSetLock(true,undefined,15,[address]),150);
  });
 }catch(error){$('KrgStatus').textContent=error.message;}
}
root.srgOpenKrg=()=>{
 if(!bridge){$('KrgStatus').textContent='Połączenie USB dostępne w aplikacji Android.';return;}
 if(connected){readKrgFromPanel();return;}
 scan();
 if($('Device').options.length!==1){
  $('KrgStatus').textContent=$('Device').options.length?'Wybierz konwerter przed odczytem stanu.':'Podłącz konwerter USB–RS-485.';
  krgReadOnConnect=$('Device').options.length>0;
  return;
 }
 const c=config();
 krgReadOnConnect=true;
 $('KrgStatus').textContent='Łączenie z konwerterem…';
 if(c.device!==usbAttempt){paused=false;denied='';openUsb(c);}
};
$('KrgAddress').value=localStorage.getItem('srgKrgAddress')||'1';
$('KrgScan').onclick=readKrgFromPanel;
function manualKrg(action,payload=''){
 const address=$('KrgAddress').valueAsNumber,status=$('KrgStatus');
 if(krgScan||krgReadTimer!==null){status.textContent='Trwa odczyt. Poczekaj lub przerwij skanowanie.';return;}
 const run=()=>{
  krgReadTimer=null;
  if($('KrgAddress').valueAsNumber!==address){status.textContent='Adres zmieniony. Ponów polecenie.';return;}
  if(connected&&(krgPending||Date.now()<busUntil)){
   status.textContent='Czekam na wolną magistralę RS-485…';
   krgReadTimer=setTimeout(run,100);return;
  }
  try{requestKrg(action,address,null,payload);}catch(e){status.textContent=e.message;}
 };
 run();
}
$('KrgCancelScan').onclick=()=>{if(krgScan)endKrgScan(krgScan,'Przerwano szukanie KRG-6.');};
const printPattern=$('KrgPrintPattern');
printPattern.value=localStorage.getItem('srgKrgPrintPattern')||printPattern.value;
printPattern.onchange=()=>localStorage.setItem('srgKrgPrintPattern',printPattern.value);
function printPreview(){
 const app=root.__srg?.state,stop=app?.variant?.stops?.[app.routeIndex];
 return krgPrint(printPattern.value,new Date(),{stop:stop?.sourceStopId??stop?.id,
  vehicle:JSON.parse(root.SRGFleetNative?.config()||'{}').number||root.document.getElementById('railVehicleNo')?.textContent.match(/\d+/)?.[0],
  line:app?.variant?.line});
}
for(const [id,action] of [
 ['KrgPrintPreview',()=>{$('KrgStatus').textContent='Wydruk: '+printPreview();}],
 ['KrgPrintSend',()=>manualKrg('print',printPreview())],
 ['KrgClock',()=>manualKrg('clock',krgClock(new Date()))]
]) $(id).onclick=()=>{try{action();}catch(error){$('KrgStatus').textContent=error.message;}};
for(const [button,action] of [['KrgRead','status'],['KrgLock','lock'],['KrgUnlock','unlock']]){
 $(button).onclick=()=>{try{manualKrg(action);}catch(e){$('KrgStatus').textContent=e.message;}};
}
// Duży STOP na tablicach wewnętrznych; zewnętrzna zachowuje kierunek.
// Tylko urządzenia, które użytkownik włączył, liczą się do ikony modułów.
// Kasownik liczy się dopiero po znalezieniu; wystarczy, że działa jeden.
root.srgHardwareReport=()=>{
 const r=JSON.parse(bridge?.rxStats?.()||'{}');
 return {connected:r.connected,baud:r.baud,rx:r.bytes,errors:r.errors,lastRx:r.lastRxAt,auto:$('Auto').checked,
  exteriorTx:exteriorCycle.tx,profile:config().profile,addresses:String(config().address||'').slice(0,60),monitor:$('KrgMonitor').checked,krg:krgPool.alive().join(', '),
  locked:root.srgStatusSource?.read()?.validatorLocked};
};
root.srgRgModules=()=>[...($('Auto').checked?[connected]:[]),...($('KrgMonitor').checked&&krgPool.known().length?[krgPool.alive().length>0]:[])];
root.srgRgShowStop=()=>{stopWanted=Date.now()+STOP_MS;syncDisplay();};
root.srgRgLcdState=state=>{lcdState=state;if(isInterior(config().profile)||config().alsoInterior)syncDisplay();};
initCapture();initReplay();
root.addEventListener('srg-course-selected',e=>{
 if(!$('Auto').checked||e.detail.source==='omsi')return;
 const c=config();
 if(isAutomatic(c.profile)){syncDisplay();return;}
 try{
  if(c.profile==='hex'||verified!==signature(c))throw Error('Profil niepotwierdzony.');
  send(c,c.showLine&&root.SRGExternalText?root.SRGExternalText(e.detail):e.detail.direction);
 }catch(err){log('AUTO: '+err.message);}
});
scan();
autoConnect();
// Pytania o stan nie zmieniają niczego w kasowniku. Aplikacja nigdy sama nie odblokowuje.
$('KrgMonitor').checked=localStorage.getItem('srgKrgWatch')!=='0';
$('KrgMonitor').onchange=()=>localStorage.setItem('srgKrgWatch',$('KrgMonitor').checked?'1':'0');
if(bridge)setInterval(watchKrg,3000);
if(bridge)setInterval(()=>{if(!connected&&!usbAttempt)scan();autoConnect();syncDisplay();},2000);
})(typeof window==='undefined'?globalThis:window);
