const fs=require('fs'),assert=require('assert');global.window={};global.localStorage={getItem:()=>null};
const {normalize,qualify,table,otcMargin,fugleQuote}=require('../app/src/main/assets/radar.js');
const get=k=>JSON.parse(fs.readFileSync('/tmp/wick-radar-probe/'+k+'.json','utf8'));
const ds=get('dates'),d=ds[0];for(const m of ['tse','otc']){
 const rows=normalize(get(m+'_quote'),get(m+'_master'),m).rows;
 const f=ds.map((day,i)=>table(get(m+'_foreign'+(i?'_'+day:'')),'foreign',m,day));
 const mm=m==='tse'?table(get('tse_margin'),'margin',m,d):otcMargin(get('otc_margin'),d);
 for(const x of rows){let a=f.map(t=>t[x.code]);if(a.every(Number.isFinite))x.foreign=a;if(mm[x.code])Object.assign(x,mm[x.code]);}
 let covered=rows.filter(x=>x.foreign).length, credit=rows.filter(x=>x.margin!==undefined).length;
 assert(covered>rows.length*.8,'foreign coverage below 80%');assert(credit>rows.length*.7,'credit coverage below 70%');
 let hit=rows.filter(x=>qualify(x,{red:true,green:true,ratio:.5,multiple:2,volume:true,lots:1000,foreign:true,margin:true,short:true})==='yes');
 console.log(m,'sessions',ds,'foreign coverage',covered+'/'+rows.length,'credit coverage',credit+'/'+rows.length,'intersection',hit.length,JSON.stringify(hit.map(x=>({code:x.code,foreign:x.foreign,margin:x.margin,short:x.short}))));
}
let now=Date.parse('2026-12-01T01:30:10Z'),t=(now-3000)*1000;
let q={symbol:'2330',type:'EQUITY',market:'TSE',date:'2026-12-01',lastTrade:{price:600,time:t},total:{tradeVolume:100,time:t},lastUpdated:t};
let stock={code:'2330',m:'tse'};assert(fugleQuote(q,stock,now).fresh);assert(!fugleQuote({...q,isTrial:true},stock,now).fresh);assert(!fugleQuote(q,stock,now+90000).fresh);assert.throws(()=>fugleQuote({...q,total:{}},stock,now));console.log('Fugle schema fixtures passed (not live authentication)');
