const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
const html=fs.readFileSync('app/src/main/assets/index.html','utf8');
const helper=html.match(/function correctedStopStreet\([^\n]+/)[0];
const lcd=fs.readFileSync('app/src/main/assets/app.js','utf8');
const route=lcd.match(/function routeText\([^\n]+/)[0];
const ctx={};vm.createContext(ctx);vm.runInContext(helper+'\n'+route,ctx);
for(const name of ['PLAC GRYFITÓW','DĘBICA RZESZOWSKA PLAC GRYFITÓW','Plac Gryfitow'])
 assert.equal(ctx.correctedStopStreet(name,'GŁOWACKIEGO'),'RZESZOWSKA');
const stops=[{nazwa:'TECHNIKUM',ulica:'RZESZOWSKA'},
 {nazwa:'PLAC GRYFITÓW',ulica:ctx.correctedStopStreet('PLAC GRYFITÓW','GŁOWACKIEGO')},
 {nazwa:'DWORZEC',ulica:'GŁOWACKIEGO'}];
assert.equal(ctx.routeText(stops),'RZESZOWSKA  –  GŁOWACKIEGO');
assert.equal(ctx.routeText(stops.slice(1)),'RZESZOWSKA  –  GŁOWACKIEGO');
assert.equal(ctx.routeText(stops.slice(2)),'GŁOWACKIEGO');
assert.equal(ctx.correctedStopStreet('DWORZEC','GŁOWACKIEGO'),'GŁOWACKIEGO');
assert(html.includes('ulica:window.RJParser.correctedStopStreet(x.name,x.street)'));
console.log('PASS Gryfit: Rzeszowska remains through Gryfit, only Glowackiego after departure');
