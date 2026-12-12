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
httpd=s.ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('PORT','8080'))),s.Handler)
def smoke():
    def req(method,path,body=None,cookie=''):
        conn=http.client.HTTPConnection('127.0.0.1',httpd.server_port,timeout=8)
        try:
            headers={'Cookie':cookie,'Origin':origin}
            if body is not None:headers['Content-Type']='application/x-www-form-urlencoded'
            conn.request(method,path,body,headers);res=conn.getresponse();return res.status,res.read(),res.getheader('Set-Cookie','').split(';')[0]
        finally:conn.close()
    def post(data,cookie=''):return req('POST','/',urllib.parse.urlencode(data),cookie)
    cookie='';test_account='smoke-'+secrets.token_hex(10);test_id=None
    try:
        assert req('GET','/healthz')[0]==200
        assert req('GET','/api/session')[0]==401
        assert req('GET','/')[0]==200
        if can_smoke_admin:
            code,body,cookie=post({'op':'login','account':'admin','password':password})
            assert code==200 and cookie.startswith('sid=') and '管理後台'.encode() in body
            csrf=re.search(rb'name="csrf" value="([^"]+)',body)[1].decode()
            code,body,_=req('GET','/api/session',cookie=cookie);assert code==200 and json.loads(body)['role']=='admin'
            pw=secrets.token_urlsafe(24);started=s.now()
            code,_,_=post({'op':'create','csrf':csrf,'account':test_account,'nickname':'暫時部署測試','password':pw,'months':1},cookie);assert code==200
            with s.connect() as c:
                row=c.execute('SELECT * FROM users WHERE account=?',(test_account,)).fetchone();test_id=row['id'];assert s.expiry(started,1)<=row['expires']<=s.expiry(s.now(),1)
            code,body,member_cookie=post({'op':'login','account':test_account,'password':pw});assert code==200
            for name in ('勝率榜','收益榜','反指標榜'):assert name.encode() in body
            code,body,_=req('GET','/api/session',cookie=member_cookie);assert code==200 and json.loads(body)['role']=='member'
            assert post({'op':'renew','csrf':csrf,'id':test_id,'months':3},cookie)[0]==200
            assert post({'op':'toggle','csrf':csrf,'id':test_id},cookie)[0]==200
            assert req('GET','/api/session',cookie=member_cookie)[0]==401
        print('LIVE_LOOPBACK_SMOKE_PASS health, login page, unauthorized session'+(', admin login, create member, member session, 3 boards, renew, suspend' if can_smoke_admin else ''),flush=True)
    except Exception as e:
        print('LIVE_LOOPBACK_SMOKE_FAIL '+type(e).__name__,flush=True)
    finally:
        with s.connect() as c:
            row=c.execute('SELECT id FROM users WHERE account=?',(test_account,)).fetchone()
            if row:
                uid=row['id'];c.execute('DELETE FROM sessions WHERE user_id=?',(uid,));c.execute('DELETE FROM audit WHERE target=?',(uid,));c.execute('DELETE FROM users WHERE id=?',(uid,))
            if cookie:c.execute('DELETE FROM sessions WHERE token=?',(s.tokenhash(cookie.split('=',1)[1]),))
        print('Temporary smoke account/session cleanup completed.',flush=True)
threading.Thread(target=smoke,daemon=True).start()
httpd.serve_forever()
