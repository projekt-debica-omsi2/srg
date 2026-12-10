const assert=require('assert'),settings=require('../www/settings.js');
const stops=[{id:1,lat:50,lon:21},{id:2,lat:50,lon:21.003},{id:3,lat:50,lon:21.1},{id:4,lat:null,lon:null}];
assert.deepStrictEqual(settings.choose(stops,{mode:'point',radius:500},null,[]),[]);
assert.deepStrictEqual(settings.choose(stops,{mode:'point',radius:500},{lat:50,lon:21},[]).map(x=>x.id),[1,2]);
assert.deepStrictEqual(settings.choose(stops,{mode:'favorites',radius:500},null,['3']).map(x=>x.id),[3]);
assert.deepStrictEqual(settings.choose(stops,{mode:'gps',radius:100},{lat:50,lon:21},[]).map(x=>x.id),[1]);
console.log('4 map-selection checks passed');
