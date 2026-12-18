global.window={};const assert=require('assert');global.localStorage={getItem:()=>null};const {qualify,date,n,quoteFresh}=require('../app/src/main/assets/radar.js');let p={red:true,green:true,ratio:.5,multiple:2,volume:true,lots:1000,foreign:true};let x={o:10,c:11,ratio:.7,multiple:4,v:1000001,foreign:[-1,-2,-3]};assert.equal(qualify(x,p),'yes');assert.equal(qualify({...x,v:1000000},p),'no');assert.equal(qualify({...x,foreign:undefined},p),'missing');assert.equal(qualify({...x,foreign:[-1,0,-3]},p),'no');assert.equal(qualify({...x,c:10},p),'no');assert.equal(qualify(x,{...p,red:false}),'no');assert.equal(date('1151130'),'20261130');assert.equal(n('--'),null);let t={year:'2026',month:'12',day:'01',hour:'09',minute:'30',second:'30'};assert(quoteFresh({d:'20261201',t:'09:30:01'},t));assert(!quoteFresh({d:'20261130',t:'09:30:01'},t));assert(!quoteFresh({d:'20261201',t:'09:28:01'},t));console.log('11 assertions passed');
const {sortMatches}=require('../app/src/main/assets/radar.js');
const onlyVolume={red:false,green:false,ratio:.5,multiple:2,volume:true,lots:1000};
const flat={code:'2330',o:10,c:10,ratio:0,multiple:null,v:1000001};
assert.equal(qualify(flat,onlyVolume),'yes');
assert.equal(qualify({...flat,v:1000000},onlyVolume),'no');
assert.equal(qualify({...x,ratio:0,multiple:0},onlyVolume),'yes');
assert.equal(qualify(flat,{...onlyVolume,volume:false}),'yes');
assert.equal(qualify({...flat,foreign:[-1,-2,-3]},{...onlyVolume,volume:false,foreign:true}),'yes');
assert.equal(qualify(flat,{...onlyVolume,volume:false,foreign:true}),'missing');
assert.equal(qualify({...flat,short:1},{...onlyVolume,volume:false,short:true}),'yes');
assert.equal(qualify({...flat,margin:-1},{...onlyVolume,volume:false,margin:true}),'yes');
assert.equal(qualify({...flat,big:-.1,small:.2},{...onlyVolume,volume:false,big:true,small:true}),'yes');
assert.equal(qualify({...flat,big:-.1,small:-.2},{...onlyVolume,volume:false,big:true,small:true}),'no');
assert.equal(qualify(flat,{...onlyVolume,red:true}),'no');
assert.equal(sortMatches([{...flat,code:'1111',ratio:1,v:1000001},{...flat,code:'2222',ratio:0,v:2000000}],onlyVolume)[0].code,'2222');
console.log('12 optional-filter regression assertions passed');
const {retryableRead,retryReadDelay}=require('../app/src/main/assets/radar.js');
for(const msg of ['逾時','Read timed out','HTTP 503','HTTP 520','HTTP 522','HTTP 525','Connection reset'])assert(retryableRead(Error(msg)));
for(const msg of ['HTTP 429','HTTP 403','HTTP 401','HTTP 404','HTTP 521','HTTP 526','SSLHandshakeException: certificate validation failed','禁止網址','資料過大'])assert(!retryableRead(Error(msg)));
assert.equal(retryReadDelay(Error('HTTP 522')),120000);
assert.equal(retryReadDelay(Error('HTTP 503')),3000);
assert.equal(retryReadDelay(Error('HTTP 525')),3000);
console.log('19 read-retry policy assertions passed; bounded HTTP 522/525 retries; no retry of auth/rate/certificate validation errors');

const {dailySignals}=require('../app/src/main/assets/radar.js');
const weak={o:100,h:101,l:95,c:96,v:1500000,ratio:1/6,multiple:.25};
const none={red:false,green:false,volume:false};
assert.deepEqual(dailySignals(weak),{bearClose:true,retreat:true,lowZone:true,bearBody:true});
for(const k of ['bearClose','retreat','lowZone','bearBody'])assert.equal(qualify(weak,{...none,[k]:true}),'yes');
assert.equal(qualify({...weak,c:100},{...none,bearClose:true}),'no');
assert.equal(qualify({...weak,h:null},{...none,retreat:true}),'missing');
assert.equal(qualify({...weak,o:100,h:100,l:100,c:100},{...none,lowZone:true}),'no');
assert.equal(qualify({...weak,c:98},{...none,lowZone:true}),'no');
assert.equal(qualify(weak,{...none,red:true,ratio:.5,multiple:2,bearClose:true}),'no');
assert.equal(qualify(weak,{...none,volume:true,lots:2000,retreat:true}),'no');
assert(retryableRead(Error('Connection refused')));
assert(retryableRead(Error('Failed to connect to www.twse.com.tw')));
console.log('13 additional daily signal and connection refusal regression assertions passed');

const {watchInsert,watchKey,WATCH_MAX}=require('../app/src/main/assets/radar.js');
let list={};for(let i=0;i<20;i++)assert.equal(watchInsert(list,{code:String(1000+i),name:'test',m:'tse'},20),'added');
assert.equal(Object.keys(list).length,20);assert.equal(WATCH_MAX,20000);
assert.equal(watchInsert(list,{code:'1000',m:'tse'}),'exists');
assert.equal(watchInsert(list,{code:'1020',m:'otc'},20),'full');
delete list[watchKey({code:'1000',m:'tse'})];assert.equal(watchInsert(list,{code:'1020',m:'otc'}),'added');
assert.equal(Object.keys(list).length,20);
console.log('25 watch-list capacity, duplicate and remove/re-add assertions passed');

const {datedTseRows,reconcileTse}=require('../app/src/main/assets/radar.js');
const d='20261201',fields=['收盤價','證券名稱','成交股數','證券代號','開盤價','最高價','最低價'];
const master=Array.from({length:110},(_,i)=>({'公司代號':String(1000+i)}));
const data=master.map(x=>['10.5','test','1,234,567',x['公司代號'],'10','11','9']);
const report={stat:'OK',date:d,tables:[{fields:['指數'],data:[['x']]},{fields,data}]};
const fixed=reconcileTse(report,d,master,110);
assert.equal(fixed.value.rows.length,110);
assert.equal(fixed.value.rows[0].v,1234567);
assert.equal(fixed.value.rows[0].o,10);
assert.equal(fixed.value.rows[0].c,10.5);
assert.throws(()=>datedTseRows({...report,date:'20261130'},d));
assert.throws(()=>datedTseRows({...report,date:undefined},d));
assert.throws(()=>datedTseRows({...report,stat:'error'},d));
assert.throws(()=>datedTseRows({...report,tables:[{fields:fields.slice(1),data}]},d));
assert.throws(()=>datedTseRows({...report,tables:[report.tables[1],report.tables[1]]},d));
assert.throws(()=>datedTseRows({...report,tables:[{...report.tables[1],date:'20261130'}]},d));
assert.throws(()=>reconcileTse(report,d,master,140));
console.log('11 dated TWSE close fallback schema, date, units and coverage assertions passed (synthetic)');
// A missing optional inner date is compatible; an explicitly invalid date is not.
for(const value of [null,'',0,false,undefined])assert.throws(()=>datedTseRows({...report,tables:[{...report.tables[1],date:value}]},d));
assert.equal(datedTseRows({...report,tables:[{...report.tables[1],date:d}]},d).length,110);
assert.equal(datedTseRows(report,d).length,110);
console.log('7 dated TWSE explicit inner date regression assertions passed (synthetic)');
// A valid outer status cannot certify a contradictory nested close table.
for(const stat of ['ERROR',null,false,0,'',undefined])assert.throws(()=>datedTseRows({...report,tables:[{...report.tables[1],stat}]},d),/行情表狀態不符/);
assert.equal(datedTseRows({...report,tables:[{...report.tables[1],stat:'OK'}]},d).length,110);
assert.equal(datedTseRows({...report,tables:[null,0,false,[],report.tables[1]]},d).length,110);
assert.throws(()=>datedTseRows({...report,tables:[null,0,false,[]]},d),/欄位未驗證/);
console.log('9 dated TWSE nested status and malformed table assertions passed (synthetic)');

