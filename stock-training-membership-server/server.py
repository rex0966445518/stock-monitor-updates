#!/usr/bin/env python3
"""V0.22 membership preview; private SQLite, server-ranked practice."""
import argparse,calendar,csv,datetime as dt,hashlib,hmac,html,json,os,re,secrets,sqlite3,time
from decimal import Decimal,ROUND_HALF_UP
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import parse_qs,urlsplit
from zoneinfo import ZoneInfo
import urllib.request, urllib.error
import math, threading, zlib, shutil
from urllib.parse import urlencode
DB=os.environ.get('TRAINING_DB','training.sqlite3')
TZ=ZoneInfo('Asia/Taipei'); MONTHS=(1,3,6,12); MIN_TRADES=20; RANKED_TARGET=500
CORE={'2454','3661','3711','2408','2449','2327','6770','00631L','2886','2880'}
# Additional listed electronic / AI candidates; never change the independent core research cohort.
RANKED_FALLBACK={'2330','2317','2303','2308','2382','3037'}
def ranked_symbols():return CORE | RANKED_FALLBACK
def now():return int(time.time())
def expiry(base,months):
    d=dt.datetime.fromtimestamp(base,TZ);m=d.month-1+months;y=d.year+m//12;m=m%12+1
    return int(d.replace(year=y,month=m,day=min(d.day,calendar.monthrange(y,m)[1])).timestamp())
def fmt(t):return dt.datetime.fromtimestamp(t,TZ).strftime('%Y/%m/%d %H:%M') if t else '—'
def hashpw(p,s=None):
    s=s or secrets.token_hex(16);return s+':'+hashlib.scrypt(p.encode(),salt=bytes.fromhex(s),n=16384,r=8,p=1).hex()
def verify(p,x):
    try:return hmac.compare_digest(hashpw(p,x.split(':')[0]),x)
    except (ValueError,TypeError):return False
def tokenhash(t):return hashlib.sha256(t.encode()).hexdigest()
class ClosingConnection(sqlite3.Connection):
    def __exit__(self,*args):
        try:return super().__exit__(*args)
        finally:self.close()
def connect():
    c=sqlite3.connect(DB,timeout=10,factory=ClosingConnection);c.row_factory=sqlite3.Row;c.execute('PRAGMA foreign_keys=ON');return c
def init():
    with connect() as c:
        c.executescript('''PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, account TEXT UNIQUE NOT NULL, nickname TEXT NOT NULL, pw TEXT NOT NULL, role TEXT NOT NULL, expires INTEGER NOT NULL, active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id),csrf TEXT NOT NULL,expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,actor INTEGER,action TEXT,target INTEGER,at INTEGER);
CREATE TABLE IF NOT EXISTS questions(id INTEGER PRIMARY KEY,symbol TEXT,day TEXT,bars TEXT,source TEXT,UNIQUE(symbol,day));
CREATE TABLE IF NOT EXISTS question_limit_checks(question_id INTEGER PRIMARY KEY REFERENCES questions(id),limit_status TEXT NOT NULL,upper_price TEXT,lower_price TEXT,limit_source TEXT NOT NULL,minutes INTEGER NOT NULL,upper_minutes INTEGER NOT NULL,lower_minutes INTEGER NOT NULL,checked INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS attempts(id INTEGER PRIMARY KEY,user_id INTEGER REFERENCES users(id),question_id INTEGER REFERENCES questions(id),idx INTEGER NOT NULL,side TEXT,entry INTEGER,exit INTEGER,net INTEGER,done INTEGER NOT NULL DEFAULT 0,created INTEGER,finished INTEGER,UNIQUE(user_id,question_id));
CREATE TABLE IF NOT EXISTS login_limits(ip TEXT PRIMARY KEY,n INTEGER,until INTEGER);
CREATE TABLE IF NOT EXISTS market_limits(scope TEXT PRIMARY KEY,n INTEGER,until INTEGER);
CREATE TABLE IF NOT EXISTS market_personal_owner(singleton INTEGER PRIMARY KEY CHECK(singleton=1),user_id INTEGER NOT NULL REFERENCES users(id),updated INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS market_day_cache(symbol TEXT NOT NULL,day TEXT NOT NULL,tf TEXT NOT NULL,body BLOB NOT NULL,meta TEXT NOT NULL,quality TEXT NOT NULL,source TEXT NOT NULL,fetched INTEGER NOT NULL,retry_at INTEGER NOT NULL,PRIMARY KEY(symbol,day,tf));
''')
        if 'must_change' not in {r['name'] for r in c.execute('PRAGMA table_info(users)')}:
            c.execute('ALTER TABLE users ADD COLUMN must_change INTEGER NOT NULL DEFAULT 0')

def market_ready():
    # Explicit operator confirmation of provider permission for member delivery AND local storage/export.
    return os.environ.get('FUGLE_MEMBER_DATA_AUTHORIZED')=='1' and bool(os.environ.get('FUGLE_API_KEY'))
def market_mode(c,u):
    if not usable(u) or u['role']!='member':return 'none'
    if market_ready():return 'shared'
    if not os.environ.get('FUGLE_API_KEY'):return 'none'
    r=c.execute('SELECT user_id FROM market_personal_owner WHERE singleton=1').fetchone()
    return 'personal' if r and r['user_id']==u['id'] else 'none'
def select_personal_owner(c,admin,p):
    if admin['role']!='admin' or len(p.get('admin_password',''))>128 or not verify(p.get('admin_password',''),admin['pw']):raise ValueError('管理員密碼錯誤')
    account=p.get('owner_account','').strip()
    if not account:
        c.execute('DELETE FROM market_personal_owner WHERE singleton=1')
        return
    if p.get('owner_confirm')!='yes' or not phone_account(account):raise ValueError('請確認是本人富果帳號')
    u=c.execute("SELECT * FROM users WHERE account=? AND role='member'",(account,)).fetchone()
    if not usable(u):raise ValueError('本人會員須有效且已修改初始密碼')
    c.execute('INSERT INTO market_personal_owner VALUES(1,?,?) ON CONFLICT(singleton) DO UPDATE SET user_id=excluded.user_id,updated=excluded.updated',(u['id'],now()))
    c.execute('INSERT INTO audit(actor,action,target,at) VALUES(?,?,?,?)',(admin['id'],'select_personal_market_owner',u['id'],now()))
def personal_market(url,uid):
    # Personal-use access only. No shared cache access, no raw server storage.
    with connect() as c:
        u=c.execute('SELECT * FROM users WHERE id=?',(uid,)).fetchone()
        if market_mode(c,u)!='personal':return 403,{'error':'personal_access_denied'}
        if not market_quota(c,uid,personal=True):return 429,{'error':'rate_limit'}
    code,data=market_fetch(url)
    if code==200 and '/historical/candles/' in urlsplit(url).path:
        p=urlsplit(url);q=parse_qs(p.query);sym=p.path.rsplit('/',1)[-1];tf=q['timeframe'][0]
        days=market_days(dt.date.fromisoformat(q['from'][0]),dt.date.fromisoformat(q['to'][0]))
        try:groups,meta=validate_market_rows(data,sym,tf,days)
        except (ValueError,KeyError,TypeError,OverflowError):return 502,{'error':'invalid_market_rows'}
        data={**meta,'symbol':sym,'timeframe':tf,'sort':'asc','data':[r for day in days for r in groups[day]],'cache':{'hit_days':0,'derived_days':0,'upstream_requests':1,'quality_by_day':{day:market_quality(groups[day],tf) for day in days}}}
    return code,data
class MarketNoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
MARKET_OPENER=urllib.request.build_opener(MarketNoRedirect())
# Radar uses the same explicitly selected personal owner and shared quota.
# It does not enable member redistribution or persist intraday payloads on the server.
def radar_owner_ready(c,u):
    if not usable(u) or u['role']!='member' or not os.environ.get('FUGLE_API_KEY'):return False
    owner=c.execute('SELECT user_id FROM market_personal_owner WHERE singleton=1').fetchone()
    return bool(owner and owner['user_id']==u['id'])
def radar_request(path,query):
    m=re.fullmatch(r'/api/radar/(quote|candles)/([0-9]{4})',path)
    if not m or query:raise ValueError('radar route')
    kind,symbol=m.groups()
    return 'https://api.fugle.tw/marketdata/v1.0/stock/intraday/'+kind+'/'+symbol+('?timeframe=1&sort=asc' if kind=='candles' else '')
def radar_fetch(url):
    # Exact route constructed above; never expose credentials, upstream headers or errors.
    try:
        req=urllib.request.Request(url,headers={'X-API-KEY':os.environ['FUGLE_API_KEY'],'Accept':'application/json'})
        with MARKET_OPENER.open(req,timeout=12) as r:
            body=r.read(1000001)
            if len(body)>1000000:return 502,{'error':'response_too_large'}
            data=json.loads(body)
            if not isinstance(data,dict):return 502,{'error':'invalid_upstream'}
            fields=('symbol','name','type','exchange','market','date','timeframe','sort','data','lastTrade','total','avgPrice','openPrice','previousClose','highPrice','lowPrice','lastUpdated','isTrial','isClose','isDelayedOpen','isDelayedClose','isLimitUpHalt','isLimitDownHalt','tradingHalt')
            return 200,{k:data[k] for k in fields if k in data}
    except urllib.error.HTTPError as ex:
        return (429 if ex.code==429 else 404 if ex.code==404 else 403 if ex.code in (401,403) else 502),{'error':'radar_upstream'}
    except Exception:return 503,{'error':'radar_unavailable'}

def market_request(path,query):
    m=re.fullmatch(r'/api/market/(candles|ticker)/([0-9A-Z]{4,8})',path)
    if not m:raise ValueError('route')
    kind,symbol=m.groups()
    if kind=='ticker':
        if query:raise ValueError('query')
        return 'https://api.fugle.tw/marketdata/v1.0/stock/intraday/ticker/'+symbol
    q=parse_qs(query,max_num_fields=8,strict_parsing=True)
    if set(q)-{'from','to','timeframe','sort','fields','adjusted'} or any(len(v)!=1 for v in q.values()):raise ValueError('query')
    a,b=[dt.date.fromisoformat(q[k][0]) for k in ('from','to')]
    tf=q['timeframe'][0]
    if tf not in ('D','1','5') or q.get('sort',['asc'])[0]!='asc':raise ValueError('timeframe')
    max_days=199 if tf=='D' else 20
    if not dt.timedelta(0)<=b-a<=dt.timedelta(days=max_days) or b>=dt.datetime.now(TZ).date():raise ValueError('range')
    fields='open,high,low,close,volume'+(',turnover,average' if tf=='D' else '')
    args={'from':a.isoformat(),'to':b.isoformat(),'timeframe':tf,'sort':'asc','fields':fields}
    if tf=='D':args['adjusted']='false'
    return 'https://api.fugle.tw/marketdata/v1.0/stock/historical/candles/'+symbol+'?'+urlencode(args)
def market_quota(c,uid,personal=False):
    # Sliding window per scope via fixed one-minute cooldown from first request;
    # conservative cap per member and account, not the provider's actual full entitlement.
    c.execute('BEGIN IMMEDIATE');stamp=now()
    for scope,cap in [('global',24),('member:'+str(uid),12 if personal else 8)]:
        r=c.execute('SELECT * FROM market_limits WHERE scope=?',(scope,)).fetchone()
        if r and r['until']>stamp and r['n']>=cap:c.rollback();return False
        c.execute('INSERT INTO market_limits VALUES(?,?,?) ON CONFLICT(scope) DO UPDATE SET n=excluded.n,until=excluded.until',(scope,r['n']+1 if r and r['until']>stamp else 1,r['until'] if r and r['until']>stamp else stamp+60))
    c.commit();return True
def market_fetch(url):
    try:
        req=urllib.request.Request(url,headers={'X-API-KEY':os.environ['FUGLE_API_KEY'],'Accept':'application/json'})
        with MARKET_OPENER.open(req,timeout=20) as r:
            body=r.read(8*1024*1024+1)
            if len(body)>8*1024*1024:return 502,{'error':'response_too_large'}
            data=json.loads(body)
            if not isinstance(data,dict):return 502,{'error':'invalid_upstream'}
            # allowlist returned metadata; do not return upstream headers or error bodies
            return 200,{k:data[k] for k in ('symbol','name','type','exchange','market','timeframe','sort','data') if k in data}
    except urllib.error.HTTPError as e:
        return (429 if e.code==429 else 404 if e.code==404 else 403 if e.code in (401,403) else 502),{'error':'market_upstream'}
    except Exception:return 503,{'error':'market_unavailable'}


# One Railway replica, bounded striped locks, SQLite persistent per-symbol/day/period.
# This is a cache, not certification for ranked questions.
CACHE_LOCKS=[threading.Lock() for _ in range(64)]
CACHE_MAX_BYTES=200*1024*1024
CACHE_MIN_FREE=100*1024*1024
GRID1=set(range(540,805))|{810}
GRID5=set(range(540,805,5))|{810}
def market_days(a,b):
    return [(a+dt.timedelta(days=i)).isoformat() for i in range((b-a).days+1)]
def contiguous_missing(days):
    runs=[]
    for day in days:
        if not runs or dt.date.fromisoformat(day)-dt.date.fromisoformat(runs[-1][-1])!=dt.timedelta(days=1):runs.append([day])
        else:runs[-1].append(day)
    return runs
def validate_market_rows(data,symbol,tf,days):
    if not isinstance(data,dict) or data.get('symbol')!=symbol or str(data.get('timeframe'))!=tf or not isinstance(data.get('data'),list):raise ValueError('schema')
    groups={d:[] for d in days}; seen=set()
    for row in data['data']:
        if not isinstance(row,dict):raise ValueError('row')
        stamp=row['date']
        if not isinstance(stamp,str):raise ValueError('date')
        if tf=='D':
            day=dt.date.fromisoformat(stamp).isoformat()
            if stamp!=day:raise ValueError('daily date')
        else:
            x=dt.datetime.fromisoformat(stamp)
            if x.utcoffset()!=dt.timedelta(hours=8) or x.second or x.microsecond:raise ValueError('minute timezone')
            day=x.date().isoformat()
            if x.hour*60+x.minute not in (GRID1 if tf=='1' else GRID5):raise ValueError('session')
            stamp=x.isoformat()
        if day not in groups or stamp in seen:raise ValueError('date or duplicate')
        seen.add(stamp)
        o,h,l,c,v=(row[k] for k in ('open','high','low','close','volume'))
        if not all(type(y) in (float,int) and math.isfinite(y) for y in (o,h,l,c,v)) or not 0<l<=min(o,c)<=max(o,c)<=h or v<0 or v!=int(v) or (tf!='D' and v<=0):raise ValueError('OHLCV')
        out={'date':stamp,'open':o,'high':h,'low':l,'close':c,'volume':int(v)}
        for k in ('average','turnover'):
            y=row.get(k)
            if type(y) in (float,int) and math.isfinite(y) and y>=0:out[k]=y
        groups[day].append(out)
    for rows in groups.values():rows.sort(key=lambda r:r['date'])
    meta={k:data[k] for k in ('name','type','exchange','market') if isinstance(data.get(k),str) and len(data[k])<256}
    return groups,meta
