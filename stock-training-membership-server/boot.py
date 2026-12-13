import os,re,threading,http.client,urllib.parse,json,secrets
from pathlib import Path
if os.getuid()==0:
    os.makedirs('/data',exist_ok=True);os.chown('/data',10001,10001)
    for name in ('training.sqlite3','training.sqlite3-wal','training.sqlite3-shm'):
        p=Path('/data')/name
        if p.exists() and not p.is_symlink():os.chown(p,10001,10001)
    os.setgroups([]);os.setgid(10001);os.setuid(10001)
import server as s
origin=os.environ.get('TRAINING_ORIGIN','')
if not re.fullmatch(r'https://[A-Za-z0-9.-]+(?::[0-9]+)?',origin) or os.environ.get('TRAINING_LOCAL_HTTP')=='1':raise SystemExit('HTTPS origin required')
s.init();created=False;password=os.environ.get('TRAINING_ADMIN_PASSWORD','')
with s.connect() as c:
    c.execute('BEGIN IMMEDIATE')
    u=c.execute("SELECT * FROM users WHERE role='admin' LIMIT 1").fetchone()
    if not u:
        if not 16<=len(password)<=128:raise SystemExit('Set TRAINING_ADMIN_PASSWORD in Railway Variables (16+ chars)')
        s.add_user(c,'admin','管理員',password,12,'admin');created=True
    elif not s.active(u):raise SystemExit('Admin account expired or disabled; operator recovery required')
    can_smoke_admin=created or bool(password and u and u['account']=='admin' and s.verify(password,u['pw']))
print('Persistent database ready; administrator exists; no test data imported.',flush=True)
with s.connect() as c:
    total,screened,_=s.ranked_counts(c)
print('RANKED_BANK_STATUS '+json.dumps({'total':total,'screened':screened,'target':s.RANKED_TARGET}),flush=True)
seed=os.environ.pop('TRAINING_PHONE_PROVISION','')
if seed:
    try:
        provision=s.provision_phone_members(seed)
        print('PHONE_PROVISION_RESULT '+json.dumps(provision),flush=True)
    except Exception as e:
        print('PHONE_PROVISION_FAIL '+type(e).__name__,flush=True)
    finally:
        del seed
httpd=s.ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('PORT','8080'))),s.Handler)
def smoke():
    def req(method,path,body=None,cookie='',request_origin=origin):
        conn=http.client.HTTPConnection('127.0.0.1',httpd.server_port,timeout=8)
        try:
            headers={'Cookie':cookie,'Origin':request_origin}
            if body is not None:headers['Content-Type']='application/x-www-form-urlencoded'
            conn.request(method,path,body,headers);res=conn.getresponse();return res.status,res.read(),res.getheader('Set-Cookie','').split(';')[0]
        finally:conn.close()
    def post(data,cookie='',request_origin=origin):
        if data.get('op')=='login':
            code,body,login_cookie=req('GET','/')
            assert code==200 and login_cookie.startswith('__Host-login_csrf=')
            token=re.search(rb'name="login_csrf" value="([^"]+)',body)[1].decode()
            data=dict(data,login_csrf=token);cookie=login_cookie
        return req('POST','/',urllib.parse.urlencode(data),cookie,request_origin)
    cookie='';test_id=None;member_cookie='';test_account='0900'+str(secrets.randbelow(1000000)).zfill(6)
    try:
        assert req('GET','/healthz')[0]==200
        assert req('GET','/api/session')[0]==401
        assert req('GET','/')[0]==200
        if can_smoke_admin:
            code,body,cookie=post({'op':'login','account':'admin','password':password})
            assert code==200 and cookie.startswith('sid=') and '管理後台'.encode() in body
            csrf=re.search(rb'name="csrf" value="([^"]+)',body)[1].decode()
            code,body,_=req('GET','/api/session',cookie=cookie);assert code==200 and json.loads(body)['role']=='admin'
            with s.connect() as c:
                if c.execute('SELECT 1 FROM users WHERE account=?',(test_account,)).fetchone():raise RuntimeError('test account collision')
            pw=secrets.token_urlsafe(24);started=s.now()
            code,_,_=post({'op':'create','csrf':csrf,'account':test_account,'nickname':'暫時部署測試','password':pw,'months':1},cookie);assert code==200
            with s.connect() as c:
                row=c.execute('SELECT * FROM users WHERE account=?',(test_account,)).fetchone();test_id=row['id'];assert s.expiry(started,1)<=row['expires']<=s.expiry(s.now(),1)
            code,body,member_cookie=post({'op':'login','account':test_account,'password':pw},request_origin='null');assert code==200
            assert '首次登入'.encode() in body
            assert req('GET','/api/session',cookie=member_cookie)[0]==401
            assert req('GET','/api/market/status',cookie=member_cookie)[0]==401
            mcsrf=re.search(rb'name="csrf" value="([^"]+)',body)[1].decode()
            newpw='TestA9'+secrets.token_urlsafe(20)
            assert post({'op':'change_password','csrf':mcsrf,'old_password':pw,'password':newpw,'confirm_password':newpw},member_cookie,request_origin='null')[0]==200
            assert req('GET','/api/session',cookie=member_cookie)[0]==401
            code,body,member_cookie=post({'op':'login','account':test_account,'password':newpw},request_origin='null');assert code==200
            code,body,_=req('GET','/?screen=rankings',cookie=member_cookie);assert code==200
            for name in ('勝率榜','收益榜','反指標榜'):assert name.encode() in body
            code,body,_=req('GET','/api/session',cookie=member_cookie);assert code==200 and json.loads(body)['role']=='member'
            assert post({'op':'renew','csrf':csrf,'id':test_id,'months':3},cookie)[0]==200
            assert post({'op':'toggle','csrf':csrf,'id':test_id},cookie)[0]==200
            assert req('GET','/api/session',cookie=member_cookie)[0]==401
        print('LIVE_LOOPBACK_SMOKE_PASS health, login page, unauthorized session'+(', admin login, create phone member, WebView null-Origin login, mandatory password change, relogin, member session, 3 boards, renew, suspend' if can_smoke_admin else ''),flush=True)
    except Exception as e:
        print('LIVE_LOOPBACK_SMOKE_FAIL '+type(e).__name__,flush=True)
    finally:
        with s.connect() as c:
            if test_id is not None:
                uid=test_id;c.execute('DELETE FROM sessions WHERE user_id=?',(uid,));c.execute('DELETE FROM audit WHERE target=?',(uid,));c.execute('DELETE FROM users WHERE id=?',(uid,))
            if cookie:c.execute('DELETE FROM sessions WHERE token=?',(s.tokenhash(cookie.split('=',1)[1]),))
        print('Temporary smoke account/session cleanup completed.',flush=True)
