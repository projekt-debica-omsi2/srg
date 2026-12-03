const fs=require('node:fs'),assert=require('node:assert/strict');
const {chromium}=require(process.env.SRG_PLAYWRIGHT_MODULE||'playwright');
(async()=>{const browser=await chromium.launch({channel:'msedge',headless:true});try{
 const page=await browser.newPage({viewport:{width:320,height:480}});
 const phone=fs.readFileSync('app/src/main/assets/phone-layout.css','utf8');
 await page.setContent('<style>body{margin:0}.top{display:flex;justify-content:space-between;align-items:center}.clock{white-space:nowrap}</style><style>'+phone+'</style><div class="top"><span>Linia / Kierunek:</span><span class="clock">12:34:56</span></div>');
 await page.evaluate(()=>{document.documentElement.dataset.device='phone';window.reading={present:true,level:75,charging:false,plugged:false};window.SRGBattery={state:()=>JSON.stringify(window.reading)};});
 await page.addScriptTag({content:fs.readFileSync('app/src/main/assets/battery-status.js','utf8')});
 assert.equal(await page.locator('.srgBatteryPercent').innerText(),'75%');
 assert.equal(await page.locator('.srgClockGroup .clock').innerText(),'12:34:56');
 await page.evaluate(()=>{reading.level=12;reading.charging=true;dispatchEvent(new Event('srg-battery'));});
 assert.equal(await page.locator('.srgBatteryPercent').innerText(),'12% ⚡');
 assert(!(await page.locator('.srgBattery').getAttribute('class')).includes('low'));
 await page.evaluate(()=>{reading.charging=false;dispatchEvent(new Event('srg-battery'));});assert(await page.locator('.srgBattery').evaluate(x=>x.classList.contains('low')));
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=320));
 await page.evaluate(()=>{reading.present=false;dispatchEvent(new Event('srg-battery'));});assert.equal(await page.locator('.srgBattery').count(),0);assert.equal(await page.locator('.clock').innerText(),'12:34:56');
 await page.evaluate(()=>{reading.present=true;dispatchEvent(new Event('srg-battery'));dispatchEvent(new Event('srg-battery'));});assert.equal(await page.locator('.srgBattery').count(),1);
 console.log('PASS battery percentage, charging, low battery, hidden when absent, narrow layout and no duplicate badges');
}finally{await browser.close()}})().catch(e=>{console.error(e);process.exit(1)});
