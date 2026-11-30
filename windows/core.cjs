'use strict';
const fs=require('fs'),path=require('path'),crypto=require('crypto');
function inside(base,name){const f=path.resolve(base,name);if(f!==path.resolve(base)&&!f.startsWith(path.resolve(base)+path.sep))throw Error('Niedozwolona ścieżka');return f;}
function read(file,fallback={}){try{return JSON.parse(fs.readFileSync(file,'utf8'))}catch{return fallback}}
function save(file,value){fs.mkdirSync(path.dirname(file),{recursive:true});fs.writeFileSync(file+'.tmp',JSON.stringify(value));fs.renameSync(file+'.tmp',file);}
function identity(config){return {...config,device:config.device||crypto.randomUUID(),secret:config.secret||crypto.randomBytes(32).toString('hex')};}
function serverUrl(value){const u=new URL(value);if(!['http:','https:'].includes(u.protocol)||u.username||u.password||u.search||u.hash||!['','/'].includes(u.pathname))throw Error('Podaj adres serwera HTTP lub HTTPS');return u.origin;}
function fresh(p,now=Date.now()){return p&&Number.isFinite(p.lat)&&Math.abs(p.lat)<=90&&Number.isFinite(p.lon)&&Math.abs(p.lon)<=180&&Number.isFinite(p.accuracy)&&p.accuracy>=0&&p.accuracy<=10000&&Number.isFinite(p.ageMs)&&p.ageMs>=0&&p.ageMs<=30000;}
function gpsFix(p,now=Date.now()){
 if(!p||!Number.isFinite(p.ts)||now-p.ts>30000||p.ts>now+1000||!Number.isFinite(p.lat)||Math.abs(p.lat)>90||!Number.isFinite(p.lon)||Math.abs(p.lon)>180||!Number.isFinite(p.acc)||p.acc<0)return null;
 return [p.lat,p.lon,p.acc,Number.isFinite(p.speed)&&p.speed>=0?p.speed:null,Number.isFinite(p.bearing)&&p.bearing>=0&&p.bearing<360?p.bearing:null,null];
}
module.exports={inside,read,save,identity,serverUrl,fresh,gpsFix};