const {tseMargin,otcMargin}=require('../app/src/main/assets/radar.js');
const creditRows=Array.from({length:110},(_,i)=>({Date:d,SecuritiesCompanyCode:String(1000+i),MarginPurchaseBalancePreviousDay:'100',MarginPurchaseBalance:'98',ShortSaleBalancePreviousDay:'10',ShortSaleBalance:'13'}));
assert.deepEqual(otcMargin(creditRows,d)['1000'],{margin:-2,short:3});
assert.throws(()=>otcMargin(creditRows,'20261202'),/要求 20261202，實際 20261201/);
assert.throws(()=>otcMargin([],d),/缺日期/);
assert.throws(()=>otcMargin(creditRows.slice(0,99),d),/有效筆數不足/);
assert.deepEqual(otcMargin([...creditRows,{...creditRows[0],Date:'20261130',MarginPurchaseBalance:'999'}],d)['1000'],{margin:-2,short:3});
assert.throws(()=>otcMargin(creditRows.map(x=>({...x,SecuritiesCompanyCode:''})),d),/有效筆數不足/);
assert.throws(()=>tseMargin({stat:'很抱歉，沒有符合條件的資料'},d),/官方回覆/);
assert.throws(()=>tseMargin({stat:'OK',date:'20261130'},d),/實際 20261130/);
assert.throws(()=>tseMargin({stat:'OK'},d),/缺日期/);
const creditTable={stat:'OK',date:d,fields:['股票代號','前日餘額','今日餘額','前日餘額','今日餘額'],data:creditRows.map(x=>[x.SecuritiesCompanyCode,'100','98','10','13'])};
assert.deepEqual(tseMargin(creditTable,d)['1000'],{margin:-2,short:3});
console.log('10 credit date, missing data, coverage and parsing assertions passed (synthetic)');

const {latestOfficialDate}=require('../app/src/main/assets/radar.js');
{
 const today='20261202',row={Date:'1151201',TradeVolume:'12604360605',Transaction:'4524685',TAIEX:'41540.04'};
 assert.equal(latestOfficialDate([row],today),'20261201');
 assert.equal(latestOfficialDate([{...row,Date:'1151130'},row],today),'20261201');
 assert.equal(latestOfficialDate([row],'20261205'),'20261201');
 assert.throws(()=>latestOfficialDate([],today));
 assert.throws(()=>latestOfficialDate({stat:'OK'},today));
 assert.throws(()=>latestOfficialDate([{...row,Date:'1151203'}],today));
 assert.throws(()=>latestOfficialDate([{...row,Date:'1151131'}],today));
 assert.throws(()=>latestOfficialDate([{...row,TradeVolume:'--'}],today));
 assert.throws(()=>latestOfficialDate([{...row,Transaction:'0'}],today));
 console.log('9 independent official latest-session reference assertions passed (synthetic)');
 assert.throws(()=>latestOfficialDate([row],'20261232'));
 assert.throws(()=>latestOfficialDate([{...row,TradeVolume:'1.5'}],today));
 assert.throws(()=>latestOfficialDate([{...row,Transaction:'2.5'}],today));
 assert.throws(()=>latestOfficialDate([{...row,TradeVolume:'9007199254740992'}],today));
 assert.throws(()=>latestOfficialDate([{...row,Transaction:'9007199254740992'}],today));
 assert.throws(()=>latestOfficialDate([row,{...row,Date:'20261201',Transaction:'4524686'}],today));
 assert.throws(()=>latestOfficialDate([row,{...row,TAIEX:'41541.04'}],today));
 assert.equal(latestOfficialDate([row,{...row,Date:'20261201',TradeVolume:'12,604,360,605'}],today),'20261201');
 console.log('8 independent market-reference integer/date/duplicate regression assertions passed (synthetic)');
}


{
 const {normalize}=require('../app/src/main/assets/radar.js');
 const master=Array.from({length:1000},(_,i)=>({'公司代號':String(1000+i)}));
 for(const market of ['tse','otc']){
  const rows=master.map(x=>market==='tse'?{Date:'20261201',Code:x['公司代號'],Name:'fixture',OpeningPrice:'10',HighestPrice:'11',LowestPrice:'9',ClosingPrice:'10.5',TradeVolume:'1000000'}:{Date:'20261201',SecuritiesCompanyCode:x['公司代號'],CompanyName:'fixture',Open:'10',High:'11',Low:'9',Close:'10.5',TradingShares:'1000000'});
  assert.equal(normalize(rows,master,market).rows.length,1000);
  assert.equal(normalize(rows.slice(0,900),master,market).rows.length,900);
  assert.throws(()=>normalize(rows.slice(0,899),master,market),/覆蓋不足90%/);
  assert.throws(()=>normalize(rows.slice(0,101),master,market),/覆蓋不足90%/);
  assert.throws(()=>normalize([...rows.slice(0,899),rows[0]],master,market),/覆蓋不足90%/);
 }
 console.log('10 ordinary-share coverage regression assertions passed (synthetic)');
}

{
 const {normalize,n}=require('../app/src/main/assets/radar.js');
 assert.equal(n('1,234,567'),1234567);
 assert.equal(n('-1,234.50'),-1234.5);
 assert.equal(n('1,2,3'),null);
 assert.equal(n('1234,567'),null);
 assert.equal(n('9'.repeat(310)),null);
 const master=Array.from({length:110},(_,i)=>({'公司代號':String(1000+i)}));
 for(const market of ['tse','otc']){
  const rows=master.map(x=>market==='tse'?{Date:'20261201',Code:x['公司代號'],Name:'fixture',OpeningPrice:'10',HighestPrice:'11',LowestPrice:'9',ClosingPrice:'10.5',TradeVolume:'1000000'}:{Date:'20261201',SecuritiesCompanyCode:x['公司代號'],CompanyName:'fixture',Open:'10',High:'11',Low:'9',Close:'10.5',TradingShares:'1000000'});
  const key=market==='tse'?'TradeVolume':'TradingShares';
  for(const v of ['1,2,3','1000000.5','9'.repeat(310),'9007199254740992','0']){
   const changed=[{...rows[0],[key]:v},...rows.slice(1)];
   assert.equal(normalize(changed,master,market).rows.some(x=>x.code==='1000'),false);
  }
  assert.equal(normalize([{...rows[0],[key]:'1,234,567'},...rows.slice(1)],master,market).rows[0].v,1234567);
 }
 console.log('17 strict numeric and integer-share regression assertions passed (synthetic)');
}


{
 const {date,normalize,holdingChange}=require('../app/src/main/assets/radar.js');
 for(const x of ['20261201','1151201','2026-12-01','115/12/01','115.12.1',1151201])assert.equal(date(x),'20261201');
 assert.equal(date('2024-02-29'),'20240229');
 for(const x of ['2026-02-29','115/11/31','20260001','20261301','20261200','prefix20261201','2026-12/01','2026 12 01','20261201x','',null])assert.equal(date(x),null);
 const master=Array.from({length:110},(_,i)=>({'公司代號':String(1000+i)}));
 for(const market of ['tse','otc']){
  const rows=master.map(x=>market==='tse'?{Date:'20261201',Code:x['公司代號'],Name:'fixture',OpeningPrice:'10',HighestPrice:'11',LowestPrice:'9',ClosingPrice:'10.5',TradeVolume:'1000000'}:{Date:'20261201',SecuritiesCompanyCode:x['公司代號'],CompanyName:'fixture',Open:'10',High:'11',Low:'9',Close:'10.5',TradingShares:'1000000'});
  const v=normalize([{...rows[0],Date:'20261299'},{...rows[1],Date:'x20261201'},...rows.slice(2)],master,market);
  assert.equal(v.d,'20261201');
  assert.equal(v.rows.length,108);
 }
 const w={'20261127':{'2330':{b:7000,s:1200}},'20261120':{'2330':{b:7100,s:1100}},'20261131':{'2330':{b:1,s:1}}};
 assert.deepEqual(holdingChange({code:'2330',d:'20261201'},w),{big:-1,small:1,holdingDates:['20261127','20261120']});
 assert.equal(holdingChange({code:'2330',d:'20261299'},w),null);
 console.log('24 strict calendar-date and malformed-cache assertions passed (synthetic)');
}

