const fs=require('fs'),assert=require('assert');global.window={};global.localStorage={getItem:()=>null};
const {parseHoldings,holdingChange,normalize,archiveWeek,qualify}=require('../app/src/main/assets/radar.js');
const p='/tmp/wick-radar-probe/';
const get=k=>JSON.parse(fs.readFileSync(p+k+'.json','utf8'));
const weeks=parseHoldings(fs.readFileSync(p+'tdcc.json','utf8'));
let dates=Object.keys(weeks).sort().reverse(),d=dates[0];
assert(dates.length>=1);
let total=0,covered=0;
for(const m of ['tse','otc']){
 const rows=normalize(get(m+'_quote'),get(m+'_master'),m).rows;
 const n=rows.filter(x=>weeks[d][x.code]).length;
 total+=rows.length;covered+=n;
 console.log(m,'TDCC date',d,'single-week coverage',n+'/'+rows.length);
}
assert(covered>total*.85,'TDCC current snapshot coverage below 85%');
const row={code:'2330',d:'20261130'},fixture={'20261127':{'2330':{b:7000,s:1200}},'20261120':{'2330':{b:7100,s:1100}}};
assert.deepEqual(holdingChange(row,fixture),{big:-1,small:1,holdingDates:['20261127','20261120']});
assert.equal(holdingChange(row,{'20261127':fixture['20261127']}),null);
assert.equal(holdingChange(row,{'20261127':fixture['20261127'],'20261113':fixture['20261120']}),null);
assert.equal(holdingChange(row,{'20261127':fixture['20261127'],'20261125':fixture['20261120']}),null);
assert.equal(holdingChange({code:'2330',d:'20261220'},fixture),null);
assert.equal(holdingChange({code:'9999',d:'20261130'},fixture),null);
assert.throws(()=>parseHoldings('bad,data'));
console.log('TDCC live single-week coverage verified; 7 synthetic comparison/schema assertions passed; not live two-week history');

const historical={};
for(const d of ['20261120','20261127']){
 historical[d]=archiveWeek(fs.readFileSync(p+'tdcc_archive_'+d+'.json','utf8'),d);
 assert(Object.keys(historical[d]).length>1000);
}
assert.throws(()=>archiveWeek(fs.readFileSync(p+'tdcc_archive_20261120.json','utf8'),'20261127'));
if(d==='20261127'){
 const official=weeks[d],archive=historical[d],codes=Object.keys(official).sort();
 assert.deepEqual(Object.keys(archive).sort(),codes,'current archive/official coverage mismatch');
 for(const code of codes)assert.deepEqual(archive[code],official[code],'current archive/official aggregate mismatch '+code);
 console.log('TDCC 20261127 pinned archive matches official aggregates for',codes.length,'codes');
}
for(const m of ['tse','otc']){
 const rows=normalize(get(m+'_quote'),get(m+'_master'),m).rows;
 const comparable=rows.map(x=>({...x,d:'20261130',...holdingChange({...x,d:'20261130'},historical)})).filter(x=>x.holdingDates);
 assert(comparable.length>rows.length*.8,'historical coverage below 80%');
 const cfg={red:false,green:false,volume:false,big:true,small:true};
 const both=comparable.filter(x=>qualify(x,cfg)==='yes');
 assert.equal(both.length,comparable.filter(x=>x.big<0&&x.small>0).length);
 console.log(m,'archived 20261120 -> 20261127 coverage',comparable.length+'/'+rows.length,'big down',comparable.filter(x=>x.big<0).length,'small up',comparable.filter(x=>x.small>0).length,'both',both.length,JSON.stringify(both.slice(0,3).map(x=>({code:x.code,big:x.big,small:x.small}))));
}
console.log('Actual archived two-week TDCC records compared; historical prior is third-party archive, not live official historical endpoint');
