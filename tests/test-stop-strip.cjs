'use strict';
// node tests/test-stop-strip.cjs (Playwright + Edge)
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {chromium}=require('playwright');
const assets=path.resolve(__dirname,'../app/src/main/assets');
const course={
 kursAktywny:true,kursId:'s27',aktualnyIndeks:0,linia:'1',kierunek:'Rzeszów',
 przystanki:[{nazwa:'Dębica'},{nazwa:'Rzeszów'}],aktualny:{nazwa:'Dębica'},
 przesiadka:{stop:'Dębica',rows:[{carrier:'1',direction:'Kępa',time:'10:15'}]}
};
const on={fresh:true,requested:true},off={fresh:true,requested:false};
function screen(type,stopRequest=on){
 return {...course,lcdConfig:{steps:[{type,seconds:120}]},stopRequest};
}
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true,args:['--disable-gpu','--no-first-run']});
 try{
  const page=await browser.newPage({viewport:{width:960,height:540}});
  page.setDefaultTimeout(5000);
  const errors=[];
  page.on('pageerror',err=>errors.push(err.message));
  let state=screen('advert',off),stall=false;
  await page.route('**/*',route=>{
   const f=new URL(route.request().url()).pathname;
   if(f==='/api/state')return stall?undefined:route.fulfill({json:state});
   if(f==='/api/reklamy')return route.fulfill({json:[]});
   if(/^\/[\w.-]+$/.test(f)&&fs.existsSync(path.join(assets,f)))return route.fulfill({path:path.join(assets,f)});
   return route.abort();
  });
  const box=id=>page.locator(id).boundingBox();
  async function checkStrip(){
   await page.waitForSelector('#stopRequest');
   assert.deepEqual(await box('#stopRequest'),await box('#info'));
   assert.equal(await page.locator('#info .panel:visible').count(),0);
   const layout=await page.locator('#stopRequest').evaluate(e=>{
    const b=e.getBoundingClientRect();
    return {limits:[e.scrollWidth,e.clientWidth,e.scrollHeight,e.clientHeight],targets:[1,b.width/2,b.width-1].map(x=>document.elementFromPoint(x,b.top+b.height/2)?.id)};
   });
   assert.deepEqual(layout.targets,['stopRequest','stopRequest','stopRequest']);
   const [w,cw,h,ch]=layout.limits;
   assert.ok(w<=cw&&h<=ch,JSON.stringify(layout));
  }
  await page.goto('http://localhost/lcd.html');
  await page.waitForSelector('#adMedia .greeting-ad');
  await page.waitForSelector('#stopPanel');
  const ad=await page.locator('.greeting-ad').elementHandle(),before=await box('#ad');
  assert.equal(await page.locator('#stopRequest').isVisible(),false);
  state=screen('advert');
  await checkStrip();
  if(process.env.SRG_STOP_PREVIEW)await page.screenshot({path:process.env.SRG_STOP_PREVIEW});
  state=screen('advert',off);
  await page.waitForSelector('#stopPanel');
  assert.equal(await page.locator('#stopLabel').innerText(),'REKLAMA:');
  assert.ok(await ad.evaluate(e=>e.isConnected));
  assert.deepEqual(await box('#ad'),before);
  // Wideo ma zachować ten sam odtwarzacz i pozycję podczas zmiany nagłówka.
  await page.evaluate(async()=>{
   const video=document.createElement('video');
   video.className='aditem';
   document.querySelector('#adMedia').replaceChildren(video);
   window.adBefore=video;
   const canvas=document.createElement('canvas'),ctx=canvas.getContext('2d');
   video.srcObject=canvas.captureStream(20);
   video.muted=true;
   window.frameTimer=setInterval(()=>ctx.fillRect(0,0,20,20),50);
   await video.play();
  });
  async function preview(next){
   state=next;
   await page.evaluate(data=>window.SRGLcdPreview.setState(data),next);
  }
  for(const [width,height] of [[1280,720],[1024,300],[800,600],[1920,1080],[480,800]]){
   await page.setViewportSize({width,height});
   for(const [type,panel] of [['route','route'],['clock','clock'],['namedays','stop'],['advert','stop'],['transfers','clock']]){
    await preview(screen(type));
    await checkStrip();
    if(type==='transfers')assert.ok(await page.locator('#transferDraft').isVisible());
    else assert.ok(await page.locator('#adMedia video').isVisible());
    await preview(screen(type,off));
    assert.ok(await page.locator('#'+panel+'Panel').isVisible(),type);
   }
  }
  await page.waitForFunction(()=>window.adBefore.currentTime>0);
  assert.ok(await page.evaluate(()=>{
   clearInterval(window.frameTimer);
   return !window.adBefore.paused&&window.adBefore===document.querySelector('#adMedia video');
  }));
  await preview({...screen('clock'),lcdManual:{type:'current',name:'Dębica',index:0,expiresAt:Date.now()+60000,id:1}});
  await checkStrip();
  await preview({...state,stopRequest:{fresh:false,requested:true}});
  assert.ok(await page.locator('#stopPanel').isVisible());
  await preview({kursAktywny:false,stopRequest:on});
  await checkStrip();
  stall=true;
  await page.waitForSelector('#clockPanel');
  stall=false;
  await checkStrip();
  await preview({kursAktywny:false});
  assert.ok(await page.locator('#clockPanel').isVisible());
  assert.deepEqual(errors,[]);
  console.log('OK: STOP, reklama, zmiana ekranu, przesiadki, odwołanie, utrata i powrót łączności');
 }finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1});
