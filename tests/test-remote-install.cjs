const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict");
const code=fs.readFileSync(__dirname+"/../app/src/main/java/pl/srgmobile/classic/RemoteInstaller.java","utf8");
const guard=JSON.parse(code.match(/String IDLE=(".+");/)[1]);
function idle(state,saved=null,omsi=false){
  return vm.runInNewContext(guard,{window:{__srg:{state},SRGOmsi:{enabled:omsi}},localStorage:{getItem:k=>k==="srgCourseSession1420"?saved:null}});
}
assert.equal(idle(undefined),false);
assert.equal(idle({course:{},variant:{}}),false);
assert.equal(idle({course:{manualDuty:true},view:"idle"}),false);
assert.equal(idle({course:{extra:true}}),false);
assert.equal(idle({variant:{}}),false);
assert.equal(idle({},"saved"),false);
assert.equal(idle({},null,true),false);
assert.equal(idle({course:null,variant:null}),true);
console.log("8 idle checks OK");
