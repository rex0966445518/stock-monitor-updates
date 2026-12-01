const fs=require('fs'),assert=require('assert');global.window={};global.localStorage={getItem:()=>null};
const {parseHoldings,holdingChange,normalize}=require('../app/src/main/assets/radar.js');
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
