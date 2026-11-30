const fs = require('node:fs');
const crypto = require('node:crypto');
const assert = require('node:assert/strict');
const state = JSON.parse(fs.readFileSync('.tts_status.json','utf8'));
const manifest=JSON.parse(fs.readFileSync('NAGRANIA_79_SHA256.json','utf8'));
// The immutable legacy bundle covers 68 original stop IDs and seven direction recordings.
// New user-generated GRG recordings have their own manifest and do not replace this fixture.
const files=Object.keys(manifest).filter(f=>!f.startsWith('chimes/'));
assert.equal(files.length,79);assert.equal(new Set(files).size,79);
assert.equal(files.filter(f=>f.startsWith('stops/')).length,68);
assert.equal(files.filter(f=>f.startsWith('start/')).length,7);
for(const f of files) {
  const path='app/src/main/assets/audio/'+f;
  assert(state[f]&&/^[0-9a-f]{64}$/.test(state[f]),'Missing recorded TTS text hash: '+f);
  assert(fs.existsSync(path),'Missing TTS MP3: '+path);
  const data=fs.readFileSync(path);
  assert(data.length>1000,'MP3 too small: '+f);
  assert((data[0]===0x49&&data[1]===0x44&&data[2]===0x33)||
         (data[0]===0xff&&(data[1]&0xe0)===0xe0),'MP3 header invalid: '+f);
  assert.equal(crypto.createHash('sha256').update(data).digest('hex'),manifest[f],
    'MP3 contents changed from uploaded bundle: '+f);
}
const chime=fs.readFileSync('app/src/main/assets/audio/chimes/1.mp3');
assert.equal(crypto.createHash('sha256').update(chime).digest('hex'),manifest['chimes/1.mp3'],
  'Selected B2 E4 C4 chime changed');
console.log('PASS: 79 MP3 Marek Neural from user + user-selected B2 E4 C4 piano chime; immutable SHA256');
