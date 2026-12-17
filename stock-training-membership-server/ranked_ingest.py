"""Authorized ranked ingest: independent official reference manifest is required."""
import csv,datetime as dt,json,os,tempfile,time,urllib.request,urllib.parse,re
from decimal import Decimal
from pathlib import Path
from itertools import islice
import server as s

FIELDS=['symbol','date','time','open','high','low','close','volume_shares','quality','source','limit_status','limit_up','limit_down','limit_source']
REFERENCE=['symbol','date','open','high','low','close','volume_shares','daily_source','limit_status','limit_up','limit_down','limit_source']
MANIFEST='/data/ranked_reference.csv'
# Confirmed exchange closures. Never mark an unknown date closed solely because an API fails.
# TWSE 115-year calendar: https://www.twse.com.tw/holidaySchedule/holidaySchedule?queryYear=91&response=html
# Unscheduled typhoon closure 2026-07-10: https://www.cna.com.tw/news/afe/202607090360.aspx
# Unscheduled typhoon closure 2026-10-23: https://www.sinotrade.com.tw/newweb/AnnouncementPage/?GUID=40b671e2-b134-47b2-b33a-d005b4904a9d
CONFIRMED_CLOSED_2026=frozenset((
    '2026-01-01','2026-02-12','2026-02-13','2026-02-16','2026-02-17','2026-02-18','2026-02-19','2026-02-20','2026-02-27',
    '2026-04-03','2026-04-06','2026-05-01','2026-06-19','2026-07-10','2026-09-25','2026-09-28','2026-10-09','2026-10-23','2026-10-26','2026-12-25'))
# 2025 scheduled cash-market closures (including settlement-only days).
# https://www.wstock.net/wstock/big5/twholiday.htm
# https://stock.concords.com.tw/event/event_data_view.aspx?ID=4105
CONFIRMED_CLOSED_2025=frozenset((
    '2025-01-01','2025-01-23','2025-01-24','2025-01-27','2025-01-28','2025-01-29','2025-01-30','2025-01-31',
    '2025-02-28','2025-04-03','2025-04-04','2025-05-01','2025-05-30','2025-09-29','2025-10-06','2025-10-10','2025-10-24','2025-12-25'))
CONFIRMED_CLOSED=CONFIRMED_CLOSED_2025 | CONFIRMED_CLOSED_2026

# Symbol-specific suspension, confirmed by TWSE ETF announcement dated 2026-02-10.
# https://www.twse.com.tw/zh/ETFortune/announcement?company=A00005&date=20260210&fund=00631L&seq=1&type=all
SYMBOL_CLOSED={'00631L':frozenset(('2026-03-25','2026-03-26','2026-03-27','2026-03-30'))}
def candidate_market_day(day,symbol=None):
    return day.weekday()<5 and day.isoformat() not in CONFIRMED_CLOSED and day.isoformat() not in SYMBOL_CLOSED.get(symbol,())
def enabled():
    return bool(os.environ.get('FUGLE_API_KEY')) and os.environ.get('FUGLE_NONCOMMERCIAL_RANKED_AUTHORIZED')=='1' and os.environ.get('TRAINING_RANKED_INGEST_AUTHORIZED')=='1'
def prices(row):
    return tuple(Decimal(str(row[k])) for k in ('open','high','low','close'))
def minute_gap_diagnostic(rows,tf):
    grid=s.GRID1 if tf=='1' else s.GRID5
    times={dt.datetime.fromisoformat(r['date']).hour*60+dt.datetime.fromisoformat(r['date']).minute for r in rows}
    fmt=lambda m:f'{m//60:02}:{m%60:02}'
    return {'expected':len(grid),'received':len(rows),'missing_count':len(grid-times),'missing_times':[fmt(m) for m in sorted(grid-times)],'unexpected_times':[fmt(m) for m in sorted(times-grid)]}
def sparse_bucket_evidence(one,five):
    # Diagnostics only: equal aggregates are evidence of no omitted traded volume,
    # not independent certification of empty minutes. Never generate replacement candles.
    minute=lambda r:dt.datetime.fromisoformat(r['date']).hour*60+dt.datetime.fromisoformat(r['date']).minute
    bucket=lambda m:810 if m==810 else m//5*5
    observed={}
    for r in one:observed.setdefault(bucket(minute(r)),[]).append(r)
    expected={}
    for m in s.GRID1:expected.setdefault(bucket(m),set()).add(m)
    five_by={minute(r):r for r in five}
    result={'matching_sparse_buckets':0,'matching_sparse_missing_minutes':0,'volume_mismatch_buckets':0,'ohlc_mismatch_buckets':0,'missing_five_buckets':0,'missing_one_buckets':0,'complete_matching_buckets':0}
    for k,grid in expected.items():
        rows=sorted(observed.get(k,[]),key=minute);f=five_by.get(k)
        if f is None:result['missing_five_buckets']+=1;continue
        if not rows:result['missing_one_buckets']+=1;continue
        if sum(r['volume'] for r in rows)!=f['volume']:result['volume_mismatch_buckets']+=1;continue
        o,h,l,c=prices(f)
        if (Decimal(str(rows[0]['open'])),max(Decimal(str(r['high'])) for r in rows),min(Decimal(str(r['low'])) for r in rows),Decimal(str(rows[-1]['close'])))!=(o,h,l,c):
            result['ohlc_mismatch_buckets']+=1;continue
        missing=len(grid-{minute(r) for r in rows})
        if missing:
            result['matching_sparse_buckets']+=1;result['matching_sparse_missing_minutes']+=missing
        else:result['complete_matching_buckets']+=1
    return result
