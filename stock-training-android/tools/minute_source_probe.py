"""Authorized Fugle source probe; no credentials, raw licensed data or response bodies in logs. No unauthorized Yahoo fallback."""
import csv, datetime as dt, json, math, os, socket, time, urllib.request, urllib.parse, urllib.error
from pathlib import Path
from zoneinfo import ZoneInfo
TZ=ZoneInfo("Asia/Taipei")
SYMS="2454 3661 3711 2408 2449 2327 6770 00631L 2886 2880".split()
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
def choose_dates(daily, now):
    cutoff=now.date() if now.hour>=18 else now.date()-dt.timedelta(days=1)
    per_symbol={s:sorted({dt.date.fromisoformat(d) for sym,d in daily if sym==s and dt.date.fromisoformat(d)<=cutoff}) for s in SYMS}
    common=set.intersection(*(set(days) for days in per_symbol.values()))
    if not common: raise ValueError('no completed common day in daily archive')
    latest=max(common).isoformat()
    deep={s:days[-250].isoformat() if len(days)>=250 else None for s,days in per_symbol.items()}
    return latest,deep

def probe_plan(latest,deep):
    # Test recent access and target-depth access together for each symbol.
    # This prevents a time-budget or quota cutoff in deep-only probes from
    # hiding whether any recent minute data can be retrieved.
    pairs=[pair for s in SYMS for pair in ([(s,latest),(s,deep[s])] if deep[s] else [(s,latest)])]
    return [(s,d,tf) for s,d in dict.fromkeys(pairs) for tf in ("1","5","D")]

def daily_check(rows,date,reference):
    result={'matching_daily_date':len(rows)==1 and rows[0].get('date')==date}
    if not result['matching_daily_date']: return result
    x=rows[0]; keys=('open','high','low','close','volume','turnover')
    values=[x.get(k) for k in keys]
    if not all(map(number,values)): return {**result,'daily_structure_ok':False}
    o,h,l,c,v,t=values
    result['daily_structure_ok']=0<l<=min(o,c)<=max(o,c)<=h and v>=0 and int(v)==v and t>=0
    if result['daily_structure_ok'] and reference:
        result['archive_ohlc_match']=all(abs(x[k]-float(reference[k]))<1e-6 for k in keys[:4])
        result['archive_volume_match']=v==int(reference['volume'])
        result['archive_turnover_match']=t==int(reference['turnover'])
    return result

def chronological_response(rows, direction):
    """Validate documented wire order before reversing a descending response."""
    if direction not in ("asc","desc"): raise ValueError("unknown response sort")
    times=[dt.datetime.fromisoformat(x["date"]) for x in rows]
    if len(times)!=len(set(times)) or times!=sorted(times,reverse=(direction=="desc")):
        raise ValueError("duplicate or inconsistent response order")
    return list(reversed(rows)) if direction=="desc" else rows

def canonical_bars(rows,date,tf):
    """Fugle bar-start times; strict regular-session shape, no filling."""
    if tf not in ("1","5"): raise ValueError("timeframe")
    out=[]
    for x in rows:
        d=dt.datetime.fromisoformat(x["date"])
        if d.utcoffset()!=dt.timedelta(hours=8) or d.date().isoformat()!=date or d.second or d.microsecond: raise ValueError("timestamp")
        o,h,l,c,v=[x[k] for k in ("open","high","low","close","volume")]
        if not all(map(number,(o,h,l,c,v))) or not(0<l<=min(o,c)<=max(o,c)<=h) or v<=0 or v!=int(v): raise ValueError("OHLCV")
        out.append((d.hour*60+d.minute,o,h,l,c,int(v)*1000))
    times=[x[0] for x in out]
    if times!=sorted(set(times)): raise ValueError("duplicate or unordered")
    expected=EXPECTED if tf=="1" else set(range(540,805,5))|{810}
    if set(times)-expected: raise ValueError("unexpected time")
    return out,expected-set(times)
def aggregate5(bars):
    """Independent 5-minute rollup; 13:30 auction stays separate."""
    groups={}
    for m,o,h,l,c,v in bars:
        k=810 if m==810 else m//5*5
        if k not in groups: groups[k]=[k,o,h,l,c,v]
        else:
            b=groups[k];b[2]=max(b[2],h);b[3]=min(b[3],l);b[4]=c;b[5]+=v
    return [tuple(x) for x in groups.values()]
def crosscheck(a,b):
    if not a or not b:return False
    calc=aggregate5(a)
    return len(calc)==len(b) and all(x[0]==y[0] and x[5]==y[5] and all(abs(x[i]-y[i])<=1e-6 for i in range(1,5)) for x,y in zip(calc,b))
