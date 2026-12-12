"""Authorized ranked ingest: independent official reference manifest is required."""
import csv,datetime as dt,json,os,tempfile,time
from decimal import Decimal
from pathlib import Path
from itertools import islice
import server as s

FIELDS=['symbol','date','time','open','high','low','close','volume_shares','quality','source','limit_status','limit_up','limit_down','limit_source']
REFERENCE=['symbol','date','open','high','low','close','volume_shares','daily_source','limit_status','limit_up','limit_down','limit_source']
MANIFEST='/data/ranked_reference.csv'
def enabled():
    return s.market_ready() and os.environ.get('TRAINING_RANKED_INGEST_AUTHORIZED')=='1'
def prices(row):
    return tuple(Decimal(str(row[k])) for k in ('open','high','low','close'))
def convert_day(ref,one,five,daily):
    sym,day=ref['symbol'],ref['date']
    if sym not in s.CORE or dt.date.fromisoformat(day).weekday()>=5:raise ValueError('symbol_or_date')
    if not s.safe_source(ref['daily_source']):raise ValueError('daily_source')
    limit=s.price_limit_metadata(ref)
    if len(daily)!=1 or s.market_quality(one,'1')!='grid_complete_structural' or s.market_quality(five,'5')!='grid_complete_structural':raise ValueError('incomplete')
    if prices(daily[0])!=prices(ref) or int(daily[0]['volume'])!=int(ref['volume_shares']):raise ValueError('daily_reference_mismatch')
    derived=s.derived5(one)
    def canonical(r):return (r['date'],prices(r),int(r['volume']))
    if list(map(canonical,derived))!=list(map(canonical,five)):raise ValueError('five_minute_mismatch')
    # Intraday whole-lot volume is a subset of the full-day total; do not require equality.
    if sum(r['volume'] for r in one)*1000>int(ref['volume_shares']):raise ValueError('volume_scope')
    o,h,l,c=prices(ref)
    if Decimal(str(one[0]['open']))!=o or Decimal(str(one[-1]['close']))!=c or max(Decimal(str(r['high'])) for r in one)>h or min(Decimal(str(r['low'])) for r in one)<l:raise ValueError('minute_daily_mismatch')
    src='https://api.fugle.tw/marketdata/v1.0/stock/historical/candles/'+sym
    rows=[]
    for r in one:
        stamp=dt.datetime.fromisoformat(r['date'])
        # Provider uses start time; ranked player reveals only completed candles.
        if (stamp.hour,stamp.minute)!=(13,30):stamp+=dt.timedelta(minutes=1)
        rows.append(dict(symbol=sym,date=day,time=stamp.strftime('%H:%M'),open=r['open'],high=r['high'],low=r['low'],close=r['close'],volume_shares=r['volume']*1000,quality='verified',source=src,limit_status=ref['limit_status'],limit_up=ref['limit_up'],limit_down=ref['limit_down'],limit_source=ref['limit_source']))
    return rows
def fetch_day(sym,day,tf):
    if not enabled():raise PermissionError('authorization_required')
    with s.connect() as c:
        if not s.market_quota(c,-1):raise RuntimeError('rate_limit')
    url=s.market_request('/api/market/candles/'+sym,'from='+day+'&to='+day+'&timeframe='+tf)
    code,data=s.market_fetch(url)
    if code!=200:raise RuntimeError('upstream_'+str(code))
    groups,_=s.validate_market_rows(data,sym,tf,[day])
    return groups[day]
def run_batch(path=MANIFEST,max_days=2):
    if not enabled():return {'status':'authorization_required','added':0}
    if not Path(path).is_file():return {'status':'official_reference_manifest_missing','added':0}
    with open(path,encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        if not set(REFERENCE)<=set(reader.fieldnames or []):raise ValueError('reference_schema')
        refs=list(islice(reader,10001))
    if len(refs)>10000:raise ValueError('reference_too_large')
    with s.connect() as c:
        existing={(r['symbol'],r['day']) for r in c.execute('SELECT symbol,day FROM questions')}
        counts={sym:sum(k[0]==sym for k in existing) for sym in s.CORE}
        # Persist outcomes only, never raw unverified market rows.
        c.execute('CREATE TABLE IF NOT EXISTS ranked_ingest_audit(symbol TEXT,day TEXT,status TEXT,checked INTEGER,PRIMARY KEY(symbol,day))')
        recent={ (r['symbol'],r['day']) for r in c.execute("SELECT symbol,day FROM ranked_ingest_audit WHERE checked>? OR status='excluded_limit'",(s.now()-86400,))}
    result={'status':'ok','added':0,'attempted':0,'outcomes':[]}
    seen=set()
    for ref in sorted(refs,key=lambda r:(counts.get(r['symbol'],999),r['symbol'],r['date']),reverse=False):
        sym,day=ref['symbol'],ref['date'];key=(sym,day)
        if key in existing or key in recent or key in seen or counts.get(sym,50)>=50:continue
        if result['attempted']>=max_days or len(existing)+result['added']>=s.RANKED_TARGET:break
        seen.add(key);result['attempted']+=1;status='error'
        try:
            if sym not in s.CORE or not s.safe_source(ref['daily_source']):raise ValueError('reference')
            d=dt.date.fromisoformat(day)
            if d.weekday()>=5 or d>=dt.datetime.now(s.TZ).date():raise ValueError('reference_date')
            s.price_limit_metadata(ref)
            rows=convert_day(ref,fetch_day(sym,day,'1'),fetch_day(sym,day,'5'),fetch_day(sym,day,'D'))
            if not enabled():raise PermissionError('authorization_required')
            # Private temporary file; deleted even if import fails.
            with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',newline='',suffix='.csv') as tmp:
                w=csv.DictWriter(tmp,fieldnames=FIELDS);w.writeheader();w.writerows(rows);tmp.flush()
                n=s.import_questions(tmp.name)
            result['added']+=n;counts[sym]+=n
            status='imported' if n else 'excluded_limit'
        except (PermissionError,RuntimeError,ValueError,KeyError,TypeError,ArithmeticError) as e:
            status=str(e) if re_safe(str(e)) else type(e).__name__
        with s.connect() as c:
            c.execute('INSERT OR REPLACE INTO ranked_ingest_audit VALUES(?,?,?,?)',(sym,day,status,s.now()))
        result['outcomes'].append({'symbol':sym,'date':day,'status':status})
        if status in ('authorization_required','rate_limit','upstream_429','upstream_403','upstream_503'):break
    return result
def re_safe(value):
    return bool(value) and len(value)<80 and all(x.isascii() and (x.isalnum() or x=='_') for x in value)
def worker():
    while True:
        try:
            result=run_batch()
            print('RANKED_BATCH '+json.dumps(result,ensure_ascii=False),flush=True)
        except Exception as e:print('RANKED_BATCH_ERROR '+type(e).__name__,flush=True)
        time.sleep(3600)

if __name__=='__main__':
    s.init();print(json.dumps(run_batch(),ensure_ascii=False))