def verified_daily_match(ref,daily):
    return (len(daily)==1 and daily[0]['date']==ref['date']
            and prices(daily[0])==prices(ref) and int(daily[0]['volume'])==int(ref['volume_shares']))
def daily_mismatch_fields(ref,daily):
    if len(daily)!=1:return ['row_count']
    if daily[0]['date']!=ref['date']:return ['date']
    fields=[k for k,a,b in zip(('open','high','low','close'),prices(ref),prices(daily[0])) if a!=b]
    if int(daily[0]['volume'])!=int(ref['volume_shares']):fields.append('volume_shares')
    return fields
def persist_verified_daily(ref,daily):
    # Independent daily archive, not a formal question. Only exact cross-source matches.
    if not enabled():raise PermissionError('authorization_required')
    if not verified_daily_match(ref,daily):
        # Limited numerical diagnostic for private service logs, never raw payloads or credentials.
        fields=daily_mismatch_fields(ref,daily)
        diagnostic={'symbol':ref['symbol'],'date':ref['date'],'mismatch_fields':fields}
        if 'volume_shares' in fields:
            diagnostic['official_volume_shares']=int(ref['volume_shares'])
            diagnostic['volume_delta_shares']=int(daily[0]['volume'])-int(ref['volume_shares'])
        print('DAILY_REFERENCE_DIAGNOSTIC '+json.dumps(diagnostic),flush=True)
        return False
    with s.connect() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS research_verified_daily(symbol TEXT,day TEXT,open TEXT,high TEXT,low TEXT,close TEXT,volume_shares INTEGER,official_source TEXT,fugle_source TEXT,checked INTEGER,quality TEXT,PRIMARY KEY(symbol,day))""")
        c.execute("""INSERT INTO research_verified_daily VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(symbol,day) DO UPDATE SET open=excluded.open,high=excluded.high,low=excluded.low,close=excluded.close,volume_shares=excluded.volume_shares,official_source=excluded.official_source,fugle_source=excluded.fugle_source,checked=excluded.checked,quality=excluded.quality""",
                  (ref['symbol'],ref['date'],*map(str,prices(ref)),int(ref['volume_shares']),ref['daily_source'],'https://api.fugle.tw/marketdata/v1.0/stock/historical/candles/'+ref['symbol'],s.now(),'cross_verified_daily'))
    return True
def convert_day(ref,one,five,daily):
    sym,day=ref['symbol'],ref['date']
    if sym not in s.ranked_symbols() or dt.date.fromisoformat(day).weekday()>=5:raise ValueError('symbol_or_date')
    if not s.safe_source(ref['daily_source']):raise ValueError('daily_source')
    limit=s.price_limit_metadata(ref)
    if len(daily)!=1 or s.market_quality(one,'1')!='grid_complete_structural' or s.market_quality(five,'5')!='grid_complete_structural':raise ValueError('incomplete')
    if not verified_daily_match(ref,daily):raise ValueError('daily_reference_mismatch')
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
def persist_sparse_research(ref,one,five,daily):
    # Preserve actual trades only. Evidence is same-provider aggregation plus
    # independently verified daily reference, not a complete minute grid.
    # Never expose this archive to the ranked player or create synthetic candles.
    if not enabled():raise PermissionError('authorization_required')
    sym,day=ref['symbol'],ref['date']
    if sym not in s.CORE or not s.safe_source(ref['daily_source']):return False
    s.price_limit_metadata(ref)
    one=s.validate_market_rows(dict(symbol=sym,timeframe='1',data=one),sym,'1',[day])[0][day]
    five=s.validate_market_rows(dict(symbol=sym,timeframe='5',data=five),sym,'5',[day])[0][day]
    if s.market_quality(one,'1')!='partial_unconfirmed' or s.market_quality(five,'5')!='grid_complete_structural':return False
    if not verified_daily_match(ref,daily):return False
    gaps=minute_gap_diagnostic(one,'1');e=sparse_bucket_evidence(one,five)
    if not gaps['missing_count'] or gaps['unexpected_times']:return False
    if any(e[k] for k in ('volume_mismatch_buckets','ohlc_mismatch_buckets','missing_five_buckets','missing_one_buckets')):return False
    if e['matching_sparse_missing_minutes']!=gaps['missing_count'] or e['matching_sparse_buckets']+e['complete_matching_buckets']!=len(s.GRID5):return False
    o,h,l,c=prices(ref)
    if sum(r['volume'] for r in one)*1000>int(ref['volume_shares']):return False
    if Decimal(str(one[0]['open']))!=o or Decimal(str(one[-1]['close']))!=c or max(Decimal(str(r['high'])) for r in one)>h or min(Decimal(str(r['low'])) for r in one)<l:return False
    source='https://api.fugle.tw/marketdata/v1.0/stock/historical/candles/'+sym
    with s.connect() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS research_sparse_minutes(symbol TEXT,day TEXT,one BLOB NOT NULL,five BLOB NOT NULL,missing TEXT NOT NULL,source TEXT NOT NULL,official_source TEXT NOT NULL,checked INTEGER NOT NULL,PRIMARY KEY(symbol,day))""")
        c.execute("""INSERT INTO research_sparse_minutes VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(symbol,day) DO UPDATE SET one=excluded.one,five=excluded.five,missing=excluded.missing,source=excluded.source,official_source=excluded.official_source,checked=excluded.checked""",(sym,day,s.pack_rows(one),s.pack_rows(five),json.dumps(gaps['missing_times']),source,ref['daily_source'],s.now()))
    return True

