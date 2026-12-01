const fs=require('fs'),assert=require('assert');global.window={};global.localStorage={getItem:()=>null};
const {normalize,qualify,table,otcMargin,fugleQuote}=require('../app/src/main/assets/radar.js');
const get=k=>JSON.parse(fs.readFileSync('/tmp/wick-radar-probe/'+k+'.json','utf8'));
const ds=get('dates'),d=ds[0],failures=[];
function check(label,fn){try{return fn()}catch(e){const msg=label+': '+e.message;failures.push(msg);console.error(msg);return null}}
for(const m of ['tse','otc']){
 const rows=normalize(get(m+'_quote'),get(m+'_master'),m).rows;
 const f=check(m+' foreign '+ds.join('/'),()=>{
  const maps=ds.map((day,i)=>table(get(m+'_foreign'+(i?'_'+day:'')),'foreign',m,day));
  for(const x of rows){const a=maps.map(t=>t[x.code]);if(a.every(Number.isFinite))x.foreign=a}
  const covered=rows.filter(x=>x.foreign).length;
  console.log(m,'sessions',ds,'foreign coverage',covered+'/'+rows.length);
  assert(covered>rows.length*.8,'foreign coverage below 80%');return maps;
 });
 const mm=check(m+' credit '+d,()=>{
  const raw=get(m+'_margin');
  if(m==='tse'&&raw.stat&&raw.stat!=='OK')throw Error('official response stat='+String(raw.stat).slice(0,160)+'; same-day credit not verified');
  const map=m==='tse'?table(raw,'margin',m,d):otcMargin(raw,d);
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
