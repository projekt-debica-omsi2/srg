"use strict";
const http=require('http'),fs=require('fs'),path=require('path');
const {inside}=require('./core.cjs');
const files=new Set(['lcd.html','app.css','app.js','lcd-cycle.js','transfer-draft.js']);
function createLcdServer(assets,state){return http.createServer((req,res)=>{
 res.setHeader('Cache-Control','no-store');
 res.setHeader('X-Content-Type-Options','nosniff');
 if(!['GET','HEAD'].includes(req.method)){res.writeHead(405);return res.end()}
 try{
 const u=new URL(req.url,'http://localhost');let n=decodeURIComponent(u.pathname).replace(/^\//,'');
 if(n==='api/state'||n==='api/reklamy'){res.setHeader('Content-Type','application/json; charset=utf-8');return res.end(req.method==='HEAD'?'':JSON.stringify(n==='api/state'?state():[]))}
 if(!n)n='lcd.html';
 if(!files.has(n)){res.writeHead(404);return res.end()}
 const f=inside(assets,n);res.setHeader('Content-Type',({'.html':'text/html; charset=utf-8','.js':'application/javascript; charset=utf-8','.css':'text/css; charset=utf-8'})[path.extname(f)]);
 const body=fs.readFileSync(f);res.setHeader('Content-Length',body.length);res.end(req.method==='HEAD'?undefined:body);
 }catch{res.writeHead(404);res.end()}
 });}
module.exports={createLcdServer};
