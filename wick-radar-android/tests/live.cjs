const fs=require('fs');const assert=require('assert');global.window={};global.localStorage={getItem:()=>null};
const {normalize,qualify}=require('../app/src/main/assets/radar.js');
const get=k=>JSON.parse(fs.readFileSync('/tmp/wick-radar-probe/'+k+'.json','utf8'));
const cfg={red:true,green:true,ratio:0.5,multiple:2,volume:true,lots:1000};
let ds=[];
for(const m of ['tse','otc']){
 const a=normalize(get(m+'_quote'),get(m+'_master'),m);ds.push(a.d);
 assert(a.rows.length>100);assert.equal(new Set(a.rows.map(x=>x.code)).size,a.rows.length);
 assert(a.rows.every(x=>/^\d{4}$/.test(x.code)&&x.ratio>=0&&x.ratio<=1));
 const hit=a.rows.filter(x=>qualify(x,cfg)==='yes');console.log(m,a.d,'master',a.masterCount,'valid ordinary shares',a.rows.length,'wick candidates',hit.length,JSON.stringify(hit.slice(0,3)));
}
assert.equal(ds[0],ds[1],'market trading dates must match');