import concurrent.futures, json, pathlib, sys, urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo
root=pathlib.Path('/tmp/wick-radar-probe');root.mkdir(exist_ok=True)
mandatory={
 'tse_quote':'https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL',
 'tse_master':'https://openapi.twse.com.tw/v1/opendata/t187ap03_L',
 'otc_quote':'https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes',
 'otc_master':'https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O',
}
def fetch(pair):
 name,url=pair
 try:
  req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 WickRadar/2.0','Accept':'application/json,text/csv,*/*','Referer':'https://mis.twse.com.tw/stock/index.jsp'})
  with urllib.request.urlopen(req,timeout=25) as r: raw=r.read(25000001)
  if len(raw)>25000000: raise ValueError('response too large')
  (root/(name+'.json')).write_bytes(raw)
  try:
   data=json.loads(raw)
   first=data[0] if isinstance(data,list) and data else data
   print(name,'bytes',len(raw),'count',len(data),'sample',str(first)[:1000],flush=True)
  except ValueError: print(name,'bytes',len(raw),'header',raw[:300],flush=True)
  return True
 except Exception as e:
  print(name,'FAILED',repr(e),flush=True);return False
optional='--optional' in sys.argv
if optional:
 date=json.loads((root/'tse_quote.json').read_bytes())[0]['Date']
 date=str(int(date[:3])+1911)+date[3:] if len(date)==7 else date
 sources={
  'calendar':'https://www.twse.com.tw/rwd/zh/afterTrading/FMTQIK?response=json&date='+date,
  'tse_foreign':'https://www.twse.com.tw/rwd/zh/fund/T86?response=json&selectType=ALLBUT0999&date='+date,
  'otc_foreign':'https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade?type=Daily&sect=EW&id=&response=json&date='+str(int(date[:4])-1911)+'%2F'+date[4:6]+'%2F'+date[6:],
  'tse_margin':'https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN?response=json&selectType=ALL&date='+date,
  'otc_margin':'https://www.tpex.org.tw/openapi/v1/tpex_mainboard_margin_balance',
  'tdcc':'https://opendata.tdcc.com.tw/getOD.ashx?id=1-5',
  'tdcc_archive_20261120':'https://raw.githubusercontent.com/wirelessr/tdcc-opendata-archive/147fc2697f3e63cf95e3249b18530777830f27bb/snapshots/2026/2026-11-20.csv',
  'tdcc_archive_20261127':'https://raw.githubusercontent.com/wirelessr/tdcc-opendata-archive/ca7c30917ec8002e5e93e18da631e1914249e472/snapshots/2026/2026-11-27.csv',
 }
else: sources=mandatory
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool: results=list(pool.map(fetch,sources.items()))
if not optional and not all(results):sys.exit('Official daily source missing')
if optional:
 cal=json.loads((root/'calendar.json').read_bytes())
 def fmt(s):
  y,m,d=s.split('/')
  return f'{int(y)+1911:04d}{int(m):02d}{int(d):02d}'
 dates=sorted(set(fmt(r[0]) for r in cal['data'] if fmt(r[0])<=date),reverse=True)[:3]
 if len(dates)!=3 or dates[0]!=date:sys.exit('Three trading sessions unavailable')
 additional={}
 for d in dates[1:]:
  additional['tse_foreign_'+d]='https://www.twse.com.tw/rwd/zh/fund/T86?response=json&selectType=ALLBUT0999&date='+d
  additional['otc_foreign_'+d]='https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade?type=Daily&sect=EW&id=&response=json&date='+str(int(d[:4])-1911)+'%2F'+d[4:6]+'%2F'+d[6:]
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool: ok=list(pool.map(fetch,additional.items()))
 (root/'dates.json').write_text(json.dumps(dates))
 if not all(ok):sys.exit('Foreign history missing')