def research_tables(c):
    c.execute("""CREATE TABLE IF NOT EXISTS research_complete_minutes(
        symbol TEXT,day TEXT,one BLOB NOT NULL,five BLOB NOT NULL,
        source TEXT NOT NULL,official_source TEXT NOT NULL,checked INTEGER NOT NULL,
        PRIMARY KEY(symbol,day))""")
    c.execute("""CREATE TABLE IF NOT EXISTS research_history_audit(
        symbol TEXT,day TEXT,status TEXT,checked INTEGER,PRIMARY KEY(symbol,day))""")

def recent_research_candidates(today=None,limit=250,symbol=None):
    # Calendar candidates, not a claim that every date had a trading session.
    # Actual exchange references must pass before a day can be saved.
    day=(today or dt.datetime.now(s.TZ).date())-dt.timedelta(days=1)
    dates=[]
    while len(dates)<limit:
        if candidate_market_day(day,symbol):dates.append(day.isoformat())
        day-=dt.timedelta(days=1)
    return dates

def complete_research_keys(c):
    research_tables(c)
    return {(r['symbol'],r['day']) for r in c.execute(
        'SELECT q.symbol,q.day FROM questions q JOIN question_limit_checks l ON l.question_id=q.id '
        'UNION SELECT symbol,day FROM research_complete_minutes')}

def persist_complete_research(ref,one,five,daily):
    # The study archive uses the same strict market checks, but never imports a
    # question, applies a per-symbol ranked cap, or exposes research to members.
    if not enabled():raise PermissionError('authorization_required')
    sym,day=ref['symbol'],ref['date']
    if dt.date.fromisoformat(day)>=dt.datetime.now(s.TZ).date():raise ValueError('reference_date')
    one=s.validate_market_rows(dict(symbol=sym,timeframe='1',data=one),sym,'1',[day])[0][day]
    five=s.validate_market_rows(dict(symbol=sym,timeframe='5',data=five),sym,'5',[day])[0][day]
    convert_day(ref,one,five,daily)
    source='https://api.fugle.tw/marketdata/v1.0/stock/historical/candles/'+sym
    with s.connect() as c:
        research_tables(c)
        if (sym,day) in complete_research_keys(c):return False
        c.execute('INSERT INTO research_complete_minutes VALUES(?,?,?,?,?,?,?)',
                  (sym,day,s.pack_rows(one),s.pack_rows(s.derived5(one)),source,ref['daily_source'],s.now()))
    return True

def run_research_batch(max_days=2):
    if not enabled():return {'status':'authorization_required','added':0,'research_added':0}
    dates_by_symbol={sym:recent_research_candidates(symbol=sym) for sym in s.CORE}
    windows={sym:set(dates) for sym,dates in dates_by_symbol.items()}
    dates=sorted(set().union(*windows.values()),reverse=True)
    with s.connect() as c:
        existing=complete_research_keys(c)
        sparse_checked={(r['symbol'],r['day']):r['checked'] for r in c.execute('SELECT symbol,day,checked FROM research_sparse_minutes')} if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='research_sparse_minutes'").fetchone() else {}
        audit={(r['symbol'],r['day']):(r['checked'],r['status']) for r in c.execute('SELECT symbol,day,checked,status FROM research_history_audit')}
    audit_checked={key:record[0] for key,record in audit.items()}
    now=s.now()
    recent={key for key,checked in audit_checked.items() if checked>now-86400}
    counts={sym:sum(k[0]==sym and k[1] in windows[sym] for k in existing) for sym in s.CORE}
    fresh=[(sym,day) for day in dates for sym in sorted(s.CORE,key=lambda sym:(counts[sym],sym)) if day in windows[sym] and (sym,day) not in existing and (sym,day) not in sparse_checked and (sym,day) not in recent]
    # Reserve at most one slot for sparse recheck, including when fresh dates remain.
    # First recheck after one day; subsequent failures cool down for seven days.
    pending=[key for key in sparse_checked if key[0] in windows and key[1] in windows[key[0]] and key not in existing]
    def last_checked(key):
        return max(sparse_checked[key],audit_checked.get(key,0))
    def cooldown(key):
        return (1 if key not in audit or audit[key][1]=='research_sparse_saved' else 7)*86400
    eligible=[key for key in pending if last_checked(key)<=now-cooldown(key)]
    retry_key=min(eligible,key=lambda key:(counts[key[0]],last_checked(key),key)) if eligible and max_days>0 else None
    candidates=([retry_key]+fresh if retry_key else fresh)
    result={'status':'ok','added':0,'research_added':0,'attempted':0,'outcomes':[],'sparse_recheck':False,'fresh_candidates':len(fresh),'sparse_pending':len(pending),'sparse_eligible':len(eligible)}
    for sym,day in candidates:
        retry=(sym,day)==retry_key
        if result['attempted']>=max_days:break
        if result['attempted']:time.sleep(3)
        result['attempted']+=1
        if retry:result['sparse_recheck']=True
        try:
            ref=official_reference(sym,day)
            daily=fetch_day(sym,day,'D')
            if not persist_verified_daily(ref,daily):raise ValueError('daily_reference_mismatch')
            one=fetch_day(sym,day,'1');five=fetch_day(sym,day,'5')
            one_quality=s.market_quality(one,'1');five_quality=s.market_quality(five,'5')
            if one_quality!='grid_complete_structural' or five_quality!='grid_complete_structural':
                # Private diagnostic only; no raw OHLCV, credentials or synthetic candles.
                # A diagnostic failure must not alter the existing acceptance rules.
                try:
                    print('RESEARCH_GAP_DIAGNOSTIC '+json.dumps({'symbol':sym,'date':day,'retry':retry,'one_quality':one_quality,'five_quality':five_quality,'one':minute_gap_diagnostic(one,'1'),'five':minute_gap_diagnostic(five,'5'),'bucket_evidence':sparse_bucket_evidence(one,five)},ensure_ascii=False),flush=True)
                except (ValueError,KeyError,TypeError,ArithmeticError) as exc:
                    print('RESEARCH_GAP_DIAGNOSTIC_ERROR '+type(exc).__name__,flush=True)
            if one_quality=='grid_complete_structural' and five_quality=='grid_complete_structural':
                n=persist_complete_research(ref,one,five,daily)
                result['research_added']+=int(n)
                status='research_complete_saved' if n else 'already_complete'
            elif retry:
                # The original sparse snapshot remains unchanged on failed promotion.
                status='research_sparse_still_incomplete'
            elif persist_sparse_research(ref,one,five,daily):
                status='research_sparse_saved'
            else:status='incomplete'
        except (PermissionError,RuntimeError,ValueError,KeyError,TypeError,ArithmeticError,OSError) as e:
            status=str(e) if re_safe(str(e)) else type(e).__name__
        result['outcomes'].append({'symbol':sym,'date':day,'status':status})
        if status in ('authorization_required','rate_limit','upstream_429','upstream_403','upstream_503','upstream_502'):break
        with s.connect() as c:
            research_tables(c)
            c.execute('INSERT OR REPLACE INTO research_history_audit VALUES(?,?,?,?)',(sym,day,status,s.now()))
    return result

