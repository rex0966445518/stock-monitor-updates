import csv, io, concurrent.futures, json, pathlib, sys, urllib.request, urllib.error, urllib.parse, threading, time, socket, re, subprocess
from decimal import Decimal
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
root=pathlib.Path('/tmp/wick-radar-probe');root.mkdir(exist_ok=True)
mandatory={
 'market_reference':'https://openapi.twse.com.tw/v1/exchangeReport/FMTQIK',
 'tse_quote':'https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL',
 'tse_master':'https://openapi.twse.com.tw/v1/opendata/t187ap03_L',
 'otc_quote':'https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes',
 'otc_master':'https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O',
}
holdings={
 'tdcc':'https://opendata.tdcc.com.tw/getOD.ashx?id=1-5',
 'tdcc_archive_20261120':'https://raw.githubusercontent.com/wirelessr/tdcc-opendata-archive/147fc2697f3e63cf95e3249b18530777830f27bb/snapshots/2026/2026-11-20.csv',
 'tdcc_archive_20261204':'https://raw.githubusercontent.com/wirelessr/tdcc-opendata-archive/1a7bf43d886dac3e82f9d32114408333fac4a9c9/snapshots/2026/2026-12-04.csv',
 'tdcc_archive_20261127':'https://raw.githubusercontent.com/wirelessr/tdcc-opendata-archive/ca7c30917ec8002e5e93e18da631e1914249e472/snapshots/2026/2026-11-27.csv',
}
locks={}
guard=threading.Lock()
def fmt(value, *, listing=False):
 s=str(value).strip()
 # Listing dates can predate 2000 and use two-digit ROC years. Keep
 # trading/report date validation unchanged; the exception is listing-only.
 year_pattern=r'([0-9]{2,4})' if listing else r'([0-9]{3,4})'
 compact=re.fullmatch(year_pattern+r'([0-9]{2})([0-9]{2})',s)
 separated=re.fullmatch(year_pattern+r'([./-])([0-9]{1,2})\2([0-9]{1,2})',s)
 if compact:y,m,d=compact.groups()
 elif separated:y,_,m,d=separated.groups()
 else:raise ValueError('invalid date format')
 year=int(y)+(1911 if len(y)<4 else 0)
 if not (1989 if listing else 2000)<=year<=2099:raise ValueError('invalid date year')
 return datetime(year,int(m),int(d)).strftime('%Y%m%d')
def latest_feed_date(rows,name):
 if not isinstance(rows,list) or not rows:raise ValueError(name+' empty or invalid feed')
 dates=[]
 for i,row in enumerate(rows):
  try:dates.append(fmt(row['Date']))
  except (ValueError,KeyError,TypeError) as exc:raise ValueError(name+' invalid Date at row '+str(i+1)) from exc
 return max(dates)
def date_gate(target,a,b,today):
 # Log observed dates before rejecting; do not substitute a newer stock feed
 # for the independent market-wide reference or silently accept a stale one.
 print('Observed official dates: FMTQIK='+target+' TWSE='+a+' TPEx='+b+' Taipei='+today,flush=True)
 if target>today or max(a,b)>target:raise ValueError('Market reference and stock feed dates disagree; no latest-session acceptance')
def validated_market_sessions(report,observed,today):
 if fmt(observed)!=observed or fmt(today)!=today or observed>today or not isinstance(report,dict) or report.get('stat')!='OK' or fmt(report.get('date'))[:6]!=observed[:6]:raise ValueError('Invalid dated market report')
 fields=report.get('fields');rows=report.get('data')
 keys=['日期','成交股數','成交金額','成交筆數','發行量加權股價指數']
 if not isinstance(fields,list) or not isinstance(rows,list) or not rows:raise ValueError('Invalid dated market schema')
 fields=[str(x).strip() for x in fields]
 if not all(fields.count(k)==1 for k in keys):raise ValueError('Invalid dated market fields')
 ix=[fields.index(k) for k in keys];seen={}
 for row in rows:
  if not isinstance(row,list) or len(row)<=max(ix):raise ValueError('Invalid dated market row')
  d=fmt(row[ix[0]]);vals=[]
  for i in ix[1:]:
   s=str(row[i]).strip()
   if not re.fullmatch(r'[-+]?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?',s):raise ValueError('Invalid dated market numeric value')
   v=Decimal(s.replace(',',''))
   if v<=0:raise ValueError('Nonpositive dated market value')
   vals.append(v)
  if d[:6]!=observed[:6] or d>today or any(v!=v.to_integral_value() or v>9007199254740991 for v in vals[:3]) or vals[3]>Decimal('1.7976931348623157e308'):raise ValueError('Invalid dated market date or units')
  if d in seen and seen[d]!=vals:raise ValueError('Conflicting dated market duplicate')
  seen[d]=vals
 return sorted(seen,reverse=True)
def dated_market_reference(report,observed,today,minimum=None):
 minimum=observed if minimum is None else minimum
 if fmt(minimum)!=minimum or minimum>observed:raise ValueError('Unverified market reference minimum')
 dates=validated_market_sessions(report,observed,today)
 if minimum[:6]==observed[:6]:
  if minimum!=observed or observed not in dates:raise ValueError('Dated market report does not confirm '+observed)
 elif observed!=today or dates[0]<=minimum:raise ValueError('Cross-month market reference not confirmed')
 return dates[0]
def market_reference_anchor(target,observed,today):
 if any(fmt(d)!=d for d in (target,observed,today)) or target>today or observed>today:raise ValueError('Unverified market or stock feed date')
 anchor=max(target,observed)
 if anchor[:6]!=today[:6]:return today
 return anchor if target<today or observed>target else None