{
 const {table,tseMargin,otcMargin}=require('../app/src/main/assets/radar.js');
 const d='20261201',codes=Array.from({length:110},(_,i)=>String(1000+i));
 const f={date:d,fields:['證券代號','外陸資買賣超股數'],data:codes.map(c=>[c,'-1,000'])};
 assert.equal(table(f,'foreign','tse',d)['1000'],-1000);
 for(const v of ['-0.5','9007199254740992','1,2,3']){
  assert.equal(table({...f,data:[[codes[0],v],...f.data.slice(1)]},'foreign','tse',d)['1000'],undefined);
 }
 assert.equal(table({...f,data:[...f.data,[codes[0],'100'],[codes[0],'-1000']]},'foreign','tse',d)['1000'],undefined);
 assert.equal(table({...f,data:[...f.data,[codes[0],'-1000']]},'foreign','tse',d)['1000'],-1000);
 const t={stat:'OK',date:d,fields:['股票代號','前日餘額','今日餘額','前日餘額','今日餘額'],data:codes.map(c=>[c,'100','98','10','13'])};
 const o=codes.map(c=>({Date:d,SecuritiesCompanyCode:c,MarginPurchaseBalancePreviousDay:'100',MarginPurchaseBalance:'98',ShortSaleBalancePreviousDay:'10',ShortSaleBalance:'13'}));
 for(const v of ['-1','98.5','9007199254740992']){
  assert.equal(tseMargin({...t,data:[[codes[0],'100',v,'10','13'],...t.data.slice(1)]},d)['1000'],undefined);
  assert.equal(otcMargin([{...o[0],MarginPurchaseBalance:v},...o.slice(1)],d)['1000'],undefined);
 }
 assert.equal(tseMargin({...t,data:[...t.data,[codes[0],'100','110','10','13']]},d)['1000'],undefined);
 assert.equal(otcMargin([...o,{...o[0],MarginPurchaseBalance:'110'}],d)['1000'],undefined);
 assert.deepEqual(tseMargin({...t,data:[...t.data,t.data[0]]},d)['1000'],{margin:-2,short:3});
 assert.deepEqual(otcMargin([...o,o[0]],d)['1000'],{margin:-2,short:3});
 console.log('16 strict integer and duplicate-conflict chip assertions passed (synthetic)');
 // A combined total can have the opposite sign to foreign excluding dealers.
 const combined='外資及陸資買賣超股數',exclusive='外資及陸資買賣超股數(不含外資自營商)';
 for(const market of ['tse','otc']){
  const reordered={date:d,fields:['證券代號',combined,exclusive],data:codes.map(c=>[c,'1000','-1000'])};
  assert.equal(table(reordered,'foreign',market,d)['1000'],-1000);
  assert.equal(table({...reordered,fields:['證券代號',exclusive,combined],data:codes.map(c=>[c,'-1000','1000'])},'foreign',market,d)['1000'],-1000);
  assert.throws(()=>table({...reordered,fields:['證券代號',exclusive,exclusive]},'foreign',market,d));
  assert.throws(()=>table({...reordered,fields:['證券代號',combined,'外陸資買賣超股數']},'foreign',market,d));
  assert.equal(table(f,'foreign',market,d)['1000'],-1000);
 }
 console.log('10 foreign column specificity and ambiguity assertions passed (synthetic)');
 // The integration parser must reject a contradictory parent report even
 // when its nested table carries the requested session.
 for(const market of ['tse','otc']){
  assert.equal(table({date:d,tables:[f]},'foreign',market,d)['1000'],-1000);
  assert.equal(table({tables:[f]},'foreign',market,d)['1000'],-1000);
  for(const wrong of ['20261130','20261232',null]){
   assert.throws(()=>table({date:wrong,tables:[f]},'foreign',market,d));
  }
 }
 assert.throws(()=>table({stat:'查無資料',date:d,tables:[f]},'foreign','tse',d));
 assert.equal(table({stat:'OK',date:d,tables:[f]},'foreign','tse',d)['1000'],-1000);
 console.log('12 parent report date and status assertions passed (synthetic)');
}

{
 const {normalize}=require('../app/src/main/assets/radar.js');
 const master=Array.from({length:120},(_,i)=>({'公司代號':String(1000+i)}));
 for(const market of ['tse','otc']){
  const rows=master.map(x=>market==='tse'?{Date:'20261201',Code:x['公司代號'],Name:'fixture',OpeningPrice:'10',HighestPrice:'11',LowestPrice:'9',ClosingPrice:'10.5',TradeVolume:'1000000'}:{Date:'20261201',SecuritiesCompanyCode:x['公司代號'],CompanyName:'fixture',Open:'10',High:'11',Low:'9',Close:'10.5',TradingShares:'1000000'});
  const vk=market==='tse'?'TradeVolume':'TradingShares',hk=market==='tse'?'HighestPrice':'High';
  const has=a=>normalize(a,master,market).rows.some(x=>x.code==='1000');
  assert.equal(normalize([...rows,rows[0]],master,market).rows.length,120);
  assert(has([...rows,{...rows[0],[vk]:'1,000,000'}]));
  assert(!has([...rows,{...rows[0],[hk]:'12'}]));
  assert(!has([{...rows[0],[hk]:'12'},...rows]));
  assert(!has([...rows,{...rows[0],[vk]:'2000000'},rows[0]]));
  assert(has([...rows,{...rows[0],Date:'20261130',[vk]:'2000000'}]));
  assert(!has([...rows,{...rows[0],[vk]:'--'}]));
  assert(!has([{...rows[0],[vk]:'--'},...rows]));
  assert.throws(()=>normalize([...rows.slice(0,108),{...rows[0],[vk]:'2000000'}],master,market),/覆蓋不足90%/);
 }
 console.log('18 daily OHLCV duplicate-conflict and coverage assertions passed (synthetic)');
}

{
 const {datedMarketReference}=require('../app/src/main/assets/radar.js');
 const row=['115/12/02','2,000','4,000','20','40,001.00','1'];
 const prev=['115/12/01','1,000','2,000','10','40,000.00','1'];
 const j={stat:'OK',date:'20261201',fields:['日期','成交股數','成交金額','成交筆數','發行量加權股價指數','漲跌點數'],data:[prev,row]};
 const verify=x=>datedMarketReference(x,'20261202','20261202');
 assert.equal(verify(j),'20261202');
 assert.equal(verify({...j,data:[prev,row,row]}),'20261202');
 for(const bad of [{...j,stat:'error'},{...j,date:'20261101'},{...j,fields:j.fields.slice(0,4)},{...j,data:[prev]},{...j,data:[row,['115/12/03',...row.slice(1)]]},{...j,data:[row,['115/12/02','3,000',...row.slice(2)]]},{...j,data:[['115/12/02','2,0,0',...row.slice(2)]]},{...j,data:[['115/12/02','2.5',...row.slice(2)]]}])assert.throws(()=>verify(bad));
 console.log('10 independently dated market-reference assertions passed (synthetic)');
}

