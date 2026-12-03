const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const nodes=new Map();
function node(id){if(!nodes.has(id))nodes.set(id,{textContent:'',value:'',checked:false,querySelector(){return this},prepend(){},append(){}});return nodes.get(id)}
const sent=[],timers=[];
const state={course:{task:'S-24',tripNo:2,startTime:'12:20'},variant:{stops:[{name:'Dębica',lat:50,lon:21.4}]},routeIndex:0};
const native={config:()=>JSON.stringify({enabled:true,number:'777',display:'',server:'http://matixi.pl:8790'}),setStopMode(){},publish:s=>sent.push(JSON.parse(s))};
let brokenTime=false;
const api={state,getAutoGpsEnabled:()=>true,plannedTimeInfo:()=>{if(brokenTime)throw Error('Missing local timetable');return {time:'12:20'}},setVehicleNumber(){}};
const events={};const window={__srg:api,SRGFleetNative:native,addEventListener:(name,f)=>events[name]=f};node('courseDest').textContent='Rzeszów';node('courseDelay').textContent='-02:00';
vm.runInNewContext(fs.readFileSync('app/src/main/assets/fleet-client.js','utf8'),{window,document:{getElementById:node,createElement:()=>node(Symbol()),querySelector:()=>node('content'),head:node('head')},setInterval:f=>timers.push(f),localStorage:{setItem(){},removeItem(){}},Date,Event:class{}});
events['srg-course-selected']();assert.equal(sent.length,2,'Course selection publishes immediately');
assert.equal(sent[0].duty,'S-24','Publish active course immediately, without waiting for interval');
state.course={task:'S-27',tripNo:5};brokenTime=true;
window.srgFleetSendNow();
assert.equal(sent.at(-1).duty,'S-27','Native pull sees current course with interval timers stopped');
assert.equal(sent.at(-1).route.length,1,'Missing stop time cannot suppress the course');
state.course=null;state.variant=null;
window.srgFleetSendNow();assert.equal(sent.at(-1).duty,null);assert.equal(sent.at(-1).direction,'Bez kursu');
console.log('PASS immediate snapshot, native forced pull, incomplete timetable, explicit course end');
