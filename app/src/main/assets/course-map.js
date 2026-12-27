(()=>{'use strict';
const api=window.__srg;if(!api||!window.L)return;
const course=document.querySelector('#course'),box=document.createElement('div');box.id='courseMapBox';box.innerHTML='<div id="courseMap"></div><button id="mapExpand" aria-label="Powiększ mapę">⛶</button><button id="mapClose" aria-label="Zamknij powiększenie">×</button><button id="mapLocate" aria-label="Pokaż moją pozycję GPS" title="Moja pozycja GPS">◎</button><div id="mapGoogle" hidden><button id="googleNext">➤ Google: przystanek</button><button id="googleCourse">➤ Google: 10 przystanków</button></div><span id="mapMessage"></span>';course.querySelector('.meta').after(box);
const tile=document.createElement('button');tile.className='rgTile settingTile';tile.innerHTML='<b class="rgIcon"><img class="srgIcon" src="status-icons/menu_mapa.svg" alt=""></b><span>Mapa i nawigacja</span>';tile.onclick=()=>api.go('mapSettings');document.querySelector('#settings .settingsTiles').prepend(tile);
const settings=document.createElement('section');settings.id='mapSettings';settings.className='view subView';settings.innerHTML='<div class="top">MAPA TRASY</div><div class="mapSettings"><label>Widok mapy <select id="mapMode"><option value="off">Wyłączona</option><option value="road">Drogowa — offline</option><option value="google">Google Maps — nawigacja online</option><option value="satellite">Satelitarna / zdjęcia lotnicze — internet</option></select></label><p>Mapa drogowa powiatu dębickiego i okolic jest zapisana w aplikacji. Zdjęcia lotnicze Geoportalu wymagają internetu. Nie są pobierane w trybie drogowym ani przy wyłączonej mapie.</p><p>Google Maps — nawigacja online: na mapie pojawiają się przyciski, które otwierają aplikację Google Maps ze wskazówkami skrętów do następnego przystanku albo przez 10 najbliższych (więcej Google nie przyjmuje). SRGMobile działa dalej w tle; wróć do niego przyciskiem Wstecz albo z powiadomienia GPS. Google prowadzi jak samochód osobowy, więc trasa może różnić się od trasy autobusu. Bez internetu zostaje mapa offline.</p><p>Trójkąt pokazuje kierunek jazdy. Kropka zamiast trójkąta oznacza, że kierunek nie jest jeszcze znany.</p><p>Kropki oznaczają przystanki. Zielona linia pokazuje orientacyjny przebieg po drogach z mapy offline. Odcinki bez połączenia drogowego pozostają puste. Przebieg może różnić się od trasy przewoźnika.</p><details><summary>Źródła i licencje map</summary><p>Dane © OpenStreetMap contributors, ODbL 1.0 — openstreetmap.org/copyright. Zdjęcia: Geoportal / GUGiK. Biblioteka Leaflet — BSD-2-Clause.</p></details><p>Dotknij minimapy, aby ją powiększyć. Przesuwaj jednym palcem; przybliżaj i oddalaj dwoma. × przywraca ekran kursu.</p><button id="mapSettingsBack">Wróć</button></div>';course.parentElement.append(settings);document.querySelector('#mapSettingsBack').onclick=()=>api.go('settings');
let mode='road';try{mode=localStorage.getItem('srgMapMode')||mode}catch(e){}if(!['off','road','google','satellite'].includes(mode))mode='road';const select=document.querySelector('#mapMode');select.value=mode;
const map=L.map('courseMap',{zoomControl:false,attributionControl:true,preferCanvas:true,zoomAnimation:!window.SRGWindows,fadeAnimation:!window.SRGWindows,minZoom:7,maxZoom:19}).setView([50.01,21.4],11);map.attributionControl.setPrefix(false);map.attributionControl.addAttribution('© OpenStreetMap contributors');
const roads=L.layerGroup().addTo(map),stops=L.layerGroup().addTo(map),position=L.layerGroup().addTo(map);let satellite=null,dataLoaded=false,lastKey='',lastFix='',roadData=window.SRGOfflineMap,errors=0,followGps=true,firstFix=true;
function drawRoads(){roads.clearLayers();if(!roadData||mode==='off'||mode==='satellite')return;const bounds=map.getBounds().pad(.15),zoom=map.getZoom(),groups={};for(const [kind,,pts] of roadData.roads){if(zoom<12&& !['motorway','trunk','primary','secondary','tertiary'].includes(kind))continue;if(zoom<14&&['footway','path','service','track','cycleway'].includes(kind))continue;if(!pts.some(p=>bounds.contains(p)))continue;const major=['motorway','trunk','primary','secondary'].includes(kind);(groups[major?'major':'minor']||=[]).push(pts)}for(const [k,lines] of Object.entries(groups))L.polyline(lines,{color:k==='major'?'#65776d':'#364d42',weight:k==='major'?3:1.5,interactive:false}).addTo(roads)}
function message(text){document.querySelector('#mapMessage').textContent=text}
function apply(){box.hidden=mode==='off';box.classList.toggle('googleMode',mode==='google');document.querySelector('#mapGoogle').hidden=mode!=='google';if(mode==='off'){lastKey='';pathVersion++;box.classList.remove('expanded');if(satellite)map.removeLayer(satellite);roads.clearLayers();return}if(mode==='satellite'){if(!satellite){satellite=L.tileLayer.wms('https://mapy.geoportal.gov.pl/wss/service/PZGIK/ORTO/WMS/StandardResolution',{layers:'Raster',format:'image/jpeg',version:'1.1.1',attribution:'Zdjęcia: Geoportal / GUGiK',maxZoom:19});satellite.on('tileerror',()=>{if(++errors>=3)message('Brak zdjęć — sprawdź internet lub wybierz mapę drogową')});satellite.on('load',()=>{errors=0})}satellite.addTo(map);roads.clearLayers()}else{if(satellite)map.removeLayer(satellite);drawRoads()}setTimeout(()=>map.invalidateSize(),50);lastKey='';refresh()}
select.onchange=()=>{mode=select.value;try{localStorage.setItem('srgMapMode',mode)}catch(e){}apply()};function fitRoute(){const pts=(api.state.variant?.stops||[]).filter(s=>Number.isFinite(s.lat)&&Number.isFinite(s.lon)&&Math.abs(s.lat)>1).map(s=>[s.lat,s.lon]);if(pts.length)map.fitBounds(pts,{padding:[25,25],maxZoom:15,animate:false})}function expand(){box.classList.add('expanded');map.invalidateSize();fitRoute()}document.querySelector('#mapExpand').onclick=expand;map.on('click',()=>{if(!box.classList.contains('expanded'))expand()});document.querySelector('#mapClose').onclick=e=>{e.stopPropagation();box.classList.remove('expanded');map.invalidateSize();fitRoute()};map.on('moveend zoomend',drawRoads);map.on('dragstart',()=>{followGps=false});document.querySelector('#mapLocate').onclick=e=>{e.stopPropagation();followGps=true;const f=api.state.gpsLast;if(f&&Number.isFinite(f.lat)&&Number.isFinite(f.lon)){map.setView([f.lat,f.lon],Math.max(map.getZoom(),15));}else{message('Oczekiwanie na pozycję GPS…');api.startGps()}};
// Jeden znacznik na stałe: dzięki temu obrót jest płynny zamiast przeskakiwać co sekundę.
const heading=window.SRGHeading.create();let bus=null;
function showBus(ll,angle,text){
 if(!bus)bus=L.marker(ll,{icon:L.divIcon({className:'srgBus',html:'<svg viewBox="0 0 32 32"><path class="arrow" d="M16 1 27 30 16 24 5 30Z"/><circle class="dot" cx="16" cy="16" r="8"/></svg>',iconSize:[34,34],iconAnchor:[17,17]})}).bindPopup(text).addTo(position);
 bus.setLatLng(ll).setPopupContent(text);
 const svg=bus.getElement().firstElementChild;svg.classList.toggle('known',angle!==null);svg.style.transform=`rotate(${angle||0}deg)`;
}
// The road graph is loaded only for a course with at least two mapped stops.
// Split construction and successive legs across frames to keep GPS/UI responsive.
const coursePath=L.layerGroup().addTo(map);
const routePane=map.createPane('srgRoute');
routePane.style.zIndex='405';routePane.style.pointerEvents='none';
const markerPane=map.createPane('srgStops');
markerPane.style.zIndex='410';
let building=null,pathVersion=0;
function loadScript(name){
 return new Promise((resolve,reject)=>{
  const script=document.createElement('script');
  script.onload=resolve;script.onerror=reject;script.src=name;document.head.appendChild(script);
 });
}
function roadGraph(){
 if(!building)building=Promise.all([loadScript('road-route.js'),loadScript('road-links.js')]).then(async()=>{
  const graph=window.SRGRoadRoute.create(roadData.roads,window.SRGRoadLinks);
  while(!graph.load(2500))await new Promise(resolve=>setTimeout(resolve,0));
  return graph;
 });
 return building;
}
async function matchCourse(points){
 const version=++pathVersion;
 coursePath.clearLayers();
 if(points.length<2||!roadData)return;
 try{
  const graph=await roadGraph();
  if(version!==pathVersion)return;
  const legs=[];let from=graph.project(points[0]),started=performance.now();
  for(let i=1;i<points.length;i++){
   const to=graph.project(points[i]),line=graph.trace(from,to);
   if(line&&line.length>1)legs.push(line);
   from=to;
   if(performance.now()-started>10){
    await new Promise(resolve=>setTimeout(resolve,0));
    if(version!==pathVersion)return;
    started=performance.now();
   }
  }
  if(!legs.length)return;
  const style={interactive:false,pane:'srgRoute',lineJoin:'round',lineCap:'round',smoothFactor:.5};
  L.polyline(legs,{...style,color:'#082c21',weight:7,opacity:.88}).addTo(coursePath);
  L.polyline(legs,{...style,color:'#56ed87',weight:4,opacity:1}).addTo(coursePath);
 }catch(e){console.warn('Przebieg drogi niedostępny',e)}
}
function openGoogle(count){
 const points=window.SRGHeading.targets(api.state.variant?.stops||[],api.state.routeIndex||0,api.state.gpsLast).slice(0,count);
 if(!points.length){window.srgOriginal.toast('Brak przystanków z GPS w tym kursie');return}
 if(!window.SRGApp?.navigate){window.srgOriginal.toast('Dostępne w aplikacji Android');return}
 if(!window.SRGApp.network()){window.srgOriginal.toast('Brak internetu — korzystaj z mapy offline');return}
 const result=window.SRGApp.navigate(points.map(p=>p.lat+','+p.lon).join('|'));
 if(result)window.srgOriginal.toast(result);
}
document.querySelector('#googleNext').onclick=()=>openGoogle(1);
// Google przyjmuje najwyżej 9 punktów pośrednich i cel.
document.querySelector('#googleCourse').onclick=()=>openGoogle(10);
function refresh(){if(mode==='off'||api.state.view!=='course')return;if(!api.state.gpsRequested&&!api.state.mapGpsAttempted){api.state.mapGpsAttempted=true;api.startGps()}const ss=api.state.variant?.stops||[],valid=ss.filter(s=>Number.isFinite(s.lat)&&Number.isFinite(s.lon)&&Math.abs(s.lat)>1),key=JSON.stringify(valid.map(s=>[s.id,s.lat,s.lon]));if(key!==lastKey){lastKey=key;stops.clearLayers();matchCourse(valid);if(valid.length){for(const s of valid)L.circleMarker([s.lat,s.lon],{pane:'srgStops',radius:4,color:'#10824c',fillColor:'#fff',fillOpacity:1,weight:2}).bindPopup(document.createTextNode(String(s.name||'Przystanek')+' · ID '+s.id),{autoPan:true}).addTo(stops);map.invalidateSize();map.fitBounds(valid.map(s=>[s.lat,s.lon]),{padding:[20,20],maxZoom:15})}}const fix=api.state.gpsLast,k=fix?`${fix.lat},${fix.lon},${fix.ts}`:'';if(k!==lastFix){lastFix=k;if(!fix){position.clearLayers();bus=null;heading.reset()}if(fix&&Number.isFinite(fix.lat)&&Number.isFinite(fix.lon)){const ll=[fix.lat,fix.lon];showBus(ll,heading.update(fix),'Twoja pozycja GPS'+(Number.isFinite(fix.acc)?' · dokładność '+Math.round(fix.acc)+' m':''));if(followGps&&(firstFix||!map.getBounds().pad(-.15).contains(ll))){map.panTo(ll,{animate:false});firstFix=false}}}document.querySelector('#mapLocate').classList.toggle('gpsReady',!!fix);message(!fix?'Brak pozycji GPS — dotknij ◎':fix.cached||Date.now()-fix.ts>30000?'Ostatnia pozycja GPS — czekam na sygnał satelitarny':valid.length?'':ss.length?'Brak GPS przystanków':'Wybierz kurs')}
apply();setInterval(refresh,window.SRGWindows?3000:1000);
})();
