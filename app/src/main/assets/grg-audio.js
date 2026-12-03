(function(root){'use strict';
 const key=s=>String(s||'').toUpperCase().replace(/[^\p{L}\p{N}_]+/gu,' ').trim();
 function stopRow(stop){return [root.SRGGRGAudioData?.stops?.[stop?.id],root.SRGBakAudioData?.stops?.[stop?.id]].find(row=>row&&key(row.name)===key(stop?.name));}
 function stopFile(stop){return stopRow(stop)?.file||null}
 function startFile(variant){const ss=variant?.stops||[],k=key(ss[0]?.name)+'|'+key(ss.at(-1)?.name);return root.SRGGRGAudioData?.starts?.[k]||root.SRGBakAudioData?.starts?.[k]||null}
 function play(file,mode,onRequest,webAudio,chime){
  if(!file)return false;
  if(root.SRGNativeAudio?.announceGRG){try{root.SRGNativeAudio.announceGRG(file,mode,onRequest);return true}catch(e){}}
  webAudio([chime(),...(mode==='next'||mode==='terminal'?['next.mp3']:[]),'grg/'+file,...(onRequest?['na_zadanie.mp3']:[]),...(mode==='terminal'?['terminal.mp3']:[])]);return true;
 }
 root.SRGGRGAudio={stopFile,startFile,playStop:(stop,mode,onRequest,webAudio,chime)=>play(stopFile(stop),mode,onRequest&&!stopRow(stop)?.containsOnRequest,webAudio,chime),playStart:(variant,webAudio,chime)=>play(startFile(variant),'start',false,webAudio,chime)};
})(typeof window==='object'?window:globalThis);
