(()=>{'use strict';
const native=window.SRGBattery;if(!native)return;
const icons=new Map();
const style=document.createElement('style');style.textContent='.srgClockGroup{display:inline-flex;align-items:center;justify-content:flex-end;gap:12px;margin-left:auto;flex-shrink:0;white-space:nowrap}.srgBattery{display:inline-flex;align-items:center;gap:5px;font:700 16px Arial;vertical-align:middle}.srgBatteryIcon{display:inline-block;position:relative;width:24px;height:14px;border:2px solid currentColor;border-radius:3px;box-sizing:border-box}.srgBatteryIcon:after{content:"";position:absolute;right:-5px;top:3px;width:3px;height:5px;background:currentColor}.srgBatteryFill{position:absolute;left:2px;top:2px;bottom:2px;width:calc(16px * var(--battery-level));background:#9ce5b5}.srgBattery.low .srgBatteryFill{background:#ff8b79}.srgBatteryPercent{margin-left:3px}html[data-device="phone"] .srgClockGroup{gap:7px}html[data-device="phone"] .srgBattery{font-size:12px;gap:3px}';document.head.append(style);
function render(){
 let b;try{b=JSON.parse(native.state());}catch(e){b=null;}
 const valid=b?.present===true&&Number.isFinite(b.level)&&b.level>=0&&b.level<=100;
 for(const [clock,icon] of icons)if(!clock.isConnected){icon.parentElement?.remove();icons.delete(clock);}
 for(const clock of document.querySelectorAll('.clock')){
  let icon=icons.get(clock);
  if(!valid){if(icon){const group=icon.parentElement;group.before(clock);group.remove();icons.delete(clock);}continue;}
  if(!icon){const group=document.createElement('span');group.className='srgClockGroup';icon=document.createElement('span');icon.className='srgBattery';icon.setAttribute('role','img');
   icon.innerHTML='<span class="srgBatteryIcon" aria-hidden="true"><span class="srgBatteryFill"></span></span><span class="srgBatteryPercent" aria-hidden="true"></span>';
   clock.before(group);group.append(icon,clock);icons.set(clock,icon);}
  const level=Math.round(b.level),status=b.charging?'ładowanie':b.plugged?'podłączono zasilanie':'zasilanie z baterii';
  icon.style.setProperty('--battery-level',String(level/100));icon.classList.toggle('low',level<15&&!b.charging);
  icon.querySelector('.srgBatteryPercent').textContent=level+'%'+(b.charging?' ⚡':'');icon.setAttribute('aria-label','Bateria '+level+'%, '+status);icon.title='Bateria '+level+'% — '+status;
 }
}
render();window.addEventListener('srg-battery',render);window.addEventListener('focus',render);document.addEventListener('visibilitychange',()=>{if(!document.hidden)render();});
setInterval(()=>{if(!document.hidden)render();},60000);
})();
