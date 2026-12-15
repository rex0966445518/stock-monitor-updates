const fs=require('fs'),assert=require('assert');global.window={};global.localStorage={getItem:()=>null};
const {parseHoldings,holdingChange,normalize,archiveWeek,qualify,pinnedArchive}=require('../app/src/main/assets/radar.js');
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
for(const d of ['20261120','20261127','20261204']){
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
// Validate the same actual trading date and ordinary-share universe as the daily
// integration gate. The historical archives are evidence, not a fixed scan date.
const markets=['tse','otc'].map(m=>({m,...normalize(get(m+'_quote'),get(m+'_master'),m)}));
const session=markets[0].d;
assert.equal(markets[1].d,session,'TDCC integration requires matching verified daily sessions');
const officialDate=dates.find(x=>x<=session);
assert(officialDate,'No official TDCC snapshot on or before verified trading session '+session);
// Independently verify the actual app's pinned fallback, without substituting it for the dynamic gate.
const pinned=pinnedArchive(officialDate);
if(pinned&&historical[pinned.d]){
 const compatible={[officialDate]:weeks[officialDate],[pinned.d]:historical[pinned.d]};
 for(const {m,rows} of markets){
  const matches=rows.filter(x=>holdingChange(x,compatible));
  assert(matches.length>rows.length*.8,'pinned TDCC comparison coverage below 80% '+m);
  console.log('TDCC pinned fallback actual data',m,session,officialDate,pinned.d,'coverage',matches.length+'/'+rows.length,'dynamic gate remains independent');
 }
}
// Exercise the actual production discovery/request code through a Node transport
// shim. This is a public-network integration test, not the Android WebView bridge.
// Keep the pinned snapshots above as regression evidence, but never let them
// conceal a broken dynamic discovery path in the release gate.
// Report only known endpoint stages and numeric response headers. No response
// body, credential, request URL or redirect target is written to CI logs.
// Keep HTTP status text unchanged for the production retry/404 policy.
function archiveHttpDiagnostic(url,response){
 const stage=url.startsWith('https://raw.githubusercontent.com/')?'csv-download':
  url.endsWith('/commits/main')?'commit-discovery':'year-directory';
 const numeric=name=>{const v=response.headers.get(name);return v!==null&&/^[0-9]{1,20}$/.test(v)?v:'unknown'};
 const remaining=numeric('x-ratelimit-remaining'),reset=numeric('x-ratelimit-reset'),retry=numeric('retry-after');
 const limited=response.status===429||((response.status===403)&&(remaining==='0'||retry!=='unknown'));
 return 'TDCC archive '+stage+' HTTP '+response.status+' rate-limit='+ (limited?'indicated':'not-confirmed')+
  ' remaining='+remaining+' reset-epoch='+reset+' retry-after-seconds='+retry;
}
{
 const fake=(status,headers)=>({status,headers:{get:k=>headers[k]??null}});
 assert.equal(archiveHttpDiagnostic('https://api.github.com/repos/wirelessr/tdcc-opendata-archive/commits/main',fake(403,{'x-ratelimit-remaining':'0','x-ratelimit-reset':'1234567890'})),
  'TDCC archive commit-discovery HTTP 403 rate-limit=indicated remaining=0 reset-epoch=1234567890 retry-after-seconds=unknown');
 assert(archiveHttpDiagnostic('https://api.github.com/repos/wirelessr/tdcc-opendata-archive/contents/snapshots/2026?ref=fixture',fake(403,{'retry-after':'60'})).includes('year-directory HTTP 403 rate-limit=indicated'));
 assert(archiveHttpDiagnostic('https://raw.githubusercontent.com/fixture',fake(429,{})).includes('csv-download HTTP 429 rate-limit=indicated'));
 assert(archiveHttpDiagnostic('https://raw.githubusercontent.com/fixture',fake(403,{'x-ratelimit-remaining':'bad-header'})).includes('rate-limit=not-confirmed remaining=unknown'));
 console.log('4 TDCC HTTP diagnostic fixture assertions passed');
}
async function dynamicArchiveIntegration(){
 const vm=require('node:vm');
 const context=vm.createContext({window:{},localStorage:{getItem:()=>null},setTimeout,clearTimeout,console});
 const permitted=url=>url==='https://api.github.com/repos/wirelessr/tdcc-opendata-archive/commits/main'
   ||/^https:\/\/api[.]github[.]com\/repos\/wirelessr\/tdcc-opendata-archive\/contents\/snapshots\/20[0-9]{2}[?]ref=[0-9a-f]{40}$/.test(url)
   ||/^https:\/\/raw[.]githubusercontent[.]com\/wirelessr\/tdcc-opendata-archive\/[0-9a-f]{40}\/snapshots\/20[0-9]{2}\/20[0-9]{2}-[0-9]{2}-[0-9]{2}[.]csv$/.test(url);
 context.Native=context.window.Native={get(id,url){
  (async()=>{
   if(!permitted(url))throw Error('unexpected archive URL');
   const response=await fetch(url,{redirect:'manual',signal:AbortSignal.timeout(25000),headers:{'User-Agent':'Mozilla/5.0 WickRadar/2.0','Accept':'application/json,text/csv,*/*'}});
   if(response.status!==200){console.error(archiveHttpDiagnostic(url,response));await response.body?.cancel();throw Error('HTTP '+response.status)}
   const reader=response.body.getReader(),chunks=[];let bytes=0;
   try{
    for(;;){const {done,value}=await reader.read();if(done)break;bytes+=value.byteLength;if(bytes>25000000){await reader.cancel();throw Error('archive response too large')}chunks.push(Buffer.from(value))}
   }finally{reader.releaseLock()}
   return Buffer.concat(chunks).toString('utf8');
  })().then(raw=>context.window.nativeReply(id,true,raw),e=>context.window.nativeReply(id,false,String(e.message)));
 }};
 vm.runInContext(fs.readFileSync(require.resolve('../app/src/main/assets/radar.js'),'utf8'),context);
 context.officialDate=officialDate;
 const picked=await vm.runInContext('discoverArchive(officialDate)',context);
 assert(permitted(picked.url),'archive planner returned unexpected URL');
 context.archiveUrl=picked.url;
 const raw=await vm.runInContext('request(archiveUrl)',context);
 const dynamic=archiveWeek(raw,picked.d);
 assert(Object.keys(dynamic).length>1000,'dynamic archive coverage too low');
 if(historical[picked.d]){
  assert.deepEqual(dynamic,historical[picked.d],'dynamic and pinned aggregates differ for the same snapshot');
  console.log('TDCC dynamic archive agrees with pinned snapshot',picked.d);
 }
 console.log('TDCC dynamic public discovery verified',picked.d,'commit',picked.sha,'valid codes',Object.keys(dynamic).length);
 return {date:picked.d,data:dynamic};
}
(async()=>{
const dynamic=await dynamicArchiveIntegration();
const available={...Object.fromEntries(Object.entries(historical).filter(([day])=>day<officialDate)),[dynamic.date]:dynamic.data,...weeks};
const cfg={red:false,green:false,volume:false,big:true,small:true};
for(const {m,rows} of markets){
 assert(rows.every(x=>x.d===session),'TDCC rows must retain verified daily date');
 const comparable=rows.map(x=>({...x,...holdingChange(x,available)})).filter(x=>x.holdingDates);
 assert(comparable.length>rows.length*.8,'TDCC current two-week coverage below 80% for '+m+' session '+session+' latest official '+officialDate+'; missing compatible prior week or stale data');
 assert(comparable.every(x=>x.holdingDates[0]===officialDate&&x.holdingDates[1]===dynamic.date),'TDCC comparison did not use verified dynamic prior week');
 const both=comparable.filter(x=>qualify(x,cfg)==='yes');
 assert.equal(both.length,comparable.filter(x=>x.big<0&&x.small>0).length);
 console.log(m,'TDCC actual session',session,'weeks',comparable[0].holdingDates.join(' -> '),'coverage',comparable.length+'/'+rows.length,'big down',comparable.filter(x=>x.big<0).length,'small up',comparable.filter(x=>x.small>0).length,'both',both.length,JSON.stringify(both.slice(0,3).map(x=>({code:x.code,big:x.big,small:x.small}))));
}
console.log('Actual TDCC comparison verified against daily session and dynamically resolved public archive; not Android network or physical-device acceptance');
})().catch(e=>{console.error(e);process.exitCode=1});
