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
  'tdcc':'https://smart.tdcc.com.tw/opendata/getOD.ashx?id=1-5',
  'mis':'https://mis.twse.com.tw/stock/api/getStockInfo.jsp?json=1&delay=0&ex_ch=tse_2330.tw%7Cotc_6488.tw',
 }
else: sources=mandatory
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool: results=list(pool.map(fetch,sources.items()))
if not optional and not all(results):sys.exit('Official daily source missing')