def private_market_probe():
    # Personal operator diagnostic only. No public endpoint, no raw prices, no secret output.
    if not os.environ.get('FUGLE_API_KEY'):
        print('PRIVATE_MARKET_PROBE skipped: key not configured',flush=True);return
    try:
        d='2025-12-01'
        for tf in ('1','5','D'):
            q=urllib.parse.urlencode({'from':d,'to':d,'timeframe':tf,'sort':'asc'})
            url=s.market_request('/api/market/candles/2454',q)
            status,result=s.market_fetch(url)
            rows=result.get('data',[])
            ok=status==200 and result.get('symbol')=='2454' and str(result.get('timeframe'))==tf and isinstance(rows,list) and bool(rows)
            print('PRIVATE_MARKET_PROBE '+json.dumps({'symbol':'2454','date':d,'timeframe':tf,'status':status,'rows':len(rows) if isinstance(rows,list) else 0,'schema_ok':ok,'shared_access_enabled':s.market_ready()}),flush=True)
            if status in (401,403,429,503):break
    except Exception as e:
        print('PRIVATE_MARKET_PROBE failed: '+type(e).__name__,flush=True)
def private_download_range_probe():
    # Owner diagnostics only; do not log prices, credentials, or retain market data.
    if not os.environ.get('FUGLE_API_KEY'):return
    for tf,a,z in [('D','2026-06-05','2026-12-12'),('1','2026-09-13','2026-10-03')]:
        try:
            url=s.market_request('/api/market/candles/3037',urllib.parse.urlencode({'from':a,'to':z,'timeframe':tf,'sort':'asc'}))
            code,data=s.market_fetch(url)
            groups,_=s.validate_market_rows(data,'3037',tf,s.market_days(s.dt.date.fromisoformat(a),s.dt.date.fromisoformat(z))) if code==200 else ({},{})
            print('PRIVATE_RANGE_PROBE '+json.dumps({'tf':tf,'from':a,'to':z,'status':code,'rows':sum(len(x) for x in groups.values()),'nonempty_days':sum(bool(x) for x in groups.values()),'valid':bool(groups)}),flush=True)
        except Exception as e:print('PRIVATE_RANGE_PROBE failed '+type(e).__name__,flush=True)
import ranked_ingest
threading.Thread(target=ranked_ingest.worker,daemon=True).start()
if os.environ.get('TRAINING_RUN_RANGE_PROBE')=='1':threading.Thread(target=private_download_range_probe,daemon=True).start()
threading.Thread(target=smoke,daemon=True).start()
if os.environ.get('TRAINING_RUN_MARKET_PROBE')=='1':threading.Thread(target=private_market_probe,daemon=True).start()
httpd.serve_forever()