def run_daily_gap_batch(max_days=2):
    # Separate daily evidence repair: no minute grid or price-limit requirement.
    # Existing official cross-source equality, quotas and authorization still apply.
    result={'status':'ok','added':0,'research_added':0,'daily_added':0,'attempted':0,'outcomes':[]}
    if not enabled():return dict(result,status='authorization_required')
    with s.connect() as c:
        known=complete_research_keys(c)
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='research_verified_daily'").fetchone():
            known.update((r['symbol'],r['day']) for r in c.execute('SELECT symbol,day FROM research_verified_daily'))
        c.execute('CREATE TABLE IF NOT EXISTS research_daily_gap_audit(symbol TEXT,day TEXT,status TEXT,checked INTEGER,PRIMARY KEY(symbol,day))')
        recent={(r['symbol'],r['day']) for r in c.execute('SELECT symbol,day FROM research_daily_gap_audit WHERE checked>?',(s.now()-86400,))}
    candidates=sorted(((sym,day) for sym in s.CORE for day in recent_research_candidates(symbol=sym) if (sym,day) not in known and (sym,day) not in recent),key=lambda k:(k[1],k[0]),reverse=True)
    for sym,day in candidates:
        if result['attempted']>=max_days:break
        if result['attempted']:time.sleep(3)
        result['attempted']+=1
        try:
            ref=official_daily_reference(sym,day)
            daily=fetch_day(sym,day,'D')
            if not persist_verified_daily(ref,daily):raise ValueError('daily_reference_mismatch')
            result['daily_added']+=1
            status='daily_gap_saved'
        except (PermissionError,RuntimeError,ValueError,KeyError,TypeError,ArithmeticError,OSError) as e:
            status=str(e) if re_safe(str(e)) else type(e).__name__
        result['outcomes'].append({'symbol':sym,'date':day,'status':status})
        if status in ('authorization_required','rate_limit','upstream_429','upstream_403','upstream_503','upstream_502'):break
        with s.connect() as c:
            c.execute('INSERT OR REPLACE INTO research_daily_gap_audit VALUES(?,?,?,?)',(sym,day,status,s.now()))
    return result

def fetch_day(sym,day,tf):
    if not enabled():raise PermissionError('authorization_required')
    with s.connect() as c:
        if not s.market_quota(c,-1):raise RuntimeError('rate_limit')
    url=s.market_request('/api/market/candles/'+sym,'from='+day+'&to='+day+'&timeframe='+tf)
    code,data=s.market_fetch(url)
    if code!=200:raise RuntimeError('upstream_'+str(code))
    groups,_=s.validate_market_rows(data,sym,tf,[day])
    return groups[day]
# Official TWSE reports: date, code, and named columns must match; never infer limits.
DAILY_URL='https://www.twse.com.tw/rwd/zh/afterTrading/STOCK_DAY'
LIMIT_URL='https://www.twse.com.tw/rwd/zh/variation/TWT84U'
LIMIT_FALLBACK='https://www.twse.com.tw/exchangeReport/TWT84U'
def official_json(url,params):
    req=urllib.request.Request(url+'?'+urllib.parse.urlencode(params),headers={'Accept':'application/json','User-Agent':'StockTraining/0.26'})
    # Reuse no-redirect opener; official hosts only.
    with s.MARKET_OPENER.open(req,timeout=15) as r:
        raw=r.read(8*1024*1024+1)
        if len(raw)>8*1024*1024:raise ValueError('official_response_size')
        data=json.loads(raw)
    if not isinstance(data,dict) or data.get('stat')!='OK':raise ValueError('official_report_unavailable')
    return data
def dec(value):
    d=Decimal(str(value).replace(',','').strip())
    if not d.is_finite():raise ValueError('official_numeric')
    return d
def report_date_matches(data,day):
    d=dt.date.fromisoformat(day);roc=d.year-1911
    # Accept explicit exact date or exact ROC date in report title; not month-only.
    explicit=str(data.get('date','')).strip()
    if explicit:
        return explicit in (day,d.strftime('%Y%m%d'),f'{roc}/{d.month:02}/{d.day:02}',f'{roc}.{d.month:02}.{d.day:02}')
    title=str(data.get('title',''))
    return bool(re.search(r'(?<!\d)'+str(roc)+r'年0?'+str(d.month)+r'月0?'+str(d.day)+r'日',title))