{
 // Real Dec 7 shape: the requested date selects a month, not a single day.
 const {marketReferenceAnchor,datedMarketReference,calendarSessions}=require('../app/src/main/assets/radar.js');
 const fields=['日期','成交股數','成交金額','成交筆數','發行量加權股價指數'];
 const report={stat:'OK',date:'20261204',fields,data:['01','02','03','04','07'].map(d=>['115/12/'+d,'2,000','3,000','100','22,000.50'])};
 const target='20261204',today='20261207';
 assert.equal(marketReferenceAnchor(target,target,today),target);
 assert.equal(marketReferenceAnchor(target,today,today),today);
 assert.equal(marketReferenceAnchor(today,today,today),null);
 assert.equal(marketReferenceAnchor(today,target,today),null);
 assert.equal(datedMarketReference(report,marketReferenceAnchor(target,target,today),today),today);
 assert.deepEqual(calendarSessions(report,today),[today,target,'20261203']);
 assert.throws(()=>calendarSessions(report,target));
 assert.throws(()=>datedMarketReference(report,target,'20261206'));
 assert.throws(()=>marketReferenceAnchor(target,'20261208',today));
 assert.throws(()=>marketReferenceAnchor('20261208',target,today));
 assert.throws(()=>marketReferenceAnchor(target,'20261232',today));
 assert.equal(datedMarketReference({...report,data:report.data.slice(0,4)},target,today),target);
 console.log('12 lagging market-reference and same-month calendar assertions passed (synthetic)');
 const stale='20261130',now='20261205';
 assert.equal(marketReferenceAnchor(stale,stale,now),now);
 assert.equal(marketReferenceAnchor(stale,'20261204',now),'20261204');
 assert.equal(datedMarketReference({...report,data:report.data.slice(0,4)},now,now,stale),'20261204');
 assert.throws(()=>datedMarketReference({...report,data:[]},now,now,stale));
 assert.throws(()=>datedMarketReference({...report,date:stale},now,now,stale));
 assert.throws(()=>datedMarketReference(report,now,now,stale));
 assert.throws(()=>datedMarketReference({...report,data:report.data.slice(0,4)},now,now,'20261203'));
 assert.equal(marketReferenceAnchor('20261231','20261231','20270102'),'20270102');
 console.log('8 cross-month market-reference assertions passed (synthetic)');
}

{
 const {parseHoldings}=require('../app/src/main/assets/radar.js');
 const header='資料日期,證券代號,持股分級,人數,股數,占集保庫存數比例%';
 const day='20261127',code='1000';
 const rows=Array.from({length:120},(_,i)=>Array.from({length:15},(_,k)=>[day,String(1000+i),k+1,1,100,k===14?86:1].join(','))).flat();
 const read=rs=>parseHoldings([header,...rs].join('\n'))[day];
 const good=rows[0];
 assert.equal(Object.keys(read(rows)).length,120);
 assert.deepEqual(read([...rows,good])[code],read(rows)[code]);
 for(const invalid of ['--','-1','101','1,2,3','2']){
  const bad=[day,code,1,1,100,invalid].join(',');
  assert.equal(read([...rows,bad])[code],undefined);
  assert.equal(read([bad,...rows])[code],undefined);
 }
 assert.equal(Object.keys(read([...rows,[day,code,1,1,100,'--'].join(',')])).length,119);
 console.log('13 TDCC malformed and conflicting tier duplicate regression assertions passed (synthetic)');
 // A malformed quote must reject the complete report, not be stripped
 // from a numeric field or swallow records until the end of the file.
 const base=[header,...rows].join('\n');
 for(const bad of ['"1','1""','"1"0','"1" ','1"2"'])
  assert.throws(()=>parseHoldings(base+'\n'+[day,code,1,1,100,bad].join(',')),/集保 CSV 引號/);
 const quoted=[header,...rows.map(r=>r.split(',').map(v=>'"'+v+'"').join(','))].join('\r\n');
 assert.equal(Object.keys(parseHoldings(quoted)[day]).length,120);
 assert.deepEqual(parseHoldings(quoted)[day][code],read(rows)[code]);
 assert.deepEqual(parseHoldings(quoted+'\r\n')[day][code],read(rows)[code]);
 assert.deepEqual(parseHoldings(base+'\n')[day][code],read(rows)[code]);
 console.log('9 TDCC CSV quote and line-ending regression assertions passed (synthetic)');
 // Validate integer holder/share counts and exact two-decimal percentage
 // precision before accepting or collapsing an identified duplicate tier.
 for(const [holders,shares,pct] of [
  ['--',100,1],[-1,100,1],[1.5,100,1],[1,'--',1],[1,-1,1],
  [1,100.5,1],[1,'9007199254740993',1],[1,100,'1.001'],
  [2,100,1],[1,101,1]
 ]){
  const bad=[day,code,1,holders,shares,pct].join(',');
  assert.equal(read([...rows,bad])[code],undefined);
  assert.equal(read([bad,...rows])[code],undefined);
 }
 assert.deepEqual(read([...rows,[day,code,1,'01','0100','1.00'].join(',')])[code],read(rows)[code]);
 const changed=rows.map((r,i)=>i===0?[day,code,1,1,100,'1.01'].join(','):r);
 assert.equal(read(changed)[code].s,301);
 console.log('22 TDCC count, precision and duplicate consistency assertions passed (synthetic)');
 // Header fields are positional: do not accept unrelated or swapped columns.
 for(const bad of [header.replace('人數','成交量'),header.replace('股數','成交額'),header.replace('人數,股數','股數,人數'),header.replace('資料日期','錯誤日期'),header.replace('證券代號','其他代號'),header.replace('持股分級','其他分級'),header.replace('占集保庫存數比例%','其他比例')])
  assert.throws(()=>parseHoldings([bad,...rows].join('\n')),/集保欄位未驗證/);
 assert.deepEqual(parseHoldings('\uFEFF'+base)[day][code],read(rows)[code]);
 assert.deepEqual(parseHoldings([header.split(',').map(v=>'"'+v+'"').join(','),...rows].join('\n'))[day][code],read(rows)[code]);
 console.log('9 TDCC exact positional header assertions passed (synthetic)');

}

{
 const {readHoldingCache,holdingChange}=require('../app/src/main/assets/radar.js');
 const weeks={'20261127':{'2330':{b:7000,s:1200}},'20261120':{'2330':{b:7100,s:1100}}};
 const origins={'20261127':'集保官方','20261120':'TDCC 公開歷史備份（GitHub）'};
 const cache=entries=>({getItem:k=>entries[k]??null});
 const legacy=cache({weeksV2:JSON.stringify(weeks),weekOriginsV1:JSON.stringify(origins)});
 const row={code:'2330',d:'20261203'};
 assert.deepEqual(readHoldingCache(legacy),{weeks:{},origins:{}});
 assert.equal(holdingChange(row,readHoldingCache(legacy).weeks),null);
 const v3=cache({wickHoldingCacheV3:JSON.stringify({weeks,origins})});
 assert.deepEqual(readHoldingCache(v3),{weeks:{},origins:{}});
 assert.equal(holdingChange(row,readHoldingCache(v3).weeks),null);
 const v4=cache({wickHoldingCacheV4:JSON.stringify({weeks,origins})});
 assert.deepEqual(readHoldingCache(v4),{weeks:{},origins:{}});
 assert.equal(holdingChange(row,readHoldingCache(v4).weeks),null);
 const load=v=>readHoldingCache(cache({wickHoldingCacheV5:JSON.stringify(v)}));
 assert.deepEqual(load({weeks,origins}),{weeks,origins});
 assert.deepEqual(holdingChange(row,load({weeks,origins}).weeks),{big:-1,small:1,holdingDates:['20261127','20261120']});
 for(const bad of [null,[],{weeks},{weeks:[],origins},{weeks,origins:[]}])assert.deepEqual(load(bad),{weeks:{},origins:{}});
 assert.deepEqual(readHoldingCache(cache({wickHoldingCacheV5:'{broken'})),{weeks:{},origins:{}});
 assert.equal(holdingChange(row,load({weeks,origins:{'20261127':'集保官方'}}).weeks),null);
 assert.equal(holdingChange(row,load({weeks,origins:{...origins,'20261120':''}}).weeks),null);
 assert.equal(load({weeks:{...weeks,'20261131':{}},origins:{...origins,'20261131':'invalid'}}).weeks['20261131'],undefined);
 assert.deepEqual(readHoldingCache({getItem:()=>{throw Error('storage unavailable')}}),{weeks:{},origins:{}});
 console.log('18 TDCC legacy cache invalidation, atomic provenance and malformed storage assertions passed (synthetic)');
}

