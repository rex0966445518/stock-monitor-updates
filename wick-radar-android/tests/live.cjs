const fs=require('fs');const assert=require('assert');global.window={};global.localStorage={getItem:()=>null};
const {normalize,qualify,reconcileTse,latestOfficialDate,datedMarketReference,marketReferenceAnchor}=require('../app/src/main/assets/radar.js');
const get=k=>JSON.parse(fs.readFileSync('/tmp/wick-radar-probe/'+k+'.json','utf8'));
const cfg={red:true,green:true,ratio:0.5,multiple:2,volume:true,lots:1000};
const dir='/tmp/wick-radar-probe/';
const today=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Taipei',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date()).filter(p=>['year','month','day'].includes(p.type)).reduce((a,p)=>(a[p.type]=p.value,a),{});
const todayKey=today.year+today.month+today.day;
let target=latestOfficialDate(get('market_reference'),todayKey);
let original=normalize(get('tse_quote'),get('tse_master'),'tse');
const otc=normalize(get('otc_quote'),get('otc_master'),'otc');
const observed=[original.d,otc.d].sort().at(-1);
const anchor=marketReferenceAnchor(target,observed,todayKey);
if(anchor){
 target=datedMarketReference(get('market_reference_dated'),anchor,todayKey,[target,observed].sort().at(-1));
 console.log('Independent dated market turnover report confirmed',target);
}
assert(original.d<=target&&otc.d<=target,'stock feed newer than independent market reference');
if(original.d<target){
 const {raw,value}=reconcileTse(get('tse_dated'),target,get('tse_master'),original.rows.length);
 fs.copyFileSync(dir+'tse_quote.json',dir+'tse_quote_openapi_original.json');
 fs.writeFileSync(dir+'tse_quote.json',JSON.stringify(raw));
 console.log('TWSE dated report verified',value.d,value.rows.length,'ordinary shares; preserved OpenAPI date',original.d);
}
// Discovery only: prove the official dated all-trades TPEx report has the
// same ordinary-share OHLCV semantics as the primary feed on its own date.
// Do not substitute it or alter the latest-session gate until verified.
if(otc.d<target){
 try{
  const {date}=require('../app/src/main/assets/radar.js');
  const master=get('otc_master');
  const keys=['代號','名稱','開盤','最高','最低','收盤','成交股數'];
  const fields=['SecuritiesCompanyCode','CompanyName','Open','High','Low','Close','TradingShares'];
  const parse=(j,d)=>{
   assert(j&&j.stat==='ok'&&date(j.date)===d&&Array.isArray(j.tables),'TPEx dated parent status/date');
   const tables=j.tables.filter(t=>t&&t.title==='上櫃股票行情');
   assert.equal(tables.length,1,'TPEx dated mainboard table ambiguity');
   const t=tables[0];
   assert(date(t.date)===d&&(!Object.hasOwn(t,'stat')||t.stat==='ok'),'TPEx dated table status/date');
   assert(Array.isArray(t.fields)&&keys.every(k=>t.fields.filter(f=>f===k).length===1)&&Array.isArray(t.data),'TPEx dated exact field names');
   const ix=keys.map(k=>t.fields.indexOf(k));
   const raw=t.data.filter(r=>Array.isArray(r)&&r.length>ix[0]).map(r=>r.length===t.fields.length?Object.assign({Date:d},Object.fromEntries(fields.map((k,i)=>[k,r[ix[i]]]))):{Date:d,SecuritiesCompanyCode:r[ix[0]]});
   const v=normalize(raw,master,'otc');assert.equal(v.d,d);return v;
  };
  const base=parse(get('otc_dated_baseline'),otc.d),next=parse(get('otc_dated_candidate'),target);
  const a=new Map(otc.rows.map(x=>[x.code,x])),b=new Map(base.rows.map(x=>[x.code,x]));
  const overlap=[...a.keys()].filter(k=>b.has(k)),cols=['o','h','l','c','v'];
  const mismatches=overlap.filter(k=>cols.some(c=>a.get(k)[c]!==b.get(k)[c]));
  const primaryOnly=[...a.keys()].filter(k=>!b.has(k)),datedOnly=[...b.keys()].filter(k=>!a.has(k));
  console.log('TPEx dated OHLCV same-session equivalence diagnostics',JSON.stringify({baseline:otc.d,target,master:next.masterCount,primary:a.size,dated:b.size,overlap:overlap.length,tupleMismatches:mismatches.length,primaryOnly:primaryOnly.length,datedOnly:datedOnly.length,latest:next.rows.length,latestWicks:next.rows.filter(x=>qualify(x,cfg)==='yes').length,mismatchSample:mismatches.slice(0,5).map(k=>({code:k,primary:cols.map(c=>a.get(k)[c]),dated:cols.map(c=>b.get(k)[c])}))}));
  assert(!mismatches.length&&!primaryOnly.length&&!datedOnly.length,'TPEx same-session OHLCV equivalence not established');
  console.log('TPEx dated candidate equivalence and coverage passed; diagnostic only, production fallback not enabled');
 }catch(e){console.log('TPEx dated OHLCV candidate rejected:',e.message);}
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
assert.equal(ds[0],target,'TWSE must match official market reference');
assert.equal(ds[1],target,'TPEx must match official market reference');
console.log('Both stock feeds match independent official FMTQIK latest published date',target);