def named_rows(data,required):
    tables=[data]+[x for x in data.get('tables',[]) if isinstance(x,dict)]
    for t in tables:
        fields=t.get('fields');rows=t.get('data')
        if not isinstance(fields,list) or not isinstance(rows,list):continue
        names=[str(x).strip() for x in fields]
        if all(x in names for x in required):
            return [dict(zip(names,r)) for r in rows if isinstance(r,list) and len(r)==len(names)]
    raise ValueError('official_schema')
def parse_daily_reference(sym,day,daily):
    d=dt.date.fromisoformat(day);roc=f'{d.year-1911}/{d.month:02}/{d.day:02}'
    if not re.search(r'(?<![0-9A-Z])'+re.escape(sym)+r'(?![0-9A-Z])',str(daily.get('title',''))):raise ValueError('official_daily_symbol_mismatch')
    dr=[r for r in named_rows(daily,['日期','成交股數','開盤價','最高價','最低價','收盤價']) if str(r['日期']).strip()==roc]
    if len(dr)!=1:raise ValueError('official_row_missing')
    r=dr[0];vol=dec(r['成交股數'])
    if vol<=0 or vol!=int(vol):raise ValueError('official_volume')
    out=dict(symbol=sym,date=day,open=str(dec(r['開盤價'])),high=str(dec(r['最高價'])),low=str(dec(r['最低價'])),close=str(dec(r['收盤價'])),volume_shares=str(int(vol)),daily_source=DAILY_URL)
    o,h,lo,c=prices(out)
    if not 0<lo<=min(o,c)<=max(o,c)<=h:raise ValueError('official_ohlc')
    return out
def official_daily_reference(sym,day):
    return parse_daily_reference(sym,day,official_json(DAILY_URL,{'date':day.replace('-',''),'stockNo':sym,'response':'json'}))

def parse_reference(sym,day,daily,limits,limit_url=LIMIT_URL):
    d=dt.date.fromisoformat(day);roc=f'{d.year-1911}/{d.month:02}/{d.day:02}'
    if not report_date_matches(limits,day):raise ValueError('official_limit_date_mismatch')
    # STOCK_DAY is one symbol per monthly report; require code in its title.
    if not re.search(r'(?<![0-9A-Z])'+re.escape(sym)+r'(?![0-9A-Z])',str(daily.get('title',''))):raise ValueError('official_daily_symbol_mismatch')
    dr=[r for r in named_rows(daily,['日期','成交股數','開盤價','最高價','最低價','收盤價']) if str(r['日期']).strip()==roc]
    try:
        lrows=named_rows(limits,['證券代號','本日漲停價','本日跌停價'])
    except ValueError:
        # Official grouped header can label only "漲停價"/"跌停價".
        # Require both labels exactly once to prevent ambiguous column mapping.
        lrows=[]
        for table in [limits]+[x for x in limits.get('tables',[]) if isinstance(x,dict)]:
            f=table.get('fields');rr=table.get('data')
            if not isinstance(f,list) or not isinstance(rr,list):continue
            f=[str(x).strip() for x in f]
            if not all(f.count(k)==1 for k in ('證券代號','漲停價','跌停價')):continue
            i,j,k=[f.index(k) for k in ('證券代號','漲停價','跌停價')]
            lrows=[{'證券代號':r[i],'本日漲停價':r[j],'本日跌停價':r[k]} for r in rr if isinstance(r,list) and len(r)==len(f)]
            break
        if not lrows:raise ValueError('official_limit_schema')
    lr=[r for r in lrows if str(r['證券代號']).strip()==sym]
    if len(dr)!=1 or len(lr)!=1:raise ValueError('official_row_missing')
    r=dr[0];l=lr[0];up=dec(l['本日漲停價']);down=dec(l['本日跌停價'])
    if not up>down>0:raise ValueError('official_limit_invalid')
    vol=dec(r['成交股數'])
    if vol<=0 or vol!=int(vol):raise ValueError('official_volume')
    out=dict(symbol=sym,date=day,open=str(dec(r['開盤價'])),high=str(dec(r['最高價'])),low=str(dec(r['最低價'])),close=str(dec(r['收盤價'])),volume_shares=str(int(vol)),daily_source=DAILY_URL,limit_status='limited',limit_up=str(up),limit_down=str(down),limit_source=limit_url)
    o,h,lo,c=prices(out)
    if not 0<lo<=min(o,c)<=max(o,c)<=h:raise ValueError('official_ohlc')
    return out
def official_reference(sym,day):
    date=day.replace('-','')
    daily=official_json(DAILY_URL,{'date':date,'stockNo':sym,'response':'json'})
    last=None
    for url in (LIMIT_URL,LIMIT_FALLBACK):
        try:
            limits=official_json(url,{'date':date,'selectType':'ALLBUT0999','response':'json'})
            return parse_reference(sym,day,daily,limits,url)
        except Exception as e:
            last=e
            # Diagnostic only; do not log payloads, request headers or credentials.
            code=getattr(e,'code',None)
            reason=str(e) if isinstance(e,ValueError) and re_safe(str(e)) else type(e).__name__
            print('OFFICIAL_LIMIT_DIAGNOSTIC '+json.dumps({'symbol':sym,'date':day,'endpoint':url,'reason':reason,'http_status':code if isinstance(code,int) else None}),flush=True)
    raise ValueError('official_limit_unavailable') from last
