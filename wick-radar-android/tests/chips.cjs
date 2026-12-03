const fs=require('fs'),assert=require('assert');global.window={};global.localStorage={getItem:()=>null};
const {normalize,qualify,table,tseMargin,otcMargin,fugleQuote}=require('../app/src/main/assets/radar.js');
const get=k=>JSON.parse(fs.readFileSync('/tmp/wick-radar-probe/'+k+'.json','utf8'));
const ds=get('dates'),d=ds[0],failures=[];
function check(label,fn){try{return fn()}catch(e){const msg=label+': '+e.message;failures.push(msg);console.error(msg);return null}}
// Independent validation of official combined foreign/Overseas Chinese or
// mainland ownership ratios. This is not the daily foreign net-buy field.
// Do not expose the filters in the app until both real feeds pass this check.
const {date,n}=require('../app/src/main/assets/radar.js');
const ownershipFields=['證券代號','發行股數','全體外資及陸資持有股數','全體外資及陸資持股比率'];
function ownership(raw,m,d,allowed){
 assert(date(d)===d,'invalid expected session');
 let entries;
 if(m==='tse'){
  assert(raw&&raw.stat==='OK'&&date(raw.date)===d,'TWSE ownership date/status mismatch');
  assert(Array.isArray(raw.fields)&&Array.isArray(raw.data),'TWSE ownership schema');
  assert(ownershipFields.every(k=>raw.fields.filter(f=>f===k).length===1),'TWSE ownership exact columns missing or ambiguous');
  const ix=ownershipFields.map(k=>raw.fields.indexOf(k));
  entries=raw.data.map(row=>{assert(Array.isArray(row)&&row.length>Math.max(...ix),'TWSE ownership malformed row');return ix.map(i=>row[i])});
 }else{
  assert(m==='otc'&&Array.isArray(raw)&&raw.length>0,'TPEx ownership schema');
  assert(raw.every(row=>row&&date(row.Date)===d),'TPEx ownership mixed/stale/invalid dates');
  entries=raw.map(row=>[row.SecuritiesCompanyCode,row.NumberOfSharesIssued,row['CurrentlySharesOC/FIHeld'],row['PercentageOfSharesOC/FMIHeld']]);
 }
 const out=new Map(),bad=new Set();
 for(const [id,issuedRaw,heldRaw,pctRaw] of entries){
  const code=String(id??'').trim();
  if(!allowed.has(code)||bad.has(code))continue;
  const issued=n(issuedRaw),held=n(heldRaw),p=String(pctRaw??'').trim();
  const pct=(m==='otc'?/^(?:\d+)(?:\.\d+)?%$/:/^(?:\d+)(?:\.\d+)?$/).test(p)?n(p.replace(/%$/,'')):null;
  // Published percentages are in percentage points; allow 0.01 point
  // rounding/truncation, not a factor-of-100 or shares/lots mismatch.
  const valid=Number.isSafeInteger(issued)&&issued>0&&Number.isSafeInteger(held)&&held>=0&&held<=issued&&pct!==null&&pct>=0&&pct<=100&&Math.abs(held/issued*100-pct)<=0.010000001;
  const previous=out.get(code);
  if(!valid||(previous&&(previous.issued!==issued||previous.held!==held||previous.pct!==pct))){out.delete(code);bad.add(code);continue}
  out.set(code,{issued,held,pct});
 }
 return {out,bad};
}
{
 const allowed=new Set(['2330','2892']),d='20261203';
 const fixture={stat:'OK',date:d,fields:ownershipFields,data:[['2330','100,000','5,000',5],['2892','100000','4990','4.99'],['00400A','1000','10',1]]};
 const a=ownership(fixture,'tse',d,allowed);
 assert.equal(a.out.size,2);assert.equal(a.out.get('2330').pct,5);assert.equal(a.out.get('2892').pct<5,true);assert.equal(a.out.get('2330').pct<5,false);
 assert.throws(()=>ownership({...fixture,date:'20261202'},'tse',d,allowed));
 assert.throws(()=>ownership({...fixture,fields:ownershipFields.slice(0,3)},'tse',d,allowed));
 assert.equal(ownership({...fixture,data:[...fixture.data,['2330','100000','6000',6]]},'tse',d,allowed).out.has('2330'),false);
 assert.equal(ownership({...fixture,data:[['2330','100000','5000',.05]]},'tse',d,allowed).out.size,0);
 assert.equal(ownership({...fixture,data:[['2330','100000','5000','']]},'tse',d,allowed).out.size,0);
 const otc={Date:'1151203',SecuritiesCompanyCode:'2330',NumberOfSharesIssued:'100000','CurrentlySharesOC/FIHeld':'15000','PercentageOfSharesOC/FMIHeld':'15.00%'};
 assert.equal(ownership([otc],'otc',d,allowed).out.get('2330').pct,15);
 assert.throws(()=>ownership([otc,{...otc,Date:'1151202'}],'otc',d,allowed));
 assert.equal(ownership([{...otc,'PercentageOfSharesOC/FMIHeld':'15.00'}],'otc',d,allowed).out.size,0);
 assert.equal(ownership([{...otc,'CurrentlySharesOC/FIHeld':'15001.5'}],'otc',d,allowed).out.size,0);
 console.log('13 ownership date, schema, units, duplicate, strict-threshold fixture assertions passed (synthetic)');
}
for(const m of ['tse','otc']){
 const rows=normalize(get(m+'_quote'),get(m+'_master'),m).rows;
 check(m+' ownership '+d,()=>{
  assert(rows.every(x=>x.d===d),'ownership comparison requires same-session OHLCV');
  const allowed=new Set(rows.map(x=>x.code));
  const {out,bad}=ownership(get(m+'_ownership_candidate'),m,d,allowed);
  const counts=[5,10,15].map(limit=>({strictlyBelow:limit,count:[...out.values()].filter(x=>x.pct<limit).length}));
  console.log(m,d,'OWNERSHIP validated coverage',out.size+'/'+rows.length,'invalid or conflicting ordinary rows',bad.size,'thresholds',JSON.stringify(counts),'sample',JSON.stringify([...out.entries()].slice(0,3)));
  assert(out.size>=Math.ceil(rows.length*.9),'ownership coverage below 90%');
 });
 const f=check(m+' foreign '+ds.join('/'),()=>{
  const maps=ds.map((day,i)=>table(get(m+'_foreign'+(i?'_'+day:'')),'foreign',m,day));
  for(const x of rows){const a=maps.map(t=>t[x.code]);if(a.every(Number.isFinite))x.foreign=a}
  const covered=rows.filter(x=>x.foreign).length;
  console.log(m,'sessions',ds,'foreign coverage',covered+'/'+rows.length);
  assert(covered>rows.length*.8,'foreign coverage below 80%');return maps;
 });
 const mm=check(m+' credit '+d,()=>{
  const raw=get(m+'_margin');
  const map=m==='tse'?tseMargin(raw,d):otcMargin(raw,d);
  for(const x of rows)if(map[x.code])Object.assign(x,map[x.code]);
  const credit=rows.filter(x=>x.margin!==undefined).length;
  console.log(m,d,'credit coverage',credit+'/'+rows.length);
  assert(credit>rows.length*.7,'credit coverage below 70%');return map;
 });
 if(f&&mm){
  const hit=rows.filter(x=>qualify(x,{red:true,green:true,ratio:.5,multiple:2,volume:true,lots:1000,foreign:true,margin:true,short:true})==='yes');
  console.log(m,'intersection',hit.length,JSON.stringify(hit.map(x=>({code:x.code,foreign:x.foreign,margin:x.margin,short:x.short}))));
 }else console.log(m,'intersection NOT VERIFIED (missing required same-date data)');
}
let now=Date.parse('2026-12-01T01:30:10Z'),t=(now-3000)*1000;
let q={symbol:'2330',type:'EQUITY',market:'TSE',date:'2026-12-01',lastTrade:{price:600,time:t},total:{tradeVolume:100,time:t},lastUpdated:t};
let stock={code:'2330',m:'tse'};assert(fugleQuote(q,stock,now).fresh);assert(!fugleQuote({...q,isTrial:true},stock,now).fresh);assert(!fugleQuote(q,stock,now+90000).fresh);assert.throws(()=>fugleQuote({...q,total:{}},stock,now));console.log('Fugle schema fixtures passed (not live authentication)');
assert.equal(failures.length,0,'Required independent chip checks failed: '+failures.join(' | '));