def trading_calendar(report,d,previous=None):
 current=validated_market_sessions(report,d,d)
 if current[0]!=d:raise ValueError('Trading calendar does not confirm '+d)
 if len(current)>=3:return current[:3]
 if previous is None:return current
 prev=(datetime.strptime(d,'%Y%m%d').replace(day=1)-timedelta(days=1)).strftime('%Y%m%d')
 return (current+validated_market_sessions(previous,prev,d))[:3]
def sessions(rows,d):
 return sorted({fmt(r[0]) for r in rows if fmt(r[0])<=d},reverse=True)[:3]
def retryable(e):
 if isinstance(e,urllib.error.HTTPError):return e.code in (500,502,503,504,520,522,525)
 if isinstance(e,urllib.error.URLError):return isinstance(e.reason,(TimeoutError,socket.timeout,ConnectionResetError,ConnectionRefusedError))
 return isinstance(e,(TimeoutError,ConnectionResetError,ConnectionRefusedError))
def retry_delay(e):
 # Cloudflare documents 522 as an origin timeout; allow one retry after
 # at least 120 seconds, without changing TLS or retrying auth/rate errors.
 return 120 if isinstance(e,urllib.error.HTTPError) and e.code==522 else 3
def fetch(pair):
 name,url=pair
 path=root/(name+'.json')
 path.unlink(missing_ok=True)
 host=urllib.parse.urlparse(url).hostname
 with guard:lock=locks.setdefault(host,threading.Lock())
 with lock:
  for attempt in range(2):
   try:
    req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 WickRadar/2.0','Accept':'application/json,text/csv,*/*'})
    with urllib.request.urlopen(req,timeout=25) as r:raw=r.read(25000001)
    if len(raw)>25000000:raise ValueError('response too large')
    if name.startswith('tdcc'):
     if not raw.decode('utf-8-sig').splitlines()[0].startswith('資料日期,證券代號,持股分級,'):raise ValueError('TDCC header mismatch')
    else:json.loads(raw)
    path.write_bytes(raw)
    print(name,'bytes',len(raw),'attempt',attempt+1,flush=True)
    return True
   except Exception as e:
    print(name,'attempt',attempt+1,'FAILED',repr(e),flush=True)
    if attempt or not retryable(e):return False
    time.sleep(retry_delay(e))
 return False
# Official catalog https://data.gov.tw/dataset/25036 names this exact CSV.
# Discovery only: never replace the mandatory OpenAPI master or pass a gate.
def inspect_otc_master_csv(raw,today):
 for enc in ('utf-8-sig','cp950'):
  try:body=raw.decode(enc);break
  except UnicodeError:continue
 else:raise ValueError('Unknown CSV encoding')
 reader=csv.reader(io.StringIO(body,newline=''),strict=True)
 header=[x.strip() for x in next(reader,[])]
 keys=['出表日期','公司代號','公司名稱','上櫃日期','已發行普通股數或TDR原股發行股數']
 if not all(header.count(k)==1 for k in keys):raise ValueError('Official master CSV header mismatch')
 ix=[header.index(k) for k in keys];seen=set();codes=set();dates=set()
 for row in reader:
  if not row or all(not x.strip() for x in row):continue
  if len(row)!=len(header):raise ValueError('Master CSV row length mismatch')
  d,code,name,listing,_=(row[i].strip() for i in ix)
  d=fmt(d)
  if d>today or fmt(listing,listing=True)>d or not name or not re.fullmatch(r'[0-9A-Z]{4,6}',code) or code in seen:raise ValueError('Master CSV invalid date, company or duplicate')
  seen.add(code);dates.add(d)
  if re.fullmatch(r'[0-9]{4}',code):codes.add(code)
 if len(dates)!=1 or not codes:raise ValueError('Master CSV missing or mixed dates')
 return next(iter(dates)),codes,len(seen),enc

def diagnose_otc_master():
 url='https://mopsfin.twse.com.tw/opendata/t187ap03_O.csv'
 try:
  req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 WickRadar/2.0','Accept':'text/csv,*/*'})
  with urllib.request.urlopen(req,timeout=25) as r:
   final=urllib.parse.urlparse(r.geturl())
   if final.scheme!='https' or final.hostname!='mopsfin.twse.com.tw' or final.path!='/opendata/t187ap03_O.csv':raise ValueError('Unexpected CSV response URL')
   raw=r.read(5000001)
  if not raw or len(raw)>5000000:raise ValueError('Master CSV response size invalid')
  today=datetime.now(ZoneInfo('Asia/Taipei')).strftime('%Y%m%d')
  d,codes,total,enc=inspect_otc_master_csv(raw,today)
  if len(codes)<100:raise ValueError('Master CSV company coverage too small')
  print('OTC MASTER CSV diagnostic only: report date',d,'today',today,'encoding',enc,'bytes',len(raw),'unique companies',total,'four-digit companies',len(codes),flush=True)
  quote=root/'otc_quote.json'
  if quote.exists():
   rows=json.loads(quote.read_bytes())
   session=latest_feed_date(rows,'otc_quote')
   quoted={str(x.get('SecuritiesCompanyCode','')).strip() for x in rows if fmt(x['Date'])==session}
   print('OTC MASTER CSV diagnostic only: quote date',session,'matched four-digit companies',len(codes & quoted),'of CSV',len(codes),flush=True)
  print('OTC MASTER CSV NOT ACCEPTED: independent schema/coverage evidence only, original gate unchanged',flush=True)
 except Exception as e:
  print('OTC MASTER CSV diagnostic unavailable:',repr(e),flush=True)

def required(sources, defer_failure=False):
 with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:results=list(pool.map(fetch,sources.items()))
 failed=[k for k,ok in zip(sources,results) if not ok]
 if failed:
  print('Required source unavailable: '+', '.join(failed),flush=True)
  if 'otc_master' in failed:diagnose_otc_master()
  if not defer_failure:sys.exit(1)
 return failed