def ranked_candidates(yesterday,counts,existing,tried,days=730):
    # Exhaust eligible core pairs before considering listed fallback candidates.
    # An official-reference failure does not authorize bypassing the source.
    for pool in (s.CORE,s.RANKED_FALLBACK-s.CORE):
        for offset in range(days):
            day=yesterday-dt.timedelta(days=offset)
            if not candidate_market_day(day):continue
            for sym in sorted(pool,key=lambda x:(counts.get(x,0),x)):
                key=(sym,day.isoformat())
                if candidate_market_day(day,sym) and counts.get(sym,0)<50 and key not in existing and key not in tried:yield key

def run_auto_batch(max_days=2):
    if not enabled():return {'status':'authorization_required','added':0}
    with s.connect() as c:
        c.execute('CREATE TABLE IF NOT EXISTS ranked_reference_audit(symbol TEXT,day TEXT,status TEXT,checked INTEGER,PRIMARY KEY(symbol,day))')
        counts={sym:c.execute('SELECT COUNT(*) FROM questions WHERE symbol=?',(sym,)).fetchone()[0] for sym in s.ranked_symbols()}
        existing={(r['symbol'],r['day']) for r in c.execute('SELECT symbol,day FROM questions')}
        tried={(r['symbol'],r['day']) for r in c.execute('SELECT symbol,day FROM ranked_reference_audit WHERE checked>?',(s.now()-86400,))}
    refs=[];outcomes=[];attempts=0
    yesterday=dt.datetime.now(s.TZ).date()-dt.timedelta(days=1)
    if len(existing)>=s.RANKED_TARGET:return {'status':'target_reached','added':0}
    for key in ranked_candidates(yesterday,counts,existing,tried):
        if attempts>=max_days:break
        sym,day=key
        if attempts:time.sleep(3)
        attempts+=1
        try:
            ref=official_reference(*key);refs.append(ref);status='reference_ready'
        except Exception as e:status=str(e) if re_safe(str(e)) else type(e).__name__
        with s.connect() as c:c.execute('INSERT OR REPLACE INTO ranked_reference_audit VALUES(?,?,?,?)',(*key,status,s.now()))
        outcomes.append({'symbol':sym,'date':day,'status':status})
    if not refs:return {'status':'official_reference_unavailable','added':0,'reference_outcomes':outcomes}
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',newline='',suffix='.csv') as tmp:
        w=csv.DictWriter(tmp,fieldnames=REFERENCE);w.writeheader();w.writerows(refs);tmp.flush()
        result=run_batch(tmp.name,max_days)
    result['reference_outcomes']=outcomes
    return result
