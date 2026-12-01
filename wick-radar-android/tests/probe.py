import concurrent.futures, json, pathlib, sys, urllib.request, urllib.error, urllib.parse, threading, time, socket, re, subprocess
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
 'tdcc_archive_20261127':'https://raw.githubusercontent.com/wirelessr/tdcc-opendata-archive/ca7c30917ec8002e5e93e18da631e1914249e472/snapshots/2026/2026-11-27.csv',
}
locks={}
guard=threading.Lock()
def fmt(value):
 s=re.sub(r'\D','',str(value))
 if len(s)==7:s=str(int(s[:3])+1911)+s[3:]
 if len(s)!=8:raise ValueError('invalid date')
 return datetime.strptime(s,'%Y%m%d').strftime('%Y%m%d')
def sessions(rows,d):
 return sorted({fmt(r[0]) for r in rows if fmt(r[0])<=d},reverse=True)[:3]
def retryable(e):
 if isinstance(e,urllib.error.HTTPError):return e.code in (500,502,503,504,520)
 if isinstance(e,urllib.error.URLError):return isinstance(e.reason,(TimeoutError,socket.timeout,ConnectionResetError,ConnectionRefusedError))
 return isinstance(e,(TimeoutError,ConnectionResetError,ConnectionRefusedError))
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
    time.sleep(3)
 return False
def required(sources, partial_diagnostics=False):
 with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:results=list(pool.map(fetch,sources.items()))
 failed=[k for k,ok in zip(sources,results) if not ok]
 if failed:
  print('Required source unavailable: '+', '.join(failed),flush=True)
  if partial_diagnostics:
   # Keep missing files missing. The independent checks report every available
   # source, but a fetch failure still fails this integration gate.
   subprocess.run(['node',str(pathlib.Path(__file__).with_name('chips.cjs'))],check=False,timeout=60)
  sys.exit(1)
def foreign(m,d):
 if m=='tse':return 'https://www.twse.com.tw/rwd/zh/fund/T86?response=json&selectType=ALLBUT0999&date='+d
 return 'https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade?type=Daily&sect=EW&id=&response=json&date='+str(int(d[:4])-1911)+'%2F'+d[4:6]+'%2F'+d[6:]
def main():
 if '--self-test' in sys.argv:
  assert sessions([['115/12/01'],['115/12/02'],['115/11/30'],['115/11/27']],'20261201')==['20261201','20261130','20261127']
  assert fmt('1151130')=='20261130'
  assert retryable(TimeoutError())
  assert retryable(urllib.error.URLError(ConnectionRefusedError(111,'Connection refused')))
  assert not retryable(urllib.error.URLError(socket.gaierror(-2,'Name or service not known')))
  assert retryable(urllib.error.HTTPError('',503,'',{},None))
  assert not retryable(urllib.error.HTTPError('',429,'',{},None))
  assert not retryable(urllib.error.HTTPError('',403,'',{},None))
  assert retryable(urllib.error.HTTPError('',520,'',{},None))
  print('9 calendar and retry-policy assertions passed')
  return
 if '--holdings' in sys.argv:required(holdings);return
 if '--chips' not in sys.argv and '--optional' not in sys.argv:
  required(mandatory)
  fallback=root/'tse_dated.json'
  fallback.unlink(missing_ok=True)
  def latest(k):
   return max(fmt(x['Date']) for x in json.loads((root/(k+'.json')).read_bytes()))
  a,b=latest('tse_quote'),latest('otc_quote')
  today=datetime.now(ZoneInfo('Asia/Taipei')).strftime('%Y%m%d')
  target=latest('market_reference')
  if target>today or max(a,b)>target:sys.exit('Market reference and stock feed dates disagree; no latest-session acceptance')
  print('Independent official FMTQIK latest published date',target,'TWSE',a,'TPEx',b,flush=True)
  if a<target:
   print('TWSE OpenAPI lag',a,'official market reference',target,'request dated official report',flush=True)
   required({'tse_dated':'https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?response=json&type=ALLBUT0999&date='+target})
  return
 (root/'dates.json').unlink(missing_ok=True)
 d=max(fmt(x['Date']) for x in json.loads((root/'tse_quote.json').read_bytes()))
 base='https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?response=json&date='
 required({'calendar':base+d})
 rows=json.loads((root/'calendar.json').read_bytes())['data']
 dates=sessions(rows,d)
 if len(dates)<3:
  prev=(datetime.strptime(d,'%Y%m%d').replace(day=1)-timedelta(days=1)).strftime('%Y%m%d')
  required({'calendar_previous':base+prev})
  dates=sessions(rows+json.loads((root/'calendar_previous.json').read_bytes())['data'],d)
 if len(dates)!=3 or dates[0]!=d:sys.exit('Three actual trading sessions unavailable')
 sources={'tse_margin':'https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN?response=json&selectType=ALL&date='+d,'otc_margin':'https://www.tpex.org.tw/openapi/v1/tpex_mainboard_margin_balance'}
 for i,day in enumerate(dates):
  for m in ('tse','otc'):sources[m+'_foreign'+('_'+day if i else '')]=foreign(m,day)
 (root/'dates.json').write_text(json.dumps(dates))
 required(sources,partial_diagnostics=True)
 if '--optional' in sys.argv:required(holdings)
if __name__=='__main__':main()