{
 const {table,tseMargin,otcMargin}=require('../app/src/main/assets/radar.js');
 const d='20261203',codes=Array.from({length:120},(_,i)=>String(1000+i));
 const f={date:d,fields:['證券代號','外陸資買賣超股數'],data:codes.map(c=>[c,'-1000'])};
 const t={stat:'OK',date:d,fields:['股票代號','前日餘額','今日餘額','前日餘額','今日餘額'],data:codes.map(c=>[c,'100','98','10','13'])};
 const o=codes.map(c=>({Date:d,SecuritiesCompanyCode:c,MarginPurchaseBalancePreviousDay:'100',MarginPurchaseBalance:'98',ShortSaleBalancePreviousDay:'10',ShortSaleBalance:'13'}));
 for(const bad of ['--','1.5']){
  for(const reverse of [false,true]){
   const join=(rows,badRow)=>reverse?[badRow,...rows]:[...rows,badRow];
   assert.equal(table({...f,data:join(f.data,['1000',bad])},'foreign','tse',d)['1000'],undefined);
   assert.equal(tseMargin({...t,data:join(t.data,['1000','100',bad,'10','13'])},d)['1000'],undefined);
   assert.equal(otcMargin(join(o,{...o[0],MarginPurchaseBalance:bad}),d)['1000'],undefined);
  }
 }
 assert.equal(table({...f,data:[...f.data,['1000','--'],f.data[0]]},'foreign','tse',d)['1000'],undefined);
 assert.equal(tseMargin({...t,data:[...t.data,['1000','100','-1','10','13'],t.data[0]]},d)['1000'],undefined);
 assert.equal(otcMargin([...o,{...o[0],MarginPurchaseBalance:'-1'},o[0]],d)['1000'],undefined);
 assert.equal(table({...f,data:[...f.data,['1000','--']]},'foreign','otc',d)['1000'],undefined);
 assert.equal(table({...f,data:[...f.data,['1000','--']]},'foreign','tse',d)['1001'],-1000);
 assert.deepEqual(otcMargin([...o,{...o[0],Date:'20261202',MarginPurchaseBalance:'--'}],d)['1000'],{margin:-2,short:3});
 console.log('18 malformed duplicate foreign/credit assertions passed (synthetic)');
}

{
 // A dated fallback must not discard malformed identifiable duplicates.
 const {reconcileTse}=require('../app/src/main/assets/radar.js');
 const d='20261204',fields=['收盤價','證券名稱','成交股數','證券代號','開盤價','最高價','最低價'];
 const master=Array.from({length:110},(_,i)=>({'公司代號':String(1000+i)}));
 const rows=master.map(x=>['10.5','test','1,234,567',x['公司代號'],'10','11','9']);
 const report=data=>({stat:'OK',date:d,tables:[{fields,data}]});
 for(const malformed of [rows[0].slice(0,4),[...rows[0],'unexpected']]){
  for(const data of [[malformed,...rows],[...rows,malformed]]){
   const v=reconcileTse(report(data),d,master,110).value;
   assert.equal(v.rows.length,109);
   assert.equal(v.rows.some(x=>x.code==='1000'),false);
   assert.equal(v.rows.find(x=>x.code==='1001').v,1234567);
  }
 }
 assert.equal(reconcileTse(report([...rows,rows[0]]),d,master,110).value.rows.length,110);
 console.log('13 dated TWSE malformed duplicate assertions passed (synthetic)');
}

{
 // A pinned archive must contain only the requested date, even in rows
 // that parseHoldings would otherwise ignore or filter as a small group.
 const {archiveWeek}=require('../app/src/main/assets/radar.js');
 const day='20261127';
 const header='資料日期,證券代號,持股分級,人數,股數,占集保庫存數比例%';
 const rows=Array.from({length:120},(_,i)=>Array.from({length:15},(_,k)=>[day,String(1000+i),k+1,1,100,k===14?86:1].join(','))).flat();
 const raw=(rs)=>[header,...rs].join('\n');
 const expected=archiveWeek(raw(rows),day);
 assert.equal(Object.keys(expected).length,120);
 assert.deepEqual(archiveWeek('\uFEFF'+raw(rows)+'\r\n',day),expected);
 assert.deepEqual(archiveWeek(raw([...rows,'',',,,,,']),day),expected);
 for(const foreign of ['20261120,1000,1,1,100,1','20261131,1000,1,1,100,1','20261120,0050,1,1,100,1',',1000,1,1,100,1']){
  assert.throws(()=>archiveWeek(raw([...rows,foreign]),day),/集保備份含非指定日期/);
 }
 assert.throws(()=>archiveWeek(raw(rows),'20261131'),/集保備份日期不符/);
 console.log('8 pinned TDCC archive date-isolation regression assertions passed (synthetic)');
}

{
 // Three foreign-flow sessions must come from validated official market dates.
 // The first-month probe may return fewer than three dates; a supplied
 // previous-month response must be valid and complete, never silently null.
 const {calendarSessions}=require('../app/src/main/assets/radar.js');
 const fields=['日期','成交股數','成交金額','成交筆數','發行量加權股價指數'];
 const row=day=>[day,'2,000','3,000','100','22,000.50'];
 const report=(date,days)=>({stat:'OK',date,fields,data:days.map(row)});
 const current=report('20261201',['115/12/01','115/12/02']);
 const previous=report('20261101',['115/11/27','115/11/30']);
 const complete=report('20261201',['115/12/01','115/12/03','115/12/02','115/12/04']);
 assert.deepEqual(calendarSessions(complete,'20261204'),['20261204','20261203','20261202']);
 assert.deepEqual(calendarSessions({...complete,data:[...complete.data,complete.data[0]]},'20261204'),['20261204','20261203','20261202']);
 assert.deepEqual(calendarSessions(current,'20261202'),['20261202','20261201']);
 assert.deepEqual(calendarSessions(current,'20261202',previous),['20261202','20261201','20261130']);
 for(const bad of [null,{...previous,stat:'error'},{...previous,date:'20261001'},{...previous,data:[]},{...previous,data:[row('115/12/01')]}]){
  assert.throws(()=>calendarSessions(current,'20261202',bad));
 }
 assert.throws(()=>calendarSessions(current,'20261203'));
 assert.throws(()=>calendarSessions(current,'20261201'));
 assert.throws(()=>calendarSessions({...complete,data:[...complete.data,['115/12/04','2,001','3,000','100','22,000.50']]},'20261204'));
 assert.throws(()=>calendarSessions(report('20261201',['115/12/01']),'20261201',report('20261101',['115/11/30'])));
 console.log('13 foreign-flow trading calendar regression assertions passed (synthetic)');
}

{
 // Array.every on empty or sparse arrays is not three days of evidence.
 const p={red:false,green:false,volume:false,foreign:true};
 const x={o:10,h:11,l:9,c:10,v:1000001};
 for(const bad of [undefined,null,[],[-1],[-1,-2],[-1,-2,-3,-4],[-1,,-3],[-1,NaN,-3],[-1,Infinity,-3],[-1,-2.5,-3],[-1,'-2',-3],[-1,-Number.MAX_SAFE_INTEGER-1,-3],'-1,-2,-3']){
  assert.equal(qualify({...x,foreign:bad},p),'missing');
 }
 assert.equal(qualify({...x,foreign:[-1,-2,-3]},p),'yes');
 assert.equal(qualify({...x,foreign:[-1,0,-3]},p),'no');
 assert.equal(qualify({...x,foreign:[-1,2,-3]},p),'no');
 assert.equal(qualify({...x,foreign:[]},{...p,foreign:false}),'yes');
 assert.equal(qualify({...x,foreign:[]},{...p,volume:true,lots:2000}),'no');
 console.log('18 complete three-day foreign-flow qualification regression assertions passed (synthetic)');
}


