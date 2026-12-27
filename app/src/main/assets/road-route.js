/* Display-only matching of consecutive stops to the bundled OSM road network.
   Never access navigation, stop detection, GPS, or the user's manually drawn routes. */
(function(root){
'use strict';
const X=71500,Y=111200,cell=(lat,lon)=>Math.floor(lat*100)*40000+Math.floor(lon*100);
const dist=(a,b)=>Math.hypot((a[1]-b[1])*X,(a[0]-b[0])*Y);
const weights={service:1.75,living_street:1.55,residential:1.28,unclassified:1.16,motorway:1.35,motorway_link:1.35};
function create(roads,links){
 if(!links||links.count!==roads.length)throw Error('Mapa i sieć drogowa mają różne wersje');
 const n=links.nodes,m=links.edges.reduce((a,e)=>a+e.length/2-1,0);
 const head=new Int32Array(n).fill(-1),next=new Int32Array(2*m),dest=new Int32Array(2*m);
 const road=new Int32Array(m),lo=new Int32Array(m),hi=new Int32Array(m),length=new Float32Array(m),direction=new Int8Array(m);
 const grid=new Map(),best=new Float64Array(n),prev=new Int32Array(n),seen=new Uint32Array(n);
 let cursor=0,count=0,stamp=0;
 function add(r,flag,start,end,a,b){
  const i=count++,pts=roads[r][2];
  road[i]=r;lo[i]=a;hi[i]=b;direction[i]=flag;
  dest[i*2]=end;dest[i*2+1]=start;
  if(flag!==-1){next[i*2]=head[start];head[start]=i*2}
  if(flag!==1){next[i*2+1]=head[end];head[end]=i*2+1}
  let l=0,last=-1;
  for(let k=a;k<=b;k++){
   const p=pts[k],q=pts[k-1],len=k===a?0:dist(q,p);
   l+=len;
   // Also index long straight sections without intermediate OSM points.
   const steps=Math.max(1,Math.ceil(len/500));
   for(let j=1;j<=steps;j++){
    const id=j===steps?cell(p[0],p[1]):cell(q[0]+(p[0]-q[0])*j/steps,q[1]+(p[1]-q[1])*j/steps);
    if(id===last)continue;
    last=id;
    let list=grid.get(id);if(!list)grid.set(id,list=[]);list.push(i);
   }
  }
  length[i]=l;
 }
 function load(batch=2500){
  const stop=Math.min(cursor+batch,links.edges.length);
  for(;cursor<stop;cursor++){
   const e=links.edges[cursor],r=e[0];
   let u=e[2],a=0;
   for(let k=4;k<e.length;k+=2){
    add(r,e[1],u,e[k+1],a,e[k]);u=e[k+1];a=e[k];
   }
   add(r,e[1],u,e[3],a,roads[r][2].length-1);
  }
  return cursor===links.edges.length;
 }
 function project(stop){
  const {lat,lon}=stop,v=[lat,lon],center=cell(lat,lon);
  let nearest=null,score=145;
  for(let y=-1;y<=1;y++)for(let x=-1;x<=1;x++){
   const list=grid.get(center+40000*y+x);
   if(!list)continue;
   for(const i of list){
    const pts=roads[road[i]][2];let along=0;
    for(let k=lo[i];k<hi[i];k++){
     const a=pts[k],b=pts[k+1],dx=(b[1]-a[1])*X,dy=(b[0]-a[0])*Y;
     const l2=dx*dx+dy*dy;if(!l2)continue;
     const t=Math.max(0,Math.min(1,((lon-a[1])*X*dx+(lat-a[0])*Y*dy)/l2));
     const p=[a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t],d=dist(p,v);
     const s=d+(roads[road[i]][0]==='service'?9:0);
     if(s<score){score=s;nearest={i,k,p,along:along+t*Math.sqrt(l2)}}
     along+=Math.sqrt(l2);
    }
   }
  }
  return nearest;
 }
 function trace(a,b){
  if(!a||!b)return null;
  const direct=dist(a.p,b.p);
  if(a.i===b.i&&(direction[a.i]===0||(b.along-a.along)*direction[a.i]>=0)){
   const [u,v]=a.along<=b.along?[a,b]:[b,a];
   const pts=[u.p,...roads[road[u.i]][2].slice(u.k+1,v.k+1),v.p];
   return u===a?pts:pts.reverse();
  }
  // A* over real junctions, retaining the complete polyline between them.
  const heap=[];stamp++;
  let cost=Math.min(180000,Math.max(2300,4*direct+1000)),last=-1,exit;
  function offer(node,g,via,endpoint){
   if(seen[node]===stamp&&best[node]<=g)return;
   const f=g+dist(endpoint,b.p);if(f>=cost)return;
   seen[node]=stamp;best[node]=g;prev[node]=via;
   let j=heap.length;
   while(j>0){const parent=(j-1)>>1;if(heap[parent].f<=f)break;heap[j]=heap[parent];j=parent}
   heap[j]={node,g,f};
  }
  function pop(){
   const item=heap[0],end=heap.pop();
   if(heap.length){
    let j=0;
    while(j*2+1<heap.length){
     let child=j*2+1;
     if(child+1<heap.length&&heap[child+1].f<heap[child].f)child++;
     if(end.f<=heap[child].f)break;heap[j]=heap[child];j=child;
    }
    heap[j]=end;
   }
   return item;
  }
  function weight(i){return weights[roads[road[i]][0]]||1}
  const start=roads[road[a.i]][2];
  if(direction[a.i]!==1||a.along<0.01)offer(dest[a.i*2+1],a.along*weight(a.i),-1,start[lo[a.i]]);
  if(direction[a.i]!==-1||length[a.i]-a.along<0.01)offer(dest[a.i*2],Math.max(0,length[a.i]-a.along)*weight(a.i),-2,start[hi[a.i]]);
  let visits=0;
  while(heap.length&&visits++<40000){
   const {node,g,f}=pop();if(f>=cost)break;if(best[node]!==g)continue;
   function finish(extra,atStart){
    const candidate=g+Math.max(0,extra)*weight(b.i);
    if(candidate<cost){cost=candidate;last=node;exit=atStart}
   }
   if(node===dest[b.i*2+1]&&(direction[b.i]!==-1||b.along<0.01))finish(b.along,true);
   if(node===dest[b.i*2]&&(direction[b.i]!==1||length[b.i]-b.along<0.01))finish(length[b.i]-b.along,false);
   for(let arc=head[node];arc>=0;arc=next[arc]){
    const i=arc>>1;
    offer(dest[arc],g+length[i]*weight(i),arc,roads[road[i]][2][arc%2?lo[i]:hi[i]]);
   }
  }
  if(last<0)return null;
  const arcs=[];
  while(prev[last]>=0){const arc=prev[last];arcs.push(arc);last=dest[arc^1]}
  function tail(s,toStart){
   const pts=roads[road[s.i]][2];
   return [s.p,...(toStart?pts.slice(lo[s.i],s.k+1).reverse():pts.slice(s.k+1,hi[s.i]+1))];
  }
  const result=tail(a,prev[last]===-1);
  for(const arc of arcs.reverse()){
   const i=arc>>1,pts=roads[road[i]][2].slice(lo[i],hi[i]+1);
   result.push(...(arc%2?pts.reverse():pts).slice(1));
  }
  result.push(...tail(b,exit).reverse().slice(1));
  return result;
 }
 return {load,project,trace};
}
const api={create};
if(typeof module!=='undefined')module.exports=api;
root.SRGRoadRoute=api;
})(typeof window==='undefined'?globalThis:window);
