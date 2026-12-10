const assert=require('node:assert/strict'),C=require('../www/local-core.js');
for(const [text,id] of [['srgmonis://stop?id=111',111],['srgmonis://stop?id=68',1],['http://matixi.pl:8790/mymonis/?screen=stop&id=56',14],['https://matixi.pl/monis/?id=111&screen=stop',111]])assert.equal(C.qrId(text),id);
for(const text of ['','id=1','srgmonis://stop?id=-1','srgmonis://stop?id=0','srgmonis://stop?id=1&id=2','https://evil.example/monis/?screen=stop&id=1','http://matixi.pl/monis/?id=1','srgmonis://stop?id=9999999999999'])assert.equal(C.qrId(text),-1,text);
console.log('QR JS: 12 grammar cases passed');
