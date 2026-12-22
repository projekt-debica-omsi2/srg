const fs=require('fs'),html=fs.readFileSync('app/src/main/assets/index.html','utf8'),win={};
const lib=html.split('<script>').find(x=>x.includes('root.RJParser=')).split('</script>')[0];
new Function('window',lib)(win);
new Function('window',fs.readFileSync('app/src/main/assets/bundled-rj.js','utf8'))(win);
const r=win.RJParser.parse(Uint8Array.from(Buffer.from(win.SRGBundledRJ.base64,'base64')));
const cp=require("child_process"),assert=require("node:assert/strict");
const trip=require('../app/src/main/assets/kursowki_godziny_z_fotografii.json').kursy['S-27:6'];
const variant=r.variants[trip.wariant_RJ];
const stops=trip.przystanki_z_ekranu.map((x,i)=>{
 assert.equal(x.kolejnosc,i+1);
 return {time:x.godzina,name:x.nazwa_w_RJ||x.skrot_oryginalny,short:!x.nazwa_w_RJ};
});
assert.equal(stops.length,32);
assert.equal(stops[0].time,'14:20');
assert.equal(stops.at(-1).time,'15:45');
const course={},s={variant,course,routeIndex:1,rgArrival:{course,index:1,at:0}};
const data=[];
for(const ver of ['1.6.1','1.6.2','1.6.3']){
 const code=cp.execFileSync('python',['-c','import zipfile,sys;sys.stdout.buffer.write(zipfile.ZipFile(sys.argv[1]).read("assets/rg-usb.js"))','../wydania/998/SRGMobile-'+ver+'-pilot-testgps.apk'],{encoding:'utf8'});
 const m={};new Function('module','window',code)(m,win);
 const opt={profile:'etl-nul',line:'',utf8:false},clock={},events=[];
 for(let t=0;t<270000;t+=300){
 const text=m.exports.exteriorRoute(s,'DĘBICA',t,opt,clock)||'DĘBICA';
 if(text===events.at(-1)?.text)continue;
 const fields={};
 for(const pkt of m.exports.frames(opt,text)){
 const b=Buffer.from(pkt.replaceAll(' ',''),'hex');
 if(b.subarray(2,4).toString()!=='7E')continue;
 const a=b.subarray(6,-3);assert.equal(a.length,parseInt(b.subarray(4,6).toString(),16));
 fields[a.subarray(0,a.indexOf(0)).toString()]=Array.from(a.subarray(a.indexOf(0)+1,-1),n=>'ĄĆĘŁŃÓŚŹŻ'[ [164,143,168,157,227,224,151,141,189].indexOf(n)]||String.fromCharCode(n)).join('');
 }
 events.push({t,text,a:fields.KierL1||fields.Kier,b:fields.KierL2||''});
 if(!fields.KierL2)break;
 }
 console.log(ver,events.length,events[0].b.slice(0,100));
 data.push({ver,events});
}
const tpl=fs.readFileSync('tools/etl-preview.html','utf8');
fs.writeFileSync('../wydania/998/Tablice-998.html',tpl.replace('/*DATA*/',JSON.stringify({data,stops})));