{
 // The date/commit planner must never use arbitrary URLs from API metadata.
 const {archiveSha,archiveYears,archiveCandidate}=require('../app/src/main/assets/radar.js');
 const sha='a'.repeat(40),file=(d,extra={})=>({type:'file',name:d+'.csv',path:'snapshots/'+d.slice(0,4)+'/'+d+'.csv',download_url:'https://example.invalid/bad',...extra});
 assert.equal(archiveSha({sha}),sha);
 for(const bad of [null,{}, {sha:'main'},{sha:'a'.repeat(39)},{sha:'g'.repeat(40)}])assert.throws(()=>archiveSha(bad));
 assert.deepEqual(archiveYears('20270105'),['2027','2026']);
 assert.throws(()=>archiveYears('20261131'));
 const pick=archiveCandidate('20261204',sha,[[file('2026-11-20'),file('2026-11-27'),file('2026-12-04'),file('2026-12-02'),file('2026-11-30',{type:'dir'}),file('2026-12-01',{path:'wrong'}),file('2026-11-31')]]);
 assert.deepEqual(pick,{d:'20261127',sha,url:'https://raw.githubusercontent.com/wirelessr/tdcc-opendata-archive/'+sha+'/snapshots/2026/2026-11-27.csv'});
 assert.equal(archiveCandidate('20270105',sha,[[file('2027-01-02')],[file('2026-12-30')]]).d,'20270102');
 assert.equal(archiveCandidate('20270105',sha,[[],[file('2026-12-30')]]).d,'20261230');
 assert.throws(()=>archiveCandidate('20270105',sha,[[]]));
 assert.throws(()=>archiveCandidate('20261204',sha,[[file('2026-11-23'),file('2026-12-02')]]));
 assert.throws(()=>archiveCandidate('20261204','main',[[]]));
 console.log('14 TDCC dynamic immutable archive discovery assertions passed (synthetic)');
}

{
 // Exact 50% and 2x upper wick using decimal-price OHLC, not pre-rounded ratios.
 const p={red:true,green:true,ratio:.5,multiple:2,volume:true,lots:1000};
 const candle=(o,c,h,l)=>{const u=h-Math.max(o,c);return {o,c,h,l,v:1000001,ratio:u/(h-l),multiple:u/Math.abs(c-o)}};
 const red=candle(10.2,10.3,10.5,10.1),green=candle(10.3,10.2,10.5,10.1);
 assert(red.ratio<.5&&red.multiple<2,'fixture must reproduce binary rounding');
 assert.equal(qualify(red,p),'yes');
 assert.equal(qualify(green,p),'yes');
 assert.equal(qualify(candle(10.2,10.3,10.5,10.09),p),'no');
 assert.equal(qualify(candle(10.2,10.3,10.49,10.12),p),'no');
 assert.equal(qualify({...red,v:1000000},p),'no');
 assert.equal(qualify({...red,ratio:NaN},p),'no');
 assert.equal(qualify({...red,multiple:Infinity},p),'no');
 console.log('8 wick threshold floating-point regression assertions passed (synthetic)');
}

{
 const {applyForeignHistory}=require('../app/src/main/assets/radar.js');
 const ds=['20261204','20261203','20261202'], rows=['1111','2222','3333'].map(code=>({code,d:ds[0],foreign:[-9,-9,-9]}));
 const maps=[{'1111':-1,'2222':0},{'1111':-2,'2222':-2,'3333':-3},{'1111':-3,'2222':-4,'3333':'-5'}];
 assert.deepEqual(applyForeignHistory(rows,ds,maps),{daily:[2,3,2],complete:2,total:3});
 assert.deepEqual(rows[0].foreign,[-1,-2,-3]);
 assert.deepEqual(rows[1].foreign,[0,-2,-4]);
 assert.equal(rows[2].foreign,undefined);
 assert.deepEqual(applyForeignHistory(rows,ds,[maps[0],null,maps[2]]),{daily:[2,0,2],complete:0,total:3});
 assert(rows.every(x=>x.foreign===undefined));
 assert.throws(()=>applyForeignHistory(rows,[ds[0],ds[0],ds[2]],maps));
 assert.throws(()=>applyForeignHistory(rows,ds.slice(0,2),maps));
 assert.throws(()=>applyForeignHistory([{code:'1111',d:ds[1]}],ds,maps));
 assert.throws(()=>applyForeignHistory(rows,ds,maps.slice(0,2)));
 console.log('10 foreign history coverage / explicit zero / partial source assertions passed (synthetic)');
}

{
 // An explicit invalid TWSE status is not equivalent to an omitted optional field.
 const {table,tseMargin}=require('../app/src/main/assets/radar.js');
 const d='20261204',codes=Array.from({length:101},(_,i)=>String(1000+i));
 const f={date:d,fields:['證券代號','外資及陸資買賣超股數'],data:codes.map(c=>[c,'-1000'])};
 const m={date:d,fields:['股票代號','前日餘額','今日餘額','前日餘額','今日餘額'],data:codes.map(c=>[c,'100','98','10','13'])};
 for(const stat of [null,false,0,'',undefined]){
  assert.throws(()=>table({...f,stat},'foreign','tse',d),/報表日期或狀態未驗證/);
  assert.throws(()=>tseMargin({...m,stat},d),/官方回覆/);
 }
 assert.equal(table(f,'foreign','tse',d)['1000'],-1000);
 assert.equal(table({...f,stat:'OK'},'foreign','tse',d)['1000'],-1000);
 assert.deepEqual(tseMargin(m,d)['1000'],{margin:-2,short:3});
 assert.deepEqual(tseMargin({...m,stat:'OK'},d)['1000'],{margin:-2,short:3});
 console.log('14 explicit invalid TWSE status / omitted field compatibility assertions passed (synthetic)');
}

{
 // Explicit null/undefined nested dates cannot inherit the parent date.
 const {table,tseMargin}=require('../app/src/main/assets/radar.js');
 const d='20261204',codes=Array.from({length:101},(_,i)=>String(1000+i));
 const f={fields:['證券代號','外資及陸資買賣超股數'],data:codes.map(c=>[c,'-1000'])};
 const m={fields:['股票代號','前日餘額','今日餘額','前日餘額','今日餘額'],data:codes.map(c=>[c,'100','98','10','13'])};
 for(const market of ['tse','otc']){
  for(const bad of [null,undefined,'',false,0,'20261203'])
   assert.throws(()=>table({date:d,tables:[{...f,date:bad}]},'foreign',market,d),/欄位未驗證/);
  assert.throws(()=>table({date:undefined,tables:[{...f,date:d}]},'foreign',market,d),/報表日期或狀態未驗證/);
  assert.equal(table({date:d,tables:[f]},'foreign',market,d)['1000'],-1000);
  assert.equal(table({date:d,tables:[{...f,date:d}]},'foreign',market,d)['1000'],-1000);
  assert.equal(table({tables:[{...f,date:d}]},'foreign',market,d)['1000'],-1000);
 }
 for(const bad of [null,undefined,'',false,0,'20261203'])
  assert.throws(()=>tseMargin({date:d,tables:[{...m,date:bad}]},d),/欄位未驗證/);
 assert.deepEqual(tseMargin({date:d,tables:[m]},d)['1000'],{margin:-2,short:3});
 assert.deepEqual(tseMargin({date:d,tables:[{...m,date:d}]},d)['1000'],{margin:-2,short:3});
 console.log('28 nested chip-report date isolation assertions passed (synthetic)');
}