def self_test():
    # Synthetic fixtures exercise the algorithm only; never count as market data.
    date="2026-12-04"
    def row(m):
        return {"date":f"{date}T{m//60:02d}:{m%60:02d}:00+08:00","open":100,"high":101,"low":99,"close":100,"volume":2}
    rows=[row(m) for m in sorted(EXPECTED)]
    assert chronological_response(rows,"asc")==rows
    assert chronological_response(rows[::-1],"desc")==rows
    for bad,direction in ((rows[::-1],"asc"),(rows,"desc"),(rows+[rows[-1]],"asc"),(rows,"unknown")):
        try: chronological_response(bad,direction)
        except ValueError: pass
        else: raise AssertionError("invalid wire order accepted")
    a,missing=canonical_bars(chronological_response(rows[::-1],"desc"),date,"1")
    assert len(a)==266 and not missing and a[0][5]==2000
    b=aggregate5(a)
    assert len(b)==54 and b[-2][0]==800 and b[-1][0]==810 and b[-1][5]==2000 and b[0][5]==10000
    assert crosscheck(a,b) and not crosscheck(a,b[:-1])
    altered=list(b);altered[0]=(540,100,101,99,100,9999)
    assert not crosscheck(a,altered)
    assert canonical_bars(rows[:-1],date,"1")[1]=={810}
    for bad in (rows+[rows[-1]],rows[::-1],rows+[row(805)], [dict(rows[0],volume=0)]):
        try: canonical_bars(bad,date,"1")
        except ValueError: pass
        else: raise AssertionError("invalid fixture accepted")
    return True
def fugle(sym,date,tf,key,cache):
    fields="open,high,low,close,volume,"+("turnover" if tf=="D" else "average")
    query=urllib.parse.urlencode({"from":date,"to":date,"timeframe":tf,"fields":fields,**({"adjusted":"false"} if tf=="D" else {})})
    url="https://api.fugle.tw/marketdata/v1.0/stock/historical/candles/"+sym+"?"+query
    status,obj=get(url,{"X-API-KEY":key,"Accept":"application/json"})
    r={"source":"Fugle","symbol":sym,"date":date,"timeframe":tf,"url":url,"status":status}
    if not isinstance(obj,dict) or obj.get("symbol")!=sym or str(obj.get("timeframe"))!=tf or not isinstance(obj.get("data"),list): return r
    a=obj["data"];r["rows"]=len(a)
    if tf=="D":
        r.update(daily_check(a,date,DAILY.get((sym,date))))
        return r
    try:
        r["source_sort"]=obj.get("sort")
        a=chronological_response(a,obj.get("sort"))
        normalized,missing=canonical_bars(a,date,tf)
        cache[(sym,date,tf)]=normalized
        r["missing_regular_minutes" if tf=="1" else "missing_5m_buckets"]=len(missing)
        r["complete_time_grid"]=not missing
        if tf=="5":
            one=cache.get((sym,date,"1"))
            r["matches_aggregated_1m"]=crosscheck(one,normalized) if one else None
            return r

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
def main():
    key=os.getenv("FUGLE_API_KEY")
    out={"checked_at":dt.datetime.now(TZ).isoformat(),"fugle_key_configured":bool(key),"requests":[],"raw_data_published":False,"note":"Candidate only; no market data published to public repository. No credential content or raw responses recorded."}
    out["validator_self_test_passed"]=self_test()
    cache={}
    latest,deep=choose_dates(DAILY,dt.datetime.now(TZ))
    out["latest_common_archive_day"]=latest
    out["target_250th_session_by_symbol"]=deep
    plan=probe_plan(latest,deep)
    assert len(plan)==len(set(plan)) and len(plan)<=60
    assert all((s,d,tf) in plan for s,d in deep.items() if d for tf in ("1","5","D"))
    out["planned_request_count"]=len(plan)
    # First credential-confirmation batch: three timeframes at recent and 250th sessions for MediaTek.
    limit=int(os.getenv("FUGLE_PROBE_LIMIT","6"))
    if not 1<=limit<=60: raise ValueError("invalid probe limit")
    out["batch_request_limit"]=limit
    out["probe_order"]="recent_then_target_depth_per_symbol"
    assert plan[0]==(SYMS[0],latest,"1")
    out["strict_grid_note"]="Missing bars may reflect no trades or exceptional sessions; only normal full grids are candidates, never fabricate bars."
    out["daily_comparison_note"]="Volume and turnover differences are reported separately; archive and Fugle session scopes may differ."
    if key:
        print("Authorized key present; starting metadata-only probe",flush=True)
        started=time.monotonic()
        for sym,date,tf in plan[:limit]:
            if time.monotonic()-started>300:
                out["stop_reason"]="probe time budget reached";break
            r=fugle(sym,date,tf,key,cache);out["requests"].append(r);print(json.dumps(r,ensure_ascii=False),flush=True);time.sleep(1.4)
            if r["status"] in (401,403,429) or isinstance(r["status"],str):
                out["stop_reason"]="authorization, quota or transport error";break
    out["yahoo_status"]="disabled: express prior permission not established; no automated Yahoo request"
    if not key: out["fugle_status"]="skipped: authorized key not configured"
    out["crosschecked_candidates"]=[{"symbol":r["symbol"],"date":r["date"]} for r in out["requests"] if r.get("strict_candidate") and any(b.get("matches_aggregated_1m") is True and b.get("complete_time_grid") and (b["symbol"],b["date"])==(r["symbol"],r["date"]) for b in out["requests"])]
    out["certified_complete_days"]=0
    out["completed_request_count"]=len(out["requests"])
    out["remaining_plan_count"]=len(plan)-len(out["requests"])
    print(json.dumps(out,ensure_ascii=False,indent=2))
    Path("minute-source-probe.json").write_text(json.dumps(out,ensure_ascii=False,indent=2))
if __name__=="__main__": main()