def market_quality(rows,tf):
    if not rows:return 'empty_unconfirmed'
    if tf=='D':return 'daily_structural'
    times={dt.datetime.fromisoformat(r['date']).hour*60+dt.datetime.fromisoformat(r['date']).minute for r in rows}
    return 'grid_complete_structural' if times==(GRID1 if tf=='1' else GRID5) else 'partial_unconfirmed'
def pack_rows(rows):return zlib.compress(json.dumps(rows,separators=(',',':'),allow_nan=False).encode(),6)
def unpack_rows(body):return json.loads(zlib.decompress(body))
def cache_put(c,sym,day,tf,rows,meta,source,fetched=None):
    stamp=now() if fetched is None else fetched
    quality=market_quality(rows,tf)
    retry=stamp+(3600 if quality=='empty_unconfirmed' else 21600 if quality=='partial_unconfirmed' else 30*86400)
    body=pack_rows(rows)
    c.execute('INSERT INTO market_day_cache VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(symbol,day,tf) DO UPDATE SET body=excluded.body,meta=excluded.meta,quality=excluded.quality,source=excluded.source,fetched=excluded.fetched,retry_at=excluded.retry_at',(sym,day,tf,body,json.dumps(meta,ensure_ascii=False),quality,source,stamp,retry))
def cache_get(c,sym,day,tf):
    row=c.execute('SELECT * FROM market_day_cache WHERE symbol=? AND day=? AND tf=? AND retry_at>?',(sym,day,tf,now())).fetchone()
    return row
