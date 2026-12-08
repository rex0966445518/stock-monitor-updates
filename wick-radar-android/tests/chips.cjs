const fs=require('fs'),assert=require('assert');global.window={};global.localStorage={getItem:()=>null};
const {applyForeignHistory,normalize,qualify,table,tseMargin,fetchOtcMargin,fugleQuote}=require('../app/src/main/assets/radar.js');
const get=k=>JSON.parse(fs.readFileSync('/tmp/wick-radar-probe/'+k+'.json','utf8'));
const ds=get('dates'),d=ds[0],failures=[];
function check(label,fn){try{return fn()}catch(e){const msg=label+': '+e.message;failures.push(msg);console.error(msg);return null}}
// Validate the actual app parser and integration, not an independent copy.
const {ownershipFields,ownership,applyOwnership}=require('../app/src/main/assets/radar.js');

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
 const base={code:'2330',m:'tse',d,o:10,h:12,l:9,c:11,v:2000000};
 const rows=[{...base},{...base,code:'2892'}];
 applyOwnership(rows,fixture,'tse',d);
 assert.equal(qualify(rows[0],{ownershipLimit:5}),'no');
 assert.equal(qualify(rows[1],{ownershipLimit:5}),'yes');
 assert.equal(qualify(rows[0],{ownershipLimit:10}),'yes');
 assert.equal(qualify({...rows[0],ownershipPct:10},{ownershipLimit:10}),'no');
 assert.equal(qualify({...rows[0],ownershipPct:15},{ownershipLimit:15}),'no');
 assert.equal(qualify({...rows[0],ownershipDate:'20261202'},{ownershipLimit:15}),'missing');
 assert.equal(qualify(base,{ownershipLimit:15}),'missing');
 assert.equal(qualify({...rows[0],foreign:[-1,-2,1]},{ownershipLimit:10,foreign:true}),'no');
 assert.throws(()=>applyOwnership([{...base}],{...fixture,data:[]},'tse',d));
 console.log('22 ownership parser, coverage, stale date and strict-threshold fixture assertions passed (synthetic)');
}
async function main(){
for(const m of ['tse','otc']){
 const rows=normalize(get(m+'_quote'),get(m+'_master'),m).rows;
 check(m+' ownership '+d,()=>{
  assert(rows.every(x=>x.d===d),'ownership comparison requires same-session OHLCV');
  const {out,bad}=applyOwnership(rows,get(m+'_ownership_candidate'),m,d);
  const counts=[5,10,15].map(limit=>({strictlyBelow:limit,count:[...out.values()].filter(x=>x.pct<limit).length}));
  console.log(m,d,'OWNERSHIP validated coverage',out.size+'/'+rows.length,'invalid or conflicting ordinary rows',bad.size,'thresholds',JSON.stringify(counts),'sample',JSON.stringify([...out.entries()].slice(0,3)));
  for(const {strictlyBelow,count} of counts)assert.equal(rows.filter(x=>qualify(x,{ownershipLimit:strictlyBelow})==='yes').length,count,'app threshold count mismatch');
 });
 const f=check(m+' foreign '+ds.join('/'),()=>{
  const maps=ds.map((day,i)=>table(get(m+'_foreign'+(i?'_'+day:'')),'foreign',m,day));
  const {complete:covered}=applyForeignHistory(rows,ds,maps);
  console.log(m,'sessions',ds,'foreign coverage',covered+'/'+rows.length);
  // Distinguish missing source records from rejected parser rows. Do not
  // interpret absent records as zero or relax the existing acceptance gate.
  for(let i=0;i<ds.length;i++){
   const raw=get(m+'_foreign'+(i?'_'+ds[i]:''));
   const tables=Array.isArray(raw.tables)?raw.tables:[raw];
   const sourceCodes=new Set();
   for(const t of tables){
    const fields=Array.isArray(t.fields)?t.fields:[];
    const ci=fields.findIndex(x=>/代號|代碼/.test(x));
    if(ci<0||!Array.isArray(t.data))continue;
    for(const row of t.data)if(Array.isArray(row)&&/^\d{4}$/.test(String(row[ci]??'').trim()))sourceCodes.add(String(row[ci]).trim());
   }
   const absent=rows.filter(x=>!sourceCodes.has(x.code));
   const rejected=rows.filter(x=>sourceCodes.has(x.code)&&!Number.isFinite(maps[i][x.code]));
   const accepted=rows.filter(x=>Number.isFinite(maps[i][x.code]));
   console.log(m,'foreign session diagnostics',ds[i],JSON.stringify({accepted:accepted.length,absent:absent.length,presentButNotAccepted:rejected.length,absentSample:absent.slice(0,12).map(x=>x.code),rejectedSample:rejected.slice(0,12).map(x=>x.code)}));
  }
  // Keep parsed evidence available for partial intersection diagnostics, but
  // record the coverage failure independently and never relax the release gate.
  check(m+' foreign coverage '+ds.join('/'),()=>assert(covered>rows.length*.8,'foreign coverage must exceed 80%; actual '+covered+'/'+rows.length+' ('+(100*covered/rows.length).toFixed(4)+'%)'));
  return maps;
 });
 let mm=null;
 try{
  let map;
  if(m==='tse')map=tseMargin(get(m+'_margin'),d);
  else{
   // Replay actual official responses through the app's router; never call this a device/network test.
   const read=async url=>url.includes('/openapi/')?get('otc_margin'):get('otc_margin_dated_'+d);
   const selected=await fetchOtcMargin(rows,d,read);
   map=selected.map;
   const calls=[];
   const forced=await fetchOtcMargin(rows,d,async url=>{calls.push(url);if(url.includes('/openapi/'))throw Error('fixture: primary unavailable');return read(url)});
   assert.equal(calls.length,2,'fallback must use exactly two reads');
   assert(forced.source.startsWith('指定日官方報表'),'fallback source not reported');
   const allowed=new Set(rows.map(x=>x.code));
   const selectedOrdinary=Object.fromEntries(Object.entries(map).filter(([code])=>allowed.has(code)));
   assert.deepEqual(forced.map,selectedOrdinary,'same-session primary/fallback ordinary-share deltas differ');
   console.log('OTC MARGIN app router actual-response replay',JSON.stringify({date:d,selected: selected.source,forcedFallback:Object.keys(forced.map).length,mismatches:0,note:'captured official responses; primary failure injected; not Android live network'}));
  }
  for(const x of rows)if(map[x.code])Object.assign(x,map[x.code]);
  const credit=rows.filter(x=>x.margin!==undefined).length;
  console.log(m,d,'credit coverage',credit+'/'+rows.length);
  check(m+' credit coverage '+d,()=>assert(credit>rows.length*.7,'credit coverage below 70%'));mm=map;
 }catch(e){const msg=m+' credit '+d+': '+e.message;failures.push(msg);console.error(msg)}
 if(f&&mm){
  const options={red:true,green:true,ratio:.5,multiple:2,volume:true,lots:1000,foreign:true,margin:true,short:true};
  const counts={yes:0,no:0,missing:0};const hit=[];
  for(const x of rows){const verdict=qualify(x,options);assert(Object.hasOwn(counts,verdict),'unexpected filter result');counts[verdict]++;if(verdict==='yes')hit.push(x)}
  assert.equal(counts.yes+counts.no+counts.missing,rows.length);
  const gateOK=rows.filter(x=>x.foreign).length>rows.length*.8&&rows.filter(x=>x.margin!==undefined).length>rows.length*.7;
  console.log(m,'intersection diagnostics',JSON.stringify({date:d,coverageGatePassed:gateOK,universe:rows.length,counts,verifiedMatches:hit.map(x=>({code:x.code,foreign:x.foreign,margin:x.margin,short:x.short})),note:'verified matches only; missing candidates are not classified as matches; coverage failure remains blocking'}));
 }else console.log(m,'intersection NOT VERIFIED (required same-date feed could not be parsed)');
}
let now=Date.parse('2026-12-01T01:30:10Z'),t=(now-3000)*1000;
let q={symbol:'2330',type:'EQUITY',market:'TSE',date:'2026-12-01',lastTrade:{price:600,size:5,time:t},total:{tradeVolume:100,time:t},lastUpdated:t};
let stock={code:'2330',m:'tse'};assert(fugleQuote(q,stock,now).fresh);assert(!fugleQuote({...q,isTrial:true},stock,now).fresh);assert(!fugleQuote(q,stock,now+90000).fresh);assert.throws(()=>fugleQuote({...q,total:{}},stock,now));console.log('Fugle schema fixtures passed (not live authentication)');
assert.equal(failures.length,0,'Required independent chip checks failed: '+failures.join(' | '));

}
main().catch(e=>{console.error(e);process.exitCode=1});
