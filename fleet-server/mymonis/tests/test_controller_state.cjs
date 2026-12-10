const assert=require('node:assert/strict'),C=require('../www/local-core.js');
const route=[{name:'Grudna Skrzyżowanie'},{name:'Grudna Dolna'},{name:'Smarżowa'}];
let state=C.controllerState({route,nextStop:'Grudna Dolna',delay:'-02:00'});
assert.equal(state.currentStop,'Grudna Dolna');assert.equal(state.nextStop,'Smarżowa');assert.equal(state.currentStopIndex,1);assert.equal(state.delay,'-02:00');
state=C.controllerState({route,currentStopIndex:0,currentStop:'Grudna Skrzyżowanie',nextStop:'Grudna Dolna',delay:'+01:30'});
assert.equal(state.currentStop,'Grudna Skrzyżowanie');assert.equal(state.nextStop,'Grudna Dolna');assert.equal(state.currentStopIndex,0);
assert.equal(C.controllerState({}).currentStop,'—');console.log('Controller metadata: legacy/new contracts, stops and variance passed');
