const {chromium}=require('playwright'),assert=require('node:assert/strict'),fs=require('fs');
(async()=>{const b=await chromium.launch({channel:'msedge',headless:true});try{
const p=await b.newPage();
p.on('pageerror',e=>console.log(e.message));
p.on('dialog',d=>d.accept());
await p.route('**/*',r=>r.abort());
await p.addInitScript(()=>{
 window.sent=[];window.tracks=[];
 window.SRGFleetNative={config:()=>JSON.stringify({number:'123',enabled:true}),dutyCameraOn:()=>!!window.onDuty,startDutyCamera:()=>window.onDuty=true,stopDutyCamera:()=>window.onDuty=false,localCameraView:v=>window.localView=v,localCameraRequest:()=>window.wanted||0,cameraReady:()=>true,cameraFrame:(n,data)=>sent.push(n),publish:()=>{},hardware:()=>{}};
 const devices=[1,2].map(n=>({deviceId:String(n),kind:'videoinput',label:'test'+n}));
 navigator.mediaDevices.enumerateDevices=async()=>devices;
 navigator.mediaDevices.getUserMedia=async opts=>{
 const c=document.createElement('canvas');c.width=320;c.height=240;
 const ctx=c.getContext('2d');const id=opts.video.deviceId?.exact||'1';
 const draw=()=>{ctx.fillStyle=id==='1'?'blue':'green';ctx.fillRect(0,0,320,240);};
 draw();const stream=c.captureStream(5);setInterval(draw,200);
 const t=stream.getVideoTracks()[0];t.getSettings=()=>({deviceId:id});tracks.push(t);return stream;
 };
});
await p.unroute('**/*');await p.route(/^https?:/,r=>r.abort());
await p.goto(require('url').pathToFileURL(require('path').resolve('app/src/main/assets/index.html')).href);
await p.evaluate(()=>{window.__srg.go('fleetSettings');document.querySelector('#fleetCameraDuty').click()});
assert.deepEqual(await p.evaluate(()=>[onDuty,tracks.length]),[true,0]);
await p.evaluate(()=>window.__srg.go('cameras'));
await p.waitForFunction(()=>window.localView&&tracks.some(t=>t.readyState==='live'),null,{timeout:5000});
await p.evaluate(()=>window.wanted=1);
await p.waitForFunction(()=>sent.includes(1),null,{timeout:5000});
await p.evaluate(()=>window.wanted=2);
await p.waitForFunction(()=>sent.includes(2),null,{timeout:5000});
await p.evaluate(()=>{window.__srg.go('fleetSettings');document.querySelector('#fleetCameraDuty').click()});
assert.deepEqual(await p.evaluate(()=>[onDuty,localView,tracks.every(t=>t.readyState==='ended')]),[false,false,true]);
console.log("Camera duty OK");
}finally{await b.close()}})();
