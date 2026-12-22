(function(root){
'use strict';
function parseHHMM(value){
 const m=/^([01]\d|2[0-3]):([0-5]\d)$/.exec(String(value||''));
 return m?Number(m[1])*60+Number(m[2]):null;
}
function formatClockMinute(mins){
 const m=((Math.round(mins)%1440)+1440)%1440;
 return String(Math.floor(m/60)).padStart(2,'0')+':'+String(m%60).padStart(2,'0');
}
function calculate({now=new Date(),plannedTime,startTime,courseDepartureAt}={}){
 const planned=parseHHMM(plannedTime),start=parseHHMM(startTime);
 if(planned===null||start===null||!Number.isFinite(courseDepartureAt)){
  return {kind:'unknown',text:'—',label:'BRAK GODZINY',title:'Nie ma wiarygodnej godziny tego przystanku.'};
 }
 // Używamy dnia startu wybranego kursu, a nie domyślnej daty tabletu.
 // Przystanek po północy należy do następnego dnia tego samego kursu.
 let offset=planned-start;if(offset<0)offset+=1440;
 const plannedAt=courseDepartureAt+offset*60000;
 if(!Number.isFinite(plannedAt))return {kind:'unknown',text:'—',label:'BRAK GODZINY',title:'Nieznany czas kursu'};
 // Zegar działa co sekundę, a planowana godzina jest początkiem wskazanej minuty.
 // Spóźnienie ma znak minus, przyspieszenie plus; exact = 0:00.
 const delta=Math.round((now.getTime()-plannedAt)/1000);
 return formatDelta(delta,plannedAt);
}
function formatDelta(delta,plannedAt){
 const kind=delta===0?'ontime':delta>0?'late':'early';
 const abs=Math.abs(delta);
 const text=delta===0?'0:00':(delta>0?'-':'+')+Math.floor(abs/60)+':'+String(abs%60).padStart(2,'0');
 const label=delta===0?'O CZASIE':delta>0?'OPÓŹNIENIE':'PRZYSPIESZENIE';
 const title=delta===0?'Zgodnie z planem':delta>0?'Spóźnienie względem rozkładu':'Przed czasem względem rozkładu';
 return {kind,text,label,title,deltaSeconds:delta,deltaMinutes:Math.trunc(delta/60),plannedAt};
}
function dist(a,b){
 if(!a||!b||a.length<2||b.length<2)return null;
 const [aLat,aLon]=a,[bLat,bLon]=b;
 if(![aLat,aLon,bLat,bLon].every(Number.isFinite))return null;
 const p=Math.PI/180,R=6371000,dLat=(bLat-aLat)*p,dLon=(bLon-aLon)*p;
 const h=Math.sin(dLat/2)**2+Math.cos(aLat*p)*Math.cos(bLat*p)*Math.sin(dLon/2)**2;
 return 2*R*Math.atan2(Math.sqrt(h),Math.sqrt(Math.max(0,1-h)));
}
// routeIndex oznacza cel odcinka. Tak jak w PlayerDuty.delay używamy
// proporcji odległości do obu przystanków, bez przesuwania zegara kursu.
function betweenStops({now,fix,from,to,previousTime,plannedTime,startTime,courseDepartureAt}){
 const point=p=>p&&Number.isFinite(p.lat)&&Number.isFinite(p.lon)&&Math.abs(p.lat)<=90&&Math.abs(p.lon)<=180?[p.lat,p.lon]:null;
 const a=point(from),b=point(to),gps=point(fix);
 if(!a||!b||!gps||fix.cached||!Number.isFinite(fix.ts)||now-fix.ts<0||now-fix.ts>30000||
    !Number.isFinite(fix.acc)||fix.acc<0||fix.acc>100)return null;
 const length=dist(a,b),gone=dist(a,gps),left=dist(gps,b);
 if(length<Math.max(2,2*fix.acc)||left<=Math.min(30,length*.2))return null;
 const along=(length*length+gone*gone-left*left)/(2*length);
 const lateral=Math.sqrt(Math.max(0,gone*gone-along*along));
 if(along< -fix.acc||along>=length||lateral>Math.max(80,length*.35,fix.acc))return null;
 const base={now,startTime,courseDepartureAt};
 const prev=calculate({...base,plannedTime:previousTime}).plannedAt;
 const next=calculate({...base,plannedTime}).plannedAt;
 if(!(next>prev))return null;
 const fraction=gone/(gone+left);
 const plannedAt=prev+fraction*(next-prev);
 return {...formatDelta(Math.round((now-plannedAt)/1000),plannedAt),fraction};
}
function estimateAnchoredTime({index,stops,times,positions,roadWeights={}}={}){
 if(!Array.isArray(stops)||!Array.isArray(times)||index<0||index>=stops.length)return null;
 const values=[];let previous=null;
 for(const value of times){let m=parseHHMM(value);if(m!==null){while(previous!==null&&m<previous)m+=1440;previous=m}values.push(m)}
 if(values[index]!=null)return {time:times[index],estimated:false};
 let first=index-1,last=index+1;
 while(first>=0&&values[first]==null)first--;
 while(last<stops.length&&values[last]==null)last++;
 if(first<0||last>=stops.length)return null;
 const point=s=>[Number.isFinite(s?.lat)?s.lat:positions?.[String(s?.id)]?.[0],Number.isFinite(s?.lon)?s.lon:positions?.[String(s?.id)]?.[1]];
 let sum=0,before=0;
 for(let i=first;i<last;i++){
  const coords=[...point(stops[i]),...point(stops[i+1])];if(!coords.every(Number.isFinite))return null;
  const weight=roadWeights[coords.map(n=>n.toFixed(6)).join(',')];
  if(!Number.isFinite(weight)||weight<=0)return null;
  sum+=weight;if(i<index)before+=weight;
 }
 return {time:formatClockMinute(values[first]+(values[last]-values[first])*before/sum),estimated:true};
}
function estimateTimes({startTime,endTime,stops,positions}={}){
 const start=parseHHMM(startTime),end=parseHHMM(endTime);
 if(start===null||end===null||!Array.isArray(stops)||!stops.length)return [];
 let duration=end-start;if(duration<0)duration+=1440;
 if(stops.length===1)return [formatClockMinute(start)];
 const weights=[];
 for(let i=1;i<stops.length;i++){
  const a=positions?.[String(stops[i-1]?.id)],b=positions?.[String(stops[i]?.id)];
  const meters=dist(a,b);
  // Minimum 200 m postoju/manewrów i 250 m dystansu na odcinek;
  // limit chroni przed pomylonymi współrzędnymi.
  weights.push(meters===null?750:(Math.max(250,Math.min(12000,meters))+200));
 }
 const sum=weights.reduce((x,y)=>x+y,0);
 let cumulative=0;
 return stops.map((s,i)=>{
  if(i>0)cumulative+=weights[i-1];
  return formatClockMinute(start+Math.round(duration*cumulative/sum));
 });
}
root.SRGScheduleDeviation={parseHHMM,calculate,betweenStops,estimateTimes,estimateAnchoredTime,formatClockMinute};
if(typeof module!=='undefined'&&module.exports)module.exports=root.SRGScheduleDeviation;
})(typeof window!=='undefined'?window:globalThis);