def derived5(rows):
    if market_quality(rows,'1')!='grid_complete_structural':raise ValueError('incomplete minute grid')
    out={}
    for r in rows:
        d=dt.datetime.fromisoformat(r['date']); m=d.hour*60+d.minute;k=810 if m==810 else m//5*5
        stamp=d.replace(hour=k//60,minute=k%60).isoformat()
        if k not in out:out[k]={'date':stamp,'open':r['open'],'high':r['high'],'low':r['low'],'close':r['close'],'volume':r['volume']}
        else:
            b=out[k];b['high']=max(b['high'],r['high']);b['low']=min(b['low'],r['low']);b['close']=r['close'];b['volume']+=r['volume']
    return [out[k] for k in sorted(out)]
def storage_available(c,extra=0):
    # Bound cache footprint and keep headroom for membership data/WAL.
    used=c.execute('SELECT COALESCE(SUM(length(body)),0) FROM market_day_cache').fetchone()[0]
    directory=os.path.dirname(os.path.abspath(DB))
    return used+extra<=CACHE_MAX_BYTES and shutil.disk_usage(directory).free-extra>=CACHE_MIN_FREE
def cache_stats(c):
    rows=c.execute('SELECT tf,quality,COUNT(*) n,COALESCE(SUM(length(body)),0) bytes FROM market_day_cache GROUP BY tf,quality').fetchall()
    return {'groups':[dict(r) for r in rows],'compressed_bytes':sum(r['bytes'] for r in rows),'limit_bytes':CACHE_MAX_BYTES}
def cached_market(url,uid):
    # Caller already checked member permission; enforce it again before using cache.
    if not market_ready():return 403,{'error':'market_not_authorized'}
    parsed=urlsplit(url)
    if '/historical/candles/' not in parsed.path:
        with connect() as c:
            if not market_quota(c,uid):return 429,{'error':'rate_limit'}
        return market_fetch(url)
    sym=parsed.path.rsplit('/',1)[-1];q=parse_qs(parsed.query);tf=q['timeframe'][0]
    days=market_days(dt.date.fromisoformat(q['from'][0]),dt.date.fromisoformat(q['to'][0]))
    lock=CACHE_LOCKS[int(hashlib.sha256(sym.encode()).hexdigest(),16)%len(CACHE_LOCKS)]
    if not lock.acquire(timeout=2):return 429,{'error':'cache_busy_retry'}
    try:
        hit=0;derived=0;fetched=0
        with connect() as c:
            for day in days:
                if cache_get(c,sym,day,tf):hit+=1;continue
                if tf=='5':
                    one=cache_get(c,sym,day,'1')
                    if one and one['quality']=='grid_complete_structural':
                        rows=derived5(unpack_rows(one['body']))
                        if not storage_available(c,len(pack_rows(rows))):return 507,{'error':'cache_storage_full'}
                        cache_put(c,sym,day,'5',rows,json.loads(one['meta']),'derived_fugle_1m',one['fetched']);derived+=1
            c.commit()
            missing=[d for d in days if not cache_get(c,sym,d,tf)]
        # Split only missing date ranges; a partial/empty response has a retry TTL,
        # and is never called a complete trading day or an official holiday.
        for run in contiguous_missing(missing):
            if not market_ready():return 403,{'error':'market_not_authorized'}
            with connect() as c:
                if not storage_available(c):return 507,{'error':'cache_storage_full'}
                if not market_quota(c,uid):return 429,{'error':'rate_limit'}
            sub={k:v[0] for k,v in q.items()};sub['from']=run[0];sub['to']=run[-1]
            source=parsed.scheme+'://'+parsed.netloc+parsed.path+'?'+urlencode(sub)
            status,data=market_fetch(source)
            if status!=200:return status,data
            try:groups,meta=validate_market_rows(data,sym,tf,run)
            except (ValueError,KeyError,TypeError,OverflowError):return 502,{'error':'invalid_market_rows'}
            with connect() as c:
                c.execute('BEGIN IMMEDIATE')
                if not storage_available(c,sum(len(pack_rows(rows)) for rows in groups.values())):return 507,{'error':'cache_storage_full'}
                for day,rows in groups.items():cache_put(c,sym,day,tf,rows,meta,source)
                c.commit()
            fetched+=1
        with connect() as c:
            result=[];qualities={};meta={}
            for day in days:
                row=cache_get(c,sym,day,tf)
                if row is None:return 503,{'error':'cache_retry'}
                result.extend(unpack_rows(row['body']));qualities[day]=row['quality'];meta.update(json.loads(row['meta']))
        return 200,{**meta,'symbol':sym,'timeframe':tf,'sort':'asc','data':result,'cache':{'hit_days':hit,'derived_days':derived,'upstream_requests':fetched,'quality_by_day':qualities}}
    finally:lock.release()

def add_user(c,account,nick,pw,months,role='member'):
    account=account.strip().lower();nick=nick.strip()
    if not re.fullmatch(r'[a-z0-9_.-]{3,40}',account) or not 1<=len(nick)<=30 or not 10<=len(pw)<=128 or months not in MONTHS:raise ValueError('帳號3–40英數字元、暱稱1–30字、密碼10–128字，期限必須為指定方案')
    return c.execute('INSERT INTO users(account,nickname,pw,role,expires) VALUES(?,?,?,?,?)',(account,nick,hashpw(pw),role,expiry(now(),months))).lastrowid
def phone_account(account):
    return bool(re.fullmatch(r'09[0-9]{8}',account))
def add_phone_member(c,account,nick,pw,months):
    account=account.strip()
    if not phone_account(account) or not 8<=len(pw)<=128 or months not in MONTHS:raise ValueError('手機號碼或初始密碼不符')
    nick=nick.strip() or ('會員 '+account[-4:])
    if len(nick)>30:raise ValueError('暱稱過長')
    return c.execute("INSERT INTO users(account,nickname,pw,role,expires,must_change) VALUES(?,?,?,?,?,1)",(account,nick,hashpw(pw),'member',expiry(now(),months))).lastrowid
def active(u):return bool(u and u['active'] and u['expires']>now())
def usable(u):return active(u) and not u['must_change']
def change_password(c,u,p):
    old=p.get('old_password','');new=p.get('password','')
    if not 10<=len(new)<=128 or len(old)>128 or not verify(old,u['pw']):raise ValueError('密碼不符')
    if u['role']=='member' and (new==old or new==u['account'] or not re.search(r'[A-Za-z]',new) or not re.search(r'[0-9]',new) or new!=p.get('confirm_password')):raise ValueError('新密碼不符')
    c.execute('UPDATE users SET pw=?,must_change=0 WHERE id=?',(hashpw(new),u['id']))
    c.execute('DELETE FROM sessions WHERE user_id=?',(u['id'],))
    c.execute('INSERT INTO audit(actor,action,target,at) VALUES(?,?,?,?)',(u['id'],'change_password',u['id'],now()))
def provision_phone_members(payload):
    if not payload:return {'created':0,'existing':0,'verified':0}
    spec=json.loads(payload)
    if not isinstance(spec,list) or len(spec)>20:raise ValueError('invalid provisioning batch')
    result={'created':0,'existing':0,'verified':0}
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        for entry in spec:
            account=entry['phone'];pw=entry['temporary_password'];months=entry['months']
            if not phone_account(account):raise ValueError('invalid phone')
            u=c.execute('SELECT * FROM users WHERE account=?',(account,)).fetchone()
            if u:
                if u['role']!='member':raise ValueError('account conflict')
                result['existing']+=1
            else:
                uid=add_phone_member(c,account,'',pw,months)
                u=c.execute('SELECT * FROM users WHERE id=?',(uid,)).fetchone()
                result['created']+=1
            if active(u) and u['must_change'] and verify(pw,u['pw']):result['verified']+=1
    return result
def rank_month(value=None):
    current=dt.datetime.fromtimestamp(now(),TZ).strftime('%Y-%m')
    if not isinstance(value,str) or not re.fullmatch(r'20[0-9]{2}-(0[1-9]|1[0-2])',value) or value>current:return current
    return value
def rank_bounds(month=None):
    month=rank_month(month);d=dt.date.fromisoformat(month+'-01')
    nxt=dt.date(d.year+(d.month==12),1 if d.month==12 else d.month+1,1)
    return tuple(int(dt.datetime.combine(x,dt.time(),TZ).timestamp()) for x in (d,nxt))
def rank(c,kind,month=None):
    order={'win':'wins*1.0/trades DESC,net DESC,u.id','profit':'net DESC,wins*1.0/trades DESC,u.id','reverse':'wins*1.0/trades ASC,net ASC,u.id'}[kind]
    lo,hi=rank_bounds(month)
    return c.execute("""SELECT u.id,u.nickname,COUNT(*) trades,SUM(CASE WHEN a.net>0 THEN 1 ELSE 0 END) wins,SUM(a.net) net FROM attempts a JOIN users u ON u.id=a.user_id WHERE a.done=1 AND a.side IN ('long','short') AND a.net IS NOT NULL AND u.role='member' AND a.finished>=? AND a.finished<? GROUP BY u.id HAVING COUNT(*)>=? ORDER BY """+order+' LIMIT 100',(lo,hi,MIN_TRADES)).fetchall()
def rank_months(c):
    current=rank_month();months={current}
    for r in c.execute("SELECT DISTINCT finished FROM attempts WHERE done=1 AND side IN ('long','short') AND net IS NOT NULL AND finished IS NOT NULL AND finished>0"):
        try:months.add(dt.datetime.fromtimestamp(r[0],TZ).strftime('%Y-%m'))
        except (ValueError,OverflowError,OSError):continue
    return sorted((m for m in months if m<=current),reverse=True)
def net_pnl(side,entry,exit):
    buy,sell=(entry,exit) if side=='long' else (exit,entry)
    buy=Decimal(str(buy))*5000;sell=Decimal(str(sell))*5000
    fee=lambda x:(x*Decimal('0.001425')).quantize(Decimal('1'),rounding=ROUND_HALF_UP)
    return int((sell-buy-fee(buy)-fee(sell)).quantize(Decimal('1'),rounding=ROUND_HALF_UP))
def safe_source(value):
    u=urlsplit(value)
    return u.scheme=='https' and bool(u.hostname) and not (u.username or u.password or u.query or u.fragment)
def price_limit_metadata(r):
    status=r.get('limit_status','')
    source=r.get('limit_source','')
    if not safe_source(source):raise ValueError('缺少官方漲跌停價來源')
    if status=='unrestricted':
        if r.get('limit_up') or r.get('limit_down'):raise ValueError('無價格限制日不可填入漲跌停價')
        return status,None,None,source
    if status!='limited':raise ValueError('缺少當日漲跌幅限制狀態')
    try:upper,lower=Decimal(r['limit_up']),Decimal(r['limit_down'])
    except (ArithmeticError,KeyError,TypeError):raise ValueError('漲跌停價格式錯誤')
    if not upper.is_finite() or not lower.is_finite() or not upper>lower>0:raise ValueError('漲跌停價不合理')
    return status,upper,lower,source
def check_limit_minutes(rows,meta):
    status,upper,lower,_=meta
    # Existing canonical close-stamped 1m grid: 09:01..13:25.
    # The separate 13:30 closing auction is not five continuous minutes.
    regular=rows[:-1]
    up=down=0
    if status=='limited':
        for row in rows:
            o,h,l,cl=map(Decimal,row[1:5])
            if l<lower or h>upper:raise ValueError('行情超過當日官方價格限制')
        up=sum(all(Decimal(v)==upper for v in row[1:5]) for row in regular)
        down=sum(all(Decimal(v)==lower for v in row[1:5]) for row in regular)
    return len(regular),up,down
def import_questions(path):
    groups={};limits={}
    with open(path,encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            if r['quality']!='verified' or r['symbol'] not in ranked_symbols() or not safe_source(r['source']):raise ValueError('來源／品質／股票不合格')
            day=dt.date.fromisoformat(r['date'])
            if day.weekday()>=5:raise ValueError('非平日')
            t=dt.time.fromisoformat(r['time'])
            if t.second or t.microsecond or t.tzinfo is not None:raise ValueError('時間格式錯誤')
            vals=[Decimal(r[x]) for x in ('open','high','low','close')];o,h,l,cl=vals;v=int(r['volume_shares'])
            if not all(x.is_finite() and x>0 for x in vals) or not l<=min(o,cl)<=max(o,cl)<=h or v<=0:raise ValueError('OHLCV 不合格')
            key=(r['symbol'],r['date']);meta=price_limit_metadata(r)
            if key in limits and limits[key]!=meta:raise ValueError('同日漲跌停資訊不一致')
            limits[key]=meta
            groups.setdefault(key,[]).append((t.hour*60+t.minute,*map(str,vals),v,r['source']))
    expected=list(range(541,806))+[810]
    accepted=0;excluded=[];duplicates=0
    with connect() as c:
        for (sym,day),rows in groups.items():
            if [r[0] for r in rows]!=expected or len({r[-1] for r in rows})!=1:raise ValueError('時間不完整、重複、排序異常或來源不一致')
            meta=limits[(sym,day)];n,up,down=check_limit_minutes(rows,meta)
            if (up+down)*10>=n*9:
                excluded.append({'symbol':sym,'date':day,'minutes':n,'upper_minutes':up,'lower_minutes':down,'reason':'limit_90_percent'})
                continue
            existing=c.execute('SELECT id FROM questions WHERE symbol=? AND day=?',(sym,day)).fetchone()
            if existing:
                duplicates+=1;continue
            qid=c.execute('INSERT INTO questions(symbol,day,bars,source) VALUES(?,?,?,?)',(sym,day,json.dumps([r[:-1] for r in rows]),rows[0][-1])).lastrowid
            status,upper,lower,source=meta
            c.execute('INSERT INTO question_limit_checks VALUES(?,?,?,?,?,?,?,?,?)',(qid,status,str(upper) if upper is not None else None,str(lower) if lower is not None else None,source,n,up,down,now()))
            accepted+=1
    print('RANKED_IMPORT '+json.dumps({'accepted':accepted,'duplicate_days':duplicates,'excluded':excluded},ensure_ascii=False),flush=True)
    return accepted
def ranked_counts(c,uid=None):
    total=c.execute('SELECT COUNT(*) FROM questions').fetchone()[0]
    screened=c.execute('SELECT COUNT(*) FROM question_limit_checks').fetchone()[0]
    available=None if uid is None else c.execute('SELECT COUNT(*) FROM questions WHERE id NOT IN (SELECT question_id FROM attempts WHERE user_id=?)',(uid,)).fetchone()[0]
    return total,screened,available
def attempt(c,uid):return c.execute('SELECT a.*,q.bars,q.symbol,q.day FROM attempts a JOIN questions q ON q.id=a.question_id WHERE a.user_id=? AND a.done=0',(uid,)).fetchone()
def action(c,uid,op,expected_attempt=None,expected_idx=None):
    c.execute('BEGIN IMMEDIATE');a=attempt(c,uid)
    if op=='start':
        if a:return
        q=c.execute('SELECT id FROM questions WHERE id NOT IN (SELECT question_id FROM attempts WHERE user_id=?) ORDER BY RANDOM() LIMIT 1',(uid,)).fetchone()
        if not q:raise ValueError('目前無尚未練習的合格真實題目')
        c.execute('INSERT INTO attempts(user_id,question_id,idx,created) VALUES(?,?,?,?)',(uid,q['id'],29,now()));return
    if not a:raise ValueError('沒有進行中的題目')
    if expected_attempt is not None and (str(a['id'])!=expected_attempt or str(a['idx'])!=expected_idx):raise ValueError('操作已更新，請重新整理')
    bars=json.loads(a['bars']);i=a['idx'];side=a['side']
    if op in ('long','short') and not side and i<len(bars)-1:c.execute('UPDATE attempts SET side=?,entry=? WHERE id=?',(op,i,a['id']));return
    if op=='next' and i<len(bars)-1:
        i+=1;c.execute('UPDATE attempts SET idx=? WHERE id=?',(i,a['id']))
        if i<len(bars)-1:return
    elif op=='close' and side:pass
    elif op=='skip' and not side:pass
    else:raise ValueError('操作不允許')
    net=net_pnl(side,bars[a['entry']][4],bars[i][4]) if side else 0
    c.execute('UPDATE attempts SET side=?,exit=?,net=?,done=1,finished=? WHERE id=?',(side or 'skip',i,net,now(),a['id']))
def esc(s):return html.escape(str(s),quote=True)
STYLE='''<style>*{box-sizing:border-box}body{font:16px system-ui,sans-serif;background:#0b1220;color:#e8edf5;margin:0}main{max-width:950px;margin:auto;padding:20px}section{background:#142033;border:1px solid #293b54;border-radius:14px;padding:16px;margin:15px 0}h1,h2{color:#f3c775}input,select,button{font:inherit;padding:10px;border-radius:8px;margin:4px;background:#1d3047;color:white;border:1px solid #45617e;max-width:100%}button{background:#1d655b;cursor:pointer}a{color:#82b9ff}table{width:100%;border-collapse:collapse}td,th{padding:9px;border-bottom:1px solid #344258;text-align:left}small,p{color:#b6c5d9}form{margin:4px 0}.scroll{overflow:auto}.bad{color:#ff9f9f}.good{color:#72dec6}.member-edit{border:1px solid #45617e;border-radius:12px;padding:12px;margin:12px 0}.member-edit label{display:block}.member-edit input[type=datetime-local]{display:block;width:min(100%,340px);margin:7px 0}.member-edit .save-expiry{display:block;background:#e9bd63;color:#142033;font-weight:800;border-color:#f3d38e;width:min(100%,340px);margin:8px 0}.member-edit small{display:block;margin-bottom:10px}.expiry-notice{padding:12px;border:1px solid #72dec6;border-radius:8px;color:#72dec6;background:#13332e}</style>'''
LOGIN_STYLE="<style>\n#king-login{max-width:520px;margin:0 auto;padding:clamp(22px,6vw,42px) 15px 36px;position:relative}\nbody:has(#king-login){min-height:100vh;background:radial-gradient(ellipse at 95% 8%,#06416a80,transparent 32%),radial-gradient(ellipse at 92% 88%,#6422aa50,transparent 39%),linear-gradient(155deg,#100b2a,#07192e 45%,#080c22);color:#eef5ff}\n#king-login .brand{position:relative;isolation:isolate;margin-bottom:28px;overflow:hidden;padding:4px 3px 14px}\n#king-login .brand h1{position:relative;z-index:1;margin:0 0 8px;font-size:clamp(31px,8.8vw,48px);font-weight:900;letter-spacing:.035em;line-height:1.24;color:#ffe5a0;text-shadow:0 0 18px #e78d35a0}\n#king-login .brand h1:after{content:\"\";display:block;width:88%;height:2px;margin-top:7px;background:linear-gradient(90deg,transparent,#ffb84c,transparent);box-shadow:0 0 10px #ffac39}\n#king-login .brand small{position:relative;z-index:1;font-size:13px;color:#ccddf4;line-height:1.6}\n#king-login .candles{position:absolute;z-index:0;right:-5px;top:0;width:40%;height:100%;opacity:.48;display:flex;align-items:center;justify-content:space-evenly;transform:rotate(-9deg);pointer-events:none}\n#king-login .candles i{display:block;position:relative;width:7%;height:var(--h);background:var(--c);transform:translateY(var(--y));box-shadow:0 0 9px var(--c)}\n#king-login .candles i:before{content:\"\";position:absolute;left:calc(50% - .5px);top:-35%;height:170%;width:1px;background:var(--c)}\n#king-login .login-card{position:relative;overflow:hidden;margin:0;padding:15px 16px 20px;border:1.5px solid #56e7ff;border-radius:23px;background:radial-gradient(ellipse at 9% 0%,#44218a65,transparent 38%),radial-gradient(ellipse at 99% 100%,#5420a35c,transparent 45%),linear-gradient(145deg,#0a1931,#0c122b);box-shadow:0 0 16px #37dfff60,inset 0 0 20px #2779c02c,5px 8px 28px #7826cb45}\n#king-login .login-head{display:flex;align-items:center;gap:5px;min-height:116px;border-bottom:1px solid #29d8f36b;margin-bottom:16px;padding-bottom:8px}\n#king-login .login-head h2{flex:1;min-width:0;margin:0;color:#f8faff;font-size:clamp(19px,5.3vw,28px);font-weight:850;line-height:1.4;text-shadow:0 0 10px #b4d7fb44}\n#king-login .login-head h2:after{content:\"\";display:block;margin-top:10px;width:48px;height:7px;background:repeating-linear-gradient(125deg,#1ce6fa 0 9px,transparent 9px 14px);filter:drop-shadow(0 0 4px #1ce6fa)}\n#king-login .monk{display:block;width:40%;max-width:145px;height:auto;object-fit:contain;flex-shrink:0;filter:drop-shadow(0 0 10px #ff314e60);border-radius:12px;animation:king-bob 3.4s ease-in-out infinite}\n@keyframes king-bob{0%,100%{transform:translateY(0)}50%{transform:translateY(-3px)}}@media(prefers-reduced-motion:reduce){#king-login .monk{animation:none}}\n#king-login form{margin:0;display:flex;flex-direction:column;gap:11px}\n#king-login .field{display:flex;align-items:center;gap:10px;padding:0 12px;min-height:55px;border:1px solid #32d6ef;border-radius:13px;background:linear-gradient(120deg,#122f49,#152440);box-shadow:0 0 9px #29def333,inset 0 0 8px #29def31a}\n#king-login .field:focus-within{border-color:#c4faff;box-shadow:0 0 12px #29def380}\n#king-login .field-icon{display:block;flex:0 0 24px;width:24px;height:24px;color:#54e7ff}\n#king-login .field-icon svg{display:block;width:24px;height:24px;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}\n#king-login .field input{flex:1;width:0;min-width:0;border:0;border-left:1px solid #41627a;border-radius:0;background:transparent;color:#f6faff;font-size:16px;padding:12px 0 12px 10px;margin:0;outline:none}\n#king-login input::placeholder{color:#a7b9d0;opacity:1}\n#king-login .hint{font-size:12px;color:#b1e9f8;margin:-4px 2px 1px}\n#king-login .bad{margin:0 0 10px;color:#ffb8bc;font-size:13px}\n#king-login .bad:empty{display:none}\n#king-login button{display:block;width:100%;margin:7px 0 0;min-height:55px;font-size:23px;font-weight:850;color:white;border:1.5px solid #b5ff8f;border-radius:17px;background:linear-gradient(135deg,#087d89,#075347 58%,#0799a6);box-shadow:0 0 15px #52eea367,inset 0 0 11px #c3ff9b42}\n#king-login button:focus-visible,#king-login summary:focus-visible{outline:2px solid #fff;outline-offset:3px}\n#king-login details{margin:14px 0 0;color:#c1d6ee;font-size:13px;text-align:center}\n#king-login summary{cursor:pointer;color:#9fe8f7;padding:7px}\n#king-login details p{font-size:12px;line-height:1.6;margin:5px 0;color:#c1d6ee}\n#king-login .foot{font-size:11px;color:#a9bbd8;text-align:center;margin:18px 0 0}\n</style>"
LOGIN_LOOP_STYLE="<style>\n#king-login{padding:clamp(16px,4.5vw,26px) 15px 32px}\n#king-login .login-card{padding:12px 14px 20px}\n#king-login .king-trade-banner{margin:0 0 17px;overflow:hidden;border-radius:15px;border:1px solid #6d68d7;background:radial-gradient(ellipse at 50% 70%,#301045,#100f31 55%,#09172a);box-shadow:0 0 13px #6b49ee50,inset 0 0 18px #40c4f32a}\n#king-login .king-trade-banner picture{display:block;width:100%;aspect-ratio:16/9;min-height:120px;max-height:230px}\n#king-login .king-trade-banner img{display:block;width:100%;height:100%;object-fit:contain;animation:none;transform:none}\n#king-login .king-trade-banner figcaption{padding:5px 8px;text-align:center;color:#b9c6e6;font-size:10px;border-top:1px solid #503b7b}\n#king-login form{gap:13px}\n</style>"
KING_LIVE_SCENE="<svg class=\"king-live-scene\" xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 640 320\" role=\"img\" aria-label=\"唐僧連續操作模擬股市，按買入、賣出，模擬獲利168000後歡笑\">\n<title>唐僧模擬交易關節動畫</title>\n<defs>\n <linearGradient id=\"kt-bg\" x2=\"1\" y2=\"1\"><stop stop-color=\"#15103d\"/><stop offset=\"1\" stop-color=\"#071425\"/></linearGradient>\n <radialGradient id=\"kt-light\"><stop stop-color=\"#b01876\" stop-opacity=\".55\"/><stop offset=\"1\" stop-color=\"#39164e\" stop-opacity=\"0\"/></radialGradient>\n <linearGradient id=\"kt-gold\" x2=\".7\" y2=\"1\"><stop stop-color=\"#fff3b0\"/><stop offset=\".45\" stop-color=\"#f9bc43\"/><stop offset=\"1\" stop-color=\"#a65b13\"/></linearGradient>\n <linearGradient id=\"kt-sleeve\" x2=\".3\" y2=\"1\"><stop stop-color=\"#ff6670\"/><stop offset=\".37\" stop-color=\"#c5263e\"/><stop offset=\".8\" stop-color=\"#8d1029\"/><stop offset=\"1\" stop-color=\"#400a28\"/></linearGradient>\n <linearGradient id=\"kt-metal\" x2=\".5\" y2=\"1\"><stop stop-color=\"#f7f1ff\"/><stop offset=\".4\" stop-color=\"#a6a2c8\"/><stop offset=\"1\" stop-color=\"#4b456b\"/></linearGradient>\n <linearGradient id=\"kt-visor\" x2=\"0\" y2=\"1\"><stop stop-color=\"#101e39\"/><stop offset=\".6\" stop-color=\"#030b1b\"/><stop offset=\"1\" stop-color=\"#11213a\"/></linearGradient>\n <linearGradient id=\"kt-panel\" x2=\"1\" y2=\"1\"><stop stop-color=\"#102a46\"/><stop offset=\"1\" stop-color=\"#09172b\"/></linearGradient>\n <clipPath id=\"kt-staff\"><path d=\"M102 73 L153 69 167 142 220 148 242 195 230 265 227 320 204 369 227 407 258 421 258 486 295 707 273 721 245 720 234 647 196 499 168 481 163 419 151 353 91 372 70 319 73 248 65 197 89 166 110 155Z\"/></clipPath>\n <clipPath id=\"kt-body\"><path d=\"M174 415 Q235 398 298 405 L347 373 485 375 497 407 492 473 581 479 588 422 Q642 458 658 536 L666 586 621 634 583 665 577 708 294 716 279 654 198 642 170 614 192 542 177 483Z\"/></clipPath>\n <clipPath id=\"kt-head\"><path d=\"M227 111 288 119 309 49 390 70 448 7 514 77 566 65 575 147 563 191 Q596 231 599 285 L590 348 610 382 670 465 652 493 590 445 564 389 504 390 406 394 361 372 339 430 293 405 310 359 265 353 243 323 238 276 251 238 278 207 241 194Z\"/></clipPath>\n</defs>\n<style>\n.king-live-scene{display:block;width:100%;height:auto;aspect-ratio:2/1;overflow:hidden}\n.king-live-scene .kt-upper{animation:kt-reach 8s ease-in-out infinite;transform-origin:0 0}\n.king-live-scene .kt-lower{animation:kt-elbow 8s ease-in-out infinite;transform-origin:0 0}\n.king-live-scene .kt-finger{animation:kt-finger 8s ease-in-out infinite;transform-origin:0 0}\n.king-live-scene .kt-head-motion{animation:kt-head-turn 8s ease-in-out infinite;transform-origin:430px 378px}\n.king-live-scene .kt-eyes{animation:kt-eyes 8s ease-in-out infinite;transform-box:fill-box;transform-origin:center}\n.king-live-scene .kt-mouth{animation:kt-mouth 8s ease-in-out infinite;transform-box:fill-box;transform-origin:center}\n.king-live-scene .kt-candle{animation:kt-market 2.7s ease-in-out infinite;transform-box:fill-box;transform-origin:center bottom}\n.king-live-scene .kt-buy-light{animation:kt-buy 8s ease-in-out infinite}\n.king-live-scene .kt-sell-light{animation:kt-sell 8s ease-in-out infinite}\n.king-live-scene .kt-buy-ripple{animation:kt-ripple-buy 8s ease-out infinite;transform-box:fill-box;transform-origin:center}\n.king-live-scene .kt-sell-ripple{animation:kt-ripple-sell 8s ease-out infinite;transform-box:fill-box;transform-origin:center}\n.king-live-scene .kt-profit{animation:kt-profit 8s ease-in-out infinite;transform-box:fill-box;transform-origin:center}\n.king-live-scene .kt-coin{animation:kt-coins 8s ease-out infinite;transform-origin:0 0;animation-delay:var(--delay)}\n@keyframes kt-reach{0%,13%,34%,43%,65%,100%{transform:rotate(55deg)}22%,27%{transform:rotate(12deg)}29%{transform:rotate(10deg)}51%,55%{transform:rotate(27deg)}57%{transform:rotate(29deg)}72%,82%{transform:rotate(-75deg)}77%,87%{transform:rotate(-92deg)}92%{transform:rotate(-65deg)}}\n@keyframes kt-elbow{0%,13%,34%,43%,65%,100%{transform:rotate(64deg)}22%,29%,51%,57%{transform:rotate(0deg)}72%,92%{transform:rotate(-12deg)}}\n@keyframes kt-finger{0%,13%,34%,43%,65%,100%{transform:rotate(70deg)}22%,29%,51%,57%{transform:rotate(0deg)}72%,92%{transform:rotate(85deg)}}\n@keyframes kt-head-turn{0%,100%{transform:rotate(0deg)}12%,26%{transform:rotate(4deg)}37%,55%{transform:rotate(-2deg)}71%,86%{transform:rotate(-5deg)}77%,91%{transform:rotate(3deg)}}\n@keyframes kt-eyes{0%,10%,15%,32%,38%,48%,53%,67%,100%{transform:scaleY(1)}12%,35%,50%{transform:scaleY(.13)}76%,90%{transform:scale(1.08,1.2)}}\n@keyframes kt-mouth{0%,65%,100%{transform:scale(.8,.5)}73%,90%{transform:scale(1.3,2.1)}}\n@keyframes kt-market{0%,100%{transform:scaleY(.9)}50%{transform:scaleY(1.18)}}\n@keyframes kt-buy{0%,20%,34%,100%{opacity:.1}26%,29%{opacity:1}}\n@keyframes kt-sell{0%,49%,65%,100%{opacity:.1}54%,57%{opacity:1}}\n@keyframes kt-ripple-buy{0%,24%{opacity:0;transform:scale(.3)}27%{opacity:1;transform:scale(.7)}33%,100%{opacity:0;transform:scale(1.8)}}\n@keyframes kt-ripple-sell{0%,52%{opacity:0;transform:scale(.3)}55%{opacity:1;transform:scale(.7)}62%,100%{opacity:0;transform:scale(1.8)}}\n@keyframes kt-profit{0%,62%,100%{opacity:0;transform:translateY(7px) scale(.92)}71%,91%{opacity:1;transform:translateY(0) scale(1)}96%{opacity:0;transform:translateY(-4px) scale(1.03)}}\n@keyframes kt-coins{0%,68%{opacity:0;transform:translate(0,0) rotate(0deg)}74%{opacity:1}89%,100%{opacity:0;transform:translate(var(--drift),var(--rise)) rotate(75deg)}}\n@media(prefers-reduced-motion:reduce){.king-live-scene *{animation:none!important}.king-live-scene .kt-upper{transform:rotate(55deg)}.king-live-scene .kt-lower{transform:rotate(64deg)}.king-live-scene .kt-profit,.king-live-scene .kt-coin,.king-live-scene .kt-buy-ripple,.king-live-scene .kt-sell-ripple{opacity:0}}\n</style>\n<rect width=\"640\" height=\"320\" rx=\"18\" fill=\"url(#kt-bg)\"/>\n<ellipse cx=\"150\" cy=\"210\" rx=\"250\" ry=\"165\" fill=\"url(#kt-light)\"/>\n<path d=\"M0 283Q180 240 350 283T640 280\" fill=\"none\" stroke=\"#a840e5\" stroke-opacity=\".45\" stroke-width=\"2\"/>\n<ellipse cx=\"150\" cy=\"294\" rx=\"126\" ry=\"12\" fill=\"#d83d91\" opacity=\".22\"/>\n<rect x=\"291\" y=\"24\" width=\"330\" height=\"255\" rx=\"15\" fill=\"url(#kt-panel)\" stroke=\"#48dbff\" stroke-width=\"2\"/>\n<rect x=\"298\" y=\"31\" width=\"316\" height=\"240\" rx=\"10\" fill=\"none\" stroke=\"#3472a4\" stroke-opacity=\".5\"/>\n<text x=\"308\" y=\"47\" fill=\"#b7f3ff\" font-size=\"13\" font-weight=\"700\">模擬股市 · K線</text>\n<g stroke=\"#34516a\" stroke-width=\".7\" opacity=\".65\"><path d=\"M307 67H606M307 103H606M307 139H606M307 175H606M332 57V178M386 57V178M440 57V178M494 57V178M548 57V178M602 57V178\"/></g>\n<g><g class=\"kt-candle\" style=\"animation-delay:-0s\"><path d=\"M320 117v41\" stroke=\"#37e9c3\" stroke-width=\"1.6\"/><rect x=\"315\" y=\"127\" width=\"10\" height=\"21\" rx=\"1.5\" fill=\"#37e9c3\"/></g><g class=\"kt-candle\" style=\"animation-delay:-0.19s\"><path d=\"M344 107v51\" stroke=\"#37e9c3\" stroke-width=\"1.6\"/><rect x=\"339\" y=\"117\" width=\"10\" height=\"31\" rx=\"1.5\" fill=\"#37e9c3\"/></g><g class=\"kt-candle\" style=\"animation-delay:-0.38s\"><path d=\"M368 123v44\" stroke=\"#e83b83\" stroke-width=\"1.6\"/><rect x=\"363\" y=\"133\" width=\"10\" height=\"24\" rx=\"1.5\" fill=\"#e83b83\"/></g><g class=\"kt-candle\" style=\"animation-delay:-0.5700000000000001s\"><path d=\"M392 93v65\" stroke=\"#37e9c3\" stroke-width=\"1.6\"/><rect x=\"387\" y=\"103\" width=\"10\" height=\"45\" rx=\"1.5\" fill=\"#37e9c3\"/></g><g class=\"kt-candle\" style=\"animation-delay:-0.76s\"><path d=\"M416 103v51\" stroke=\"#e83b83\" stroke-width=\"1.6\"/><rect x=\"411\" y=\"113\" width=\"10\" height=\"31\" rx=\"1.5\" fill=\"#e83b83\"/></g><g class=\"kt-candle\" style=\"animation-delay:-0.95s\"><path d=\"M440 122v38\" stroke=\"#e83b83\" stroke-width=\"1.6\"/><rect x=\"435\" y=\"132\" width=\"10\" height=\"18\" rx=\"1.5\" fill=\"#e83b83\"/></g><g class=\"kt-candle\" style=\"animation-delay:-1.1400000000000001s\"><path d=\"M464 104v53\" stroke=\"#37e9c3\" stroke-width=\"1.6\"/><rect x=\"459\" y=\"114\" width=\"10\" height=\"33\" rx=\"1.5\" fill=\"#37e9c3\"/></g><g class=\"kt-candle\" style=\"animation-delay:-1.33s\"><path d=\"M488 83v62\" stroke=\"#37e9c3\" stroke-width=\"1.6\"/><rect x=\"483\" y=\"93\" width=\"10\" height=\"42\" rx=\"1.5\" fill=\"#37e9c3\"/></g><g class=\"kt-candle\" style=\"animation-delay:-1.52s\"><path d=\"M512 93v50\" stroke=\"#e83b83\" stroke-width=\"1.6\"/><rect x=\"507\" y=\"103\" width=\"10\" height=\"30\" rx=\"1.5\" fill=\"#e83b83\"/></g><g class=\"kt-candle\" style=\"animation-delay:-1.71s\"><path d=\"M536 62v66\" stroke=\"#37e9c3\" stroke-width=\"1.6\"/><rect x=\"531\" y=\"72\" width=\"10\" height=\"46\" rx=\"1.5\" fill=\"#37e9c3\"/></g><g class=\"kt-candle\" style=\"animation-delay:-1.9s\"><path d=\"M560 68v56\" stroke=\"#e83b83\" stroke-width=\"1.6\"/><rect x=\"555\" y=\"78\" width=\"10\" height=\"36\" rx=\"1.5\" fill=\"#e83b83\"/></g><g class=\"kt-candle\" style=\"animation-delay:-2.09s\"><path d=\"M584 41v72\" stroke=\"#37e9c3\" stroke-width=\"1.6\"/><rect x=\"579\" y=\"51\" width=\"10\" height=\"52\" rx=\"1.5\" fill=\"#37e9c3\"/></g></g>\n<path d=\"M310 158 Q350 134 383 151T451 119T518 99T606 74\" fill=\"none\" stroke=\"#be83ff\" stroke-width=\"2.1\" opacity=\".9\"/>\n<g><rect x=\"326\" y=\"187\" width=\"103\" height=\"35\" rx=\"8\" fill=\"#095a48\" stroke=\"#55f5ac\" stroke-width=\"1.6\"/><rect class=\"kt-buy-light\" x=\"326\" y=\"187\" width=\"103\" height=\"35\" rx=\"8\" fill=\"#3fed9b\" opacity=\".1\"/><text x=\"377.5\" y=\"210\" fill=\"#e8fff7\" text-anchor=\"middle\" font-size=\"18\" font-weight=\"800\">買入</text></g>\n<g><rect x=\"326\" y=\"229\" width=\"103\" height=\"35\" rx=\"8\" fill=\"#6e1941\" stroke=\"#ff739e\" stroke-width=\"1.6\"/><rect class=\"kt-sell-light\" x=\"326\" y=\"229\" width=\"103\" height=\"35\" rx=\"8\" fill=\"#ff477b\" opacity=\".1\"/><text x=\"377.5\" y=\"252\" fill=\"#fff0f5\" text-anchor=\"middle\" font-size=\"18\" font-weight=\"800\">賣出</text></g>\n<g class=\"kt-profit\" opacity=\"0\"><rect x=\"439\" y=\"188\" width=\"166\" height=\"76\" rx=\"10\" fill=\"#382710\" stroke=\"#ffc65e\" stroke-width=\"1.7\"/><text x=\"522\" y=\"211\" fill=\"#ffdf9c\" font-size=\"13\" text-anchor=\"middle\">模擬獲利</text><text x=\"522\" y=\"246\" fill=\"#ffd15e\" font-size=\"29\" font-weight=\"900\" text-anchor=\"middle\">+168000</text></g>\n<svg x=\"8\" y=\"13\" width=\"285\" height=\"291\" viewBox=\"0 0 737 752\">\n <g clip-path=\"url(#kt-body)\"><image href=\"/brand/monk_robot.webp\" width=\"737\" height=\"752\" preserveAspectRatio=\"none\"/></g>\n <g clip-path=\"url(#kt-staff)\"><image href=\"/brand/monk_robot.webp\" width=\"737\" height=\"752\" preserveAspectRatio=\"none\"/></g>\n <g class=\"kt-head-motion\"><g clip-path=\"url(#kt-head)\"><image href=\"/brand/monk_robot.webp\" width=\"737\" height=\"752\" preserveAspectRatio=\"none\"/></g>\n  <path d=\"M365 239Q390 223 419 240Q473 260 526 244L553 237Q567 261 561 300Q558 339 520 349Q456 367 399 345Q360 336 358 297Z\" fill=\"url(#kt-visor)\"/>\n  <g class=\"kt-eyes\" fill=\"none\" stroke=\"#35e6ff\" stroke-width=\"12\" stroke-linecap=\"round\"><path d=\"M388 299Q415 266 441 299\"/><path d=\"M505 299Q528 272 549 299\"/></g>\n  <path class=\"kt-mouth\" d=\"M458 316Q477 332 495 316Q479 342 458 316Z\" fill=\"#48eaff\"/>\n </g>\n</svg>\n<g transform=\"translate(211 176)\">\n <g class=\"kt-upper\" style=\"transform:rotate(55deg)\">\n  <path d=\"M-8 -17Q18 -24 59 -13L66 15Q27 24 -7 16Z\" fill=\"url(#kt-sleeve)\" stroke=\"#f6a44e\" stroke-width=\"2\"/><path d=\"M10 -18L19 18M46 -16L52 17\" stroke=\"#ffc15c\" stroke-width=\"2.5\" opacity=\".9\"/><circle cx=\"60\" cy=\"0\" r=\"10\" fill=\"url(#kt-metal)\" stroke=\"#696080\" stroke-width=\"2\"/>\n  <g transform=\"translate(62 0)\"><g class=\"kt-lower\" style=\"transform:rotate(64deg)\">\n   <path d=\"M-5 -12L40 -12 47 12 0 13Z\" fill=\"url(#kt-sleeve)\" stroke=\"#f6a44e\" stroke-width=\"2\"/><path d=\"M36 -13L42 13\" stroke=\"#ffcf71\" stroke-width=\"5\"/>\n   <rect x=\"41\" y=\"-11\" width=\"21\" height=\"23\" rx=\"7\" fill=\"url(#kt-metal)\" stroke=\"#514967\" stroke-width=\"1.5\"/>\n   <path d=\"M47 2H60M47 7H59\" stroke=\"#665c85\" stroke-width=\"1.5\"/>\n   <g transform=\"translate(59 -5)\"><g class=\"kt-finger\" style=\"transform:rotate(70deg)\"><rect x=\"-2\" y=\"-4\" width=\"18\" height=\"8\" rx=\"4\" fill=\"url(#kt-metal)\" stroke=\"#514967\" stroke-width=\"1.3\"/><path d=\"M6 -3V3\" stroke=\"#777090\"/></g></g>\n  </g></g>\n </g>\n</g>\n<circle class=\"kt-buy-ripple\" cx=\"342\" cy=\"204\" r=\"15\" fill=\"none\" stroke=\"#84ffbb\" stroke-width=\"2\" opacity=\"0\"/>\n<circle class=\"kt-sell-ripple\" cx=\"334\" cy=\"244\" r=\"15\" fill=\"none\" stroke=\"#ff9cb4\" stroke-width=\"2\" opacity=\"0\"/>\n<g transform=\"translate(260 266)\"><g class=\"kt-coin\" style=\"--rise:-58px;--drift:-25px;--delay:0s\"><ellipse rx=\"9\" ry=\"13\" fill=\"url(#kt-gold)\" stroke=\"#fff3a3\" stroke-width=\"1.5\"/><path d=\"M0 -5V5M-3 -3H3M-3 3H3\" fill=\"none\" stroke=\"#ad6c12\" stroke-width=\"1.3\"/></g></g><g transform=\"translate(308 254)\"><g class=\"kt-coin\" style=\"--rise:-78px;--drift:-15px;--delay:0.12s\"><ellipse rx=\"9\" ry=\"13\" fill=\"url(#kt-gold)\" stroke=\"#fff3a3\" stroke-width=\"1.5\"/><path d=\"M0 -5V5M-3 -3H3M-3 3H3\" fill=\"none\" stroke=\"#ad6c12\" stroke-width=\"1.3\"/></g></g><g transform=\"translate(356 242)\"><g class=\"kt-coin\" style=\"--rise:-98px;--drift:-5px;--delay:0.24s\"><ellipse rx=\"9\" ry=\"13\" fill=\"url(#kt-gold)\" stroke=\"#fff3a3\" stroke-width=\"1.5\"/><path d=\"M0 -5V5M-3 -3H3M-3 3H3\" fill=\"none\" stroke=\"#ad6c12\" stroke-width=\"1.3\"/></g></g><g transform=\"translate(404 266)\"><g class=\"kt-coin\" style=\"--rise:-58px;--drift:5px;--delay:0.36s\"><ellipse rx=\"9\" ry=\"13\" fill=\"url(#kt-gold)\" stroke=\"#fff3a3\" stroke-width=\"1.5\"/><path d=\"M0 -5V5M-3 -3H3M-3 3H3\" fill=\"none\" stroke=\"#ad6c12\" stroke-width=\"1.3\"/></g></g><g transform=\"translate(452 254)\"><g class=\"kt-coin\" style=\"--rise:-78px;--drift:15px;--delay:0.48s\"><ellipse rx=\"9\" ry=\"13\" fill=\"url(#kt-gold)\" stroke=\"#fff3a3\" stroke-width=\"1.5\"/><path d=\"M0 -5V5M-3 -3H3M-3 3H3\" fill=\"none\" stroke=\"#ad6c12\" stroke-width=\"1.3\"/></g></g><g transform=\"translate(500 242)\"><g class=\"kt-coin\" style=\"--rise:-98px;--drift:25px;--delay:0.6s\"><ellipse rx=\"9\" ry=\"13\" fill=\"url(#kt-gold)\" stroke=\"#fff3a3\" stroke-width=\"1.5\"/><path d=\"M0 -5V5M-3 -3H3M-3 3H3\" fill=\"none\" stroke=\"#ad6c12\" stroke-width=\"1.3\"/></g></g>\n<text x=\"320\" y=\"307\" fill=\"#b7c4e3\" text-anchor=\"middle\" font-size=\"11\">角色動畫演示｜非實際獲利</text>\n</svg>"
def king_login_page(token,msg):
    return "<!doctype html><html lang=\"zh-Hant\"><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>未來當沖王｜會員登入</title>"+STYLE+LOGIN_STYLE+LOGIN_LOOP_STYLE+"<main id=\"king-login\"><section class=\"login-card\"><figure class=\"king-trade-banner\">"+KING_LIVE_SCENE+"<figcaption>模擬動畫・非實際獲利</figcaption></figure><p class=\"bad\" role=\"alert\">"+esc(msg)+"</p><form method=\"post\" action=\"/\"><input type=\"hidden\" name=\"op\" value=\"login\"><input type=\"hidden\" name=\"login_csrf\" value=\""+esc(token)+"\"><label class=\"field\"><span class=\"field-icon\" aria-hidden=\"true\"><svg viewBox=\"0 0 24 24\" aria-hidden=\"true\"><rect x=\"6\" y=\"2\" width=\"12\" height=\"20\" rx=\"2\"/><path d=\"M10 4h4M11 19h2\"/></svg></span><input name=\"account\" aria-label=\"手機號碼或管理員帳號\" autocomplete=\"username\" required placeholder=\"手機號碼\"></label><label class=\"field\"><span class=\"field-icon\" aria-hidden=\"true\"><svg viewBox=\"0 0 24 24\" aria-hidden=\"true\"><rect x=\"4\" y=\"10\" width=\"16\" height=\"12\" rx=\"2\"/><path d=\"M8 10V7a4 4 0 0 1 8 0v3M12 15v3\"/></svg></span><input name=\"password\" type=\"password\" aria-label=\"密碼\" autocomplete=\"current-password\" required placeholder=\"密碼\"></label><button type=\"submit\">登入</button></form><details><summary>忘記密碼｜聯絡管理員</summary><p>若忘記密碼，請聯絡原會員管理員協助重設。請勿提供您的密碼。</p></details></section><p class=\"foot\">免費非營利會員操練・雷允澤</p></main>"+'</html>'
def page(title,body):return '<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+esc(title)+'</title>'+STYLE+'<main><h1>未來當沖王</h1><small>AI 智能操練｜正式排名與私人操練分開</small>'+body+'</main></html>'
def form(csrf,op,inner):return '<form method="post" action="/"><input type="hidden" name="csrf" value="'+esc(csrf)+'"><input type="hidden" name="op" value="'+op+'">'+inner+'</form>'
def password_form(csrf):
    return form(csrf,'change_password','<input type="password" name="old_password" autocomplete="current-password" required placeholder="目前密碼"><input type="password" name="password" autocomplete="new-password" minlength="10" required placeholder="新密碼（至少10字，含英文字母及數字）"><input type="password" name="confirm_password" autocomplete="new-password" minlength="10" required placeholder="再次輸入新密碼"><button>修改密碼</button>')
def options():return ''.join(f'<option value="{m}">{label}</option>' for m,label in [(1,'一個月'),(3,'三個月'),(6,'半年'),(12,'一年')])
def board(c,month=None,kind=None):
    month=rank_month(month)
    out=''
    for k,title in [('profit','收益榜'),('win','勝率榜'),('reverse','反指標榜（勝率由低至高）')]:
        if kind and kind!=k:continue
        rows=rank(c,k,month);out+=f'<section><h2>{title}</h2><p>{month}｜當月至少 {MIN_TRADES} 筆有效交易；僅正式題庫，模擬淨損益。</p><div class="scroll"><table><tr><th>名次</th><th>暱稱</th><th>交易數</th><th>勝率</th><th>淨收益</th></tr>'
        for i,r in enumerate(rows,1):out+=f'<tr><td>{i}</td><td>{esc(r["nickname"])}</td><td>{r["trades"]}</td><td>{r["wins"]/r["trades"]:.1%}</td><td>{r["net"]:,}</td></tr>'
        if not rows:out+='<tr><td colspan="5">暫無達標會員</td></tr>'
        out+='</table></div></section>'
    return out
KING_HOME_STYLE="<style>\nbody:has(#king-member-home){min-height:100vh;background:radial-gradient(ellipse at 10% 0%,#20164c,transparent 55%),linear-gradient(150deg,#0c1730,#080e1b)}\nmain:has(#king-member-home){padding:12px 12px 24px;max-width:600px}\nmain:has(#king-member-home)>h1,main:has(#king-member-home)>small{display:none}\n#king-home-banner{margin:0 0 15px;border:1px solid #56d5f2;border-radius:18px;padding:9px;background:radial-gradient(ellipse at 15% 20%,#42152e,transparent 65%),linear-gradient(145deg,#1f1640,#09192a);box-shadow:0 0 15px #38cfea30;overflow:hidden}\n#king-home-banner .scene{display:flex;align-items:center;gap:10px;min-width:0}\n#king-home-banner picture{display:block;flex:0 0 47%;min-width:0;aspect-ratio:144/122;overflow:hidden;border-radius:11px;background:#100b2b}\n#king-home-banner picture img{display:block;width:100%;height:100%;object-fit:contain}\n#king-home-banner .copy{min-width:0;padding:4px 7px 8px}\n#king-home-banner .name{font-size:clamp(20px,5.6vw,34px);line-height:1.2;font-weight:900;color:#ffdb86;text-shadow:0 0 12px #e7a13478;white-space:nowrap}\n#king-home-banner .sub{font-size:clamp(11px,3vw,15px);color:#64e6f9;margin:7px 0;line-height:1.4}\n#king-home-banner .credit{font-size:11px;color:#b9c8e1}\n#king-home-banner figcaption{text-align:center;font-size:10px;color:#b6c4e0;padding-top:5px}\n#king-member-home{padding:15px;background:linear-gradient(155deg,#111b35,#101525);border:1px solid #42619b;border-radius:20px;box-shadow:0 0 16px #3869a733}\n#king-member-home h2{font-size:clamp(19px,5vw,25px);color:#ffd783;margin:0 0 3px}\n#king-member-home p{color:#bdcce4;margin:5px 0}\n#king-member-home .hub{gap:12px;margin:12px 0}\n#king-member-home .hub a{--accent:#ffbd4d;--glow:#704400;display:flex;min-height:132px;padding:13px 10px;border:1.5px solid var(--accent);border-radius:17px;background:linear-gradient(140deg,var(--glow),#10182d 65%);box-shadow:0 0 11px color-mix(in srgb,var(--accent) 27%,transparent),inset 0 0 16px #ffffff08;color:#f8fbff;overflow-wrap:anywhere}\n#king-member-home .hub a:nth-child(2){--accent:#26e5ff;--glow:#075366}\n#king-member-home .hub a:nth-child(3){--accent:#ff65c5;--glow:#60194d}\n#king-member-home .hub a:nth-child(4){--accent:#bfa0ff;--glow:#3b246b}\n#king-member-home .hub a span{font-size:34px;color:var(--accent);line-height:1.2;text-shadow:0 0 12px var(--accent)}\n#king-member-home .hub a strong{font-size:clamp(17px,4.5vw,22px);color:#fff}\n#king-member-home .hub a small{font-size:12px;color:#d3def3}\n#future-king-update{display:block;border:1px solid #91f76a;border-radius:12px;padding:12px 8px;text-align:center;background:linear-gradient(110deg,#193b33,#142336);color:#b2ff84;text-decoration:none;font-weight:700;margin:10px 0;box-shadow:0 0 10px #91f76a26}\n</style>"
KING_HOME_BANNER="<figure id=\"king-home-banner\"><div class=\"copy\"><div class=\"name\">未來當沖王</div><div class=\"sub\">AI 智能操練・短線實戰 · 雷允澤</div></div>"+KING_LIVE_SCENE+"<figcaption>模擬動畫・非實際獲利</figcaption></figure>"
def member_home(c,u,csrf):
    total,_,remaining=ranked_counts(c,u['id'])
    return KING_HOME_STYLE+KING_HOME_BANNER+f"""<style>.hub{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin:18px 0}}.hub a{{display:flex;flex-direction:column;justify-content:space-between;min-height:142px;padding:17px 12px;border:1px solid #405775;border-radius:16px;background:linear-gradient(145deg,#1c314a,#142033);text-decoration:none;color:#f4e3be}}.hub strong{{font-size:19px}}.hub span{{font-size:28px;color:#e6bd72}}.hub small{{font-size:12px}}</style><section id="king-member-home" data-member-home="1"><h2>歡迎，{esc(u['nickname'])}</h2><p>選擇操練模式</p><div class="hub"><a href="/app/private"><span>▤</span><strong>私人操練</strong><small>自選股票・不計排行</small></a><a href="/?screen=trade"><span>▥</span><strong>正式操盤</strong><small>{remaining} 道未練習題目</small></a><a href="/?screen=rankings"><span>♜</span><strong>排行榜</strong><small>每月收益、勝率、反指標</small></a><a href="/?screen=settings"><span>⚙</span><strong>設定</strong><small>會員・更新・關於</small></a></div><a id="future-king-update" href="/app/update">↻ 一鍵更新｜保留原有資料</a><small>中央正式題庫 {total}/{RANKED_TARGET} 題｜免費非營利</small></section>"""
def member_rankings(c,month=None,kind=None):
    month=rank_month(month);kind=kind if kind in ('profit','win','reverse') else None
    suffix='&amp;kind='+kind if kind else ''
    out='<section><a href="/">← 返回首頁</a><h2>正式操盤排行榜</h2><p>每月1日00:00（台灣時間）開始新榜；依完成交易時間計入月份。歷史紀錄不刪除。</p><div class="rank-tools">'
    for k,label in [('profit','收益榜'),('win','勝率榜'),('reverse','反指標榜')]:out+=f'<a style="margin:6px" href="/?screen=rankings&amp;month={month}&amp;kind={k}">{label}</a>'
    out+='</div><form method="get" action="/"><input type="hidden" name="screen" value="rankings">'
    if kind:out+=f'<input type="hidden" name="kind" value="{kind}">'
    out+='<label>追溯歷史榜單 <select name="month">'
    for m in sorted(set(rank_months(c)+[month]),reverse=True):out+=f'<option value="{m}"'+(' selected' if m==month else '')+'>'+m+('（本月）' if m==rank_month() else '')+'</option>'
    out+='</select></label><button>查詢</button></form><a href="/?screen=rankings">回本月三榜</a></section>'
    return out+board(c,month,kind)
RANKED_STYLE="""<style>
main:has(.ranked-trade){padding:7px;max-width:760px}main:has(.ranked-trade)>h1,main:has(.ranked-trade)>small{display:none}
.ranked-trade{margin:3px 0;padding:7px;border-radius:10px;background:#101b2a;font-size:13px;line-height:1.3;font-variant-numeric:tabular-nums}
.ranked-trade h2{font-size:17px;margin:0 0 4px}.rank-top,.rank-quote,.rank-pnl{display:flex;justify-content:space-between;align-items:center;gap:5px}
.rank-quote{padding:3px 6px;margin:3px 0;background:#0e1826;border-radius:6px}.rank-price{font-size:24px;color:#f4d18a;font-weight:800}
.rank-tools{display:flex;gap:4px;flex-wrap:wrap;margin:3px 0}.rank-tools a{display:inline-block;padding:5px 8px;border:1px solid #405670;background:#1b2a40;border-radius:6px;text-decoration:none;font-size:12px;color:#e9eef7}.rank-tools a.active{background:#31557a;border-color:#81b6e8}
.rank-chart,.rank-indicator{background:#0e1826;border:1px solid #28374c;border-radius:7px;overflow:hidden;margin:2px 0}
.rank-chart svg{display:block;width:100%;height:clamp(158px,30dvh,320px)}.rank-indicator svg{display:block;width:100%;height:clamp(40px,7dvh,78px)}
.rank-indicator.macd svg{height:clamp(44px,8dvh,90px)}.rank-indicator-head{display:flex;flex-wrap:wrap;gap:4px 8px;padding:3px 6px 0;font-size:11px}
.rank-pnl{border:1px solid #425771;border-radius:8px;padding:5px 7px;margin:4px 0;background:#101b2a}.rank-pnl strong.amount{font-size:24px;line-height:1.15}.rank-pnl small{font-size:10px}
.rank-orders{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:4px;margin:3px 0}.rank-orders form{margin:0}.rank-orders button{width:100%;margin:0;min-height:40px;padding:5px 3px;font-size:13px;font-weight:700}.rank-orders .wide{grid-column:1/-1}.rank-orders button:disabled{opacity:.35}
.rank-long{background:#702f42;border-color:#ff687a}.rank-short{background:#174b43;border-color:#38d7a0}.rank-skip{background:#40351e;border-color:#ac8c49;color:#ffda87}.rank-next{background:#274467;border-color:#81b6e8}
.rank-pos{color:#ff687a}.rank-neg{color:#38d7a0}.rank-muted{color:#9aabc0;font-size:11px}.rank-meta{display:flex;gap:7px;flex-wrap:wrap;margin:3px 0}
.rank-tools button{display:inline-block;padding:5px 8px;margin:0;border:1px solid #405670;background:#1b2a40;border-radius:6px;color:#e9eef7;font-size:12px;font-weight:650;min-height:28px}.rank-tools button.selected{background:#31557a;border-color:#81b6e8}.rank-tools [hidden]{display:none!important}
.rank-interactive .rank-chart svg,.rank-interactive .rank-indicator svg{display:none}
.rank-interactive canvas{display:block;width:100%;background:#0e1826;touch-action:none;user-select:none;-webkit-user-select:none}
#dynChart{height:clamp(168px,32dvh,340px)}#dynRsi{height:clamp(44px,7dvh,82px)}#dynMacd{height:clamp(48px,8dvh,94px)}
#dynRsiValue,.rank-indicator:not(.macd) strong{color:#c9a5ff;font-weight:700}.rank-indicator.macd strong,#dynDifValue{color:#e6bd72}#dynDeaValue{color:#80b6ff}.pos{color:#ff687a}.neg{color:#38d7a0}#dynIndicatorTime{display:block;font-size:11px;text-align:center;color:#9aabc0;padding:0 6px 2px}
#dynViewStatus{font-size:11px;color:#9aabc0;align-self:center}.rank-full{position:fixed;inset:0;z-index:1000;margin:0;overflow:auto;border-radius:0;padding:6px 7px max(6px,env(safe-area-inset-bottom));background:#090f1b;overscroll-behavior:contain}.rank-full-body{overflow:hidden}.rank-full .rank-meta,.rank-full .rank-review{display:none}.rank-full .rank-tools{gap:3px}.rank-full .rank-tools button,.rank-full .rank-tools a{padding:3px 5px;font-size:11px}
#rank-client-status{color:#ffda87;padding:5px}.rank-orders button{min-height:42px}
@media(max-height:650px){#dynChart{height:clamp(132px,28dvh,210px)}#dynRsi{height:40px}#dynMacd{height:44px}}
.rank-review{border:1px solid #47617d;border-radius:7px;padding:6px;margin:4px 0;color:#b9d7ee}.ranked-trade details{margin:6px 0}.ranked-trade summary{cursor:pointer;color:#c2d5ed}
@media(max-height:650px){.rank-chart svg{height:clamp(132px,28dvh,210px)}.rank-indicator svg{height:40px}.rank-indicator.macd svg{height:44px}}
</style>"""
RANK_NAMES={'2454':'聯發科','3661':'世芯-KY','3711':'日月光投控','2408':'南亞科','2449':'京元電子','2327':'國巨','6770':'力積電','00631L':'元大台灣50正2','2886':'兆豐金','2880':'華南金'}
def rank_period(value):return value if value in ('1','5','D') else '1'
def rank_view(value):return value if value in ('30','90','all','auto') else '90'
def rank_speed(value):return value if value in ('0.5','1','2.5','5') else '0'
def rank_clock(m):return f'{m//60:02}:{m%60:02}'
def rank_aggregate(rows):
    return [rows[-1][0],rows[0][1],str(max(Decimal(r[2]) for r in rows)),str(min(Decimal(r[3]) for r in rows)),rows[-1][4],sum(int(r[5]) for r in rows)]
def rank_bars(rows,period):
    if not rows:return []
    if period=='1':return rows
    if period=='D':return [rank_aggregate(rows)]
    groups={}
    for r in rows:
        m=r[0];key=m if m>=810 else 540+((m-540+4)//5)*5
        groups.setdefault(key,[]).append(r)
    # In-progress 5m candle includes only revealed minutes, with actual last-known time.
    return [rank_aggregate(v) for v in groups.values()]
def rank_indicators(rows):
    rs=[];dif=[];dea=[];hist=[];gain=loss=0.;e12=e26=signal=None;sum12=sum26=sum_signal=0.;ns=0
    closes=[float(r[4]) for r in rows]
    for i,c in enumerate(closes):
        rv=None
        if i:
            d=c-closes[i-1];up=max(d,0);down=max(-d,0)
            if i<=14:
                gain+=up;loss+=down
                if i==14:gain/=14;loss/=14
            else:gain=(gain*13+up)/14;loss=(loss*13+down)/14
            if i>=14:rv=50 if gain==loss==0 else 100 if loss==0 else 100-100/(1+gain/loss)
        if i<12:
            sum12+=c
            if i==11:e12=sum12/12
        else:e12=(e12*11+c*2)/13
        if i<26:
            sum26+=c
            if i==25:e26=sum26/26
        else:e26=(e26*25+c*2)/27
        d=e12-e26 if e12 is not None and e26 is not None else None
        if d is not None:
            ns+=1
            if ns<=9:
                sum_signal+=d
                if ns==9:signal=sum_signal/9
            else:signal=(signal*8+d*2)/10
        rs.append(rv);dif.append(d);dea.append(signal);hist.append(d-signal if d is not None and signal is not None else None)
    return rs,dif,dea,hist
def rank_svg(rows,view,marks=(),review_cut=None):
    if not rows:return ''
    n=len(rows);start=0 if view=='all' else max(0,n-int(view));shown=rows[start:]
    L,R=12,62;W,H=480,242;top,bottom,volbottom=12,166,218
    step=(W-L-R)/len(shown);x=lambda i:L+(i+.5)*step
    lo=min(float(r[3]) for r in shown);hi=max(float(r[2]) for r in shown);pad=max((hi-lo)*.07,abs(hi)*.001,.01);lo-=pad;hi+=pad
    y=lambda p:top+(hi-float(p))/(hi-lo)*(bottom-top)
    maxv=max(1,max(int(r[5]) for r in shown))
    p=['<svg viewBox="0 0 480 242" role="img" aria-label="K線與成交量" preserveAspectRatio="none">']
    for k in range(5):
        price=hi-(hi-lo)*k/4;Y=y(price)
        p.append(f'<path d="M{L} {Y:.2f}H{W-R}" stroke="#263449" stroke-dasharray="3 4"/><text x="{W-R+4}" y="{Y+4:.2f}" fill="#9aabc0" font-size="10">{price:.2f}</text>')
    if review_cut is not None:
        j=next((i for i,r in enumerate(shown) if r[0]>review_cut),len(shown))
        cut=L+j*step
        if j<len(shown):p.append(f'<rect x="{cut:.2f}" y="{top}" width="{W-R-cut:.2f}" height="{volbottom-top}" fill="#81cbff" opacity=".09"/>')
    for i,r in enumerate(shown):
        X=x(i);o,h,l,c=map(float,r[1:5]);col='#ff687a' if c>=o else '#38d7a0';w=max(.6,min(20,step*.68));vh=int(r[5])/maxv*42
        p.append(f'<line x1="{X:.2f}" x2="{X:.2f}" y1="{y(h):.2f}" y2="{y(l):.2f}" stroke="{col}"/><rect x="{X-w/2:.2f}" y="{min(y(o),y(c)):.2f}" width="{w:.2f}" height="{max(1,abs(y(c)-y(o))):.2f}" fill="{col}"/><rect x="{X-w/2:.2f}" y="{volbottom-vh:.2f}" width="{w:.2f}" height="{vh:.2f}" fill="{col}" opacity=".65"/>')
    for window,col in ((5,'#e6bd72'),(10,'#80b6ff')):
        pts=[]
        for i in range(len(shown)):
            j=start+i
            if j>=window-1:pts.append(f'{x(i):.2f},{y(sum(float(r[4]) for r in rows[j-window+1:j+1])/window):.2f}')
        if len(pts)>1:p.append(f'<polyline points="{" ".join(pts)}" stroke="{col}" stroke-width="1.3" fill="none"/>')
    for k,(minute,price,label,col) in enumerate(marks):
        # Locate the containing candle in the full series BEFORE clipping the viewport.
        # A trade outside the visible window must never be drawn on its first candle.
        absolute=next((i for i,r in enumerate(rows) if r[0]>=minute),None)
        if absolute is not None and absolute>=start and lo<=float(price)<=hi:
            X=x(absolute-start);Y=y(price)
            anchor='end' if X>W-R-72 or k==0 and len(marks)>1 and X>L+72 else 'start'
            tx=max(L+2,min(W-R-2,X+(-6 if anchor=='end' else 6)))
            ty=max(top+11,min(bottom-3,Y+(13 if k else -8)))
            p.append(f'<g data-trade-minute="{minute}" data-trade-label="{esc(label)}"><title>{esc(label)} {rank_clock(minute)} {esc(price)} 元</title><line x1="{X:.2f}" x2="{X:.2f}" y1="{top}" y2="{volbottom}" stroke="{col}" stroke-dasharray="3 3"/><circle cx="{X:.2f}" cy="{Y:.2f}" r="4" fill="{col}" stroke="#142033" stroke-width="1"/><text x="{tx:.2f}" y="{ty:.2f}" text-anchor="{anchor}" font-size="11" font-weight="bold" fill="{col}" stroke="#142033" stroke-width="2.2" paint-order="stroke">{esc(label)} {esc(price)}</text></g>')
    for i in sorted({0,(len(shown)-1)//2,len(shown)-1}):
        p.append(f'<text x="{max(25,min(W-R-20,x(i))):.2f}" y="235" text-anchor="middle" fill="#9aabc0" font-size="10">{rank_clock(shown[i][0])}</text>')
    return ''.join(p)+'</svg>'
def rank_indicator_svg(series,view,rsi=False):
    n=len(series[0]);start=0 if view=='all' else max(0,n-int(view));size=max(1,n-start);L,R,W=12,62,480;dx=(W-L-R)/size;x=lambda i:L+(i+.5)*dx
    nums=[v for seq in series for v in seq[start:] if v is not None]
    lo,hi=(0,100) if rsi else (min([0]+nums),max([0]+nums))
    if hi==lo:lo-=.01;hi+=.01
    y=lambda v:5+(hi-v)/(hi-lo)*44
    p=['<svg viewBox="0 0 480 56" preserveAspectRatio="none" role="img" aria-label="'+('RSI' if rsi else 'MACD')+'">']
    for v in ([30,50,70] if rsi else [0]):
        Y=y(v);p.append(f'<path d="M{L} {Y:.2f}H{W-R}" stroke="#263449" stroke-dasharray="3 4"/><text x="{W-R+4}" y="{Y+3:.2f}" fill="#9aabc0" font-size="9">{v}</text>')
    if not rsi:
        for i,v in enumerate(series[2][start:]):
            if v is not None:
                Y=y(v);zero=y(0);p.append(f'<rect x="{x(i)-dx*.3:.2f}" y="{min(Y,zero):.2f}" width="{max(.5,dx*.6):.2f}" height="{max(.5,abs(Y-zero)):.2f}" fill="{("#ff687a" if v>=0 else "#38d7a0")}" opacity=".7"/>')
    for seq,col in zip(series,('#c9a5ff',) if rsi else ('#e6bd72','#80b6ff')):
        pts=[f'{x(i):.2f},{y(v):.2f}' for i,v in enumerate(seq[start:]) if v is not None]
        if len(pts)>1:p.append(f'<polyline points="{" ".join(pts)}" stroke="{col}" stroke-width="1.4" fill="none"/>')
    if not nums:p.append('<text x="18" y="18" fill="#9aabc0" font-size="11">K線數量不足</text>')
    return ''.join(p)+'</svg>'
def rank_fmt(v):return '—' if v is None else f'{v:.2f}'
def rank_link(period,view,speed,label,active=False):
    return f'<a class="{"active" if active else ""}" href="/?screen=trade&amp;period={period}&amp;view={view}&amp;speed={speed}">{esc(label)}</a>'
def rank_button(csrf,op,label,cls,period,view,speed,a=None,disabled=False,wide=False):
    if disabled:return f'<div class="{"wide" if wide else ""}"><button class="{cls}" type="button" disabled>{esc(label)}</button></div>'
    extra=f'<input type="hidden" name="period" value="{period}"><input type="hidden" name="view" value="{view}"><input type="hidden" name="speed" value="{speed}">'
    if a is not None:extra+=f'<input type="hidden" name="expected_attempt" value="{a["id"]}"><input type="hidden" name="expected_idx" value="{a["idx"]}">'
    if op=='next' and speed!='0':extra+=f'<input type="hidden" name="auto_delay" value="{speed}">'
    return '<div class="'+('wide' if wide else '')+'">'+form(csrf,op,extra+f'<button class="{cls}"'+(' id="rank-step"' if op=='next' else ' id="rank-first"' if op=='start' and a is None and not wide else '')+'>'+esc(label)+'</button>')+'</div>'
def rank_trade(c,u,csrf,a,period,view,speed,review=False):
    bars=json.loads(a['bars']);idx=a['idx'];known=bars if review else bars[:idx+1];b=bars[idx];shown=rank_bars(known,period)
    rs,dif,dea,hist=rank_indicators(shown);side=a['side'];entry=bars[a['entry']] if a['entry'] is not None else None
    exitbar=bars[a['exit']] if review and a['exit'] is not None else None
    marks=[]
    if entry:marks.append((entry[0],entry[4],'買入' if side=='long' else '現賣沖','#ff8c9c' if side=='long' else '#38d7a0'))
    if exitbar and entry:marks.append((exitbar[0],exitbar[4],'賣出' if side=='long' else '買回','#38d7a0' if side=='long' else '#ff8c9c'))
    pnl=a['net'] if review else net_pnl(side,entry[4],b[4]) if entry and side in ('long','short') else None
    ret=pnl/(float(entry[4])*5000)*100 if pnl is not None and entry else None
    pos='做多5張' if side=='long' else '做空5張' if side=='short' else '空手'
    label='已結算｜'+RANK_NAMES.get(a['symbol'],a['symbol'])+' '+a['symbol']+' '+a['day'] if review else '正式動態盲測｜股票與日期隱藏'
    out=f'<div class="rank-top"><strong>{esc(label)}</strong><small>{rank_clock(b[0])} {"已結算" if review else "模擬行情"}</small></div><div class="rank-quote"><div><small>目前回放股價</small> <strong class="rank-price">{esc(b[4])} 元</strong></div><small>已揭露 {len(known)} 根</small></div>'
    out+='<div class="rank-tools">'+''.join(rank_link(p,view,speed,n,p==period) for p,n in [('1','1分K'),('5','5分K'),('D','日K')])+''.join(rank_link(period,v,speed,n,v==view) for v,n in [('30','＋放大'),('90','－縮小'),('all','全圖')])+'</div>'
    if not review:out+='<div class="rank-tools">'+''.join(rank_link(period,view,v,n,v==speed) for v,n in [('0','暫停'),('5','正常'),('2.5','2倍'),('1','5倍'),('0.5','10倍')])+'</div>'
    if period=='D':out+='<p class="rank-muted">日K為本題當日已揭露行情合成；尚未提供前期日K背景。</p>'
    elif period=='5' and not review:out+='<small class="rank-muted">當前5分K只含已揭露分鐘。</small>'
    out+='<div class="rank-chart">'+rank_svg(shown,view,marks,b[0] if review else None)+'</div>'
    if review and marks:
        out+='<div class="rank-meta" aria-label="成交點位">'+''.join(f'<small style="color:{col}">● {esc(label)} {rank_clock(minute)}｜{esc(price)} 元</small>' for minute,price,label,col in marks)+'</div>'
        if period=='D':out+='<small class="rank-muted">日K為單根合成K線；切換1分K可查看精確成交時間。</small>'
        elif view!='all':out+='<small class="rank-muted">縮放可能隱藏較早成交點；點擊全圖可查看完整進出場。</small>'
    out+=f'<div class="rank-indicator"><div class="rank-indicator-head"><strong style="color:#c9a5ff">RSI(14) {rank_fmt(rs[-1])}</strong><small>30 / 50 / 70</small></div>'+rank_indicator_svg([rs],view,True)+'</div>'
    out+=f'<div class="rank-indicator macd"><div class="rank-indicator-head"><strong style="color:#e6bd72">MACD(12,26,9)</strong><span>DIF {rank_fmt(dif[-1])}</span><span>DEA {rank_fmt(dea[-1])}</span><span>柱 {rank_fmt(hist[-1])}</span></div>'+rank_indicator_svg([dif,dea,hist],view)+'</div>'
    color='rank-pos' if pnl is not None and pnl>0 else 'rank-neg' if pnl is not None and pnl<0 else ''
    amount='—' if pnl is None else f'{pnl:+,} 元'
    out+=f'<div class="rank-pnl"><div><strong>{"本題已實現淨損益" if review else "目前預估淨損益"}</strong><br><small>模擬成交・含雙邊手續費</small></div><div style="text-align:right"><strong class="amount {color}">{amount}</strong><br><small>{("—" if ret is None else f"{ret:+.2f}%")}</small></div></div>'
    out+='<div class="rank-orders">'
    for op,n,cl,allowed in [('long','↑ 買入做多 5張','rank-long',not side),('short','↓ 現賣沖 5張','rank-short',not side),('close','賣出平倉 5張','rank-short',side=='long'),('close','買回平倉 5張','rank-long',side=='short')]:
        out+=rank_button(csrf,op,n,cl,period,view,speed,a,disabled=review or not allowed)
    if review:
        _,_,remaining=ranked_counts(c,u['id'])
        out+=rank_button(csrf,'start','下一題 →','rank-next','1','90','5',disabled=not remaining,wide=True)
        out+='<div class="wide"><small class="rank-muted">正式題目不可重作計分；可返回私人操練練習。</small></div>'
    else:
        out+=rank_button(csrf,'skip','跳過今日・不進場','rank-skip',period,view,'0',a,disabled=bool(side),wide=True)
        out+=rank_button(csrf,'next','下一分鐘','rank-next',period,view,speed,a,wide=True)
    out+='</div>'
    out+=f'<div class="rank-meta"><small>持倉：{esc(pos)}</small><small>進場價：{esc(entry[4]) if entry else "—"}</small><small>平倉價：{esc(exitbar[4]) if exitbar and entry else "—"}</small><small>單量：5張</small></div>'
    if review:out+='<div class="rank-review">全日走勢已公開，淡藍區為結算後行情；買入／賣出或現賣沖／買回標示實際模擬成交點，不改變已記錄的正式損益。</div>'
    out+='<small class="rank-muted">紅K上漲・綠K下跌｜MA5 金色、MA10 藍色。單邊手續費0.1425%；未模擬交易稅、滑價與券源。</small>'
    # Never serialize future bars: only known is sent until the server commits settlement.
    payload={'id':a['id'],'idx':idx,'period':period,'view':view,'done':review,'bars':known,'shown':shown,'side':side,'entry':entry,'exit':exitbar}
    out+='<div hidden data-rank-payload="'+esc(json.dumps(payload,separators=(',',':')))+'"></div><script src="/ranked-replay.js" defer></script>'
    return out
def member_page(c,u,csrf,period='1',view='90',speed='0'):
    if u['must_change']:
        return '<section><h2>首次登入｜請先修改密碼</h2><p>為保護帳號，請將初始密碼改為至少10字、含英文與數字的新密碼，再重新登入。</p>'+password_form(csrf)+form(csrf,'logout','<button>登出</button>')+'</section>'
    a=attempt(c,u['id']);total,screened,remaining=ranked_counts(c,u['id'])
    out=RANKED_STYLE+f'<section class="ranked-trade"><h2>正式排行操練</h2><small>中央正式題庫：{total} / {RANKED_TARGET} 題｜尚可操練：{remaining} 題｜免費非營利</small>'
    if a:out+=rank_trade(c,u,csrf,a,period,'90' if view=='auto' else view,speed)
    else:
        r=c.execute('SELECT a.*,q.symbol,q.day,q.bars FROM attempts a JOIN questions q ON q.id=a.question_id WHERE user_id=? AND done=1 ORDER BY a.id DESC LIMIT 1',(u['id'],)).fetchone()
        if r:out+=rank_trade(c,u,csrf,r,period,'all' if view=='auto' else view,'0',True)
        elif remaining:out+='<div class="rank-orders">'+rank_button(csrf,'start','開始真實歷史操練','rank-next','1','90','5',wide=True).replace('<button class="rank-next"','<button id="rank-first" class="rank-next"',1)+'</div><script src="/ranked-replay.js" defer></script>'
        else:out+='<p>目前沒有尚未操練的正式題目。中央題庫持續驗證與更新，私人操練不計入正式排行榜。</p>'
    return out+'</section><p style="text-align:center;margin:8px"><a href="/">← 返回首頁</a></p>'
def member_settings(c,u,csrf):
    if u['must_change']:return member_page(c,u,csrf)
    total,screened,remaining=ranked_counts(c,u['id'])
    out='<section><h2>設定</h2><a href="/">← 返回首頁</a><p>會員：'+esc(u['nickname'])+'<br>帳號：'+esc(u['account'])+'<br>使用期限：'+fmt(u['expires'])+'</p>'
    out+=f'<p>中央正式題庫：{total} / {RANKED_TARGET} 題｜尚可操練：{remaining} 題</p>'
    out+='<p><a href="/app/update">一鍵更新</a></p><p><a href="/app/changelog">更新日誌</a></p><p><a href="/app/about">關於版本及作者</a></p><details><summary>帳號及密碼管理</summary>'+password_form(csrf)+form(csrf,'logout','<button>登出</button>')+'</details></section>'
    return out
def parse_member_expiry(value):
    # datetime-local is interpreted in the displayed Taiwan timezone, never server UTC.
    if not re.fullmatch(r'20[0-9]{2}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}',value or ''):
        raise ValueError('期限格式錯誤')
    stamp=dt.datetime.strptime(value,'%Y-%m-%dT%H:%M').replace(tzinfo=TZ)
    return int(stamp.timestamp())

def admin_page(c,u,csrf):
    out='<section><h2>管理後台</h2>'+form(csrf,'logout','<button>登出</button>')+form(csrf,'change_password','<input type="password" name="old_password" required placeholder="原管理員密碼"><input type="password" name="password" required placeholder="新密碼（至少10字）"><button>修改管理員密碼</button>')+form(csrf,'create','<input name="account" inputmode="numeric" pattern="09[0-9]{8}" maxlength="10" placeholder="會員手機號碼" required><input name="nickname" placeholder="暱稱（可留空）"><input type="password" name="password" placeholder="初始密碼（至少8字）" required><select name="months">'+options()+'</select><button>新增會員</button>')+'</section><section><h2>會員管理</h2>'
    for r in c.execute("SELECT * FROM users WHERE role='member' ORDER BY id DESC"):
        hidden=f'<input type="hidden" name="id" value="{r["id"]}">'
        current=dt.datetime.fromtimestamp(r['expires'],TZ).strftime('%Y-%m-%dT%H:%M')
        out+='<div class="member-edit"><p>'+esc(r['account'])+'｜'+esc(r['nickname'])+'｜目前到期：'+fmt(r['expires'])+'｜'+('有效' if active(r) else '停用／到期')+'</p>'
        out+=form(csrf,'set_expiry',hidden+'<label>使用期限（台灣時間）<input type="datetime-local" name="expires_at" value="'+esc(current)+'" required step="60"></label><button type="submit" class="save-expiry">儲存使用期限</button><small>直接設定到期日期及時間；不會自動加月。到期後停止會員授權。</small>')
        out+=form(csrf,'renew',hidden+'<label>快速延長 <select name="months">'+options()+'</select></label><button type="submit">確認續期</button>')
        out+=form(csrf,'toggle',hidden+'<button>'+('停用' if r['active'] else '啟用')+'</button>')+form(csrf,'reset',hidden+'<input type="password" name="password" placeholder="新密碼" required><button>重設密碼</button>')+'</div>'
    total,screened,_=ranked_counts(c)
    out+=f'</section><section><h2>正式題庫進度</h2><p>已匯入：{total} / {RANKED_TARGET} 題｜已通過90%漲跌停檢查：{screened} 題</p><p>90%及以上排除；尚未驗證或授權的行情不可匯入。</p>'
    stats=cache_stats(c);out+='</section><section><h2>中央行情題庫</h2><p>共享行情：'+('已開啟' if market_ready() else '尚未取得授權')+'｜快取壓縮容量 '+str(round(stats['compressed_bytes']/1048576,2))+' MB / 200 MB</p><div class="scroll"><table><tr><th>週期</th><th>品質</th><th>股票日期數</th></tr>'+''.join('<tr><td>'+esc(r['tf'])+'</td><td>'+esc(r['quality'])+'</td><td>'+str(r['n'])+'</td></tr>' for r in stats['groups'])+'</table></div><p>結構完整不等於正式題庫認證；空資料及缺根會安排重查。</p></section>'
    chosen=c.execute('SELECT u.account FROM market_personal_owner p JOIN users u ON u.id=p.user_id WHERE p.singleton=1').fetchone()
    opts='<option value="">關閉本人專用行情</option>'
    for r in c.execute("SELECT * FROM users WHERE role='member' ORDER BY id"):
        if usable(r) and phone_account(r['account']):
            opts+='<option value="'+esc(r['account'])+'"'+(' selected' if chosen and chosen['account']==r['account'] else '')+'>'+esc(r['account'])+'</option>'
    out+='<section><h2>API 持有人專用下載</h2><p>僅供富果金鑰持有人本人帳號使用，其他會員不可使用這組金鑰。此模式不寫入中央共享行情快取，亦不加入正式排行榜。請勿選擇他人帳號。</p><p>目前設定：'+(esc(chosen['account']) if chosen else '未設定')+'</p>'+form(csrf,'set_personal_owner','<select name="owner_account">'+opts+'</select><p><label><input type="checkbox" name="owner_confirm" value="yes">我確認選定帳號為富果金鑰持有人本人，僅個人使用</label></p><input type="password" name="admin_password" required autocomplete="current-password" placeholder="管理員密碼"><button>儲存本人專用權限</button>')+'</section>'
    return out+board(c)
class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup();self.connection.settimeout(15)
    def log_message(self,*a):pass
    def send(self,body,status=200,cookie=None):
        raw=body.encode();self.send_response(status);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','same-origin');self.send_header('X-Frame-Options','DENY');self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; script-src 'self'; connect-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        if cookie:self.send_header('Set-Cookie',cookie)
        if getattr(self,'login_cookie',None):self.send_header('Set-Cookie',self.login_cookie);self.login_cookie=None
        self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
    def session(self,c):
        t=next((v.strip().split('=',1)[1] for v in self.headers.get('Cookie','').split(';') if v.strip().startswith('sid=')),'')
        return c.execute('SELECT u.*,s.csrf,s.token,s.expires AS session_expires FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=? AND s.expires>?',(tokenhash(t),now())).fetchone() if t else None
    def cookie(self,t,maxage=28800):return f'sid={t}; Path=/; HttpOnly; SameSite=Strict; Max-Age={maxage}'+('' if os.environ.get('TRAINING_LOCAL_HTTP')=='1' else '; Secure')
    def csrf_cookie_name(self):
        return 'login_csrf' if os.environ.get('TRAINING_LOCAL_HTTP')=='1' else '__Host-login_csrf'
    def get_login_csrf(self):
        name=self.csrf_cookie_name()+'='
        values=[v.strip()[len(name):] for v in self.headers.get('Cookie','').split(';') if v.strip().startswith(name)]
        return values[0] if len(values)==1 else ''
    def loginpage(self,msg=''):
        token=secrets.token_urlsafe(32)
        self.login_cookie=self.csrf_cookie_name()+'='+token+'; Path=/; HttpOnly; SameSite=Strict; Max-Age=600'+('' if os.environ.get('TRAINING_LOCAL_HTTP')=='1' else '; Secure')
        return king_login_page(token,msg)
    def render(self,c,u,period='1',view='90',speed='0',screen='',month=None,kind=None):
        if u['role']=='admin':body=admin_page(c,u,u['csrf'])
        elif u['must_change']:body=member_page(c,u,u['csrf'])
        elif screen=='trade':body=member_page(c,u,u['csrf'],rank_period(period),rank_view(view),rank_speed(speed))
        elif screen=='settings':body=member_settings(c,u,u['csrf'])
        elif screen=='rankings':body=member_rankings(c,month,kind)
        else:body=member_home(c,u,u['csrf'])
        return page('會員中心',body)
    def send_json(self,data,status=200):
        raw=json.dumps(data,ensure_ascii=False).encode('utf-8');self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
    def do_GET(self):
        path=urlsplit(self.path).path
        if path=='/brand/monk_trade_loop.webp':
            with open(os.path.join(os.path.dirname(__file__),'monk_trade_loop.webp'),'rb') as asset:raw=asset.read()
            self.send_response(200);self.send_header('Content-Type','image/webp');self.send_header('Cache-Control','public, max-age=3600');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw);return
        if path=='/brand/monk_robot.webp':
            with open(os.path.join(os.path.dirname(__file__),'monk_robot.webp'),'rb') as asset:raw=asset.read()
            self.send_response(200);self.send_header('Content-Type','image/webp');self.send_header('Cache-Control','public, max-age=3600');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw);return
        if path=='/ranked-replay.js':
            with open(os.path.join(os.path.dirname(__file__),'ranked_chart.js'),'rb') as script:raw=script.read()
            self.send_response(200);self.send_header('Content-Type','application/javascript; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw);return
        if path.startswith('/api/radar/'):
            with connect() as c:
                u=self.session(c)
                if not usable(u) or u['role']!='member':return self.send_json({'ready':False,'error':'membership_required'},401)
                ready=radar_owner_ready(c,u)
                if path=='/api/radar/status':
                    if urlsplit(self.path).query:return self.send_json({'error':'invalid_query'},400)
                    return self.send_json({'ready':ready,'mode':'personal' if ready else 'none','max_requests_per_minute':12 if ready else 0})
                if not ready:return self.send_json({'error':'radar_not_authorized'},403)
                try:url=radar_request(path,urlsplit(self.path).query)
                except ValueError:return self.send_json({'error':'invalid_query'},400)
                uid=u['id']
                if not market_quota(c,uid,personal=True):return self.send_json({'error':'rate_limit'},429)
            code,data=radar_fetch(url)
            with connect() as c:
                fresh=self.session(c)
                if not usable(fresh) or fresh['id']!=uid:return self.send_json({'error':'membership_required'},401)
                if not radar_owner_ready(c,fresh):return self.send_json({'error':'radar_not_authorized'},403)
            return self.send_json(data,code)
        if path.startswith('/api/market/'):
            with connect() as c:
                u=self.session(c)
                if not usable(u) or u['role']!='member':return self.send_json({'ready':False,'error':'membership_required'},401)
                mode=market_mode(c,u)
                if path=='/api/market/status':
                    # Keep compatibility with existing APK; mode is not a credential.
                    return self.send_json({'ready':mode!='none',**({'mode':mode} if mode=='personal' else {})})
                if mode=='none':return self.send_json({'error':'market_not_authorized'},403)
                try:url=market_request(path,urlsplit(self.path).query)
                except (ValueError,KeyError):return self.send_json({'error':'invalid_query'},400)
                uid=u['id']
            code,data=(cached_market(url,uid) if mode=='shared' else personal_market(url,uid))
            with connect() as c:
                fresh=self.session(c)
                if not usable(fresh) or fresh['id']!=uid:return self.send_json({'error':'membership_required'},401)
                if market_mode(c,fresh)!=mode:return self.send_json({'error':'market_not_authorized'},403)
            return self.send_json(data,code)
        if path=='/healthz':
            with connect() as c:
                ready=bool(c.execute("SELECT 1 FROM users WHERE role='admin' AND active=1 AND expires>?",(now(),)).fetchone())
            return self.send_json({'status':'ok' if ready else 'initialization_required'},200 if ready else 503)
        if path=='/api/session':
            with connect() as c:
                u=self.session(c)
                if not usable(u):return self.send_json({'active':False},401)
                remaining=min(u['expires'],u['session_expires'])-now()
                if remaining<=0:return self.send_json({'active':False},401)
                return self.send_json({'active':True,'user_id':u['id'],'role':u['role'],'expires_in':remaining})
        if path in ('/app/private','/app/update','/app/changelog','/app/about'):
            with connect() as c:
                u=self.session(c)
                if not usable(u):return self.send(self.loginpage(),401)
                return self.send(page('App 功能','<section>此功能請在 Android App 內操作。<p><a href="/">返回首頁</a></p></section>'))
        if path!='/':return self.send('Not found',404)
        try:q=parse_qs(urlsplit(self.path).query,max_num_fields=10)
        except ValueError:return self.send('Invalid query',400)
        with connect() as c:
            u=self.session(c)
            if q.get('screen',[''])[0]=='login':return self.send(self.loginpage())
            return self.send(self.render(c,u,q.get('period',['1'])[0],q.get('view',['auto'])[0],q.get('speed',['0'])[0],q.get('screen',[''])[0],q.get('month',[None])[0],q.get('kind',[None])[0]) if active(u) else self.loginpage('會員到期或未登入' if u else ''))
    def do_POST(self):
        if urlsplit(self.path).path!='/':return self.send('Not found',404)
        origin=self.headers.get('Origin');allowed=os.environ.get('TRAINING_ORIGIN') or ('http://'+self.headers.get('Host','') if os.environ.get('TRAINING_LOCAL_HTTP')=='1' else None)
        # Android WebView/Chromium form submissions can have an opaque or absent Origin.
        # Exact non-opaque origin still required; every login must prove the host-only
        # SameSite cookie and form token; all authenticated changes retain session CSRF.
        if self.headers.get('Sec-Fetch-Site')=='cross-site' or (origin not in (None,'','null') and origin!=allowed):
            print('POST_REJECT origin_or_cross_site',flush=True)
            return self.send(page('安全驗證','<section>連線來源不符，請返回會員中心重新登入。<p><a href="/">返回登入</a></p></section>'),403)
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=8192:return self.send('Invalid request',400)
            p={k:v[0] for k,v in parse_qs(self.rfile.read(n).decode(),max_num_fields=20).items()};op=p.get('op')
            with connect() as c:
                if op=='login':
                    token=p.get('login_csrf','');bound=self.get_login_csrf()
                    if not re.fullmatch(r'[A-Za-z0-9_-]{43}',token) or not re.fullmatch(r'[A-Za-z0-9_-]{43}',bound) or not hmac.compare_digest(token,bound):
                        print('POST_REJECT login_csrf',flush=True)
                        return self.send(self.loginpage('登入驗證已過期，請重新輸入帳號密碼。'),403)
                    c.execute('BEGIN IMMEDIATE');ip=self.client_address[0];r=c.execute('SELECT * FROM login_limits WHERE ip=?',(ip,)).fetchone()
                    if r and r['until']>now() and r['n']>=10:return self.send(self.loginpage('嘗試次數過多，稍後再試'),429)
                    c.execute('INSERT INTO login_limits VALUES(?,?,?) ON CONFLICT(ip) DO UPDATE SET n=excluded.n,until=excluded.until',(ip,r['n']+1 if r and r['until']>now() else 1,r['until'] if r and r['until']>now() else now()+600))
                    u=c.execute('SELECT * FROM users WHERE account=?',(p.get('account','').strip().lower(),)).fetchone();pw=p.get('password','')
                    if not u or len(pw)>128 or not verify(pw,u['pw']) or not active(u):return self.send(self.loginpage('帳密錯誤或會員已到期／停用'),401)
                    t=secrets.token_urlsafe(32);c.execute('DELETE FROM sessions WHERE expires<=?',(now(),));c.execute('INSERT INTO sessions VALUES(?,?,?,?)',(tokenhash(t),u['id'],secrets.token_urlsafe(24),now()+28800));c.execute('DELETE FROM login_limits WHERE ip=?',(ip,));c.commit();u=self.session_from_token(c,t);return self.send(self.render(c,u),cookie=self.cookie(t))
                u=self.session(c)
                if not active(u):return self.send(self.loginpage('會員已到期或登入失效'),401)
                if not hmac.compare_digest(p.get('csrf',''),u['csrf']):
                    print('POST_REJECT session_csrf',flush=True)
                    return self.send(page('安全驗證','<section>操作驗證已失效，請返回會員中心重新操作。<p><a href="/">返回</a></p></section>'),403)
                if op=='logout':c.execute('DELETE FROM sessions WHERE token=?',(u['token'],));return self.send(self.loginpage(),cookie=self.cookie('',0))
                if op=='change_password':
                    change_password(c,u,p);c.commit();return self.send(self.loginpage('密碼已變更，請重新登入'),cookie=self.cookie('',0))
                if u['must_change']:return self.send(self.render(c,u),403)
                if u['role']=='admin':
                    if op=='set_personal_owner':
                        select_personal_owner(c,u,p);c.commit();return self.send(self.render(c,u))
                    if op=='create':target=add_phone_member(c,p['account'],p.get('nickname',''),p['password'],int(p['months']))
                    else:
                        target=int(p['id']);m=c.execute("SELECT * FROM users WHERE id=? AND role='member'",(target,)).fetchone()
                        if not m:raise ValueError('會員不存在')
                        if op=='renew':
                            months=int(p['months'])
                            if months not in MONTHS:raise ValueError('期限錯誤')
                            c.execute('UPDATE users SET expires=? WHERE id=?',(expiry(max(now(),m['expires']),months),target))
                        elif op=='set_expiry':
                            stamp=parse_member_expiry(p.get('expires_at',''))
                            c.execute('UPDATE users SET expires=? WHERE id=?',(stamp,target))
                            if stamp<=now():c.execute('DELETE FROM sessions WHERE user_id=?',(target,))
                        elif op=='toggle':c.execute('UPDATE users SET active=1-active WHERE id=?',(target,));c.execute('DELETE FROM sessions WHERE user_id=?',(target,))
                        elif op=='reset':
                            if not 8<=len(p['password'])<=128:raise ValueError('密碼長度不符')
                            c.execute('UPDATE users SET pw=?,must_change=1 WHERE id=?',(hashpw(p['password']),target));c.execute('DELETE FROM sessions WHERE user_id=?',(target,))
                        else:raise ValueError('未知操作')
                    c.execute('INSERT INTO audit(actor,action,target,at) VALUES(?,?,?,?)',(u['id'],op,target,now()))
                elif op in ('start','long','short','next','close','skip'):action(c,u['id'],op,p.get('expected_attempt'),p.get('expected_idx'))
                else:return self.send('Forbidden',403)
                c.commit()
                if u['role']=='admin' and op in ('set_expiry','renew'):
                    saved=c.execute("SELECT expires FROM users WHERE id=? AND role='member'",(target,)).fetchone()
                    notice='<p class="expiry-notice" role="status">已儲存使用期限：'+esc(m['account'])+'｜'+fmt(saved['expires'])+'（台灣時間）</p>'
                    return self.send(page('會員中心',notice+admin_page(c,u,u['csrf'])))
                # A completed attempt opens the full 1m review, even after zooming or replaying 5m/D.
                if u['role']=='member' and op in ('close','next','skip') and not attempt(c,u['id']):
                    return self.send(self.render(c,u,'1','all','0','trade'))
                return self.send(self.render(c,u,p.get('period','1'),p.get('view','90'),p.get('speed','0'),'trade'))
        except (ValueError,KeyError,AssertionError,sqlite3.IntegrityError):return self.send(page('操作未完成','<section>操作未完成，請確認欄位或題庫是否充足。<p><a href="/">返回</a></p></section>'),400)
    def session_from_token(self,c,t):return c.execute('SELECT u.*,s.csrf,s.token FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=?',(tokenhash(t),)).fetchone()
if __name__=='__main__':
    import getpass
    p=argparse.ArgumentParser();p.add_argument('cmd',choices=['init-admin','serve','import']);p.add_argument('--account',default='admin');p.add_argument('--file');p.add_argument('--port',type=int,default=int(os.environ.get('PORT','8080')));p.add_argument('--bind',default=os.environ.get('TRAINING_BIND','127.0.0.1'));p.add_argument('--verified-and-authorized',action='store_true');a=p.parse_args();init()
    if a.cmd=='init-admin':
        with connect() as c:add_user(c,a.account,'管理員',getpass.getpass('管理員密碼（至少10字）: '),12,'admin')
    elif a.cmd=='import':
        if not a.verified_and_authorized or not a.file:p.error('必須確認行情已獨立驗證及獲授權，並指定檔案')
        print('匯入完整題目：',import_questions(a.file))
    else:
        if a.bind!='127.0.0.1' and (os.environ.get('TRAINING_LOCAL_HTTP')=='1' or not re.fullmatch(r'https://[A-Za-z0-9.-]+(?::[0-9]+)?',os.environ.get('TRAINING_ORIGIN',''))):p.error('非 loopback 部署必須設定正式 HTTPS TRAINING_ORIGIN 且禁止 LOCAL_HTTP')
        ThreadingHTTPServer((a.bind,a.port),Handler).serve_forever()
