(function(root){
'use strict';
// Kierunek jazdy dla trójkąta na mapie: najpierw kurs z GPS, a gdy go brak, z przebytej drogi.
// Na postoju zostaje ostatni kierunek, bo GPS podaje wtedy przypadkowe wartości.
const MIN_SPEED=1.5,MIN_MOVE=12,STANDING=.5,JUMP=30,rad=d=>d*Math.PI/180;
function distance(a,b){
 const x=rad(b.lon-a.lon)*Math.cos(rad((a.lat+b.lat)/2)),y=rad(b.lat-a.lat);
 return Math.hypot(x,y)*6371000;
}
function bearing(a,b){
 const y=Math.sin(rad(b.lon-a.lon))*Math.cos(rad(b.lat));
 const x=Math.cos(rad(a.lat))*Math.sin(rad(b.lat))-Math.sin(rad(a.lat))*Math.cos(rad(b.lat))*Math.cos(rad(b.lon-a.lon));
 return (Math.atan2(y,x)*180/Math.PI+360)%360;
}
function create(){
 let from=null,last=null,angle=null;
 // Kąt narasta bez skoku 359° → 1°, żeby animacja szła krótszą stroną.
 const turn=to=>{angle=angle===null?to:angle+((to-angle)%360+540)%360-180;};
 return {
  update(fix){
   const usable=Number.isFinite(fix.acc)?fix.acc<=50:true;
   if(fix.cached||!usable)return angle;
   // Równe 0 bywa wysyłane zamiast braku kursu; prawdziwą północ i tak wskaże przebyta droga.
   if(Number.isFinite(fix.bearing)&&fix.bearing!==0&&(!Number.isFinite(fix.speed)||fix.speed>=MIN_SPEED)){turn(fix.bearing);from=fix;return angle;}
   // Na przystanku (0 km/h) powolne pływanie GPS nie może obrócić trójkąta, nawet po kilku minutach.
   const standing=Number.isFinite(fix.speed)&&fix.speed<STANDING;
   const pace=last?distance(last,fix)/Math.max(1,(fix.ts-last.ts)/1000||1):0;
   last=fix;
   if(!from||(standing&&pace<3)){from=fix;return angle;}
   if(distance(from,fix)>=Math.max(standing?JUMP:MIN_MOVE,fix.acc||0)){turn(bearing(from,fix));from=fix;}
   return angle;
  },
  reset(){from=null;last=null;angle=null;}
 };
}
// Cel nawigacji: przystanek z zielonego paska, a gdy autobus już na nim stoi, następny.
function targets(stops,index,fix){
 const ahead=stops.slice(Math.max(0,index)).filter(s=>Number.isFinite(s.lat)&&Number.isFinite(s.lon)&&Math.abs(s.lat)>1);
 if(ahead.length>1&&fix&&distance(fix,ahead[0])<60)ahead.shift();
 return ahead;
}
const api={create,bearing,distance,targets};
root.SRGHeading=api;
if(typeof module!=='undefined')module.exports=api;
})(typeof window==='undefined'?globalThis:window);