{
 // A nested TWSE table must not override its own explicit error status.
 const {table,tseMargin}=require('../app/src/main/assets/radar.js');
 const d='20261204',codes=Array.from({length:101},(_,i)=>String(1000+i));
 const f={fields:['證券代號','外資及陸資買賣超股數'],data:codes.map(c=>[c,'-1000'])};
 const m={fields:['股票代號','前日餘額','今日餘額','前日餘額','今日餘額'],data:codes.map(c=>[c,'100','98','10','13'])};
 for(const stat of [null,false,0,'',undefined,'ERROR']){
  assert.throws(()=>table({date:d,stat:'OK',tables:[{...f,stat}]},'foreign','tse',d),/欄位未驗證/);
  assert.throws(()=>tseMargin({date:d,stat:'OK',tables:[{...m,stat}]},d),/欄位未驗證/);
 }
 assert.equal(table({date:d,stat:'OK',tables:[null,{...f,stat:'ERROR'},f]},'foreign','tse',d)['1000'],-1000);
 assert.equal(table({date:d,tables:[{...f,stat:'OK'}]},'foreign','tse',d)['1000'],-1000);
 assert.deepEqual(tseMargin({date:d,tables:[m]},d)['1000'],{margin:-2,short:3});
 assert.deepEqual(tseMargin({date:d,tables:[{...m,stat:'OK'}]},d)['1000'],{margin:-2,short:3});
 console.log('16 nested TWSE status and malformed-table isolation assertions passed (synthetic)');
}

(async()=>{
 const {otcCreditFields:fields,otcMarginDated,fetchOtcMargin}=require('../app/src/main/assets/radar.js');
 const d='20261207',rows=Array.from({length:120},(_,i)=>({code:String(1000+i),m:'otc',d})),allowed=new Set(rows.map(x=>x.code));
 const data=rows.map(({code})=>{const z=Array(20).fill('');z[0]=code;z[2]='1,000';z[6]='998';z[10]='0';z[14]='3';return z});
 const fixture={date:d,stat:'ok',tables:[{date:'115/12/07',title:'上櫃股票融資融券餘額',fields,data}]};
 const parse=x=>otcMarginDated(x,d,allowed),withTable=x=>({...fixture,tables:[{...fixture.tables[0],...x}]});
 assert.deepEqual(parse(fixture)['1000'],{margin:-2,short:3});
 assert.equal(Object.keys(parse(withTable({data:[...data,data[0]]}))).length,120);
 for(const x of [{...fixture,date:'20261204'},{...fixture,stat:'error'},withTable({date:'115/12/04'}),withTable({stat:'error'}),withTable({fields:fields.slice().reverse()}),withTable({data:[]}),withTable({data:data.slice(0,84)}),withTable({data:[data[0].slice(0,19)]}),{...fixture,tables:[fixture.tables[0],fixture.tables[0]]}])assert.throws(()=>parse(x));
 for(const v of ['','-1','1.5','9007199254740992','1,00']){const z=data[0].slice();z[6]=v;assert.throws(()=>parse(withTable({data:[...data,z]})))}
 const conflict=data[0].slice();conflict[2]='1,001';conflict[6]='999';assert.throws(()=>parse(withTable({data:[...data,conflict]})));
 const primary=rows.map(x=>({Date:d,SecuritiesCompanyCode:x.code,MarginPurchaseBalancePreviousDay:'1000',MarginPurchaseBalance:'998',ShortSaleBalancePreviousDay:'0',ShortSaleBalance:'3'}));
 let urls=[];
 const result=await fetchOtcMargin(rows,d,async u=>{urls.push(u);if(urls.length===1)throw Error('stale');return fixture});
 assert.equal(urls.length,2);assert(urls[1].includes('115%2F12%2F07'));assert.deepEqual(result.map['1000'],{margin:-2,short:3});
 urls=[];const fresh=await fetchOtcMargin(rows,d,async u=>{urls.push(u);return primary});assert.equal(urls.length,1);assert.equal(fresh.source,'OpenAPI');
 await assert.rejects(()=>fetchOtcMargin(rows,d,async u=>u.includes('openapi')?[]:{...fixture,date:'20261204'}));
 console.log('23 TPEx dated credit parser and primary/fallback isolation assertions passed (synthetic)');
})().catch(e=>{console.error(e);process.exitCode=1});

{
 const {fugleQuote}=require('../app/src/main/assets/radar.js');
 const now=Date.parse('2026-12-01T01:00:10Z'),t=(now-3000)*1000,stock={code:'2330',m:'tse'},q={symbol:'2330',type:'EQUITY',market:'TSE',date:'2026-12-01',lastTrade:{price:600,size:5,time:t},total:{tradeVolume:100,time:t},lastUpdated:t};
 let count=0;const check=b=>{assert(b);count++},reject=x=>{assert.throws(()=>fugleQuote(x,stock,now));count++};
 check(fugleQuote(q,stock,now).fresh);
 for(const x of [undefined,0,-1,101,1.5,'5'])reject({...q,lastTrade:{...q.lastTrade,size:x}});
 for(const x of [undefined,0,-1,4,100.5,'100'])reject({...q,total:{...q.total,tradeVolume:x}});
 reject({...q,lastTrade:{...q.lastTrade,price:'600'}});reject({...q,market:'tse'});reject({...q,lastUpdated:t+0.5});reject({...q,lastUpdated:String(t)});
 for(const k of ['isTrial','isClose','isDelayedOpen','isDelayedClose','isLimitUpHalt','isLimitDownHalt']){for(const x of [true,null,0,'false'])check(!fugleQuote({...q,[k]:x},stock,now).fresh);check(fugleQuote({...q,[k]:false},stock,now).fresh)}
 for(const x of [null,{}, {isHalted:true},{isHalted:'false'}])check(!fugleQuote({...q,tradingHalt:x},stock,now).fresh);check(fugleQuote({...q,tradingHalt:{isHalted:false}},stock,now).fresh);
 for(const x of [(now-20000)*1000,(now-61000)*1000,now*1000+1]){check(!fugleQuote({...q,lastTrade:{...q.lastTrade,time:x}},stock,now).fresh);check(!fugleQuote({...q,total:{...q.total,time:x}},stock,now).fresh);check(!fugleQuote({...q,lastUpdated:x},stock,now).fresh)}
 check(!fugleQuote({...q,date:'20261130'},stock,now).fresh);check(!fugleQuote({...q,date:'20261201'},stock,now).fresh);
 for(const [day,at] of [['2026-12-01','05:30:00'],['2026-12-05','01:30:00']]){const n=Date.parse(day+'T'+at+'Z'),u=(n-1000)*1000;check(!fugleQuote({...q,date:day,lastTrade:{...q.lastTrade,time:u},total:{...q.total,time:u},lastUpdated:u},stock,n).fresh)}
 console.log(count+' strict JS quote assertions passed (synthetic; not live authentication)');
}


{
 // TPEx status isolation: missing status is compatible, explicit errors are not.
 const {table}=require('../app/src/main/assets/radar.js');
 const d='20261211',codes=Array.from({length:101},(_,i)=>String(1000+i));
 const f={date:d,fields:['證券代號','外資及陸資買賣超股數'],data:codes.map(c=>[c,'-1000'])};
 for(const stat of [null,false,0,'',undefined,'ERROR','查無資料']){
  assert.throws(()=>table({date:d,stat,tables:[f]},'foreign','otc',d),/報表日期或狀態未驗證/);
  assert.throws(()=>table({date:d,stat:'ok',tables:[{...f,stat}]},'foreign','otc',d),/欄位未驗證/);
 }
 for(const stat of ['ok','OK']){
  assert.equal(table({date:d,stat,tables:[{...f,stat}]},'foreign','otc',d)['1000'],-1000);
 }
 assert.equal(table({date:d,tables:[f]},'foreign','otc',d)['1000'],-1000);
 assert.equal(table({date:d,stat:'ok',tables:[{...f,stat:'ERROR'},f]},'foreign','otc',d)['1000'],-1000);
 console.log('18 TPEx explicit status isolation assertions passed (synthetic)');
}

