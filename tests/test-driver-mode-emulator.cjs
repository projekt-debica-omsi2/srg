// Explicit emulator-only integration test. Never targets a connected physical tablet.
const {execFileSync}=require('node:child_process'),assert=require('node:assert/strict');
const path=require('node:path'),os=require('node:os');
const adb=process.env.ADB||path.join(process.env.ANDROID_HOME||path.join(os.homedir(),'AppData','Local','Android','Sdk'),'platform-tools',process.platform==='win32'?'adb.exe':'adb');
const pkg='pl.srgmobile.classic.lcd23',run=(...args)=>execFileSync(adb,['-s','emulator-5554',...args],{encoding:'utf8',timeout:15000}).trim();
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function evaluate(expression){
 const pid=run('shell','pidof',pkg);run('forward','tcp:19224','localabstract:webview_devtools_remote_'+pid);
 const [target]=await (await fetch('http://127.0.0.1:19224/json')).json();assert(target);
 return await new Promise((resolve,reject)=>{
  const ws=new WebSocket(target.webSocketDebuggerUrl),timer=setTimeout(()=>{ws.close();reject(Error('CDP timeout'))},5000);
  ws.onerror=reject;ws.onopen=()=>ws.send(JSON.stringify({id:1,method:'Runtime.evaluate',params:{expression,returnByValue:true}}));
  ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id!==1)return;clearTimeout(timer);ws.close();if(m.error||m.result.exceptionDetails)reject(Error(JSON.stringify(m)));else resolve(m.result.result.value);};
 });
}
const state=async()=>JSON.parse(await evaluate('SRGDriverMode.state()'));
async function waitZen(expected){for(let i=0;i<30;i++){if(run('shell','settings','get','global','zen_mode')===String(expected))return;await sleep(200);}throw Error('zen_mode != '+expected+'; '+JSON.stringify(await state()));}
(async()=>{
 assert.equal(run('shell','settings','get','global','zen_mode'),'0','Test requires initially inactive DND');
 await evaluate('SRGDriverMode.configure(true,true)');await waitZen(1);
 assert((await state()).quietActive);console.log('PASS foreground enables app-owned DND');
 run('shell','input','keyevent','3');await waitZen(0);console.log('PASS Home deactivates SRG DND');
 run('shell','monkey','-p',pkg,'-c','android.intent.category.LAUNCHER','1');await waitZen(1);
 assert((await state()).enabled);console.log('PASS reopening restores configured driver mode');
 await evaluate('SRGDriverMode.configure(false,true)');await waitZen(0);console.log('PASS disabling mode restores normal notifications');
 run('shell','cmd','notification','disallow_dnd',pkg);await evaluate('SRGDriverMode.configure(true,true)');await sleep(500);
 assert(!(await state()).quietActive);assert(!(await state()).permission);await waitZen(0);
 await evaluate('SRGDriverMode.configure(false,true)');console.log('PASS missing permission leaves DND unchanged');
 run('shell','cmd','notification','allow_dnd',pkg);
 run('shell','cmd','notification','set_dnd','alarms');
 await evaluate('SRGDriverMode.configure(true,true)');await sleep(600);
 await evaluate('SRGDriverMode.configure(false,true)');await waitZen(3);
 console.log('PASS disabling SRG preserves pre-existing user DND');
 run('shell','cmd','notification','set_dnd','off');
 run('shell','cmd','notification','disallow_dnd',pkg);await waitZen(0);
})().catch(e=>{console.error(e);process.exitCode=1;});
