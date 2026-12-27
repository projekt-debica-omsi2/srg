/* Timetable and on-demand departures share the same passenger display. */
window.SRGTransferDraft={
 enabled:true,
 render(data){
  const host=document.getElementById('transferDraft');if(!host)return;
  host.replaceChildren();host.classList.toggle('td-eight',data.rowsPerPage===8);
  const make=(tag,cls,text)=>{const e=document.createElement(tag);e.className=cls;e.textContent=text;return e};
  const meta=make('div','td-meta','');meta.append(make('span','','Aktualny przystanek: '+data.stop),make('span','','Godzina: '+data.time));host.append(meta);
  host.append(make('h2','',data.partial?'PRZESIADKI · WYBRANE ODJAZDY':'PRZESIADKI'));
  host.classList.toggle('td-live',!!data.onlineTable);
  if(data.onlineTable){
   const table=make('div','td-table',''),head=make('div','td-row td-head','');
   for(const name of ['Linia','Kierunek','Przyjazd','Odjazd'])head.append(make('span','',name));
   table.append(head);
   for(const row of data.rows){
    const line=make('div','td-row',''),clip=make('div','td-clip','');
    clip.append(make('span','td-text',row.direction));
    const arrival=make('span','td-time',row.arrival),departure=make('span','td-time',row.time);
    if(row.tomorrow)departure.append(make('small','','+1'));
    if(row.arrivalTomorrow&&row.arrival!=='—')arrival.append(make('small','','+1'));
    if(row.realtime){
     departure.classList.add('td-gps');
     // A fixed vector symbol stays legible on LCDs without emoji fonts.
     const icon=make('span','td-bus','');
     icon.innerHTML='<svg viewBox="0 0 36 28" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round"><rect x="2" y="4" width="17" height="19" rx="4"/><path d="M3 14h15M6 8h9M6 23v2m9-2v2M6 18h1m7 0h1M23 10q4 4 0 8m4-12q8 8 0 16m4-19q10 11 0 22"/></svg>';
     departure.prepend(icon);
     departure.setAttribute('aria-label','Odjazd według GPS '+row.time+(row.tomorrow?' jutro':''));
     if(row.arrival!=='—')arrival.classList.add('td-gps');
    }
    line.append(make('span','td-line',row.carrier||'—'),clip,arrival,departure);
    table.append(line);
   }
   host.append(table);
  }else{
  const table=make('div','td-table','');const head=make('div','td-row td-head','');head.append(make('span','','Przewoźnik / kierunek'),make('span','','Planowy odjazd'));table.append(head);
  for(const row of data.rows){const line=make('div','td-row',''),clip=make('div','td-clip',''),label=make('span','td-text',row.carrier+' / '+row.direction);clip.append(label);line.append(clip,make('span','td-time',row.time));table.append(line)}
  if(!data.rows.length)table.append(make('div','td-row',data.emptyText||'Brak odjazdów'));
  if(data.rowsPerPage===8){for(let i=Math.max(1,data.rows.length);i<8;i++){const blank=make('div','td-row td-empty','');blank.setAttribute('aria-hidden','true');blank.append(make('span','',''),make('span','',''));table.append(blank)}}
  host.append(table);
  }
  host.hidden=false;
  requestAnimationFrame(()=>host.querySelectorAll('.td-clip').forEach(clip=>{const label=clip.firstChild,overflow=label.scrollWidth-clip.clientWidth;if(overflow>2&&window.srgScrollConfig?.scrollEnabled!==false){label.classList.add('td-moving');label.style.setProperty('--td-end',-overflow+'px');label.style.setProperty('--td-duration',Math.max(2,overflow/(window.srgScrollConfig?.scrollSpeed||48)+2)+'s')}}));
 },
 hide(){document.getElementById('transferDraft').hidden=true}
};