{
 // Strict chip table shapes; malformed identifiable duplicates quarantine a code.
 const {table}=require('../app/src/main/assets/radar.js');
 const d='20261211',codes=Array.from({length:110},(_,i)=>String(1000+i));
 let checks=0;
 for(const [market,kind,fields,tail,expected] of [
  ['otc','foreign',['證券代號','外資及陸資買賣超股數'],['-1000'],-1000],
  ['tse','foreign',['證券代號','外資及陸資買賣超股數'],['-1000'],-1000],
  ['tse','margin',['股票代號','前日餘額','今日餘額','前日餘額','今日餘額'],['100','98','10','13'],{margin:-2,short:3}]
 ]){
  const f={date:d,fields,data:codes.map(c=>[c,...tail])};
  const read=j=>table(j,kind,market,d);
  for(const bad of [{...f,fields:'invalid'},{...f,data:{}},{...f,fields:[...fields,'股票代號']}]) {
   assert.deepEqual(read({date:d,tables:[bad,f]})['1000'],expected);checks++;
   assert.throws(()=>read(bad),/欄位未驗證/);checks++;
  }
  for(const bad of [Object.fromEntries(f.data[0].map((v,i)=>[i,v])),[...f.data[0],'extra'],f.data[0].slice(0,-1)]){
   for(const data of [[bad,...f.data],[...f.data,bad]]){
    const got=read({...f,data});assert.equal(got['1000'],undefined);assert.deepEqual(got['1001'],expected);checks+=2;
   }
  }
  assert.deepEqual(read({...f,data:[null,...f.data]})['1000'],expected);checks++;
  assert.throws(()=>read({...f,tables:{}}),/欄位未驗證/);checks++;
 }
 console.log(checks+' strict chip table/row shape assertions passed (synthetic)');
}

{
 // Rows excluded from the positional TPEx arithmetic inference must not
 // inherit the inferred foreign column or overwrite a verified duplicate.
 const {table}=require('../app/src/main/assets/radar.js');
 const d='20261211';let checks=0;
 for(const width of [24,25]){
  const fields=Array.from({length:width},(_,i)=>i===0?'證券代號':i===4?'買賣超股數':'欄位'+i);
  const data=Array.from({length:110},(_,i)=>{const z=Array(width).fill('0');z[0]=String(1000+i);z[4]='-100';z[10]='-100';z[23]='-100';return z});
  const parse=rows=>table({date:d,stat:'ok',fields,data:rows},'foreign','otc',d);
  assert.equal(parse(data)['1000'],-100);checks++;
  for(const col of [7,10,13,16,19,22,23]){
   const invalid=data[0].slice();invalid[col]='--';
   for(const rows of [[invalid,...data.slice(1)],[invalid,...data],[...data,invalid]]){
    const map=parse(rows);assert.equal(map['1000'],undefined);assert.equal(map['1001'],-100);assert.equal(Object.keys(map).length,109);checks+=3;
   }
  }
  const contradictory=data[0].slice();contradictory[10]='-99';
  assert.throws(()=>parse([contradictory,...data.slice(1)]),/欄位未驗證/);checks++;
 }
 console.log(checks+' TPEx positional foreign-row evidence assertions passed (synthetic)');
}

{
 const {pinnedArchive}=require('../app/src/main/assets/radar.js');
 assert.deepEqual(pinnedArchive('20261211'),{d:'20261204',url:'https://raw.githubusercontent.com/wirelessr/tdcc-opendata-archive/1a7bf43d886dac3e82f9d32114408333fac4a9c9/snapshots/2026/2026-12-04.csv'});
 assert.equal(pinnedArchive('20261204').d,'20261127');
 assert.equal(pinnedArchive('20261218'),null);
 assert.throws(()=>pinnedArchive('20261131'));
 console.log('4 pinned TDCC date-window regression assertions passed (synthetic)');
}

{
 const {homeMarketFromDaily,homeMarketFromMonthly,homeMarketFromClose,homeMarketFromFiveSeconds,preferHomeMarket}=require('../app/src/main/assets/radar.js');
 const today='20261216',old='20261215';
 const daily=[{Date:'1151215',TradeVolume:'9531846684',Transaction:'4457510',TAIEX:'36102.06',Change:'-926.11'}];
 const previous=homeMarketFromDaily(daily,today);
 const monthly={stat:'OK',date:'20261216',fields:['日期','成交股數','成交金額','成交筆數','發行量加權股價指數','漲跌點數'],data:[['115/12/15','100','1000','10','36,102.06','-926.11'],['115/12/16','100','1000','10','36,866.52','764.46']]};
 const newest=homeMarketFromMonthly(monthly,today);
 assert.equal(newest.index,36866.52);assert.equal(newest.date,today);assert.equal(newest.change.toFixed(2),'764.46');assert.equal(newest.pct.toFixed(2),'2.12');
 const close={stat:'OK',date:today,tables:[{fields:['指數','收盤指數','漲跌(+/-)','漲跌點數','漲跌百分比(%)'],data:[['寶島股價指數','40000','+','1','1'],['發行量加權股價指數','36,866.52','<p>+</p>','764.46','2.12']]}]};
 const official=homeMarketFromClose(close,today);assert.equal(official.index,newest.index);assert.equal(official.change.toFixed(2),'764.46');
 assert.throws(()=>homeMarketFromClose({...close,date:old},today));
 const flat={stat:'OK',date:today,...close.tables[0]};
 assert.deepEqual(homeMarketFromClose(flat,today),official);
 assert.throws(()=>homeMarketFromClose({...flat,fields:['類型','成交金額'],data:[['股票','10000']]},today));
 assert.throws(()=>homeMarketFromClose({...flat,tables:{}},today));
 assert.throws(()=>homeMarketFromClose({...close,tables:[{...close.tables[0],stat:'error'}]},today));
 assert.throws(()=>homeMarketFromClose({...close,tables:[close.tables[0],close.tables[0]]},today));
 const other={...close.tables[0],data:[['臺灣生技指數','3,780.95','+','37.56','1.00']]};
 const other2={...other,data:[['藍籌30指數','21,199.17','+','676.56','3.30']]};
 assert.deepEqual(homeMarketFromClose({...close,tables:[other,close.tables[0],other2]},today),official);
 assert.throws(()=>homeMarketFromClose({...close,tables:[other,other2]},today));
 assert.throws(()=>homeMarketFromClose({...close,tables:[other,{...close.tables[0],date:old}]},today));
 assert.throws(()=>homeMarketFromClose({...close,tables:[other,{...close.tables[0],data:[...close.tables[0].data,close.tables[0].data[1]]}]},today));
 const five={stat:'OK',date:today,title:'115年12月16日 每5秒指數統計',fields:['時間','發行量加權股價指數'],data:[['09:00:00','36,102.06'],['13:29:55','36,877.02'],['13:30:00','36,866.52']]};
 const fallback=homeMarketFromFiveSeconds(five,today,previous);assert.equal(fallback.index,36866.52);assert.equal(fallback.change.toFixed(2),'764.46');
 assert.equal(homeMarketFromFiveSeconds(five,today,null).change,null);
 assert.throws(()=>homeMarketFromFiveSeconds({...five,date:old},today,previous));
 assert.throws(()=>homeMarketFromFiveSeconds({...five,title:'115年12月15日 每5秒指數統計'},today,previous));
 assert.throws(()=>homeMarketFromFiveSeconds({...five,data:five.data.slice(0,2)},today,previous));
 assert.throws(()=>homeMarketFromFiveSeconds({...five,data:[...five.data,['13:30:00','1']]},today,previous));
 assert.equal(preferHomeMarket(previous,fallback),fallback);assert.equal(preferHomeMarket(fallback,previous),fallback);assert.equal(preferHomeMarket(fallback,newest),newest);assert.equal(preferHomeMarket(official,fallback),official);
 console.log('Home index date, source priority, closing time and stale fallback assertions passed (fixture only)');
}