def foreign(m,d):
 if m=='tse':return 'https://www.twse.com.tw/rwd/zh/fund/T86?response=json&selectType=ALLBUT0999&date='+d
 return 'https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade?type=Daily&sect=EW&id=&response=json&date='+str(int(d[:4])-1911)+'%2F'+d[4:6]+'%2F'+d[6:]
def main():
 if '--self-test' in sys.argv:
  # A single unavailable required source must not suppress the independent
  # ownership and dated-credit fetches; mandatory failures still fail closed.
  from unittest.mock import patch
  with patch(__name__+'.fetch',side_effect=lambda pair:pair[0]=='available'):
   sample={'available':'fixture','missing':'fixture'}
   assert required(sample,defer_failure=True)==['missing']
   assert required({'available':'fixture'},defer_failure=True)==[]
   try:required(sample)
   except SystemExit as exc:assert exc.code==1
   else:raise AssertionError('mandatory failure did not fail closed')
  print('3 independent fetch failure policy assertions passed (mock only)')
  header='出表日期,公司代號,公司名稱,上櫃日期,已發行普通股數或TDR原股發行股數\r\n'
  row='1151216,1234,"測試,公司",1100101,10000\r\n'
  assert inspect_otc_master_csv((header+row).encode('utf-8-sig'),'20261216')[:3]==('20261216',{'1234'},1)
  assert inspect_otc_master_csv((header+row).encode('cp950'),'20261216')[3]=='cp950'
  for bad in (header,header+row+row,header+row.replace('1151216','1151217'),header+row.replace('1100101','1160101'),header+row+row.replace('1234','4321').replace('1151216','1151215'),header+row.replace(',10000',''),header.replace('公司代號','未知欄')+row):
   try:inspect_otc_master_csv(bad.encode(),'20261216')
   except (ValueError,csv.Error):pass
   else:raise AssertionError('accepted malformed diagnostic master CSV')
  # Historical listing dates are independent of the current report date.
  for listed in ('850101','0850101','19960101','85/1/1'):
   assert inspect_otc_master_csv((header+row.replace('1100101',listed)).encode(),'20261216')[:3]==('20261216',{'1234'},1)
  for listed in ('770101','850230','19960230','1160101'):
   try:inspect_otc_master_csv((header+row.replace('1100101',listed)).encode(),'20261216')
   except ValueError:pass
   else:raise AssertionError('accepted invalid listing date')
  print('17 official OTC master CSV diagnostic assertions passed (synthetic only)')
  assert sessions([['115/12/01'],['115/12/02'],['115/11/30'],['115/11/27']],'20261201')==['20261201','20261130','20261127']
  assert fmt('1151130')=='20261130'
  assert retryable(TimeoutError())
  assert retryable(urllib.error.URLError(ConnectionRefusedError(111,'Connection refused')))
  assert not retryable(urllib.error.URLError(socket.gaierror(-2,'Name or service not known')))
  assert retryable(urllib.error.HTTPError('',503,'',{},None))
  assert not retryable(urllib.error.HTTPError('',429,'',{},None))
  assert not retryable(urllib.error.HTTPError('',403,'',{},None))
  assert retryable(urllib.error.HTTPError('',520,'',{},None))
  assert retryable(urllib.error.HTTPError('',525,'',{},None))
  assert retryable(urllib.error.HTTPError('',522,'',{},None))
  assert retry_delay(urllib.error.HTTPError('',522,'',{},None))==120
  assert retry_delay(TimeoutError())==3
  assert not retryable(urllib.error.HTTPError('',526,'',{},None))
  assert fmt('115/12/2')=='20261202'
  assert fmt('2024-02-29')=='20240229'
  assert fmt('2026.12.02')=='20261202'
  for malformed in ('prefix20261202','2026/12-02','20260229','20261131','19991231','850101','202612020',''):
   try:fmt(malformed)
   except ValueError:pass
   else:raise AssertionError('accepted malformed date')
  assert latest_feed_date([{'Date':'1151201'},{'Date':'2026/12/02'}],'fixture')=='20261202'
  for malformed in ([],[{'Date':'2026/11/31'}],[{}]):
   try:latest_feed_date(malformed,'fixture')
   except ValueError:pass
   else:raise AssertionError('accepted malformed feed')
  date_gate('20261202','20261201','20261202','20261202')
  for values in (('20261201','20261202','20261201','20261202'),('20261201','20261201','20261202','20261202'),('20261203','20261202','20261202','20261202')):
   try:date_gate(*values)
   except ValueError:pass
   else:raise AssertionError('accepted inconsistent or future dates')
  fixture={'stat':'OK','date':'20261201','fields':['日期','成交股數','成交金額','成交筆數','發行量加權股價指數','漲跌點數'],'data':[['115/12/01','1,000','2,000','10','40,000.00','1'],['115/12/02','2,000','4,000','20','40,001.00','1']]}
  assert dated_market_reference(fixture,'20261202','20261202')=='20261202'
  for bad in ({**fixture,'stat':'error'},{**fixture,'date':'20261101'},{**fixture,'fields':fixture['fields'][:-2]},{**fixture,'data':fixture['data'][:1]},{**fixture,'data':fixture['data']+[['115/12/03','2,000','4,000','20','40,001.00','1']]},{**fixture,'data':fixture['data']+[['115/12/02','3,000','4,000','20','40,001.00','1']]},{**fixture,'data':[['115/12/02','2,0,0','4,000','20','40,001.00','1']]},{**fixture,'data':[['115/12/02','2.5','4,000','20','40,001.00','1']]}):
   try:dated_market_reference(bad,'20261202','20261202')
   except ValueError:pass
   else:raise AssertionError('accepted unconfirmed dated market reference')
  prior={**fixture,'date':'20261101','data':[['115/11/26','1,000','2,000','10','40,000.00','1'],['115/11/27','1,000','2,000','10','40,000.00','1'],['115/11/30','2,000','4,000','20','40,001.00','1']]}
  assert trading_calendar(fixture,'20261202')==['20261202','20261201']
  assert trading_calendar(fixture,'20261202',prior)==['20261202','20261201','20261130']
  for report,previous in (({**fixture,'stat':'error'},prior),({**fixture,'date':'20261101'},prior),({**fixture,'data':fixture['data'][:1]},prior),({**fixture,'data':fixture['data']+[['115/12/03','2,000','4,000','20','40,001.00','1']]},prior),(fixture,{**prior,'stat':'error'}),(fixture,{**prior,'date':'20261001'}),(fixture,{**prior,'data':prior['data']+[['115/11/30','3,000','4,000','20','40,001.00','1']]})):
   try:trading_calendar(report,'20261202',previous)
   except (ValueError,TypeError):pass
   else:raise AssertionError('accepted unverified trading calendar')
  print('9 original + 18 strict date + 9 dated market report assertions passed (synthetic)')
  print('9 independent trading calendar assertions passed (synthetic)')
  advanced={**fixture,'data':fixture['data']+[['115/12/03','2,000','4,000','20','40,001.00','1']]}
  assert market_reference_anchor('20261202','20261202','20261203')=='20261202'
  assert market_reference_anchor('20261202','20261203','20261203')=='20261203'
  assert market_reference_anchor('20261203','20261202','20261203') is None
  assert dated_market_reference(advanced,'20261202','20261203')=='20261203'
  assert dated_market_reference(fixture,'20261202','20261203')=='20261202'
  assert trading_calendar(advanced,'20261203')==['20261203','20261202','20261201']
  for args in (('20261204','20261202','20261203'),('20261202','20261204','20261203'),('20261202','20261232','20261203')):
   try:market_reference_anchor(*args)
   except ValueError:pass
   else:raise AssertionError('accepted future or malformed session')
  print('9 lagging market-reference assertions passed (synthetic)')
  stale,now='20261130','20261205'
  assert market_reference_anchor(stale,stale,now)==now
  assert market_reference_anchor(stale,'20261203',now)=='20261203'
  assert dated_market_reference(advanced,now,now,stale)=='20261203'
  assert market_reference_anchor('20261231','20261231','20270102')=='20270102'
  for report,minimum in (({**advanced,'data':[]},stale),({**advanced,'date':stale},stale),(advanced,'20261202'),({**advanced,'data':advanced['data']+[['115/12/06','2,000','4,000','20','40,001.00','1']]},stale)):
   try:dated_market_reference(report,now,now,minimum)
   except ValueError:pass
   else:raise AssertionError('accepted invalid cross-month market reference')
  print('8 cross-month market-reference assertions passed (synthetic)')
  return
 if '--home-index' in sys.argv:
  today=datetime.now(ZoneInfo('Asia/Taipei')).strftime('%Y%m%d')
  local=datetime.now(ZoneInfo('Asia/Taipei'))
  # This diagnostic exercises the actual JS parser against official bytes,
  # independently of the monthly turnover / individual-stock gate.
  if local.hour*60+local.minute<810 or local.weekday()>=5:
   print('Home index current-day close not yet expected; no live assertion',flush=True)
   return
  urls=[
   'https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?response=json&type=IND&date='+today,
   'https://www.twse.com.tw/exchangeReport/MI_INDEX?response=json&type=IND&date='+today,
  ]
  script=r"""
global.window={};global.localStorage={getItem:()=>null};
const fs=require('fs'),{homeMarketFromClose,homeMarketFromDaily}=require(process.argv[1]);
const raw=JSON.parse(fs.readFileSync(process.argv[2],'utf8')),day=process.argv[3];
const value=homeMarketFromClose(raw,day);
const referencePath='/tmp/wick-radar-probe/market_reference.json';
if(fs.existsSync(referencePath)){
 const ref=homeMarketFromDaily(JSON.parse(fs.readFileSync(referencePath,'utf8')),day);
 if(ref.date===value.date&&Math.abs(ref.index-value.index)>.005)throw Error('Independent official index mismatch');
}
console.log('HOME INDEX actual official JSON accepted',JSON.stringify(value));
"""
  for i,url in enumerate(urls):
   name='home_index_ind_'+str(i)
   if fetch((name,url)):
    result=subprocess.run(['node','-e',script,str(pathlib.Path(__file__).resolve().parents[1]/'app/src/main/assets/radar.js'),str(root/(name+'.json')),today],check=False,timeout=20)
    if result.returncode==0:return
  print('HOME INDEX current-day official JSON NOT VERIFIED; not physical Android acceptance',flush=True)
  # No assumption that every weekday is a trading session. If the independent
  # official reference already confirms today, the missing index is a failure.
  ref=root/'market_reference.json'
  if ref.exists() and latest_feed_date(json.loads(ref.read_bytes()),'market_reference')==today:
   sys.exit('Current official trading session confirmed but home index JSON unavailable')
  return
 if '--holdings' in sys.argv:required(holdings);return
 if '--chips' not in sys.argv and '--optional' not in sys.argv:
  required(mandatory)
  fallback=root/'tse_dated.json'
  fallback.unlink(missing_ok=True)
  def latest(k):
   return latest_feed_date(json.loads((root/(k+'.json')).read_bytes()),k)
  a,b=latest('tse_quote'),latest('otc_quote')
  today=datetime.now(ZoneInfo('Asia/Taipei')).strftime('%Y%m%d')
  target=latest('market_reference')
  dated_ref=root/'market_reference_dated.json'
  dated_ref.unlink(missing_ok=True)
  observed=max(a,b)
  if target>today or observed>today:sys.exit('Future market or stock feed date')
  anchor=market_reference_anchor(target,observed,today)
  if anchor:
   print('Recheck monthly market reference',target,'stock feeds',a,b,'anchor',anchor,flush=True)
   required({'market_reference_dated':'https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?response=json&date='+anchor})
   try:target=dated_market_reference(json.loads(dated_ref.read_bytes()),anchor,today,max(target,observed))
   except (ValueError,TypeError) as exc:sys.exit('Dated market reference rejected: '+str(exc))
  try:date_gate(target,a,b,today)
  except ValueError as exc:sys.exit(str(exc))
  print('Independent official FMTQIK latest published date',target,'TWSE',a,'TPEx',b,flush=True)
  if a<target:
   print('TWSE OpenAPI lag',a,'official market reference',target,'request dated official report',flush=True)
   required({'tse_dated':'https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?response=json&type=ALLBUT0999&date='+target})
  if b<target:
   # Discovery only. Compare the public all-trades dated report and the
   # separate OpenAPI close snapshot. Never substitute an unverified schema
   # or the no-fixed-price report into the existing all-trades OHLCV gate.
   print('TPEx OpenAPI lag',b,'expected',target,'; alternative source discovery only',flush=True)
   dated_url='https://www.tpex.org.tw/www/zh-tw/afterTrading/dailyQuotes?response=json&date='
   candidates={'otc_dated_candidate':dated_url+urllib.parse.quote(target[:4]+'/'+target[4:6]+'/'+target[6:],safe=''),
               'otc_dated_baseline':dated_url+urllib.parse.quote(b[:4]+'/'+b[4:6]+'/'+b[6:],safe=''),
               'otc_close_candidate':'https://www.tpex.org.tw/openapi/v1/tpex_mainboard_quotes'}
   for name,url in candidates.items():
    if not fetch((name,url)):
     print(name,'unavailable; not accepted',flush=True)
     continue
    raw=json.loads((root/(name+'.json')).read_bytes())
    if isinstance(raw,list):
     first=raw[0] if raw and isinstance(raw[0],dict) else {}
     dates=sorted({str(x.get('Date')) for x in raw if isinstance(x,dict)})
     print(name,'rows',len(raw),'dates',dates[:12],'fields',list(first),'sample',json.dumps(first,ensure_ascii=False)[:1500],flush=True)
    elif isinstance(raw,dict):
     print(name,'metadata',json.dumps({k:v for k,v in raw.items() if k in ('stat','date','reportDate','title','iTotalRecords','total','code','message')},ensure_ascii=False)[:1500],'keys',list(raw),flush=True)
     tables=raw.get('tables')
     if not isinstance(tables,list):tables=[raw]
     for t in tables[:10]:
      if not isinstance(t,dict):continue
      rows=t.get('data',t.get('aaData'))
      print(name,'table',json.dumps({k:v for k,v in t.items() if k in ('date','title','fields','stat','total')},ensure_ascii=False)[:3000],'rows',len(rows) if isinstance(rows,list) else None,'sample',json.dumps(rows[0] if isinstance(rows,list) and rows else None,ensure_ascii=False)[:1500],flush=True)
    else:print(name,'unknown response shape',flush=True)
   print('TPEx candidate diagnostics only; original source, date and coverage gates unchanged',flush=True)
  return
 (root/'dates.json').unlink(missing_ok=True)
 d=max(fmt(x['Date']) for x in json.loads((root/'tse_quote.json').read_bytes()))
 base='https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?response=json&date='
 required({'calendar':base+d})
 report=json.loads((root/'calendar.json').read_bytes())
 try:
  dates=trading_calendar(report,d)
  if len(dates)<3:
   prev=(datetime.strptime(d,'%Y%m%d').replace(day=1)-timedelta(days=1)).strftime('%Y%m%d')
   required({'calendar_previous':base+prev})
   dates=trading_calendar(report,d,json.loads((root/'calendar_previous.json').read_bytes()))
 except (ValueError,TypeError) as exc:sys.exit('Trading calendar rejected: '+str(exc))
 if len(dates)!=3 or dates[0]!=d:sys.exit('Three actual trading sessions unavailable')
 sources={'tse_margin':'https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN?response=json&selectType=ALL&date='+d,'otc_margin':'https://www.tpex.org.tw/openapi/v1/tpex_mainboard_margin_balance'}
 for i,day in enumerate(dates):
  for m in ('tse','otc'):sources[m+'_foreign'+('_'+day if i else '')]=foreign(m,day)
 (root/'dates.json').write_text(json.dumps(dates))
 failed_sources=required(sources,defer_failure=True)
 # Diagnose delayed TPEx credit snapshots with the official dated report.
 # Candidate evidence only: never substitute an unverified schema or date.
 try:
  margin_raw=json.loads((root/'otc_margin.json').read_bytes())
  observed=sorted({fmt(x['Date']) for x in margin_raw})
  if len(observed)==1 and observed[0]<=d:
   print('OTC MARGIN OpenAPI expected',d,'observed',observed,'; dated report discovery only',flush=True)
   for target in dict.fromkeys([d,observed[0]]):
    roc=str(int(target[:4])-1911)+'/'+target[4:6]+'/'+target[6:]
    name='otc_margin_dated_'+target
    url='https://www.tpex.org.tw/web/stock/margin_trading/margin_balance/margin_bal_result.php?l=zh-tw&o=json&d='+urllib.parse.quote(roc,safe='')
    if not fetch((name,url)):
     print(name,'unavailable; not accepted',flush=True)
     continue
    candidate=json.loads((root/(name+'.json')).read_bytes())
    if not isinstance(candidate,dict):
     print(name,'unexpected schema; not accepted',flush=True)
     continue
    print(name,'expected',target,'keys',list(candidate),'metadata',json.dumps({k:candidate[k] for k in ('date','reportDate','reportDateStr','reportTitle','title','stat','iTotalRecords','total','sDate','sTitle') if k in candidate},ensure_ascii=False)[:2000],flush=True)
    tables=candidate.get('tables')
    if not isinstance(tables,list):tables=[candidate]
    for t in tables[:10]:
     if not isinstance(t,dict):continue
     rows=t.get('data',t.get('aaData'))
     print(name,'table',json.dumps({k:t[k] for k in ('date','title','fields','columns','stat','total','iTotalRecords') if k in t},ensure_ascii=False)[:3000],'rows',len(rows) if isinstance(rows,list) else None,'sample',json.dumps(rows[0] if isinstance(rows,list) and rows else None,ensure_ascii=False)[:1500],flush=True)
   margin_script=r"""
const fs=require('fs'),assert=require('assert/strict');global.window={};global.localStorage={getItem:()=>null};
const {date,n,normalize,otcMargin}=require(process.argv[1]);
const d=process.argv[2],baseline=process.argv[3],get=k=>JSON.parse(fs.readFileSync('/tmp/wick-radar-probe/'+k+'.json','utf8'));
const fields=['代號','名稱','前資餘額(張)','資買','資賣','現償','資餘額','資屬證金','資使用率(%)','資限額','前券餘額(張)','券賣','券買','券償','券餘額','券屬證金','券使用率(%)','券限額','資券相抵(張)','備註'];
const primaryKeys=['MarginPurchaseBalancePreviousDay','MarginPurchaseBalance','ShortSaleBalancePreviousDay','ShortSaleBalance'];
function tuples(entries,allowed){
 const out=new Map(),bad=new Set();
 for(const [rawCode,...values] of entries){
  const code=String(rawCode??'').trim();
  if(!allowed.has(code)||bad.has(code))continue;
  const z=values.map(n),prior=out.get(code);
  if(z.length!==4||!z.every(v=>Number.isSafeInteger(v)&&v>=0)||(prior&&z.some((v,i)=>v!==prior[i]))){out.delete(code);bad.add(code);continue}
  out.set(code,z);
 }
 return {out,bad};
}
function dated(raw,day,allowed){
 assert.equal(date(day),day);
 assert(raw&&raw.stat==='ok'&&date(raw.date)===day,'dated parent status/date mismatch');
 assert(Array.isArray(raw.tables)&&raw.tables.length===1,'ambiguous dated tables');
 const t=raw.tables[0];
 assert(t&&t.title==='上櫃股票融資融券餘額'&&date(t.date)===day,'dated table title/date mismatch');
 assert(!Object.hasOwn(t,'stat')||t.stat==='ok','dated table status mismatch');
 assert.deepEqual(t.fields,fields,'dated exact header mismatch');
 assert(Array.isArray(t.data)&&t.data.length>0&&t.data.every(x=>Array.isArray(x)&&x.length===fields.length),'dated malformed/empty rows');
 return tuples(t.data.map(x=>[x[0],x[2],x[6],x[10],x[14]]),allowed);
}
const row=Array(20).fill('');row[0]='1234';row[2]='1,000';row[6]='998';row[10]='0';row[14]='3';
const fixture={date:'20261207',stat:'ok',tables:[{title:'上櫃股票融資融券餘額',date:'115/12/07',fields,data:[row]}]},only=new Set(['1234']);
const parse=f=>dated(f,'20261207',only),withTable=t=>({...fixture,tables:[{...fixture.tables[0],...t}]});
assert.deepEqual(parse(fixture).out.get('1234'),[1000,998,0,3]);
assert.equal(parse(withTable({data:[row,row]})).out.size,1);
for(const bad of [{...fixture,date:'20261204'},{...fixture,stat:'error'},withTable({date:'115/12/04'}),withTable({stat:'error'}),withTable({fields:fields.slice().reverse()}),withTable({data:[]}),withTable({data:[row.slice(0,19)]}),{...fixture,tables:[fixture.tables[0],fixture.tables[0]]}])assert.throws(()=>parse(bad));
for(const v of ['','-1','1.5','9007199254740992','1,00']){
 const changed=row.slice();changed[6]=v;
 assert.equal(parse(withTable({data:[row,changed]})).out.size,0);
}
const conflict=row.slice();conflict[2]='1,001';conflict[6]='999';
assert.equal(parse(withTable({data:[row,conflict]})).out.size,0);
console.log('OTC MARGIN exact schema, same-day and duplicate tuple fixture checks passed (synthetic)');
const rows=normalize(get('otc_quote'),get('otc_master'),'otc').rows;
assert(rows.every(x=>x.d===d),'universe date mismatch');
const allowed=new Set(rows.map(x=>x.code));
const raw=get('otc_margin');
assert(Array.isArray(raw)&&raw.length&&raw.every(x=>date(x.Date)===baseline),'primary baseline date mismatch');
const p=tuples(raw.map(x=>[x.SecuritiesCompanyCode,...primaryKeys.map(k=>x[k])]),allowed);
const app=otcMargin(raw,baseline);
const b=dated(get('otc_margin_dated_'+baseline),baseline,allowed),c=dated(get('otc_margin_dated_'+d),d,allowed);
const overlap=[...b.out.keys()].filter(k=>p.out.has(k));
const mismatches=overlap.filter(k=>b.out.get(k).some((v,i)=>v!==p.out.get(k)[i]));
const appMismatch=overlap.filter(k=>{const z=b.out.get(k);return app[k]?.margin!==z[1]-z[0]||app[k]?.short!==z[3]-z[2]});
const result={session:d,baseline,universe:allowed.size,primary:p.out.size,baselineDated:b.out.size,overlap:overlap.length,tupleMismatches:mismatches.length,appDeltaMismatches:appMismatch.length,latestDated:c.out.size,latestInvalid:c.bad.size,baselineInvalid:b.bad.size,primaryInvalid:p.bad.size,primaryOnly:[...p.out.keys()].filter(k=>!b.out.has(k)).length,datedOnly:[...b.out.keys()].filter(k=>!p.out.has(k)).length,mismatchSample:mismatches.slice(0,10)};
console.log('OTC MARGIN exact balance crosscheck',JSON.stringify(result));
assert(overlap.length>allowed.size*.7&&c.out.size>allowed.size*.7&&mismatches.length===0&&appMismatch.length===0&&c.bad.size===0&&b.bad.size===0&&p.bad.size===0,'dated credit equivalence/coverage not established');
console.log('OTC MARGIN candidate evidence passed; not yet wired into app or acceptance gate');
"""
   result=subprocess.run(['node','-e',margin_script,str(pathlib.Path(__file__).resolve().parents[1]/'app/src/main/assets/radar.js'),d,observed[0]],check=False,timeout=30)
   if result.returncode:print('OTC MARGIN exact crosscheck failed; candidate not accepted',flush=True)
   print('OTC MARGIN dated report diagnostic only; original source and acceptance gates unchanged',flush=True)
 except (ValueError,TypeError,KeyError,AttributeError,OSError,subprocess.TimeoutExpired) as exc:
  print('OTC MARGIN discovery unavailable:',str(exc)[:200],flush=True)
 # Discovery only: compare the documented TPEx OpenAPI snapshot against
 # the actual app's dated-report parser. Never substitute candidate values.
 name='otc_foreign_openapi_candidate'
 if fetch((name,'https://www.tpex.org.tw/openapi/v1/tpex_3insti_daily_trading')):
  script=r"""
const fs=require('fs');global.window={};global.localStorage={getItem:()=>null};
const {date,n,normalize,table}=require(process.argv[1]);
const d=process.argv[2],get=k=>JSON.parse(fs.readFileSync('/tmp/wick-radar-probe/'+k+'.json','utf8'));
const raw=get('otc_foreign_openapi_candidate');
if(!Array.isArray(raw)||!raw.length||!raw.every(x=>x&&typeof x==='object'&&!Array.isArray(x)))throw Error('invalid snapshot shape');
const dates=[...new Set(raw.map(x=>date(x.Date)||'INVALID'))].sort();
console.log('OTC FOREIGN candidate expected',d,'observed',JSON.stringify(dates),'rows',raw.length,'fields',JSON.stringify(Object.keys(raw[0])));
if(dates.length!==1||dates[0]!==d)throw Error('candidate not same session');
const rows=normalize(get('otc_quote'),get('otc_master'),'otc').rows;
if(!rows.every(x=>x.d===d))throw Error('universe date mismatch');
const allowed=new Set(rows.map(x=>x.code)),primary=table(get('otc_foreign'),'foreign','otc',d);
// Exact field spellings observed in the official 2026-12-04 response.
// In particular the sell key includes a leading space. Do not guess columns
// or use the combined foreign/dealer totals as a substitute.
const prefix='Foreign Investors include Mainland Area Investors (Foreign Dealers excluded)-';
const keys=[prefix+'Total Buy',' '+prefix+'Total Sell',prefix+'Difference'];
function parseCandidate(rows,allowed){
 const tuples=new Map(),bad=new Set();
 for(const x of rows){
  const c=String(x.SecuritiesCompanyCode??'').trim();
  if(!allowed.has(c)||bad.has(c))continue;
  const z=keys.map(k=>n(x[k])),[b,s,v]=z,prev=tuples.get(c);
  if(!z.every(Number.isSafeInteger)||b<0||s<0||b-s!==v||!Number.isSafeInteger(b-s)||(prev&&z.some((q,i)=>q!==prev[i]))){tuples.delete(c);bad.add(c);continue}
  tuples.set(c,z);
 }
 return {out:new Map([...tuples].map(([c,z])=>[c,z[2]])),bad};
}
const assert=require('assert/strict'),fixture=(b,s,v)=>({SecuritiesCompanyCode:'1234',[keys[0]]:b,[keys[1]]:s,[keys[2]]:v}),only=new Set(['1234']);
const good=fixture('1,200','1,500','-300');
assert.equal(parseCandidate([good],only).out.get('1234'),-300);
assert.equal(parseCandidate([good,good],only).out.size,1);
assert.equal(parseCandidate([fixture(0,0,0)],only).out.get('1234'),0);
for(const invalid of [fixture(1200,1500,300),fixture(-1,0,-1),fixture(1.5,0,1.5),fixture('',0,0),fixture(1200,1500,null),fixture(2200,2500,-300),{...good,[keys[1]]:undefined}]){
 if(invalid[keys[0]]!==2200)assert.equal(parseCandidate([invalid],only).out.size,0);
 for(const seq of [[good,invalid],[invalid,good]])assert.equal(parseCandidate(seq,only).out.size,0);
}
console.log('OTC FOREIGN exact-column and duplicate fixture checks passed (synthetic)');
if(!keys.every(k=>Object.hasOwn(raw[0],k)))throw Error('official snapshot exact columns missing');
const {out,bad}=parseCandidate(raw,allowed);
const overlap=[...out.keys()].filter(c=>Number.isSafeInteger(primary[c]));
const extra=[...out.keys()].filter(c=>!Number.isSafeInteger(primary[c]));
const primaryOnly=[...allowed].filter(c=>Number.isSafeInteger(primary[c])&&!out.has(c));
console.log('OTC FOREIGN candidate diagnostics',JSON.stringify({universe:allowed.size,candidate:out.size,invalid:bad.size,overlap:overlap.length,mismatches:overlap.filter(c=>out.get(c)!==primary[c]).length,candidateOnly:extra.length,candidateOnlySample:extra.slice(0,12),primaryOnly:primaryOnly.length}));
if(!overlap.length)throw Error('no validated overlap; inspect exact official buy/sell column names');
"""
  try:
   result=subprocess.run(['node','-e',script,str(pathlib.Path(__file__).resolve().parents[1]/'app/src/main/assets/radar.js'),d],check=False,timeout=30)
   if result.returncode:print('OTC FOREIGN candidate not accepted; diagnostic failed',flush=True)
  except (OSError,subprocess.TimeoutExpired) as exc:print('OTC FOREIGN candidate diagnostic unavailable:',str(exc),flush=True)
 else:print('OTC FOREIGN candidate unavailable; not accepted',flush=True)
 print('OTC FOREIGN discovery only; no substitution or gate relaxation',flush=True)
 # Government dataset 11746 documents the separate foreign-flow summary.
 # Inspect only the latest snapshot; never interpret a missing ranked row
 # as zero or use rounded lots as exact shares. No change to the gate.
 name='otc_foreign_summary_candidate'
 if fetch((name,'https://www.tpex.org.tw/openapi/v1/tpex_3insti_qfii_trading')):
  summary_script=r"""
const fs=require('fs');global.window={};global.localStorage={getItem:()=>null};
const {date,normalize,table}=require(process.argv[1]);
const d=process.argv[2],get=k=>JSON.parse(fs.readFileSync('/tmp/wick-radar-probe/'+k+'.json','utf8'));
const raw=get('otc_foreign_summary_candidate');
if(!Array.isArray(raw)||!raw.length||!raw.every(x=>x&&typeof x==='object'&&!Array.isArray(x)))throw Error('invalid summary snapshot shape');
console.log('OTC FOREIGN SUMMARY fields',JSON.stringify(Object.keys(raw[0])),'sample',JSON.stringify(raw[0]),'rows',raw.length);
const dates=[...new Set(raw.map(x=>date(x.Date)||'INVALID'))].sort();
console.log('OTC FOREIGN SUMMARY expected',d,'observed',JSON.stringify(dates));
if(dates.length!==1||dates[0]!==d)throw Error('summary session not confirmed by exact Date field');
const rows=normalize(get('otc_quote'),get('otc_master'),'otc').rows;
if(!rows.every(x=>x.d===d))throw Error('universe date mismatch');
const allowed=new Set(rows.map(x=>x.code)),primary=table(get('otc_foreign'),'foreign','otc',d);
if(!raw.every(x=>Object.hasOwn(x,'SecuritiesCompanyCode')))throw Error('inspect exact summary code column');
const codes=new Set(),duplicates=new Set();
for(const x of raw){
 const c=String(x.SecuritiesCompanyCode??'').trim();
 if(!allowed.has(c))continue;
 if(codes.has(c))duplicates.add(c);
 codes.add(c);
}
const extra=[...codes].filter(c=>!Number.isSafeInteger(primary[c]));
console.log('OTC FOREIGN SUMMARY membership only',JSON.stringify({universe:allowed.size,reportedOrdinary:codes.size,duplicateCodes:duplicates.size,primaryOverlap:[...codes].filter(c=>Number.isSafeInteger(primary[c])).length,summaryOnly:extra.length,summaryOnlySample:extra.slice(0,20),primaryOnly:[...allowed].filter(c=>Number.isSafeInteger(primary[c])&&!codes.has(c)).length}));
console.log('OTC FOREIGN SUMMARY not accepted: exact foreign excluding dealers, units, arithmetic, duplicate and historical coverage remain to be verified');
"""
  try:
   result=subprocess.run(['node','-e',summary_script,str(pathlib.Path(__file__).resolve().parents[1]/'app/src/main/assets/radar.js'),d],check=False,timeout=30)
   if result.returncode:print('OTC FOREIGN SUMMARY diagnostic rejected',flush=True)
  except (OSError,subprocess.TimeoutExpired) as exc:print('OTC FOREIGN SUMMARY diagnostic unavailable:',str(exc),flush=True)
 else:print('OTC FOREIGN SUMMARY candidate unavailable; not accepted',flush=True)
 # Discovery only: distinguish the ownership percentage feed from daily net
 # purchases. Never allow these unvalidated responses into the scan or gate.
 candidates={
  'tse_ownership_candidate':'https://www.twse.com.tw/rwd/zh/fund/MI_QFIIS?response=json&selectType=ALLBUT0999&date='+d,
  'otc_ownership_candidate':'https://www.tpex.org.tw/openapi/v1/tpex_3insti_qfii',
 }
 for name,url in candidates.items():
  print('OWNERSHIP DISCOVERY ONLY; expected session '+d+'; '+name,flush=True)
  if not fetch((name,url)):
   print('OWNERSHIP candidate unavailable; not accepted',flush=True)
   continue
  raw=json.loads((root/(name+'.json')).read_bytes())
  if isinstance(raw,dict):
   rows=raw.get('data')
   print('OWNERSHIP report metadata',json.dumps({k:raw.get(k) for k in ('stat','date','title','fields')},ensure_ascii=False)[:3000],flush=True)
   print('OWNERSHIP row count',len(rows) if isinstance(rows,list) else 0,'sample',json.dumps(rows[0] if isinstance(rows,list) and rows else None,ensure_ascii=False)[:1500],flush=True)
  elif isinstance(raw,list):
   dates=sorted({str(x.get('Date')) for x in raw if isinstance(x,dict) and 'Date' in x})
   print('OWNERSHIP row count',len(raw),'observed Date values',dates[:10],'sample',json.dumps(raw[0] if raw else None,ensure_ascii=False)[:1500],flush=True)
  else:
   print('OWNERSHIP unknown response schema',flush=True)
  print('OWNERSHIP not accepted: separate date, field, units, master coverage and duplicate checks required',flush=True)
 # Report all independent sources before failing a mandatory fetch. Missing
 # input files are never synthesized, and chips.cjs still enforces its gates.
 if failed_sources:
  print('Required sources still unavailable after independent diagnostics: '+', '.join(failed_sources),flush=True)
  subprocess.run(['node',str(pathlib.Path(__file__).with_name('chips.cjs'))],check=False,timeout=60)
  sys.exit(1)
 if '--optional' in sys.argv:required(holdings)
if __name__=='__main__':main()
