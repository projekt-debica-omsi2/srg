window.FleetRJ=(()=>{
 let key='',visible,restoring=true;
 function merge(base,events,vehicle,active){
   const match=e=>e.vehicles.includes('*')||e.vehicles.includes(String(Number(vehicle)));
   const assigned=new Set(),hidden=new Set();
   for(const e of events)if(match(e)){
     if(e.hidden===true)hidden.add(e.id);
     else if(e.hidden===false)hidden.delete(e.id);
     else if(!e.trip)assigned.add(e.id);
   }
   const all=new Map(base.map(d=>[d.id,{...d,trips:d.trips.slice()}]));
   for(const e of events)if(e.trip&&(match(e)||assigned.has(e.id))){
     if(!all.has(e.id))all.set(e.id,{id:e.id,label:e.id,trips:[]});
     const d=all.get(e.id);
     if(!d.trips.some(t=>t.tripNo===e.trip.tripNo))d.trips.push({...e.trip,direction:e.trip.to});
   }
   return [...all.values()].filter(d=>active===true||d.id===active||!hidden.has(d.id));
 }
 const api=window.SRGTimetables;
 function list(base,v,current){
   if(!api?.rjVersion)return base;
   const k=[v,api.rjVersion(),restoring,current].join('|');
   if(k!==key){
     try{visible=merge(base,JSON.parse(api.rjData()),v,restoring||current);key=k}
     catch(err){console.error(err);return base}
   }
   return visible;
 }
 function init(){
   restoring=false;
   const box=document.getElementById('rjChoose')?.parentElement;
   if(!box||!api?.rjVersion)return;
   function add(parent,tag,text){
     const x=document.createElement(tag);x.textContent=text;parent.appendChild(x);return x;
   }
   const b=add(box,'button','');b.className='bigAction';
   function status(){b.textContent='Sprawdź kursówki • '+api.rjStatus()+' #'+api.rjVersion()}
   b.onclick=()=>{api.rjRefresh();setTimeout(status,500)};status();
   setInterval(()=>{if(b.offsetWidth)status()},5000);
   const open=add(box,'button','Baza przystanków GPS');open.className='bigAction';
   open.onclick=()=>{
     if(window.BDOT)return show();
     const s=document.createElement('script');s.src='bdot-stops.js';s.onload=show;document.head.appendChild(s)
   };
   function show(){
     const p=add(document.body,'div','');
     p.style.cssText='position:fixed;inset:4%;z-index:2147483647;background:#142327;color:white;padding:14px;overflow:auto';
     add(p,'button','Zamknij').onclick=()=>p.remove();
     const area=add(p,'select','');
     for(const [id,n] of Object.entries({'':'Wszystkie','1803':'Dębicki','1815':'Ropczycko-sędziszowski','1216':'Tarnowski','1263':'Tarnów'}))add(area,'option',n).value=id;
     const q=add(p,'input','');q.placeholder='Nazwa lub ID';
     const out=add(p,'div','');
     const norm=x=>x.toLowerCase().replace(/ł/g,'l').normalize('NFD').replace(/[\u0300-\u036f]/g,'');
     function render(){
       const needle=norm(q.value);
       const rows=window.BDOT.filter(([id,t,n])=>(!area.value||area.value===t)&&norm(n+' '+id).includes(needle));
       out.textContent='GUGiK BDOT10k • '+rows.length;
       let i=0;
       function more(){
         for(const [id,t,n,y,x] of rows.slice(i,i+50))add(out,'p',(n||id)+' • '+y+', '+x);
         i+=50;if(i<rows.length){const b=add(out,'button','Więcej');b.onclick=()=>{b.remove();more()}}
       }more()
     }
     q.oninput=area.onchange=render;render()
   }
 }
 return {list,merge,init}
})();
