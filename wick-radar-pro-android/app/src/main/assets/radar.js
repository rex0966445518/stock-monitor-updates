'use strict';
const $=id=>document.getElementById(id);
let seq=0,pending=new Map(),all=[],matches=[],watch={},running=false,timer=null,scanning=false;
try{watch=JSON.parse(localStorage.getItem('watch')||'{}')}catch{}
window.nativeReply=(id,ok,msg)=>{let p=pending.get(id);if(p){pending.delete(id);ok?p[0](msg):p[1](Error(msg))}};
const requestOnce=url=>new Promise((res,rej)=>{if(!window.Native){rej(Error('需 Android App'));return}let id=String(++seq),timer=setTimeout(()=>{if(pending.delete(id))rej(Error('逾時'))},65000);pending.set(id,[v=>{clearTimeout(timer);res(v)},e=>{clearTimeout(timer);rej(e)}]);try{Native.get(id,url)}catch(e){clearTimeout(timer);pending.delete(id);rej(e)}});
function retryableRead(e){return /逾時|timed?\s*out|timeout|connection reset|connection refused|failed to connect|^HTTP (500|502|503|504|520|522|525)$/i.test(String(e?.message??e))}
// Match the data probe for HTTP 522 and 525: only retry the HTTP response, never relax TLS validation.
function retryReadDelay(e){return String(e?.message??e)==='HTTP 522'?120000:3000}
async function request(url){try{return await requestOnce(url)}catch(e){if(!retryableRead(e))throw e;await new Promise(r=>setTimeout(r,retryReadDelay(e)));return requestOnce(url)}}
const json=async u=>JSON.parse(await request(u));
const n=x=>{let s=String(x??'').trim();if(!/^[-+]?(?:\d+|\d{1,3}(?:,\d{3})+)(\.\d+)?$/.test(s))return null;let v=Number(s.replace(/,/g,''));return Number.isFinite(v)?v:null};
const date=x=>{
 const s=String(x??'').trim(),compact=/^(\d{3}|\d{4})(\d{2})(\d{2})$/.exec(s),separated=/^(\d{3}|\d{4})([./-])(\d{1,2})\2(\d{1,2})$/.exec(s);
 if(!compact&&!separated)return null;
 const y=compact?compact[1]:separated[1],m=Number(compact?compact[2]:separated[3]),d=Number(compact?compact[3]:separated[4]),year=Number(y)+(y.length===3?1911:0);
 if(year<2000||year>2099||m<1||m>12||d<1||d>31)return null;
 const t=new Date(Date.UTC(year,m-1,d));
 if(t.getUTCFullYear()!==year||t.getUTCMonth()!==m-1||t.getUTCDate()!==d)return null;
 return String(year)+String(m).padStart(2,'0')+String(d).padStart(2,'0');
};
const daysBack=(s,k)=>{let d=new Date(s.slice(0,4)+'-'+s.slice(4,6)+'-'+s.slice(6)+'T12:00:00Z');d.setUTCDate(d.getUTCDate()-k);return d.toISOString().slice(0,10).replace(/-/g,'')};
const log=s=>{$('log').textContent+=s+'\n';$('log').scrollTop=$('log').scrollHeight};
const sources={tse:{quote:'https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL',master:'https://openapi.twse.com.tw/v1/opendata/t187ap03_L',fields:['Code','Name','OpeningPrice','HighestPrice','LowestPrice','ClosingPrice','TradeVolume']},otc:{quote:'https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes',master:'https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O',fields:['SecuritiesCompanyCode','CompanyName','Open','High','Low','Close','TradingShares']}};
function normalize(raw,master,m){
 if(!Array.isArray(raw)||!Array.isArray(master))throw Error('格式不符');
 let allowed=new Set(master.map(x=>String(x['公司代號']??x.SecuritiesCompanyCode??'').trim()).filter(x=>/^\d{4}$/.test(x)));
 if(allowed.size<100)throw Error('公司主檔不足');
 let d=raw.map(x=>date(x.Date)).filter(Boolean).sort().at(-1);if(!d)throw Error('缺交易日期');
 // Equal numeric OHLCV duplicates may be collapsed; contradictory or invalid
 // same-session duplicates must not silently choose a first/last row.
 const byCode=new Map(),bad=new Set();
 for(let x of raw){let [code,name,o,h,l,c,v]=sources[m].fields.map(k=>x[k]);code=String(code??'').trim();
 if(!allowed.has(code)||bad.has(code)||date(x.Date)!==d)continue;
 [o,h,l,c,v]=[o,h,l,c,v].map(n);
 if([o,h,l,c,v].some(x=>x===null)||l<=0||l>Math.min(o,c)||h<Math.max(o,c)||!Number.isSafeInteger(v)||v<=0||h<l){byCode.delete(code);bad.add(code);continue}
 const previous=byCode.get(code);
 if(previous){if([o,h,l,c,v].some((value,i)=>value!==previous[['o','h','l','c','v'][i]])){byCode.delete(code);bad.add(code)}continue}
 let u=h-Math.max(o,c);byCode.set(code,{code,name:String(name??code),m,d,o,h,l,c,v,ratio:h===l?0:u/(h-l),multiple:o===c?null:u/Math.abs(c-o)});
 }
 const rows=[...byCode.values()];
 if(rows.length<100)throw Error('有效日線不足100檔');
 if(rows.length<Math.ceil(allowed.size*.9))throw Error('普通股行情覆蓋不足90%：'+rows.length+'/'+allowed.size+'，拒絕不完整市場');
 return {d,rows,masterCount:allowed.size};
}
// Official dated TWSE close report; never attach a requested date to an undated response.
function datedTseRows(j,d){
 if(!/^20\d{6}$/.test(d)||!j||j.stat!=='OK'||date(j.date)!==d||!Array.isArray(j.tables))throw Error('證交所指定日行情日期或狀態不符');
 const keys=['證券代號','證券名稱','開盤價','最高價','最低價','收盤價','成交股數'];
 const tables=j.tables.filter(t=>t&&typeof t==='object'&&!Array.isArray(t)&&Array.isArray(t.fields)&&Array.isArray(t.data)&&keys.every(k=>t.fields.filter(f=>String(f).trim()===k).length===1));
 if(tables.length!==1)throw Error('證交所指定日行情欄位未驗證');
 const t=tables[0];if(Object.prototype.hasOwnProperty.call(t,'date')&&date(t.date)!==d)throw Error('證交所指定日行情表日期不符');
 if(Object.prototype.hasOwnProperty.call(t,'stat')&&t.stat!=='OK')throw Error('證交所指定日行情表狀態不符');
 const ix=keys.map(k=>t.fields.findIndex(f=>String(f).trim()===k));
 const fields=sources.tse.fields;
 // Preserve an identifiable malformed row as invalid OHLCV so normalize()
 // quarantines that code even if a valid duplicate occurs before or after it.
 return t.data.filter(r=>Array.isArray(r)&&ix[0]<r.length).map(r=>{
  if(r.length!==t.fields.length||!ix.every(i=>i<r.length))return {Date:d,Code:r[ix[0]]};
  return Object.assign({Date:d},Object.fromEntries(fields.map((k,i)=>[k,r[ix[i]]])));
 });
}
function reconcileTse(j,d,master,previousCount){
 const raw=datedTseRows(j,d),value=normalize(raw,master,'tse');
 if(value.d!==d||value.rows.length<Math.ceil(previousCount*.9))throw Error('證交所指定日行情覆蓋不足');
 return {raw,value};
}
// Independent official market-wide daily turnover date. Matching two stale
// stock feeds is not evidence that either represents the latest published day.
const dailyReferenceUrl='https://openapi.twse.com.tw/v1/exchangeReport/FMTQIK';
function latestOfficialDate(raw,today){
 if(!Array.isArray(raw)||!raw.length||date(today)!==today)throw Error('官方市場成交日期未驗證');
 const seen=new Map();
 for(const x of raw){
  const d=date(x?.Date),v=n(x?.TradeVolume),t=n(x?.Transaction),index=n(x?.TAIEX);
  // Market turnover and number of transactions are positive integer counts.
  if(!d||d>today||!Number.isSafeInteger(v)||v<=0||!Number.isSafeInteger(t)||t<=0||!Number.isFinite(index)||index<=0)
   throw Error('官方市場成交日期或欄位未驗證');
  const key=JSON.stringify([v,t,index]);
  if(seen.has(d)&&seen.get(d)!==key)throw Error('官方市場成交資料衝突');
  seen.set(d,key);
 }
 return [...seen.keys()].sort().at(-1);
}
// Confirm a lagging OpenAPI reference using the independent official monthly
// market turnover report, not a stock quote's date or the requested URL alone.
function validatedMarketSessions(j,requested,today){
 const month=String(requested??'').slice(0,6),header=date(j?.date);
 if(date(requested)!==requested||date(today)!==today||requested>today||j?.stat!=='OK'||!header||header.slice(0,6)!==month||!Array.isArray(j.fields)||!Array.isArray(j.data)||!j.data.length)throw Error('官方指定月市場成交報表未驗證');
 const keys=['日期','成交股數','成交金額','成交筆數','發行量加權股價指數'];
 if(!keys.every(k=>j.fields.filter(f=>String(f).trim()===k).length===1))throw Error('官方指定月市場成交欄位未驗證');
 const ix=keys.map(k=>j.fields.findIndex(f=>String(f).trim()===k)),seen=new Map();
 for(const row of j.data){
  if(!Array.isArray(row)||!ix.every(i=>i<row.length))throw Error('官方指定月市場成交列未驗證');
  const d=date(row[ix[0]]),vals=ix.slice(1).map(i=>n(row[i]));
  if(!d||d.slice(0,6)!==month||d>today||!vals.every(v=>Number.isFinite(v)&&v>0)||!vals.slice(0,3).every(Number.isSafeInteger))throw Error('官方指定月市場成交日期或數值未驗證');
  const key=JSON.stringify(vals);if(seen.has(d)&&seen.get(d)!==key)throw Error('官方指定月市場成交資料衝突');seen.set(d,key);
 }
 return [...seen.keys()].sort().reverse();
}
function datedMarketReference(j,observed,today,minimum=observed){
 if(date(minimum)!==minimum||minimum>observed)throw Error('官方市場參考下限未驗證');
 const dates=validatedMarketSessions(j,observed,today);
 // A previous-month snapshot cannot prove the new month has no sessions.
 // Require an actual current-month row; an empty/error report fails closed.
 if(minimum.slice(0,6)===observed.slice(0,6)){
  if(minimum!==observed||!dates.includes(observed))throw Error('官方指定月市場成交報表尚無 '+observed);
 }else if(observed!==today||dates[0]<=minimum)throw Error('跨月市場成交日期未驗證');
 return dates[0];
}
// A monthly report can advance before all three OpenAPI feeds do. Recheck
// the month even when the stock feeds agree with a lagging market snapshot.
function marketReferenceAnchor(target,observed,today){
 if([target,observed,today].some(d=>date(d)!==d)||target>today||observed>today)throw Error('官方市場或行情日期未驗證');
 const anchor=observed>target?observed:target;
 if(anchor.slice(0,6)!==today.slice(0,6))return today;
 return target<today||observed>target?anchor:null;
}
let calendarCache=new Map();
function calendar(d){if(!calendarCache.has(d))calendarCache.set(d,loadCalendar(d).catch(e=>{calendarCache.delete(d);throw e}));return calendarCache.get(d)}
// Use the same independently verified monthly schema as the market date
// gate. A wrong-month/error response must never select foreign-flow dates.
function calendarSessions(report,d,previous=undefined){
 const current=validatedMarketSessions(report,d,d);
 if(current[0]!==d)throw Error('交易日曆缺少指定交易日 '+d);
 if(current.length>=3)return current.slice(0,3);
 if(previous===undefined)return current;
 const q=daysBack(d.slice(0,6)+'01',1);
 const dates=[...current,...validatedMarketSessions(previous,q,d)];
 if(dates.length<3)throw Error('交易日曆不足');
 return dates.slice(0,3);
}
async function loadCalendar(d){
 const base='https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?response=json&date=';
 const report=await json(base+d),current=calendarSessions(report,d);
 if(current.length>=3)return current;
 const sessions=calendarSessions(report,d,await json(base+daysBack(d.slice(0,6)+'01',1)));
 if(sessions.length!==3)throw Error('交易日曆不足');
 return sessions;
}
// Foreign flows are signed integer shares; credit balances are nonnegative
// integer lots. Reject conflicts instead of allowing a later duplicate to win.
function putChip(out,bad,code,value){
 if(!/^\d{4}$/.test(code)||bad.has(code))return;
 if(value===null||(Object.prototype.hasOwnProperty.call(out,code)&&JSON.stringify(out[code])!==JSON.stringify(value))){delete out[code];bad.add(code);return}
 out[code]=value;
}
function chipStatusOK(report,m){
 // TPEx uses lower-case ok in dated reports; explicit error statuses must
 // never be overridden by apparently valid nested rows.
 return !Object.prototype.hasOwnProperty.call(report,'stat')||(m==='tse'?report.stat==='OK':report.stat==='ok'||report.stat==='OK');
}
function table(j,kind,m,d){
 // A nested table cannot override a contradictory official report date/status.
 if(!j||typeof j!=='object'||!chipStatusOK(j,m)||(d&&Object.prototype.hasOwnProperty.call(j,'date')&&date(j.date)!==d))throw Error(kind+' 報表日期或狀態未驗證');
 const tables=Object.prototype.hasOwnProperty.call(j,'tables')?j.tables:[j];
 if(!Array.isArray(tables))throw Error(kind+' 欄位未驗證');
 for(let t of tables){
  if(!t||typeof t!=='object'||Array.isArray(t)||!chipStatusOK(t,m))continue;
  if(d&&date(Object.prototype.hasOwnProperty.call(t,'date')?t.date:j.date)!==d)continue;
  const f=t.fields,r=t.data;
  if(!Array.isArray(f)||!f.every(x=>typeof x==='string')||!Array.isArray(r)||!r.length)continue;
  const codes=f.map((x,i)=>/代號|代碼/.test(x)?i:-1).filter(i=>i>=0);if(codes.length!==1)continue;
  const ci=codes[0],rowValid=x=>Array.isArray(x)&&x.length===f.length;
  const rowCode=x=>String(x?.[ci]??'').trim();
  let out={},bad=new Set();
  if(kind==='foreign'){
   // Prefer the explicit foreign-excluding-dealers column regardless of order.
   // A generic total must never shadow a more precise official column.
   const columns=f.map((x,i)=>({label:String(x),i})).filter(x=>/外.*資.*買賣超/.test(x.label));
   const exclusive=columns.filter(x=>/不含.*自營商/.test(x.label));
   const generic=columns.filter(x=>!/自營商/.test(x.label));
   if(exclusive.length>1||(!exclusive.length&&generic.length>1))continue;
   let i=exclusive[0]?.i??generic[0]?.i??-1;
   let positionalRows=null;
   if(i<0&&m==='otc'&&[24,25].includes(f.length)&&/買賣超/.test(f[4])){
    let valid=r.filter(x=>rowValid(x)&&[4,7,10,13,16,19,22,23].every(k=>Number.isSafeInteger(n(x[k]))));
    if(valid.length>100&&valid.every(x=>n(x[4])+n(x[7])===n(x[10])&&n(x[16])+n(x[19])===n(x[22])&&n(x[4])+n(x[13])+n(x[22])===n(x[23]))){
     i=4;positionalRows=new Set(valid);
    }
   }
   if(i<0)continue;
   // Positional inference is not evidence for rows excluded from its checks.
   for(let x of r){let v=rowValid(x)&&(!positionalRows||positionalRows.has(x))?n(x[i]):null;putChip(out,bad,rowCode(x),Number.isSafeInteger(v)?v:null)}
  }else{
   let p=f.map((x,i)=>/前日餘額|前餘額|昨餘額/.test(x)?i:-1).filter(i=>i>=0),a=f.map((x,i)=>/今日餘額|今餘額/.test(x)?i:-1).filter(i=>i>=0);if(p.length!==2||a.length!==2)continue;
   for(let x of r){let z=rowValid(x)?[p[0],a[0],p[1],a[1]].map(i=>n(x[i])):null;putChip(out,bad,rowCode(x),z&&z.every(v=>Number.isSafeInteger(v)&&v>=0)?{margin:z[1]-z[0],short:z[3]-z[2]}:null)}
  }
  if(Object.keys(out).length>100)return out;
 }
 throw Error(kind+' 欄位未驗證');
}
async function foreignDay(m,d){let u=m==='tse'?'https://www.twse.com.tw/rwd/zh/fund/T86?response=json&selectType=ALLBUT0999&date='+d:'https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade?type=Daily&sect=EW&id=&response=json&date='+encodeURIComponent((Number(d.slice(0,4))-1911)+'/'+d.slice(4,6)+'/'+d.slice(6));let j=await json(u);if(j.date&&date(j.date)!==d)throw Error('日期不符');return table(j,'foreign',m,d)}
function tseMargin(j,d){
 if(!j||typeof j!=='object')throw Error('上市資券格式未驗證');
 if(Object.prototype.hasOwnProperty.call(j,'stat')&&j.stat!=='OK')throw Error('上市資券 '+d+' 官方回覆：'+String(j.stat).slice(0,120)+'；本日資料未驗證，請稍後重掃');
 if(date(j.date)!==d)throw Error('上市資券日期不符：要求 '+d+'，實際 '+(date(j.date)||'缺日期')+'；禁止使用舊資料');
 return table(j,'margin','tse',d);
}
function otcMargin(a,d){
 if(!Array.isArray(a))throw Error('上櫃資券格式未驗證');
 const dates=[...new Set(a.map(x=>date(x?.Date)).filter(Boolean))].sort();
 if(!dates.includes(d))throw Error('上櫃資券日期不符：要求 '+d+'，實際 '+(dates.join('、')||'缺日期')+'；禁止使用舊資料');
 let mm={},bad=new Set();
 for(let x of a){
  if(date(x?.Date)!==d)continue;
  let code=String(x.SecuritiesCompanyCode??'').trim();
  if(!/^\d{4}$/.test(code))continue;
  let v=['MarginPurchaseBalancePreviousDay','MarginPurchaseBalance','ShortSaleBalancePreviousDay','ShortSaleBalance'].map(k=>n(x[k]));
  putChip(mm,bad,code,v.every(z=>Number.isSafeInteger(z)&&z>=0)?{margin:v[1]-v[0],short:v[3]-v[2]}:null);
 }
 if(Object.keys(mm).length<100)throw Error('上櫃資券 '+d+' 欄位或有效筆數不足：'+Object.keys(mm).length+'；本日資料未驗證');
 return mm;
}
// TPEx specified-session official credit report. Schema and lots were
// cross-checked against 780 same-session OpenAPI ordinary-share tuples.
const otcCreditFields=['代號','名稱','前資餘額(張)','資買','資賣','現償','資餘額','資屬證金','資使用率(%)','資限額','前券餘額(張)','券賣','券買','券償','券餘額','券屬證金','券使用率(%)','券限額','資券相抵(張)','備註'];
function otcMarginDated(raw,d,allowed){
 const need=(ok,msg)=>{if(!ok)throw Error('上櫃指定日資券：'+msg)};
 need(date(d)===d&&raw&&raw.stat==='ok'&&date(raw.date)===d,'日期或狀態不符');
 need(Array.isArray(raw.tables)&&raw.tables.length===1,'報表不唯一');
 const t=raw.tables[0];
 need(t&&t.title==='上櫃股票融資融券餘額'&&date(t.date)===d&&(!Object.hasOwn(t,'stat')||t.stat==='ok'),'內層日期、名稱或狀態不符');
 need(Array.isArray(t.fields)&&t.fields.length===otcCreditFields.length&&t.fields.every((f,i)=>f===otcCreditFields[i]),'欄位未驗證');
 need(Array.isArray(t.data)&&t.data.length>0&&t.data.every(row=>Array.isArray(row)&&row.length===otcCreditFields.length),'空白或異常報表');
 const tuples=new Map();
 for(const row of t.data){
  const code=String(row[0]??'').trim();if(!allowed.has(code))continue;
  const z=[2,6,10,14].map(i=>n(row[i])),prior=tuples.get(code);
  need(z.every(v=>Number.isSafeInteger(v)&&v>=0)&&(!prior||prior.every((v,i)=>v===z[i])),'普通股 '+code+' 餘額異常或重複衝突');
  tuples.set(code,z);
 }
 need(tuples.size>allowed.size*.7,'有效普通股覆蓋不足 '+tuples.size+'/'+allowed.size);
 return Object.fromEntries([...tuples].map(([code,z])=>[code,{margin:z[1]-z[0],short:z[3]-z[2]}]));
}
async function fetchOtcMargin(rows,d,read=json){
 if(date(d)!==d||!rows.length||!rows.every(x=>x.m==='otc'&&x.d===d))throw Error('上櫃資券需要同日普通股行情');
 const allowed=new Set(rows.map(x=>x.code));
 let failure;
 try{
  const map=otcMargin(await read('https://www.tpex.org.tw/openapi/v1/tpex_mainboard_margin_balance'),d);
  if([...allowed].filter(k=>Object.hasOwn(map,k)).length<=allowed.size*.7)throw Error('普通股資券覆蓋不足');
  return {map,source:'OpenAPI'};
 }catch(e){failure=e.message}
 const roc=(Number(d.slice(0,4))-1911)+'/'+d.slice(4,6)+'/'+d.slice(6);
 try{
  const raw=await read('https://www.tpex.org.tw/web/stock/margin_trading/margin_balance/margin_bal_result.php?l=zh-tw&o=json&d='+encodeURIComponent(roc));
  return {map:otcMarginDated(raw,d,allowed),source:'指定日官方報表（OpenAPI：'+failure+'）'};
 }catch(e){throw Error('OpenAPI：'+failure+'；備援：'+e.message)}
}
// Official combined foreign and mainland ownership; same-session ordinary shares only.
function requireOwnership(ok,msg){if(!ok)throw Error(msg)}
const ownershipFields=['證券代號','發行股數','全體外資及陸資持有股數','全體外資及陸資持股比率'];
function ownership(raw,m,d,allowed){
 requireOwnership(date(d)===d,'invalid expected session');
 let entries;
 if(m==='tse'){
  requireOwnership(raw&&raw.stat==='OK'&&date(raw.date)===d,'TWSE ownership date/status mismatch');
  requireOwnership(Array.isArray(raw.fields)&&Array.isArray(raw.data),'TWSE ownership schema');
  requireOwnership(ownershipFields.every(k=>raw.fields.filter(f=>f===k).length===1),'TWSE ownership exact columns missing or ambiguous');
  const ix=ownershipFields.map(k=>raw.fields.indexOf(k));
  entries=raw.data.map(row=>{requireOwnership(Array.isArray(row)&&row.length>Math.max(...ix),'TWSE ownership malformed row');return ix.map(i=>row[i])});
 }else{
  requireOwnership(m==='otc'&&Array.isArray(raw)&&raw.length>0,'TPEx ownership schema');
  requireOwnership(raw.every(row=>row&&date(row.Date)===d),'TPEx ownership mixed/stale/invalid dates');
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
function applyOwnership(rows,raw,m,d){
 requireOwnership(rows.length>0&&rows.every(x=>x.d===d&&x.m===m),'ownership requires same-session market OHLCV');
 const {out,bad}=ownership(raw,m,d,new Set(rows.map(x=>x.code)));
 requireOwnership(out.size>=Math.ceil(rows.length*.9),'ownership coverage below 90%: '+out.size+'/'+rows.length);
 for(const x of rows){const v=out.get(x.code);if(v){x.ownershipPct=v.pct;x.ownershipDate=d}else{delete x.ownershipPct;delete x.ownershipDate}}
 return {out,bad};
}
function ownershipLimit(){const limits=[5,10,15].filter(k=>$('own'+k).checked);return limits.length?Math.min(...limits):null}
function ownershipValue(x){return x.ownershipDate===x.d&&date(x.d)===x.d&&Number.isFinite(x.ownershipPct)&&x.ownershipPct>=0&&x.ownershipPct<=100?x.ownershipPct:undefined}
async function ownershipDay(m,d){return json(m==='tse'?'https://www.twse.com.tw/rwd/zh/fund/MI_QFIIS?response=json&selectType=ALLBUT0999&date='+d:'https://www.tpex.org.tw/openapi/v1/tpex_3insti_qfii')}
// Keep missing daily rows distinct from explicit zero; expose coverage even
// when every candidate already fails another selected condition.
function applyForeignHistory(rows,ds,fs){
 if(!Array.isArray(ds)||ds.length!==3||!ds.every((d,i)=>date(d)===d&&(i===0||d<ds[i-1]))||!Array.isArray(fs)||fs.length!==3||!rows.every(x=>x.d===ds[0]))throw Error('外資三日日期未驗證');
 const daily=[0,0,0];let complete=0;
 for(const x of rows){
  delete x.foreign;
  const a=Array.from(fs,(f,i)=>{const v=f?.[x.code];if(Number.isSafeInteger(v)){daily[i]++;return v}return undefined});
  if(a.every(Number.isSafeInteger)){x.foreign=a;complete++}
 }
 return {daily,complete,total:rows.length};
}
async function enrich(rows,m,d){if(ownershipLimit()!==null)try{const {out,bad}=applyOwnership(rows,await ownershipDay(m,d),m,d);log(m+' 外資及陸資持股 '+d+' '+out.size+'/'+rows.length+' 檔｜異常 '+bad.size)}catch(e){log(m+' 外資及陸資持股：'+e.message)}if($('foreign').checked)try{let ds=await calendar(d),fs=[];for(let q of ds){try{fs.push(await foreignDay(m,q))}catch(e){fs.push(null);log(m+' 外資 '+q+' 取得失敗：'+e.message)}}const coverage=applyForeignHistory(rows,ds,fs);for(let i=0;i<ds.length;i++)log(m+' 外資 '+ds[i]+' '+coverage.daily[i]+'/'+coverage.total+' 檔');log(m+' 外資三日完整 '+coverage.complete+'/'+coverage.total+' 檔（'+(coverage.total?100*coverage.complete/coverage.total:0).toFixed(2)+'%）；缺失 '+(coverage.total-coverage.complete)+' 檔不視為零'+(coverage.complete<=coverage.total*.8?'；覆蓋未達驗收門檻':'') )}catch(e){log(m+' 外資：'+e.message)}
 if($('margin').checked||$('short').checked)try{let mm={};if(m==='tse'){let j=await json('https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN?response=json&selectType=ALL&date='+d);mm=tseMargin(j,d)}else{const result=await fetchOtcMargin(rows,d);mm=result.map;log(m+' 資券來源：'+result.source)}for(let x of rows)if(mm[x.code])Object.assign(x,mm[x.code]);log(m+' 資券 '+rows.filter(x=>x.margin!==undefined).length+' 檔')}catch(e){log(m+' 資券：'+e.message)}}
// Reject malformed quoting rather than silently converting corrupt numeric
// fields into valid values. Support quoted fields and LF/CRLF records.
function csv(s){
 let out=[],r=[],v='',q=false,closed=false;
 const field=()=>{r.push(v);v='';closed=false};
 const record=()=>{field();out.push(r);r=[]};
 for(let i=0;i<s.length;i++){
  let c=s[i];
  if(q){
   if(c==='"'){if(s[i+1]==='"'){v+='"';i++}else{q=false;closed=true}}
   else v+=c;
  }else if(c===','){field()}
  else if(c==='\n'||c==='\r'){if(c==='\r'&&s[i+1]==='\n')i++;record()}
  else if(closed){throw Error('集保 CSV 引號格式錯誤')}
  else if(c==='"'){if(v!=='')throw Error('集保 CSV 引號格式錯誤');q=true}
  else v+=c;
 }
 if(q)throw Error('集保 CSV 引號未閉合');
 if(v||r.length||closed)record();
 return out;
}
function parseHoldings(raw){
 const a=csv(raw.replace(/^\uFEFF/,'')),by=Object.create(null);
 const fields=['資料日期','證券代號','持股分級','人數','股數','占集保庫存數比例%'];
 if(a[0]?.length!==fields.length||fields.some((field,i)=>a[0][i].trim()!==field))throw Error('集保欄位未驗證');
 for(const r of a.slice(1)){
  const d=date(r[0]),code=String(r[1]??'').trim(),k=n(r[2]),p=n(r[5]);
  if(!d||!/^\d{4}$/.test(code)||!Number.isInteger(k)||k<1||k>15)continue;
  const x=((by[d]??=Object.create(null))[code]??={values:Object.create(null),counts:Object.create(null),bad:false});
  // An identified tier with invalid counts or sub-cent percentage precision
  // is a conflict. Do not round corrupt precision into an identical duplicate.
  const holders=n(r[3]),shares=n(r[4]),value=p===null?NaN:Math.round(p*100);
  if(r.length!==6||!Number.isSafeInteger(holders)||holders<0||!Number.isSafeInteger(shares)||shares<0||p===null||p<0||p>100||Math.abs(p*100-value)>1e-8){x.bad=true;continue;}
  const counts=holders+':'+shares;
  if(x.values[k]!==undefined&&(x.values[k]!==value||x.counts[k]!==counts))x.bad=true;
  x.values[k]=value;x.counts[k]=counts;
 }
 const weeks=Object.create(null);
 for(const [d,codes] of Object.entries(by)){
  const map=Object.create(null);
  for(const [c,x] of Object.entries(codes)){
   const sum=ks=>ks.every(k=>Number.isInteger(x.values[k]))?ks.reduce((s,k)=>s+x.values[k],0):null;
   const total=sum(Array.from({length:15},(_,i)=>i+1)),b=sum([12,13,14,15]),s=sum([1,2,3]);
   if(!x.bad&&total!==null&&total<=10015&&b!==null&&s!==null)map[c]={b,s};
  }
  if(Object.keys(map).length>100)weeks[d]=map;
 }
 if(!Object.keys(weeks).length)throw Error('集保持股分級有效資料不足');
 return weeks;
}
function holdingChange(row,weeks){
 if(date(row.d)!==row.d)return null;
 const ds=Object.keys(weeks).filter(d=>date(d)===d&&d<=row.d).sort().reverse().slice(0,2);
 if(ds.length<2||ds[1]<daysBack(ds[0],10)||ds[1]>daysBack(ds[0],3)||ds[0]<daysBack(row.d,14))return null;
 const p=weeks[ds[0]]?.[row.code],q=weeks[ds[1]]?.[row.code];
 if(!p||!q||![p.b,p.s,q.b,q.s].every(v=>Number.isInteger(v)&&v>=0&&v<=10000))return null;
 return {big:(p.b-q.b)/100,small:(p.s-q.s)/100,holdingDates:ds};
}
const tdccArchive=Object.freeze({"20261120":"https://raw.githubusercontent.com/wirelessr/tdcc-opendata-archive/147fc2697f3e63cf95e3249b18530777830f27bb/snapshots/2026/2026-11-20.csv","20261127":"https://raw.githubusercontent.com/wirelessr/tdcc-opendata-archive/ca7c30917ec8002e5e93e18da631e1914249e472/snapshots/2026/2026-11-27.csv","20261204":"https://raw.githubusercontent.com/wirelessr/tdcc-opendata-archive/1a7bf43d886dac3e82f9d32114408333fac4a9c9/snapshots/2026/2026-12-04.csv"});
// Reviewed immutable fallback snapshots; still require full CSV date and schema validation.
function pinnedArchive(current){
 if(date(current)!==current)throw Error('集保官方日期無效');
 const d=Object.keys(tdccArchive).filter(d=>d<current&&d>=daysBack(current,10)&&d<=daysBack(current,3)).sort().at(-1);
 return d?{d,url:tdccArchive[d]}:null;
}
// Resolve the public archive at one immutable Git commit. Never follow URLs
// from its metadata, and never accept a date outside the existing comparison window.
const archiveApi='https://api.github.com/repos/wirelessr/tdcc-opendata-archive';
const archiveRaw='https://raw.githubusercontent.com/wirelessr/tdcc-opendata-archive';
function archiveSha(meta){
 const sha=meta?.sha;
 if(typeof sha!=='string'||!/^[0-9a-f]{40}$/.test(sha))throw Error('集保備份版本未驗證');
 return sha;
}
function archiveYears(current){
 if(date(current)!==current)throw Error('集保官方日期無效');
 return [...new Set([daysBack(current,3).slice(0,4),daysBack(current,10).slice(0,4)])];
}
function archiveCandidate(current,sha,lists){
 archiveSha({sha});
 const years=archiveYears(current);
 if(!Array.isArray(lists)||lists.length!==years.length||lists.some(a=>!Array.isArray(a)))throw Error('集保備份目錄未驗證');
 const dates=new Set();
 for(let i=0;i<years.length;i++)for(const f of lists[i]){
  if(f?.type!=='file'||typeof f.name!=='string'||!/^\d{4}-\d{2}-\d{2}[.]csv$/.test(f.name)||f.path!=='snapshots/'+years[i]+'/'+f.name)continue;
  const d=date(f.name.slice(0,-4));
  if(d&&d.slice(0,4)===years[i]&&d>=daysBack(current,10)&&d<=daysBack(current,3))dates.add(d);
 }
 const d=[...dates].sort().at(-1);
 if(!d)throw Error('集保備份缺少相容前一期');
 return {d,sha,url:archiveRaw+'/'+sha+'/snapshots/'+d.slice(0,4)+'/'+d.slice(0,4)+'-'+d.slice(4,6)+'-'+d.slice(6)+'.csv'};
}
async function discoverArchive(current){
 const years=archiveYears(current),sha=archiveSha(await json(archiveApi+'/commits/main'));
 const lists=[];
 for(const y of years){
  try{lists.push(await json(archiveApi+'/contents/snapshots/'+y+'?ref='+sha))}
  catch(e){if(String(e.message)!=='HTTP 404')throw e;lists.push([])}
 }
 return archiveCandidate(current,sha,lists);
}
function archiveWeek(raw,expected){
 // Check every source row before parseHoldings filters out small or invalid
 // date groups. Otherwise a mixed-date archive can appear to be one week.
 if(date(expected)!==expected)throw Error('集保備份日期不符');
 const records=csv(raw.replace(/^\uFEFF/,''));
 if(records.slice(1).some(r=>r.some(v=>String(v).trim()!=='')&&date(r[0])!==expected))throw Error('集保備份含非指定日期');
 const w=parseHoldings(raw);
 if(Object.keys(w).length!==1||!w[expected])throw Error('集保備份日期不符');
 return w[expected];
}
// V4 aggregates predate strict verification of every CSV header field.
// Refetch instead of trusting aggregates without original tier rows.
const holdingCacheKey='wickHoldingCacheV5';
function readHoldingCache(storage){
 const empty=()=>({weeks:{},origins:{}});
 try{
  const v=JSON.parse(storage.getItem(holdingCacheKey)||'null');
  const record=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
  if(!record(v)||!record(v.weeks)||!record(v.origins))return empty();
  const weeks={},origins={};
  for(const d of Object.keys(v.weeks)){
   if(date(d)!==d||!record(v.weeks[d])||!Object.prototype.hasOwnProperty.call(v.origins,d)||typeof v.origins[d]!=='string'||!v.origins[d].trim())continue;
   weeks[d]=v.weeks[d];origins[d]=v.origins[d];
  }
  return {weeks,origins};
 }catch{return empty()}
}
async function holdings(rows){
 let {weeks:w,origins}=readHoldingCache(localStorage);
 let officialDate=null;
 try{
  const raw=await request('https://opendata.tdcc.com.tw/getOD.ashx?id=1-5');
  const fresh=parseHoldings(raw);Object.assign(w,fresh);
  for(const d of Object.keys(fresh))origins[d]='集保官方';
  officialDate=Object.keys(fresh).sort().at(-1);
 }catch(e){log('集保下載失敗：'+e.message+'；只採用符合日期條件的既有資料')}
 if(officialDate&&($('big').checked||$('small').checked)&&rows.some(r=>r.d>=officialDate&&officialDate>=daysBack(r.d,14))){
  const prior=Object.keys(w).filter(d=>d<officialDate&&d>=daysBack(officialDate,10)&&d<=daysBack(officialDate,3)).sort().at(-1);
  if(!prior){
   let found=false;
   try{
    const {d,sha,url}=await discoverArchive(officialDate);
    w[d]=archiveWeek(await request(url),d);origins[d]='TDCC 公開歷史備份（GitHub '+sha.slice(0,12)+'）';found=true;
    log('取得歷史備份 '+d+' @ '+sha+'，原始資料來源：集保結算所／政府資料開放授權第1版');
   }catch(e){log('自動歷史備份未取得：'+e.message)}
   if(!found){
    const pinned=pinnedArchive(officialDate),d=pinned?.d;
    if(d)try{w[d]=archiveWeek(await request(pinned.url),d);origins[d]='TDCC 公開歷史備份（GitHub 固定版本）';log('取得固定歷史備份 '+d+'，原始資料來源：集保結算所／政府資料開放授權第1版')}catch(e){log('固定歷史備份未取得：'+e.message)}
   }
  }
 }
 const ds=Object.keys(w).sort().reverse().slice(0,4);w=Object.fromEntries(ds.map(d=>[d,w[d]]));origins=Object.fromEntries(ds.map(d=>[d,origins[d]||'本機既存集保快取']));
 try{localStorage.setItem(holdingCacheKey,JSON.stringify({weeks:w,origins}))}catch(e){log('集保快取寫入失敗：'+e.message)}
 for(const x of rows){const change=holdingChange(x,w);if(change){Object.assign(x,change);x.holdingSources=change.holdingDates.map(d=>origins[d]);}}
 log('集保快取：'+(ds.map(d=>d+' '+origins[d]).join('；')||'無')+'；'+rows.filter(x=>x.big!==undefined).length+' 檔具有可比較兩期，缺少前一期不列入符合');
}

function options(){return {red:$('red').checked,green:$('green').checked,ratio:Number($('ratio').value)/100,multiple:Number($('multiple').value),volume:$('volume').checked,lots:Number($('lots').value),foreign:$('foreign').checked,ownershipLimit:ownershipLimit(),big:$('big').checked,small:$('small').checked,short:$('short').checked,margin:$('margin').checked,bearClose:$('bearClose').checked,retreat:$('retreat').checked,lowZone:$('lowZone').checked,bearBody:$('bearBody').checked}}
function dailySignals(x){
 const valid=[x.o,x.h,x.l,x.c].every(v=>Number.isFinite(v)&&v>0)&&x.h>=Math.max(x.o,x.c)&&x.l<=Math.min(x.o,x.c);
 if(!valid)return {bearClose:null,retreat:null,lowZone:null,bearBody:null};
 const range=x.h-x.l;
 return {bearClose:x.c<x.o,retreat:(x.h-x.c)/x.h>=0.03-1e-12,lowZone:range>0?(x.c-x.l)/range<=0.2+1e-12:false,bearBody:range>0&&x.c<x.o?(x.o-x.c)/range>=0.5-1e-12:false};
}
// OHLC decimal subtraction can put a mathematically exact threshold just below
// its binary floating-point representation. Use the same tiny tolerance as dailySignals.
function qualify(x,p){if(p.red||p.green){if(x.o===x.c||!(x.c>x.o?p.red:p.green)||!Number.isFinite(x.ratio)||x.ratio<p.ratio-1e-12||!Number.isFinite(x.multiple)||x.multiple<p.multiple-1e-12)return 'no';}if(p.volume&&x.v<=p.lots*1000)return 'no';let d=dailySignals(x),own=ownershipValue(x),foreign=Array.isArray(x.foreign)&&x.foreign.length===3&&Array.from(x.foreign).every(Number.isSafeInteger)?x.foreign:undefined;let rules=[[p.ownershipLimit!=null,own,own<p.ownershipLimit],[p.bearClose,d.bearClose??undefined,d.bearClose===true],[p.retreat,d.retreat??undefined,d.retreat===true],[p.lowZone,d.lowZone??undefined,d.lowZone===true],[p.bearBody,d.bearBody??undefined,d.bearBody===true],[p.foreign,foreign,foreign?.every(v=>v<0)],[p.big,x.big,x.big<0],[p.small,x.small,x.small>0],[p.short,x.short,x.short>0],[p.margin,x.margin,x.margin<0]];if(rules.some(([on,v,ok])=>on&&v!==undefined&&!ok))return 'no';return rules.some(([on,v])=>on&&v===undefined)?'missing':'yes'}
const WATCH_MAX=20000; // Maximum distinct four-digit codes across both markets.
function save(){localStorage.setItem('watch',JSON.stringify(Object.fromEntries(Object.entries(watch).map(([k,{code,name,m,d,close}])=>[k,{code,name,m,d,close}]))))}
function watchKey(x){return x.m+'_'+x.code}
function watchInsert(list,x,limit=WATCH_MAX){
 const k=watchKey(x);
 if(Object.prototype.hasOwnProperty.call(list,k))return 'exists';
 if(Object.keys(list).length>=limit)return 'full';
 list[k]={code:x.code,name:x.name,m:x.m,d:x.d,close:x.c};return 'added';
}
let watchButtonsFingerprint='';
function syncWatchButtons(force=false){
 const count=Object.keys(watch).length;
 const fingerprint=JSON.stringify([Object.keys(watch),liveWasRunning,scanning,matches.length]);
 if(!force&&fingerprint===watchButtonsFingerprint)return;
 watchButtonsFingerprint=fingerprint;
 $('watchCount').textContent='已加入監控 '+count+' 檔';
 $('liveCount').textContent='監控清單 '+count+' 檔｜至少 '+Math.ceil(count*(typeof Native.autoRadarReady==='function'&&Native.autoRadarReady()?8:2))+' 秒／全清單單次輪詢（不含分K及延遲）';
 $('watchEditHint').textContent=liveWasRunning?'監控運作中：請先停止監控再新增或移除股票。':'可新增或移除股票；監控清單會保留。';
 for(const input of $('scan').querySelectorAll('input'))input.disabled=scanning;
 syncWick();
 $('apply').disabled=scanning;
 $('addAll').disabled=liveWasRunning||scanning||count>=WATCH_MAX||!matches.some(x=>!watch[watchKey(x)]);
 for(const b of $('results').querySelectorAll('button[data-watch]')){
  const added=Object.prototype.hasOwnProperty.call(watch,b.dataset.watch);
  b.textContent=added?'✓ 已加入監控':count>=WATCH_MAX?'監控清單已滿':liveWasRunning?'請先停止監控':scanning?'掃描中，請稍候':'＋ 加入監控';
  b.className=added?'joined':'';
  b.disabled=added||liveWasRunning||scanning||count>=WATCH_MAX;
 }
}
function add(x,quiet=false){
 if(scanning){$('addNotice').textContent='掃描中，尚未完成資料驗證';return false}
 if(liveWasRunning){$('addNotice').textContent='請先停止監控再編輯清單';return false}
 const result=watchInsert(watch,x);
 if(result!=='added'){if(!quiet)$('addNotice').textContent=result==='exists'?'已在監控清單':'監控清單已滿，請先移除股票';syncWatchButtons();return false}
 try{save()}catch(e){delete watch[watchKey(x)];$('addNotice').textContent='無法儲存監控清單：'+e.message;syncWatchButtons();return false}
 if(!quiet){$('addNotice').textContent='✓ '+x.code+' '+x.name+' 已加入監控';syncWatchButtons();renderWatch()}
 return true;
}
function element(tag,s){let e=document.createElement(tag);e.textContent=s;return e}
function sortMatches(rows,p){return rows.sort((a,b)=>(p.red||p.green?b.ratio-a.ratio:0)||b.v-a.v||a.code.localeCompare(b.code))}
function syncWick(){let on=$('red').checked||$('green').checked;$('ratio').disabled=scanning||!on;$('multiple').disabled=scanning||!on;$('wickHint').textContent=on?'已啟用長上影線門檻':'未勾選紅／綠 K：不限制 K 線型態或上影線'}
function invalidateScanMatches(){
 if(scanning)return;
 matches=[];$('results').replaceChildren();
 $('status').textContent='條件已變更，請重套篩選或更新＋掃描';syncWatchButtons(true);
}
function render(){let p=options(),root=$('results');root.replaceChildren();matches=sortMatches(all.filter(x=>qualify(x,p)==='yes'),p);let missing=all.filter(x=>qualify(x,p)==='missing').length;$('status').textContent='有效行情 '+all.length+' 檔｜符合 '+matches.length+'｜候選資料不足 '+missing+'｜日期 '+[...new Set(all.map(x=>x.d))].join('、')+'｜'+((p.red||p.green)?'上影線排序':'成交量排序')+(all.length&&new Set(all.map(x=>x.m)).size!==2?'；警告：僅單一市場最新行情':'')+(missing?'；缺資料時請一鍵更新＋掃描':'');for(let x of matches){let a=element('article',x.code+' '+x.name+' '+(x.c===x.o?'平K':x.c>x.o?'紅K':'綠K')+'｜上影 '+(x.ratio*100).toFixed(1)+'%｜'+Math.floor(x.v/1000)+' 張'+(ownershipValue(x)!==undefined?'｜外資及陸資持股 '+x.ownershipPct.toFixed(2)+'%（'+x.ownershipDate+'）':'')+(x.holdingDates?'｜集保 '+x.holdingDates.join(' / ')+'（'+(x.holdingSources||[]).join(' / ')+'）｜大戶 '+x.big.toFixed(2)+'、散戶 '+x.small.toFixed(2)+' 百分點':''));let b=element('button','＋ 加入監控');b.dataset.watch=watchKey(x);b.onclick=()=>add(x);a.append(document.createElement('br'),b);root.append(a)}syncWatchButtons(true)}
async function scan(){if(scanning||!memberAllowed())return;scanning=true;calendarCache.clear();$('scanBtn').disabled=true;$('log').textContent='';all=[];matches=[];$('results').replaceChildren();$('status').textContent='取得行情中';syncWatchButtons(true);try{let t=timeTaipei(),today=t.year+t.month+t.day,rawMarket=await json(dailyReferenceUrl),latest=latestOfficialDate(rawMarket,today);ingestHomeMarket(rawMarket);log('證交所 FMTQIK 最新已公布市場成交日期：'+latest);let results=await Promise.all(Object.keys(sources).map(async m=>{try{let s=sources[m],raw=await Promise.all([json(s.quote),json(s.master)]),v=normalize(...raw,m);log(m+' '+v.d+' 有效 '+v.rows.length+'/'+v.masterCount);return {m,...v,master:raw[1]}}catch(e){log(m+' 失敗：'+e.message);return null}}));let good=results.filter(Boolean);let tse=good.find(x=>x.m==='tse');if(good.length){const observed=good.map(g=>g.d).sort().at(-1),anchor=marketReferenceAnchor(latest,observed,today);if(anchor){log('核對證交所指定月市場成交報表 '+anchor+'；市場 OpenAPI '+latest);const marketReport=await json('https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?response=json&date='+anchor);latest=datedMarketReference(marketReport,anchor,today,[latest,observed].sort().at(-1));if(anchor.slice(0,6)===today.slice(0,6))acceptHomeMarket(homeMarketFromMonthly(marketReport,today));log('指定月市場成交報表確認：'+latest);}}if(tse&&tse.d<latest){try{log('上市 OpenAPI 尚停留 '+tse.d+'，嘗試證交所指定日 '+latest);let j=await json('https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?response=json&type=ALLBUT0999&date='+latest);let {value}=reconcileTse(j,latest,tse.master,tse.rows.length);Object.assign(tse,value);log('上市指定日官方行情 '+tse.d+' 有效 '+tse.rows.length+'/'+tse.masterCount)}catch(e){log('上市指定日備援失敗：'+e.message)}}if(!good.length)throw Error('兩個市場皆未取得');for(let g of good){if(g.d!==latest){log(g.m+' '+g.d+' 非官方最新已公布日期 '+latest+'，排除');continue}all.push(...g.rows);recordRankClose(g);await enrich(g.rows,g.m,g.d)}if(!all.length)throw Error('兩市場皆未取得官方最新已公布日期 '+latest+'，禁止舊行情掃描');if(good.length!==2||good.some(g=>g.d!==latest))log('警告：全市場資料不完整');try{await holdings(all)}catch(e){log('集保：'+e.message)}render();saveScanRecord('掃描完成')}catch(e){all=[];matches=[];$('results').replaceChildren();$('status').textContent=e.message;saveScanRecord('掃描失敗')}finally{scanning=false;$('scanBtn').disabled=false;syncWatchButtons();updateHome(null,false)}}
const timeTaipei=()=>new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Taipei',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'}).formatToParts(new Date()).reduce((a,b)=>(a[b.type]=b.value,a),{});
function quoteFresh(x,t){let now=t.year+t.month+t.day,ts=String(x.t??''),clock=t.hour+':'+t.minute+':'+t.second;if(String(x.d)!==now||!/^\d{2}:\d{2}:\d{2}$/.test(ts)||!/^\d{2}:\d{2}:\d{2}$/.test(clock))return false;let day=new Date(t.year+'-'+t.month+'-'+t.day+'T00:00:00Z').getUTCDay();if(!Number.isInteger(day)||day===0||day===6)return false;let sec=s=>s.split(':').reduce((a,v)=>a*60+Number(v),0),session=s=>s>='09:00:00'&&s<'13:30:00'&&Number(s.slice(3,5))<60&&Number(s.slice(6))<60,delta=sec(clock)-sec(ts);return session(clock)&&session(ts)&&delta>=0&&delta<=60}
function fugleQuote(q,stock,now){if(q.symbol!==stock.code||q.type!=='EQUITY'||q.market!==(stock.m==='tse'?'TSE':'OTC'))throw Error('報價標的或市場不符');let p=q.lastTrade?.price,v=q.total?.tradeVolume,size=q.lastTrade?.size,trade=q.lastTrade?.time,total=q.total?.time,updated=q.lastUpdated;let times=[trade,total,updated];if(!Number.isFinite(p)||p<=0||!Number.isSafeInteger(v)||!Number.isSafeInteger(size)||size<=0||v<size||!times.every(x=>Number.isSafeInteger(x)&&x>=1e15&&x<1e16))throw Error('報價欄位缺失或矛盾');let t=parts(new Date(trade/1000)),d=t.year+t.month+t.day,ts=t.hour+':'+t.minute+':'+t.second,nt=parts(new Date(now)),has=(obj,k)=>Object.prototype.hasOwnProperty.call(obj,k),blocked=['isTrial','isClose','isDelayedOpen','isDelayedClose','isLimitUpHalt','isLimitDownHalt'].some(k=>has(q,k)&&q[k]!==false)||(has(q,'tradingHalt')&&q.tradingHalt?.isHalted!==false);let fresh=q.date===nt.year+'-'+nt.month+'-'+nt.day&&!blocked&&times.every(x=>{let a=parts(new Date(x/1000));return now*1000-x>=0&&now*1000-x<=60000000&&quoteFresh({d:a.year+a.month+a.day,t:a.hour+':'+a.minute+':'+a.second},nt)});return {p,v,trade,d,ts,fresh,avg:Number.isFinite(q.avgPrice)&&q.avgPrice>0?q.avgPrice:null}}
function parts(d){return new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Taipei',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'}).formatToParts(d).reduce((a,b)=>(a[b.type]=b.value,a),{})}
let liveTimer=null,liveWasRunning=false;
let memberLast=null,memberCheckAt=0,homeMarket=null,homeMarketBusy=false,homeMarketLastAttempt=0,homeRenderKey="";
const homeSamples=new Map();
function memberAllowed(){try{return Native.memberAllowed()===true}catch(e){return false}}
function syncMember(){
 const ok=memberAllowed(),now=Date.now();
 try{$("memberStatus").textContent=Native.memberStatus()}catch(e){$("memberStatus").textContent="會員驗證無法讀取"}
 $("memberNav").hidden=!ok; $("radarSummary").hidden=!ok;$("bottomNav").hidden=!ok;
 if(!ok){for(const id of ["home","scan","live","rank","history"])$(id).hidden=true;$("member").hidden=false;document.body.dataset.view="login";homeSamples.clear();homeRenderKey="";}
 else if(memberLast!==true){tab("home");refreshHomeMarket();}
 if(ok&&now-memberCheckAt>=30000){memberCheckAt=now;try{Native.memberRefresh()}catch(e){}}
 memberLast=ok;
}
function monitorPrerequisites(){
 const count=Object.keys(watch).length;
 let hasKey=null;
 try{const value=Native.hasQuoteKey();if(typeof value==='boolean')hasKey=value}catch(e){}
 const missing=[];
 if(!memberAllowed())missing.push("請先登入有效會員");
 if(!count)missing.push('監控清單為空：請先到全市場掃描，將股票加入監控');
 else if(count>WATCH_MAX)missing.push('監控清單數量異常');
 if(hasKey===false)missing.push('尚無已授權行情；請確認本人富果後台授權，或設定免費 API 金鑰備援');
 if(hasKey===null)missing.push('無法確認金鑰狀態，請重新開啟 App');
 $('monitorPrereq').textContent=missing.length?missing.join('；'):'監控清單及金鑰已設定；不代表行情已授權。交易日08:55起可啟動。';
 return missing.length===0;
}
function monitorStatus(){
 syncMember();
 // An unavailable bridge is not proof the native monitor stopped. Lock
 // editing/start, leave Stop available, and discard any previously shown signal.
 function show(s,unknown=false){
  liveWasRunning=unknown||s.running;
  $("radarWatch").textContent=Object.keys(watch).length+" 檔";$("radarLive").textContent=unknown?"未確認":s.running?"運作中":"停止";
  $('liveStatus').textContent=s.status;
  $('start').disabled=liveWasRunning;$('stop').disabled=!liveWasRunning;syncWatchButtons();
  for(let [k,x] of Object.entries(watch)){
   const z=!unknown&&s.running?s.rows[k]:null,verified=z?.verified===true&&Number.isFinite(z.price)&&z.price>0&&Number.isSafeInteger(z.volume)&&z.volume>0;
   x.status=unknown?'監控狀態未確認，禁止提示':!s.running?'停止':typeof z?.status==='string'?z.status:'等待報價';
   if(!verified&&(z?.weak!=null||z?.signals!=null||x.status==='原三項轉弱觀察（非進場指令）'))x.status='報價未驗證，禁止提示';
   x.price=verified?z.price??null:null;x.vol=verified?z.volume??null:null;x.time=verified?z.time??null:null;
   x.avg=verified?z.avg??null:null;x.open=verified?z.open??null:null;x.prevClose=verified&&Number.isFinite(z.prevClose)&&z.prevClose>0?z.prevClose:null;x.paper=verified&&z.paper&&typeof z.paper==="object"?z.paper:null;
   // Match the native eight-condition payload; an empty/truncated or
   // contradictory payload must not display a valid-looking score.
   const labels=['價跌且累計量增加','低於均價','低於開盤','低於昨收','刷新當日低點','較日高回落至少1%','位於日內振幅下20%','區間已分類成交量內盤占比至少60%'];
   const shape=verified&&Array.isArray(z.signals)&&z.signals.length===labels.length&&z.signals.every((v,i)=>v&&v.label===labels[i]&&[-1,0,1].includes(v.state));
   const score=shape?z.signals.filter(v=>v.state===1).length+'/8（可判定 '+z.signals.filter(v=>v.state>=0).length+' 項）':null;
   const validSignals=shape&&z.weak===score;
   x.weak=validSignals?score:null;x.signals=validSignals?z.signals:null;
   if(verified&&((z.weak!=null||z.signals!=null)&&!validSignals||x.status==='原三項轉弱觀察（非進場指令）'&&(!validSignals||!z.signals.slice(0,3).every(v=>v.state===1)))){x.weak=null;x.signals=null;x.status='評分資料異常，禁止提示';}
  }
  renderWatch();monitorPrerequisites();updateHome(s,unknown);
 }
 if(!$('rank').hidden)renderDailyRank();
 // Updater/key status is independent of the native monitor snapshot.
 try{if(typeof Native.updateStatus==='function')$('updateStatus').textContent=Native.updateStatus();if(typeof Native.updateBusy==='function')$('updateApp').disabled=Native.updateBusy();if(typeof Native.quoteKeyStatus==='function')$('keyStatus').textContent=Native.quoteKeyStatus();if(typeof Native.autoRadarReady==='function')$('localKeyBackup').hidden=Native.autoRadarReady()===true}catch(e){$('updateStatus').textContent='版本或金鑰狀態暫時無法讀取'}
 try{
  const s=JSON.parse(Native.monitorStatus());
  if(!s||typeof s.running!=='boolean'||typeof s.status!=='string'||!s.rows||typeof s.rows!=='object'||Array.isArray(s.rows))throw Error('invalid monitor snapshot');
  show(s);
 }catch(e){show({running:false,status:'監控狀態未確認，禁止提示；可按停止',rows:{}},true)}
}
let lastWatchRender='';
function renderWatch(){let root=$('watch');let fingerprint=JSON.stringify([liveWasRunning,watch]);if(fingerprint===lastWatchRender)return;lastWatchRender=fingerprint;root.replaceChildren();for(let [key,x] of Object.entries(watch)){let a=element('article','');a.className=x.paper?.state==='open'?'paper-open':x.paper?.state==='closed'?'paper-closed':'';let title=element('div',x.code+' '+x.name);title.className='watch-title';let price=element('div',Number.isFinite(x.price)?'現價 '+x.price:'現價 —');price.className='watch-price';let info=element('div',(x.status||'等待報價')+'｜累計量 '+(x.vol??'—')+' 張｜'+(x.time??'—')+'｜均價 '+(x.avg??'—')+'｜開盤 '+(x.open??'—')+'｜觀察條件 '+(x.weak??'—'));info.className='watch-details';a.append(title,price,info);let b=element('button','移除');b.disabled=liveWasRunning;b.onclick=()=>{if(liveWasRunning)return;let previous=watch[key];delete watch[key];try{save()}catch(e){watch[key]=previous;$('liveStatus').textContent='無法儲存清單';return}renderWatch();syncWatchButtons()};if(Array.isArray(x.signals)){let details=element('div','');for(let item of x.signals){let line=element('div',(item.state===1?'✓ ':item.state===0?'－ ':'? ')+item.label+(item.state===-1?'（資料不足）':''));line.className=item.state===1?'good':item.state===-1?'muted':'';details.append(line)}a.append(details)}if(x.paper){const p=x.paper;const state=p.state==="open"?"模擬空單持有":p.state==="closed"?"模擬已買回":"等待 MACD／量能訊號";
 let info=element('div',state+(Number.isFinite(p.macd)&&Number.isFinite(p.ratio)?"｜MACD柱 "+p.macd.toFixed(3)+"｜量比 "+p.ratio.toFixed(2):"｜MACD 資料不足"));
 a.append(info);
 if(Number.isFinite(p.entry)&&Number.isFinite(p.gross)&&Number.isFinite(p.pct)){let line=element('div','模擬做空價 '+p.entry.toFixed(2)+(Number.isFinite(p.exit)?"｜買回價 "+p.exit.toFixed(2):"")+"｜毛損益 "+p.gross.toFixed(0)+" 元（"+p.pct.toFixed(2)+"%）"+(p.reason?"｜"+p.reason:""));line.className='paper-summary '+(p.gross>=0?'good':'warn');a.append(line);}
 }a.append(document.createElement('br'),b);root.append(a)}}
