const fs=require('fs');const assert=require('assert');global.window={};global.localStorage={getItem:()=>null};
const {normalize,qualify,reconcileTse}=require('../app/src/main/assets/radar.js');
const get=k=>JSON.parse(fs.readFileSync('/tmp/wick-radar-probe/'+k+'.json','utf8'));
const cfg={red:true,green:true,ratio:0.5,multiple:2,volume:true,lots:1000};
const dir='/tmp/wick-radar-probe/';
let original=normalize(get('tse_quote'),get('tse_master'),'tse');
const otc=normalize(get('otc_quote'),get('otc_master'),'otc');
if(original.d<otc.d){
 const {raw,value}=reconcileTse(get('tse_dated'),otc.d,get('tse_master'),original.rows.length);
 fs.copyFileSync(dir+'tse_quote.json',dir+'tse_quote_openapi_original.json');
 fs.writeFileSync(dir+'tse_quote.json',JSON.stringify(raw));
 console.log('TWSE dated report verified',value.d,value.rows.length,'ordinary shares; preserved OpenAPI date',original.d);
}
let ds=[];
for(const m of ['tse','otc']){
 const a=normalize(get(m+'_quote'),get(m+'_master'),m);ds.push(a.d);
 assert(a.rows.length>100);assert.equal(new Set(a.rows.map(x=>x.code)).size,a.rows.length);
 assert(a.rows.every(x=>/^\d{4}$/.test(x.code)&&x.ratio>=0&&x.ratio<=1));
 const volumeCfg={...cfg,red:false,green:false};
 const volOnly=a.rows.filter(x=>qualify(x,volumeCfg)==='yes');
 const expected=a.rows.filter(x=>x.v>1000000);
 assert(expected.length>0,'official volume-only expected set must be nonempty');
 assert.deepEqual(volOnly.map(x=>x.code),expected.map(x=>x.code),'volume-only regression');
 assert.equal(a.rows.filter(x=>qualify(x,{...volumeCfg,volume:false})==='yes').length,a.rows.length);
 console.log(m,a.d,'volume-only >1000 lots',volOnly.length,'of',a.rows.length,'samples',JSON.stringify(volOnly.slice(0,3).map(x=>({code:x.code,v:x.v}))));
 const independent={bearClose:x=>x.c<x.o,retreat:x=>(x.h-x.c)/x.h>=.03-1e-12,lowZone:x=>x.h>x.l&&(x.c-x.l)/(x.h-x.l)<=.2+1e-12,bearBody:x=>x.h>x.l&&x.c<x.o&&(x.o-x.c)/(x.h-x.l)>=.5-1e-12};
 for(const [k,fn] of Object.entries(independent)){
  const p={red:false,green:false,volume:false,[k]:true};
  const got=a.rows.filter(x=>qualify(x,p)==='yes');
  assert.deepEqual(got.map(x=>x.code),a.rows.filter(fn).map(x=>x.code),k+' independent membership');
  console.log(m,a.d,'new daily condition',k,got.length);
 }
 const hit=a.rows.filter(x=>qualify(x,cfg)==='yes');console.log(m,a.d,'master',a.masterCount,'valid ordinary shares',a.rows.length,'wick candidates',hit.length,JSON.stringify(hit.slice(0,3)));
}
assert.equal(ds[0],ds[1],'market trading dates must match');