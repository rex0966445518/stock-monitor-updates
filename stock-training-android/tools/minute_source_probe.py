"""One-run source probe; no credentials, raw licensed data or response bodies in logs."""
import csv, datetime as dt, json, math, os, socket, time, urllib.request, urllib.parse, urllib.error
from pathlib import Path
from zoneinfo import ZoneInfo
TZ=ZoneInfo("Asia/Taipei")
SYMS="2454 3661 3711 2408 2449 2327 6770 00631L 2886 2880".split()
DATE="2026-12-04"
OLD="2026-10-30"
ROOT=Path(__file__).resolve().parents[1]
DAILY={(r["symbol"],r["date"]):r for r in csv.DictReader((ROOT/"data/core_daily_import.csv").open())}
EXPECTED=set(range(540,805))|{810}
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
OPENER=urllib.request.build_opener(NoRedirect())
def get(url,headers):
    try:
        with OPENER.open(urllib.request.Request(url,headers=headers),timeout=15) as response:
            return response.status,json.loads(response.read(8*1024*1024))
    except urllib.error.HTTPError as e: return e.code,None
    except Exception as e: return type(e).__name__,None
def number(x): return type(x) in (float,int) and math.isfinite(x)
def fugle(sym,date,tf,key):
    fields="open,high,low,close,volume,"+("turnover" if tf=="D" else "average")
    query=urllib.parse.urlencode({"from":date,"to":date,"timeframe":tf,"fields":fields,"sort":"asc",**({"adjusted":"false"} if tf=="D" else {})})
    url="https://api.fugle.tw/marketdata/v1.0/stock/historical/candles/"+sym+"?"+query
    status,obj=get(url,{"X-API-KEY":key,"Accept":"application/json"})
    r={"source":"Fugle","symbol":sym,"date":date,"timeframe":tf,"url":url,"status":status}
    if not isinstance(obj,dict) or obj.get("symbol")!=sym or str(obj.get("timeframe"))!=tf or not isinstance(obj.get("data"),list): return r
    a=obj["data"];r["rows"]=len(a)
    if tf!="1": return r
    try:
        times=[];vol=0
        for x in a:
            d=dt.datetime.fromisoformat(x["date"])
            if d.utcoffset()!=dt.timedelta(hours=8) or d.date().isoformat()!=date or d.second or d.microsecond: raise ValueError()
            o,h,l,c,v=[x[k] for k in ("open","high","low","close","volume")]
            if not all(map(number,(o,h,l,c,v))) or not(0<l<=min(o,c)<=max(o,c)<=h) or v<=0 or v!=int(v): raise ValueError()
            times.append(d.hour*60+d.minute);vol+=int(v)*1000
        r["missing_regular_minutes"]=len(EXPECTED-set(times));r["unexpected_minutes"]=len(set(times)-EXPECTED);r["ordered_unique"]=times==sorted(set(times))
        d=DAILY.get((sym,date))
        match=bool(a and d and abs(a[0]["open"]-float(d["open"]))<=.011 and abs(a[-1]["close"]-float(d["close"]))<=.011 and max(x["high"] for x in a)<=float(d["high"])+.011 and min(x["low"] for x in a)>=float(d["low"])-.011 and vol<=int(d["volume"]))
        r["day_ohlcv_compatible"]=match
        r["strict_candidate"]=set(times)==EXPECTED and r["ordered_unique"] and match
    except Exception: r["structure_error"]=True
    return r
def yahoo(sym):
    url="https://query1.finance.yahoo.com/v8/finance/chart/"+sym+".TW?interval=1m&range=5d&includePrePost=false"
    status,obj=get(url,{"Accept":"application/json","User-Agent":"stock-training-data-check/1.0"})
    r={"source":"Yahoo","symbol":sym,"url":url,"status":status,"strict_candidate":False}
    try:
        a=obj["chart"]["result"][0]; stamps=a["timestamp"];q=a["indicators"]["quote"][0];groups={}
        for i,t in enumerate(stamps):
            v=[q[k][i] for k in ("open","high","low","close","volume")]
            if all(map(number,v)):
                d=dt.datetime.fromtimestamp(t,TZ);groups.setdefault(d.date().isoformat(),[]).append((d.hour*60+d.minute,*v))
        r["days"]={}
        for date,rows in groups.items():
            times=[x[0] for x in rows];ts=set(times);valid=all(0<x[3]<=min(x[1],x[4])<=max(x[1],x[4])<=x[2] and x[5]>=0 and int(x[5])==x[5] for x in rows)
            d=DAILY.get((sym,date));vsum=sum(x[5] for x in rows)
            chk={"rows":len(rows),"first_minute":min(times),"last_minute":max(times),"missing_minutes":sorted(EXPECTED-ts),"extra_minutes":sorted(ts-EXPECTED),"ordered_unique":times==sorted(ts),"ohlcv_structure":valid,"has_1330":810 in ts,"matches_official_daily":None}
            if d:
                chk["matches_official_daily"]={"open":abs(rows[0][1]-float(d["open"]))<=.011,"close":abs(rows[-1][4]-float(d["close"]))<=.011,"high_within":max(x[2] for x in rows)<=float(d["high"])+.011,"low_within":min(x[3] for x in rows)>=float(d["low"])-.011,"volume_as_shares_within":vsum<=int(d["volume"]),"positive_volume":vsum>0}
            chk["structurally_complete_candidate"]=ts==EXPECTED and chk["ordered_unique"] and valid and chk["matches_official_daily"] is not None and all(chk["matches_official_daily"].values())
            r["days"][date]=chk
        r["not_certified"]="provider session/volume/closing auction and redistribution not established"
    except Exception: pass
    return r
def main():
    key=os.getenv("FUGLE_API_KEY")
    out={"checked_at":dt.datetime.now(TZ).isoformat(),"fugle_key_configured":bool(key),"requests":[],"raw_data_published":False,"note":"Candidate only; no market data published to public repository. No credential content or raw responses recorded."}
    if key:
        for sym,date,tf in [(s,DATE,"1") for s in SYMS]+[("2454",DATE,"5"),("2454",DATE,"D"),("2454",OLD,"1")]:
            r=fugle(sym,date,tf,key);out["requests"].append(r);time.sleep(1.4)
            if r["status"] in (401,403,429): break
    if not any(r.get("strict_candidate") for r in out["requests"]):
        for s in SYMS:
            r=yahoo(s);out["requests"].append(r)
            if r["status"] in (401,403,429): break
            time.sleep(1.5)
    print(json.dumps(out,ensure_ascii=False,indent=2))
    Path("minute-source-probe.json").write_text(json.dumps(out,ensure_ascii=False,indent=2))
if __name__=="__main__": main()