let lastRankRender='';
const rankOpen=new Set();
let rankCloseCount=0;
function recordRankClose(g){
 if(typeof Native.saveRankClose!=='function')return;
 const t=timeTaipei(),today=t.year+t.month+t.day;
 if(g.d>today||g.d===today&&(t.hour+':'+t.minute)<'13:30')return;
 const date=g.d.slice(0,4)+'-'+g.d.slice(4,6)+'-'+g.d.slice(6);
 const quotes=g.rows.filter(x=>Number.isFinite(x.c)&&x.c>0).map(x=>({id:g.m+'_'+x.code,price:x.c}));
 try{const n=Native.saveRankClose(date,JSON.stringify(quotes));if(n>=0)rankCloseCount+=n;else log('排行收盤資料未儲存')}catch(e){log('排行收盤資料未儲存')}
}
async function refreshRankClose(){
 if(scanning)return;
 const t=timeTaipei();if((t.hour+':'+t.minute)<'13:30'){$('rankCloseStatus').textContent='今日尚未收盤；不使用昨日價格判定今日。';return}
 $('rankClose').disabled=true;$('rankCloseStatus').textContent='正在核對官方日線…';rankCloseCount=0;
 try{await scan();$('rankCloseStatus').textContent=rankCloseCount?'已更新 '+rankCloseCount+' 檔同日收盤判定':'未取得可更新的同日收盤價；請稍後重試';renderDailyRank()}finally{$('rankClose').disabled=false}
}
function rankRate(s,h,n){const count=s?.[n]||0,hits=s?.[h]||0;return count>0?(hits/count*100).toFixed(1)+'%（'+hits+'/'+count+'）':'待判定'}
function rankNum(p){return Number.isFinite(p)&&p>0?p.toFixed(2):'—'}
function rankTime(at){if(!Number.isFinite(at)||at<=0)return '—';const t=parts(new Date(at));return t.hour+':'+t.minute+':'+t.second}
function rankState(s){return ({hit:'成功',miss:'抽樣未命中',pending:'待判定',unknown:'資料不足'})[s]||'待判定'}
function renderDailyRank(){
 const root=$('rankRows'),status=$('rankStatus');
 try{
  const r=JSON.parse(Native.dailyVoiceRank()),t=timeTaipei(),today=t.year+'-'+t.month+'-'+t.day;
  if(r.date!==today||!Array.isArray(r.rows))throw Error('rank unavailable');
  const seen=new Set();
  for(const x of r.rows){
   if(!x||typeof x.id!=='string'||!/^(tse|otc)_[0-9]{4}$/.test(x.id)||seen.has(x.id)||typeof x.name!=='string'||!Number.isSafeInteger(x.count)||x.count<=0)throw Error('invalid rank');
   seen.add(x.id);
  }
  const mode=$('rankSort').value;
  const rate=x=>x.stats?.intradayN>0?x.stats.intradayHits/x.stats.intradayN:-1;
  const sorted=r.rows.slice().sort((a,b)=>(mode==='rate'?rate(b)-rate(a):0)||b.count-a.count||a.id.localeCompare(b.id));
  const now=Date.now(),fresh=x=>Number.isFinite(x.markAt)&&now>=x.markAt&&now-x.markAt<=60000;
  const fingerprint=JSON.stringify([today,mode,sorted,sorted.map(fresh)]);if(lastRankRender===fingerprint)return;
  lastRankRender=fingerprint;root.replaceChildren();
  status.textContent=today+'｜'+sorted.length+' 檔曾完成播報';
  if(!sorted.length)root.append(element('p','今日尚無語音播報紀錄'));
  sorted.forEach((x,i)=>{
   const card=element('article',''),a=Array.isArray(x.events)?x.events:[],last=a.at(-1);
   card.append(element('b',(i+1)+'．'+x.id.split('_')[1]+' '+x.name+'｜播報 '+x.count+' 次'));
   card.append(element('div','最近播報：'+rankTime(last?.at)+'｜播報價 '+rankNum(last?.price)));
   const mark=Number.isFinite(x.closePrice)?x.closePrice:x.mark;
   const delta=last?.price>0&&mark>0?((mark/last.price-1)*100).toFixed(2)+'%':'—';
   card.append(element('div',(Number.isFinite(x.closePrice)?'官方收盤價':fresh(x)?'現價':'最後觀察價（非即時）')+' '+rankNum(mark)+'｜價差 '+delta+(Number.isFinite(x.closePrice)?'':'｜'+rankTime(x.markAt))));
   card.append(element('div','今日盤中成功率 '+rankRate(x.stats,'intradayHits','intradayN')+'｜收盤成功率 '+rankRate(x.stats,'closeHits','closeN')));
   card.append(element('div','歷史累積（含今日）盤中 '+rankRate(x.history,'intradayHits','intradayN')+'｜收盤 '+rankRate(x.history,'closeHits','closeN')));
   const details=element('details','');details.open=rankOpen.has(x.id);details.ontoggle=()=>{if(details.open)rankOpen.add(x.id);else rankOpen.delete(x.id)};
   details.append(element('summary','歷次播報紀錄（'+a.length+' 筆有價格）'));
   if(x.count>a.length)details.append(element('p','舊版或未取得有效播報價格 '+(x.count-a.length)+' 次；不納入成功率'));
   a.slice().reverse().forEach(e=>{
    const s=e.intraday==='miss'?'抽樣未命中':rankState(e.intraday);
    details.append(element('div',rankTime(e.at)+'｜播報價 '+rankNum(e.price)+'｜盤中 '+s+(e.hitPrice?' '+rankNum(e.hitPrice)+' @ '+rankTime(e.hitAt):'')+'｜收盤 '+(e.close==='miss'?'失敗':rankState(e.close))));
   });
   card.append(details);root.append(card);
  });
 }catch(e){lastRankRender='';root.replaceChildren();status.textContent='排行資料暫時無法讀取，請重試';}
}
function saveScanRecord(outcome){
 if(typeof Native.saveScanHistory!=='function')return;
 try{
  const data={outcome,options:options(),status:$('status').textContent,log:$('log').textContent,validCount:all.length,matches:matches.map(x=>({...x}))};
  if(!Native.saveScanHistory(JSON.stringify(data)))log('歷史掃描紀錄寫入失敗');
 }catch(e){log('歷史掃描紀錄寫入失敗')}
}
let historyOffset=0;
function historyToday(){const t=timeTaipei();return t.year+'-'+t.month+'-'+t.day}
function readHistory(reset=true){
 const date=$('historyDate').value,kind=$('historyKind').value,code=$('historyCode').value.trim();
 const root=$('historyRows'),status=$('historyStatus');
 if(reset){historyOffset=0;root.replaceChildren();$('historyRank').replaceChildren()}
 try{
  if(!date||date>historyToday()||!/^([0-9]{4})?$/.test(code))throw Error('請選擇有效日期及四位數股號');
  const page=JSON.parse(Native.historyPage(date,kind,code,historyOffset));
  if(page.date!==date||!Array.isArray(page.rows))throw Error('歷史資料無法讀取');
  if(reset){
   const ranks=JSON.parse(Native.historyRank(date));
   if(ranks.date===date&&Array.isArray(ranks.rows)){
    $('historyRank').append(element('h2','當日語音做空排行'));
    if(!ranks.rows.length)$('historyRank').append(element('p','無已保存語音紀錄'));
    for(const x of ranks.rows){
     if(code&&!x.id.endsWith('_'+code))continue;
     const d=element('details','');d.append(element('summary',x.id.split('_')[1]+' '+x.name+'｜播報 '+x.count+' 次｜盤中 '+rankRate(x.stats,'intradayHits','intradayN')+'｜收盤 '+rankRate(x.stats,'closeHits','closeN')));
     for(const e of x.events||[])d.append(element('div',rankTime(e.at)+'｜播報價 '+rankNum(e.price)+'｜盤中 '+rankState(e.intraday)+'｜收盤 '+(e.close==='miss'?'失敗':rankState(e.close))));
     $('historyRank').append(d);
    }
   }
  }
  for(const e of page.rows){
   const d=e.data||{},a=element('article',''),time=rankTime(e.at);
   if(e.kind==='scan'){
    const det=element('details','');det.append(element('summary',time+'｜'+(d.outcome||'掃描')+'｜符合 '+(d.matches?.length||0)+' 檔'));
    det.append(element('p',d.status||''),element('pre',JSON.stringify(d.options||{},null,2)),element('pre',d.log||''));
    for(const x of d.matches||[])det.append(element('div',x.code+' '+x.name+'｜行情日期 '+x.d+'｜收 '+rankNum(x.c)+'｜上影 '+(Number.isFinite(x.ratio)?(x.ratio*100).toFixed(1)+'%':'—')+'｜量 '+(Number.isFinite(x.v)?Math.floor(x.v/1000):'—')+' 張'));
    a.append(det);
   }else if(e.kind==='start'){
    const det=element('details','');det.append(element('summary',time+'｜開始監控 '+(d.symbols?.length||0)+' 檔'));
    for(const x of d.symbols||[])det.append(element('div',x.code+' '+x.name+'｜'+x.m));a.append(det);
   }else if(e.kind==='stop')a.textContent=time+'｜停止監控｜'+(d.reason||'');
   else{
    const det=element('details','');det.append(element('summary',time+'｜'+e.symbol.split('_')[1]+'｜'+(d.verified===true?'有效報價 '+rankNum(d.price):'未驗證')+'｜'+(d.status||'')));
    det.append(element('div','成交時間 '+(d.time||'—')+'｜累計量 '+(d.verified===true?d.volume??'—':'—')+'｜弱勢 '+(d.verified===true?d.weak??'—':'—')));
    for(const x of d.signals||[])det.append(element('div',x.label+'：'+(x.state===1?'符合':x.state===0?'未符合':'資料不足')));a.append(det);
   }
   root.append(a);
  }
  historyOffset+=page.rows.length;
  status.textContent=date+'｜已顯示 '+historyOffset+' 筆紀錄'+(page.writeFailed?'｜曾發生儲存失敗，紀錄可能不完整':'')+(historyOffset?'':'｜無已保存紀錄');
  $('historyMore').disabled=!page.more;
 }catch(e){status.textContent=e.message||'歷史紀錄無法讀取';$('historyMore').disabled=true}
}
// Home index uses official close data independently of scan/OHLCV completeness.
function homeIndexSnapshot(day,index,previous,source){
 return {date:day,index,change:previous>0?index-previous:null,pct:previous>0?(index/previous-1)*100:null,source};
}
function homeMarketFromDaily(raw,today){
 const d=latestOfficialDate(raw,today),byDate=new Map(raw.map(x=>[date(x.Date),n(x.TAIEX)]));
 const dates=[...byDate.keys()].sort(),row=raw.find(x=>date(x.Date)===d),index=byDate.get(d),change=n(row.Change);
 const previous=byDate.get(dates.at(-2))??(change!==null&&index-change>0?index-change:null);
 return homeIndexSnapshot(d,index,previous,"FMTQIK OpenAPI");
}
function homeMarketFromMonthly(report,today){
 const dates=validatedMarketSessions(report,today,today),di=report.fields.findIndex(f=>String(f).trim()==="日期"),ii=report.fields.findIndex(f=>String(f).trim()==="發行量加權股價指數");
 const byDate=new Map(report.data.map(r=>[date(r[di]),n(r[ii])])),index=byDate.get(dates[0]);
 const ci=report.fields.findIndex(f=>String(f).trim()==="漲跌點數"),row=report.data.find(r=>date(r[di])===dates[0]),change=ci>=0?n(row[ci]):null;
 return homeIndexSnapshot(dates[0],index,byDate.get(dates[1])??(change!==null&&index-change>0?index-change:null),"FMTQIK 指定月");
}
function homeMarketFromClose(report,today){
 if(date(today)!==today||report?.stat!=="OK"||date(report.date)!==today)throw Error("指數收盤日期未驗證");
 // The official price-index selector is IND, not market summary MS.
 // Accept only the exact index columns, including the legacy single-table envelope.
 const candidates=Array.isArray(report.tables)?report.tables:report.tables===undefined?[report]:[];
 const keys=["指數","收盤指數","漲跌(+/-)","漲跌點數"],tables=candidates.filter(t=>Array.isArray(t?.fields)&&Array.isArray(t?.data)&&keys.every(k=>t.fields.filter(f=>String(f).trim()===k).length===1));
 // IND contains several price-index tables with identical column names. Select
 // the unique table containing the exact TAIEX row, not an arbitrary first table.
 const matching=tables.filter(t=>{const i=t.fields.findIndex(f=>String(f).trim()===keys[0]);return t.data.some(r=>Array.isArray(r)&&String(r[i]).trim()==="發行量加權股價指數")});
 if(matching.length!==1)throw Error("指數收盤欄位未驗證");
 const t=matching[0],ix=keys.map(k=>t.fields.findIndex(f=>String(f).trim()===k));
 if(t.date!==undefined&&date(t.date)!==today)throw Error("指數收盤表日期不符");
 if(t.stat!==undefined&&t.stat!=="OK")throw Error("指數收盤表狀態不符");
 const rows=t.data.filter(r=>Array.isArray(r)&&String(r[ix[0]]).trim()==="發行量加權股價指數");
 if(rows.length!==1||!ix.every(i=>i<rows[0].length))throw Error("加權指數未驗證");
 const r=rows[0],index=n(r[ix[1]]),sign=String(r[ix[2]]).replace(/<[^>]*>/g,"").trim(),delta=n(r[ix[3]]);
 if(!(index>0)||delta===null||delta<0||!(sign==="+"||sign==="-"||((sign===""||sign===" ")&&delta===0)))throw Error("指數收盤數值未驗證");
 const previous=index-(sign==="-"?-delta:delta);
 if(!(previous>0))throw Error("指數前收未驗證");
 return homeIndexSnapshot(today,index,previous,"MI_INDEX 收盤");
}
function homeMarketFromFiveSeconds(report,today,previousMarket){
 if(date(today)!==today||report?.stat!=="OK"||date(report.date)!==today||!Array.isArray(report.fields)||!Array.isArray(report.data))throw Error("每5秒指數日期未驗證");
 // The report header, when present, must also agree with its explicit date.
 const title=String(report.title??""),m=title.match(/(\d{3,4})年(\d{1,2})月(\d{1,2})日/);
 if(m&&date(m[1]+"/"+m[2]+"/"+m[3])!==today)throw Error("每5秒指數標題日期不符");
 const keys=["時間","發行量加權股價指數"];
 if(!keys.every(k=>report.fields.filter(f=>String(f).trim()===k).length===1))throw Error("每5秒指數欄位未驗證");
 const [ti,ii]=keys.map(k=>report.fields.findIndex(f=>String(f).trim()===k)),read=time=>{
  const rows=report.data.filter(r=>Array.isArray(r)&&String(r[ti]).trim()===time);
  if(rows.length!==1||ii>=rows[0].length)return null;
  const v=n(rows[0][ii]);return v>0?v:null;
 };
 const index=read("13:30:00"),openingReference=read("09:00:00");
 if(!(index>0))throw Error("缺少13:30正式收盤指數");
 const previous=previousMarket?.date<today&&previousMarket.index===openingReference?openingReference:null;
 return homeIndexSnapshot(today,index,previous,"每5秒指數 13:30");
}
function preferHomeMarket(current,next){
 const priority={"每5秒指數 13:30":1,"FMTQIK OpenAPI":2,"FMTQIK 指定月":3,"MI_INDEX 收盤":4};
 if(!current||next.date>current.date)return next;
 if(next.date<current.date)return current;
 return (priority[next.source]??0)>=(priority[current.source]??0)?next:current;
}
function acceptHomeMarket(next){
 const t=timeTaipei(),today=t.year+t.month+t.day;
 if(next.date>today||(next.date===today&&t.hour+":"+t.minute<"13:30"))return;
 const chosen=preferHomeMarket(homeMarket,next);
 if(chosen!==homeMarket){homeMarket=chosen;homeRenderKey="";}
}
function ingestHomeMarket(raw){
 const t=timeTaipei();acceptHomeMarket(homeMarketFromDaily(raw,t.year+t.month+t.day));
}
async function refreshHomeMarket(){
 if(homeMarketBusy||!memberAllowed()||Date.now()-homeMarketLastAttempt<60000)return;
 homeMarketBusy=true;homeMarketLastAttempt=Date.now();
 const t=timeTaipei(),today=t.year+t.month+t.day,closed=t.hour+":"+t.minute>="13:30";
 const weekday=new Date(today.slice(0,4)+"-"+today.slice(4,6)+"-"+today.slice(6)+"T12:00:00Z").getUTCDay();
 const tryRead=async(url,parse)=>{try{const next=parse(await json(url));if(memberAllowed()){acceptHomeMarket(next);updateHome(null,false)}}catch(e){}};
 try{
  // The scan calendar remains independent; never promote a partial report to a trading-day gate.
  await Promise.all([
   tryRead(dailyReferenceUrl,raw=>homeMarketFromDaily(raw,today)),
   tryRead("https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?response=json&date="+today,raw=>homeMarketFromMonthly(raw,today))
  ]);
  if(closed&&weekday!==0&&weekday!==6&&(homeMarket?.date!==today||homeMarket.source==="每5秒指數 13:30")){
   await tryRead("https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?response=json&type=IND&date="+today,raw=>homeMarketFromClose(raw,today));
   if(homeMarket?.source!=="MI_INDEX 收盤"||homeMarket.date!==today)await tryRead("https://www.twse.com.tw/exchangeReport/MI_INDEX?response=json&type=IND&date="+today,raw=>homeMarketFromClose(raw,today));
   if(homeMarket?.date!==today)await tryRead("https://www.twse.com.tw/exchangeReport/MI_5MINS_INDEX?response=json&date="+today,raw=>homeMarketFromFiveSeconds(raw,today,homeMarket));
  }
 }finally{homeMarketBusy=false;if(memberAllowed())updateHome(null,false)}
}
function sparkNode(points,down){
 const ns="http://www.w3.org/2000/svg",svg=document.createElementNS(ns,"svg");svg.setAttribute("viewBox","0 0 70 24");svg.setAttribute("class","spark");
 if(points.length<2)return element("span","—");
 const lo=Math.min(...points.map(x=>x.p)),hi=Math.max(...points.map(x=>x.p)),range=hi-lo||1;
 const coords=points.map((x,i)=>((2+66*i/(points.length-1)).toFixed(1))+","+(22-20*(x.p-lo)/range).toFixed(1));
 const path=document.createElementNS(ns,"polyline");path.setAttribute("points",coords.join(" "));path.setAttribute("fill","none");path.setAttribute("stroke",down?"#46eb87":"#ff6598");path.setAttribute("stroke-width","2");path.setAttribute("stroke-linejoin","round");svg.append(path);return svg;
}
function updateHome(s,unknown){
 if(!memberAllowed())return;
 const now=Date.now(),rows=Object.entries(watch),running=s?(!unknown&&s.running):liveWasRunning;
 if(s)for(const [key,x] of rows){
  const z=s.running&&!unknown?s.rows[key]:null,at=Number.isSafeInteger(z?.tradeUs)?Math.floor(z.tradeUs/1000):0;
  let a=(homeSamples.get(key)||[]).filter(y=>now-y.at<=300000&&now>=y.at);
  if(z?.verified===true&&Number.isFinite(x.price)&&at>0&&at<=now&&now-at<=60000&&!a.some(y=>y.at===at)){a.push({at,p:x.price});a.sort((a,b)=>a.at-b.at);}
  if(a.length)homeSamples.set(key,a.slice(-30));else homeSamples.delete(key);
 }
 for(const key of homeSamples.keys())if(!Object.prototype.hasOwnProperty.call(watch,key))homeSamples.delete(key);
 const weak=rows.filter(([,x])=>Number.isFinite(x.price)&&x.signals?.slice(0,3).every(y=>y.state===1)&&x.signals.length===8).length;
 const open=rows.filter(([,x])=>Number.isFinite(x.price)&&x.paper?.state==="open").length;
 const hasScan=all.length>0&&!scanning,heat=hasScan?matches.length/all.length*100:null,scanDates=hasScan?[...new Set(all.map(x=>x.d))].join("、"):"";
 const shortlist=rows.slice().sort((a,b)=>Number(Boolean(b[1].paper?.state==="open"||b[1].paper?.state==="closed"))-Number(Boolean(a[1].paper?.state==="open"||a[1].paper?.state==="closed"))||Number(Number.isFinite(b[1].price))-Number(Number.isFinite(a[1].price))).slice(0,3);
 const key=JSON.stringify([homeMarket,rows.length,weak,open,running,heat,scanDates,shortlist.map(([id,x])=>[id,x.name,x.price,x.prevClose,x.paper?.state,x.status,homeSamples.get(id)])]);
 if(key===homeRenderKey)return;homeRenderKey=key;
 $("homeIndex").textContent=homeMarket?homeMarket.index.toLocaleString("en-US",{minimumFractionDigits:2,maximumFractionDigits:2}):"—";
 const homeClock=timeTaipei(),homeToday=homeClock.year+homeClock.month+homeClock.day;
 $("homeIndexLabel").textContent=homeMarket?.date===homeToday?"加權指數・官方收盤":"加權指數・最近收盤（非即時）";
 $("homeIndexMeta").textContent=homeMarket?homeMarket.date+(Number.isFinite(homeMarket.change)?"｜"+(homeMarket.change>0?"+":"")+homeMarket.change.toFixed(2)+" ("+(homeMarket.pct>0?"+":"")+homeMarket.pct.toFixed(2)+"%)":"")+"｜"+(homeMarket.source||"官方日線")+(homeMarket.date!==homeToday?"｜非今日":""):"尚未取得官方資料";
 $("homeHeat").textContent=$("gaugeValue").textContent=heat===null?"—":heat.toFixed(1)+"%";
 $("homeHeatBar").style.width=(heat??0)+"%";$("gaugeFill").setAttribute("stroke-dasharray",(heat??0)+" 100");
 $("homeWatchCount").textContent="("+rows.length+")";$("homeMatches").textContent=hasScan?String(matches.length):"—";$("homeWeak").textContent=running?String(weak):"—";$("homeOpen").textContent=running?String(open):"—";
 $("homeScanDate").textContent=hasScan?"行情基準 "+scanDates+"｜雷達為動畫裝飾":"未完成掃描・雷達為動畫裝飾";
 const root=$("homeWatchRows");root.replaceChildren();
 if(!shortlist.length){const p=element("p","尚未加入監控股票");p.className="muted home-empty";root.append(p);}
 for(const [id,x] of shortlist){
  const row=element("div","");row.className="preview-row";
  const name=element("span",x.code+" "+x.name);name.className="symbol";row.append(name);
  const valid=Number.isFinite(x.price)&&x.price>0,pct=valid&&Number.isFinite(x.prevClose)&&x.prevClose>0?(x.price/x.prevClose-1)*100:null;
  const price=element("span",valid?rankNum(x.price):"—"),change=element("span",pct===null?"—":(pct>0?"+":"")+pct.toFixed(2)+"%");
  if(pct!==null){price.className=change.className=pct<0?"down":pct>0?"up":"";}
  row.append(price,change,valid?sparkNode(homeSamples.get(id)||[],pct===null||pct<=0):element("span","—"));
  const label=valid&&x.paper?.state==="open"?"模擬做空":valid&&x.paper?.state==="closed"?"模擬已買回":valid&&x.status==="原三項轉弱觀察（非進場指令）"?"弱勢觀察":valid?"監控中":"待有效報價";
  const signal=element("span",label);signal.className="signal"+(label==="模擬做空"||label==="弱勢觀察"?" short":label==="模擬已買回"?" cover":"");row.append(signal);root.append(row);
 }
}
function tab(id){
 if(!memberAllowed())return;
 if(!["home","scan","live","rank","history","member"].includes(id))return;
 document.body.dataset.view=id;
 document.querySelectorAll('#memberNav [data-tab],#bottomNav [data-tab]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.tab===id)));
 for(const p of ["home","scan","live","rank","history","member"])$(p).hidden=p!==id;
 if(id==="home"){updateHome(null,false);refreshHomeMarket()}
 if(id==="live")monitorPrerequisites();if(id==="rank")renderDailyRank();
 if(id==="history"){if(!$('historyDate').value)$('historyDate').value=historyToday();$('historyDate').max=historyToday();readHistory()}
}
if(typeof document!=='undefined'){$('red').onchange=syncWick;$('green').onchange=syncWick;for(const input of $('scan').querySelectorAll('input'))input.addEventListener('change',invalidateScanMatches);syncWick();$('scanBtn').onclick=scan;$('apply').onclick=()=>{if(!scanning){render();saveScanRecord('重套篩選')}};$('addAll').onclick=()=>{if(liveWasRunning||scanning)return;const previous=watch;const next={...watch};let count=0;for(const x of matches){if(watchInsert(next,x)==='added')count++}watch=next;try{save()}catch(e){watch=previous;$('addNotice').textContent='無法儲存清單，未新增';syncWatchButtons();return}$('addNotice').textContent='✓ 新增 '+count+' 檔；目前 '+Object.keys(watch).length+' 檔';syncWatchButtons();renderWatch()};$('start').onclick=()=>{if(liveWasRunning)return;if(!monitorPrerequisites())return;let rows=Object.values(watch);Native.startMonitor(JSON.stringify(rows.map(({code,name,m})=>({code,name,m}))))};$('stop').onclick=()=>Native.stopMonitor();$('rankSort').onchange=renderDailyRank;$('rankClose').onclick=refreshRankClose;$('historyLoad').onclick=()=>readHistory();$('historyDate').onchange=()=>readHistory();$('historyMore').onclick=()=>readHistory(false);monitorStatus();liveTimer=setInterval(monitorStatus,2000);setInterval(()=>{if(!document.hidden&&document.body.dataset.view==='home')refreshHomeMarket()},60000);document.addEventListener('visibilitychange',()=>{if(!document.hidden){monitorStatus();if(document.body.dataset.view==='home')refreshHomeMarket()}})}
if(typeof module!=='undefined')module.exports={homeMarketFromDaily,homeMarketFromMonthly,homeMarketFromClose,homeMarketFromFiveSeconds,preferHomeMarket,marketReferenceAnchor,applyForeignHistory,ownershipFields,ownership,applyOwnership,ownershipValue,datedMarketReference,calendarSessions,latestOfficialDate,datedTseRows,reconcileTse,retryableRead,retryReadDelay,qualify,normalize,quoteFresh,date,n,table,tseMargin,otcMargin,otcMarginDated,fetchOtcMargin,otcCreditFields,fugleQuote,parseHoldings,holdingChange,readHoldingCache,sortMatches,archiveWeek,archiveSha,archiveYears,archiveCandidate,dailySignals,watchInsert,watchKey,WATCH_MAX,pinnedArchive};