def run_batch(path=MANIFEST,max_days=2):
    if not enabled():return {'status':'authorization_required','added':0}
    if not Path(path).is_file():
        if path==MANIFEST and os.environ.get('TRAINING_AUTO_OFFICIAL_REFERENCE')=='1':return run_auto_batch(max_days)
        return {'status':'official_reference_manifest_missing','added':0}
    with open(path,encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        if not set(REFERENCE)<=set(reader.fieldnames or []):raise ValueError('reference_schema')
        refs=list(islice(reader,10001))
    if len(refs)>10000:raise ValueError('reference_too_large')
    with s.connect() as c:
        existing={(r['symbol'],r['day']) for r in c.execute('SELECT symbol,day FROM questions')}
        counts={sym:sum(k[0]==sym for k in existing) for sym in s.ranked_symbols()}
        # Persist outcomes only, never raw unverified market rows.
        c.execute('CREATE TABLE IF NOT EXISTS ranked_ingest_audit(symbol TEXT,day TEXT,status TEXT,checked INTEGER,PRIMARY KEY(symbol,day))')
        recent={ (r['symbol'],r['day']) for r in c.execute("SELECT symbol,day FROM ranked_ingest_audit WHERE checked>? OR status='excluded_limit'",(s.now()-86400,))}
    result={'status':'ok','added':0,'attempted':0,'outcomes':[]}
    seen=set()
    for ref in sorted(refs,key=lambda r:(r['symbol'] not in s.CORE,counts.get(r['symbol'],999),r['symbol'],r['date']),reverse=False):
        sym,day=ref['symbol'],ref['date'];key=(sym,day)
        if key in existing or key in recent or key in seen or counts.get(sym,50)>=50:continue
        if result['attempted']>=max_days or len(existing)+result['added']>=s.RANKED_TARGET:break
        seen.add(key);result['attempted']+=1;status='error'
        try:
            if sym not in s.ranked_symbols() or not s.safe_source(ref['daily_source']):raise ValueError('reference')
            d=dt.date.fromisoformat(day)
            if d.weekday()>=5 or d>=dt.datetime.now(s.TZ).date():raise ValueError('reference_date')
            s.price_limit_metadata(ref)
            one=fetch_day(sym,day,'1');five=fetch_day(sym,day,'5');daily=fetch_day(sym,day,'D')
            persist_verified_daily(ref,daily)
            if len(daily)!=1 or s.market_quality(one,'1')!='grid_complete_structural' or s.market_quality(five,'5')!='grid_complete_structural':
                print('RANKED_GAP_DIAGNOSTIC '+json.dumps({'symbol':sym,'date':day,'one':minute_gap_diagnostic(one,'1'),'five':minute_gap_diagnostic(five,'5'),'daily_rows':len(daily),'bucket_evidence':sparse_bucket_evidence(one,five)},ensure_ascii=False),flush=True)
                if persist_sparse_research(ref,one,five,daily):
                    print('RESEARCH_SPARSE_SAVED '+json.dumps({'symbol':sym,'date':day,'observed_minutes':len(one),'missing_minutes':len(s.GRID1)-len(one),'ranked_eligible':False}),flush=True)
            rows=convert_day(ref,one,five,daily)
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
def batch_delay(result):
    # Two days per batch = at most six Fugle calls; retain existing 8/min
    # worker and 24/min global quotas. Delay begins after the batch finishes.
    status=result.get('status')
    if status in ('authorization_required','official_reference_manifest_missing','target_reached'):return 3600
    if status=='official_reference_unavailable':return 300
    outcomes=[x.get('status') for x in result.get('outcomes',[])]
    if any(x in ('authorization_required','upstream_403') for x in outcomes):return 3600
    if any(x in ('rate_limit','upstream_429','upstream_503','upstream_502') for x in outcomes):return 300
    if result.get('attempted',0)==0:return 300
    return 60
def private_csv(path,fields,rows):
    # Same-directory temporary file, restrictive permissions, atomic replacement.
    # Never place licensed data in GitHub, logs, or public HTTP routes.
    path=Path(path);tmp=None;count=0
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8-sig',newline='',dir=path.parent,delete=False) as f:
            tmp=f.name
            w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
            for row in rows:w.writerow(row);count+=1
            f.flush();os.fsync(f.fileno())
        os.replace(tmp,path);tmp=None
        return count
    finally:
        if tmp is not None:os.unlink(tmp)

def export_verified_history():
    if not enabled():raise PermissionError('authorization_required')
    folder=Path(s.DB).resolve().parent/'verified_history'
    folder.mkdir(mode=0o700,exist_ok=True);folder.chmod(0o700)
    stamp=lambda n:dt.datetime.fromtimestamp(n,s.TZ).isoformat()
    daily_fields=['symbol','date','open','high','low','close','volume_shares','official_source','fugle_source','verified_at','quality']
    minute_fields=FIELDS+['timezone','verified_at']
    with s.connect() as c:
        c.execute('BEGIN')
        has_daily=c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='research_verified_daily'").fetchone()
        daily=(dict(symbol=r['symbol'],date=r['day'],open=r['open'],high=r['high'],low=r['low'],close=r['close'],volume_shares=r['volume_shares'],official_source=r['official_source'],fugle_source=r['fugle_source'],verified_at=stamp(r['checked']),quality=r['quality']) for r in c.execute('SELECT * FROM research_verified_daily ORDER BY symbol,day')) if has_daily else iter(())
        daily_n=private_csv(folder/'research_verified_daily.csv',daily_fields,daily)
        def minutes():
            for q in c.execute('SELECT q.*,l.limit_status,l.upper_price,l.lower_price,l.limit_source,l.checked FROM questions q JOIN question_limit_checks l ON l.question_id=q.id ORDER BY q.symbol,q.day'):
                for m,o,h,lo,cl,v in json.loads(q['bars']):
                    yield dict(symbol=q['symbol'],date=q['day'],time=f'{m//60:02}:{m%60:02}',open=o,high=h,low=lo,close=cl,volume_shares=v,quality='verified',source=q['source'],limit_status=q['limit_status'],limit_up=q['upper_price'] or '',limit_down=q['lower_price'] or '',limit_source=q['limit_source'],timezone='Asia/Taipei',verified_at=stamp(q['checked']))
        minute_n=private_csv(folder/'ranked_verified_1m_close_stamped.csv',minute_fields,minutes())
        has_sparse=c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='research_sparse_minutes'").fetchone()
        sparse_fields=['symbol','date','time','open','high','low','close','volume_shares','quality','source','official_source','timezone','verified_at']
        def sparse_rows(tf):
            if not has_sparse:return
            for q in c.execute('SELECT * FROM research_sparse_minutes ORDER BY symbol,day'):
                for r in s.unpack_rows(q[tf]):
                    yield dict(symbol=q['symbol'],date=q['day'],time=dt.datetime.fromisoformat(r['date']).strftime('%H:%M'),open=r['open'],high=r['high'],low=r['low'],close=r['close'],volume_shares=r['volume']*1000,quality='sparse_bucket_matched_not_ranked',source=q['source'],official_source=q['official_source'],timezone='Asia/Taipei',verified_at=stamp(q['checked']))
        sparse_n=private_csv(folder/'research_sparse_1m_start_stamped.csv',sparse_fields,sparse_rows('one'))
        sparse_five_n=private_csv(folder/'research_sparse_5m_start_stamped.csv',sparse_fields,sparse_rows('five'))
        def sparse_gaps():
            if not has_sparse:return
            for q in c.execute('SELECT symbol,day,missing,source,checked FROM research_sparse_minutes ORDER BY symbol,day'):
                for t in json.loads(q['missing']):
                    yield dict(symbol=q['symbol'],date=q['day'],time=t,quality='no_trade_evidence_not_confirmed',source=q['source'],verified_at=stamp(q['checked']))
        sparse_missing=private_csv(folder/'research_sparse_missing_minutes.csv',['symbol','date','time','quality','source','verified_at'],sparse_gaps())
        sparse_days=c.execute('SELECT COUNT(*) FROM research_sparse_minutes').fetchone()[0] if has_sparse else 0
        has_complete=c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='research_complete_minutes'").fetchone()
        def complete_rows(tf):
            if not has_complete:return
            for q in c.execute('SELECT * FROM research_complete_minutes ORDER BY symbol,day'):
                for r in s.unpack_rows(q[tf]):
                    yield dict(symbol=q['symbol'],date=q['day'],time=dt.datetime.fromisoformat(r['date']).strftime('%H:%M'),open=r['open'],high=r['high'],low=r['low'],close=r['close'],volume_shares=r['volume']*1000,quality='grid_complete_cross_verified_research',source=q['source'],official_source=q['official_source'],timezone='Asia/Taipei',verified_at=stamp(q['checked']))
        complete_one_n=private_csv(folder/'research_complete_1m_start_stamped.csv',sparse_fields,complete_rows('one'))
        complete_five_n=private_csv(folder/'research_complete_5m_start_stamped.csv',sparse_fields,complete_rows('five'))
        complete_days=c.execute('SELECT COUNT(*) FROM research_complete_minutes').fetchone()[0] if has_complete else 0
        full_keys={(r['symbol'],r['day']) for r in c.execute('SELECT q.symbol,q.day FROM questions q JOIN question_limit_checks l ON l.question_id=q.id'+(' UNION SELECT symbol,day FROM research_complete_minutes' if has_complete else ''))}
        recent_window=set(recent_research_candidates())
        recent_windows={sym:set(recent_research_candidates(symbol=sym)) for sym in s.CORE}
        recent_complete={sym:sum(k[0]==sym and k[1] in recent_windows[sym] for k in full_keys) for sym in sorted(s.CORE)}
        recent_daily={sym:0 for sym in sorted(s.CORE)}
        union_query="SELECT symbol,COUNT(*) n FROM (SELECT q.symbol,q.day FROM questions q JOIN question_limit_checks l ON l.question_id=q.id"+(" UNION SELECT symbol,day FROM research_verified_daily" if has_daily else "")+") GROUP BY symbol"
        union={r['symbol']:r['n'] for r in c.execute(union_query)}
        daily_keys={(r['symbol'],r['day']) for r in c.execute('SELECT q.symbol,q.day FROM questions q JOIN question_limit_checks l ON l.question_id=q.id'+(' UNION SELECT symbol,day FROM research_verified_daily' if has_daily else ''))}
        recent_daily={sym:sum(k[0]==sym and k[1] in recent_windows[sym] for k in daily_keys) for sym in sorted(s.CORE)}
    return {'daily_rows':daily_n,'minute_rows':minute_n,'distinct_daily_evidence_by_symbol':union,'distinct_daily_evidence_total':sum(union.values()),'minute_timestamp':'close_stamped','sparse_research_days':sparse_days,'sparse_observed_1m_rows':sparse_n,'sparse_observed_5m_rows':sparse_five_n,'sparse_missing_minutes':sparse_missing,'sparse_timestamp':'start_stamped','research_complete_days':complete_days,'research_complete_1m_rows':complete_one_n,'research_complete_5m_rows':complete_five_n,'research_complete_timestamp':'start_stamped','all_distinct_complete_days':len(full_keys),'core_distinct_complete_days':sum(k[0] in s.CORE for k in full_keys),'recent_candidate_complete_by_symbol':recent_complete,'recent_candidate_daily_by_symbol':recent_daily,'recent_candidate_dates':len(recent_window),'private_storage':True}

def worker():
    last_export=None
    cycle=0
    while True:
        delay=300
        try:
            with s.connect() as c:
                total,screened,_=s.ranked_counts(c)
            # One shared worker/quota: three ranked batches then one independent
            # research batch. After the ranked target, research continues.
            research_turn=total>=s.RANKED_TARGET or cycle%4==3
            cycle+=1
            if research_turn and total>=s.RANKED_TARGET and cycle%4==1:
                result=run_daily_gap_batch()
                if result['attempted'] or result['status']!='ok':
                    result['mode']='daily_gap'
                else:
                    result=run_research_batch();result['mode']='research'
            else:
                result=run_research_batch() if research_turn else run_batch()
                result['mode']='research' if research_turn else 'ranked'
            with s.connect() as c:
                total,screened,_=s.ranked_counts(c)
                counts={r['symbol']:r['n'] for r in c.execute('SELECT symbol,COUNT(*) n FROM questions GROUP BY symbol')}
                research={r['symbol']:r['n'] for r in c.execute('SELECT symbol,COUNT(*) n FROM research_verified_daily GROUP BY symbol')} if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='research_verified_daily'").fetchone() else {}
                sparse=c.execute('SELECT COUNT(*) FROM research_sparse_minutes').fetchone()[0] if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='research_sparse_minutes'").fetchone() else 0
                complete=c.execute('SELECT COUNT(*) FROM research_complete_minutes').fetchone()[0] if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='research_complete_minutes'").fetchone() else 0
            result['research_daily_by_symbol']={sym:research.get(sym,0) for sym in sorted(s.CORE)}
            result['research_daily_total']=sum(research.values())
            result['research_sparse_days']=sparse
            result['research_complete_days']=complete
            delay=batch_delay(result)
            result.update(total=total,screened=screened,target=s.RANKED_TARGET,by_symbol={sym:counts.get(sym,0) for sym in sorted(s.CORE)},fallback_by_symbol={sym:counts.get(sym,0) for sym in sorted(s.RANKED_FALLBACK-s.CORE)},next_delay_seconds=delay)
            print('RANKED_BATCH '+json.dumps(result,ensure_ascii=False),flush=True)
            signature=(total,result['research_daily_total'],sparse,complete)
            if enabled() and signature!=last_export:
                try:
                    exported=export_verified_history()
                    print('VERIFIED_HISTORY_EXPORT '+json.dumps(exported,ensure_ascii=False),flush=True)
                    last_export=signature
                except Exception as e:print('VERIFIED_HISTORY_EXPORT_ERROR '+type(e).__name__,flush=True)
        except Exception as e:print('RANKED_BATCH_ERROR '+type(e).__name__,flush=True)
        time.sleep(delay)

if __name__=='__main__':
    s.init();print(json.dumps(run_batch(),ensure_ascii=False))
