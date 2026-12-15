(()=>{'use strict';const native=window.SRGApkUpdates,api=window.__srg;if(!native||!api)return;
const section=document.createElement('section');section.id='apkUpdates';section.className='view subView';section.innerHTML='<div class="top">AKTUALIZACJA APLIKACJI</div><div class="updateForm"><p>Aktualizacja tej samej wersji SRGMobile zachowuje ustawienia i dane. Pobierane są gotowe APK z GitHub lub naszego katalogu zgodnych aktualizacji. Instalacja sprawdza pakiet i podpis.</p><label><input id="apkAutomatic" type="checkbox"> Powiadamiaj o aktualizacjach, także w tle (wymaga internetu)</label><button id="apkCheck">Sprawdź teraz</button><button id="apkDownload">Pobierz aktualizację</button><button id="apkPrevious">Pobierz poprzednią wersję</button><p id="apkPreviousInfo">Powrót korzysta z wersji ratunkowej. Nie odinstalowuj aplikacji.</p><button id="apkInstall">Zainstaluj aktualizację</button><details><summary>Archiwum wersji APK</summary><p>Starsze wydania otwierają się do pobrania w przeglądarce. Android wymaga zgodnego podpisu i numeru instalacyjnego przy aktualizacji.</p><label>Wersja <select id="apkArchive"></select></label><button id="apkArchiveDownload">Pobierz wybraną wersję</button></details><p id="apkStatus" role="status"></p><button id="apkBack">Wróć</button></div>';document.querySelector('.content').append(section);const style=document.createElement('style');style.textContent='#apkUpdates .updateForm{padding:16px;overflow-y:auto;font-size:18px}#apkUpdates button{font:inherit;padding:12px;margin:8px}#apkUpdates label{display:flex;gap:10px;margin:16px 0}#apkUpdates p{overflow-wrap:anywhere;white-space:pre-wrap}';document.head.append(style);const $=id=>document.getElementById(id);
let archiveKey;
function render(initial=false){const s=JSON.parse(native.state());$('apkStatus').textContent=s.status;$('apkCheck').disabled=s.busy;$('apkDownload').disabled=s.busy||!s.available;$('apkPrevious').disabled=s.busy||!s.previousAvailable;$('apkPreviousInfo').textContent=s.previousAvailable?'Powrót: '+s.previousVersion+' - instalacja zachowuje dane. Wersja ratunkowa otrzymuje wyższy numer instalacyjny.':'Poprzednia wersja pojawi się po sprawdzeniu wydań, jeśli przygotowano zgodny pakiet ratunkowy.';$('apkInstall').disabled=s.busy||!s.ready;if(initial)$('apkAutomatic').checked=s.automatic;
 const files=s.archive||[];
 const key=JSON.stringify(files);
 if(key!==archiveKey){
  archiveKey=key;
  const list=$('apkArchive'),selected=list.value;
  list.replaceChildren();
  for(const file of [...files].sort((a,b)=>a.localeCompare(b,'pl',{numeric:true})).reverse())list.add(new Option(file,file));
  if(files.includes(selected))list.value=selected;
 }
 $('apkArchiveDownload').disabled=s.busy||!files.length;
}
const tile=document.createElement('button');tile.className='settingTile';tile.innerHTML='<b>↓</b><span>Aktualizacja aplikacji</span>';tile.onclick=()=>{render(true);api.go('apkUpdates');};document.querySelector('#settings .settingsTiles').append(tile);
window.srgOpenUpdates=tile.onclick;
$('apkArchiveDownload').onclick=()=>native.openArchivedVersion($('apkArchive').value);
$('apkAutomatic').onchange=()=>native.automatic($('apkAutomatic').checked);$('apkCheck').onclick=()=>{native.check();render()};$('apkDownload').onclick=()=>{native.download();render()};$('apkPrevious').onclick=()=>{if(confirm('Pobrać wersję ratunkową z funkcjami poprzedniego wydania? Nie usuwaj aplikacji. Dane zostają, a kolejną aktualizacją będzie nowsze wydanie.')){native.downloadPrevious();render()}};$('apkInstall').onclick=()=>native.install();$('apkBack').onclick=()=>api.go('settings');setInterval(()=>{if(section.classList.contains('active'))render();},1000);
})();
