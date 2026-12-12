import unittest,tempfile,os,datetime as dt,json,threading,http.client,urllib.parse,re,csv
import server as s
class Tests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();s.DB=os.path.join(self.tmp.name,'test.db');s.init();os.environ['TRAINING_LOCAL_HTTP']='1'
  with s.connect() as c:
   self.admin=s.add_user(c,'admin','Admin','longpassword123',12,'admin');self.member=s.add_user(c,'member','Member','longpassword123',1)
  self.http=s.ThreadingHTTPServer(('127.0.0.1',0),s.Handler);self.thread=threading.Thread(target=self.http.serve_forever,daemon=True);self.thread.start()
 def tearDown(self):self.http.shutdown();self.http.server_close();self.thread.join();self.tmp.cleanup()
 def req(self,op=None,cookie='',_origin=None,_site=None,_raw=False,**kw):
  if op=='login' and not _raw:
   code,form,csrf_cookie=self.req()
   self.assertEqual(code,200)
   kw['login_csrf']=re.search('name="login_csrf" value="([^"]+)',form)[1]
   cookie=(cookie+'; ' if cookie else '')+csrf_cookie
  conn=http.client.HTTPConnection('127.0.0.1',self.http.server_port,timeout=5);headers={'Cookie':cookie};body=None
  if _origin is not None:headers['Origin']=_origin
  if _site is not None:headers['Sec-Fetch-Site']=_site
  if op:body=urllib.parse.urlencode(dict(op=op,**kw));headers['Content-Type']='application/x-www-form-urlencoded'
  conn.request('POST' if op else 'GET','/',body,headers);r=conn.getresponse();out=(r.status,r.read().decode(),r.getheader('Set-Cookie','').split(';')[0]);conn.close();return out
 def login(self,account):
  code,body,cookie=self.req('login',account=account,password='longpassword123');self.assertEqual(code,200);return cookie,re.search('name="csrf" value="([^"]+)',body)[1]
 def session_api(self,cookie=''):
  conn=http.client.HTTPConnection('127.0.0.1',self.http.server_port,timeout=5);conn.request('GET','/api/session',headers={'Cookie':cookie});r=conn.getresponse();out=(r.status,json.loads(r.read()));conn.close();return out
 def market_api(self,path,cookie=''):
  conn=http.client.HTTPConnection('127.0.0.1',self.http.server_port,timeout=5);conn.request('GET',path,headers={'Cookie':cookie});r=conn.getresponse();out=(r.status,json.loads(r.read()));conn.close();return out
 def test_webview_null_origin_login_and_change(self):
  code,body,ck=self.req('login',account='member',password='longpassword123',_origin='null',_site='same-origin')
  self.assertEqual(code,200);self.assertTrue(ck.startswith('sid='))
  token=re.search('name="csrf" value="([^"]+)',body)[1]
  self.assertEqual(self.req('change_password',ck,csrf=token,old_password='longpassword123',password='replacement123',confirm_password='replacement123',_origin='null')[0],200)
  self.assertEqual(self.session_api(ck)[0],401)
  self.assertEqual(self.req('login',account='member',password='replacement123',_origin='null')[0],200)
 def test_login_csrf_blocks_cross_site_and_missing_cookie(self):
  self.assertEqual(self.req('login',account='member',password='longpassword123',_origin='null',_raw=True)[0],403)
  code,body,ck=self.req()
  token=re.search('name="login_csrf" value="([^"]+)',body)[1]
  self.assertEqual(self.req('login',ck,login_csrf=token,account='member',password='longpassword123',_origin='https://evil.invalid',_raw=True)[0],403)
  self.assertEqual(self.req('login',ck,login_csrf=token,account='member',password='longpassword123',_origin='null',_site='cross-site',_raw=True)[0],403)
  self.assertEqual(self.req('login',login_csrf=token,account='member',password='longpassword123',_origin='null',_raw=True)[0],403)
  self.assertEqual(self.req('login',ck,login_csrf=token,account='member',password='longpassword123',_origin='null',_raw=True)[0],200)
 def test_market_fail_closed(self):
  from unittest.mock import patch
  with patch.dict(os.environ,{'FUGLE_MEMBER_DATA_AUTHORIZED':'0','FUGLE_API_KEY':'fixture-only'}):
   self.assertEqual(self.market_api('/api/market/status')[0],401)
   m,_=self.login('member');a,_=self.login('admin')
   self.assertEqual(self.market_api('/api/market/status',m),(200,{'ready':False}))
   self.assertEqual(self.market_api('/api/market/status',a)[0],401)
   self.assertEqual(self.market_api('/api/market/candles/2454',m)[0],403)
 def test_market_proxy_mock(self):
  from unittest.mock import patch
  with patch.dict(os.environ,{'FUGLE_MEMBER_DATA_AUTHORIZED':'1','FUGLE_API_KEY':'fixture-only'}),patch.object(s,'market_fetch',return_value=(200,{'symbol':'2454','data':[]})) as fetch:
   m,_=self.login('member')
   self.assertEqual(self.market_api('/api/market/status',m),(200,{'ready':True}))
   p='/api/market/candles/2454?from=2025-12-01&to=2025-12-07&timeframe=1&sort=asc'
   self.assertEqual(self.market_api(p+'&extra=evil',m)[0],400)
   for _ in range(8):self.assertEqual(self.market_api(p,m)[0],200)
   self.assertEqual(self.market_api(p,m)[0],429);self.assertEqual(fetch.call_count,8)
   self.assertTrue(fetch.call_args.args[0].startswith('https://api.fugle.tw/marketdata/'))
 def test_phone_first_login_and_change(self):
  a,csrf=self.login('admin')
  self.assertEqual(self.req('create',a,csrf=csrf,account='notphone',nickname='Test',password='temp8888',months=1)[0],400)
  self.assertEqual(self.req('create',a,csrf=csrf,account='0900000201',password='temp8888',months=1)[0],200)
  code,body,ck=self.req('login',account='0900000201',password='temp8888');self.assertEqual(code,200);self.assertIn('首次登入',body)
  token=re.search('name="csrf" value="([^"]+)',body)[1]
  self.assertEqual(self.session_api(ck)[0],401);self.assertEqual(self.market_api('/api/market/status',ck)[0],401)
  self.assertEqual(self.req('start',ck,csrf=token)[0],403)
  self.assertEqual(self.req('change_password',ck,csrf=token,old_password='bad',password='replacement123',confirm_password='replacement123')[0],400)
  self.assertEqual(self.req('change_password',ck,csrf=token,old_password='temp8888',password='replacement123',confirm_password='wrong')[0],400)
  self.assertEqual(self.req('change_password',ck,csrf=token,old_password='temp8888',password='replacement123',confirm_password='replacement123')[0],200)
  self.assertEqual(self.session_api(ck)[0],401);self.assertEqual(self.req('login',account='0900000201',password='temp8888')[0],401)
  code,body,ck=self.req('login',account='0900000201',password='replacement123');self.assertEqual(code,200);self.assertIn('修改密碼',body);self.assertEqual(self.session_api(ck)[0],200)
  token=re.search('name="csrf" value="([^"]+)',body)[1]
  self.assertEqual(self.req('change_password',ck,csrf=token,old_password='replacement123',password='changed123456',confirm_password='changed123456')[0],200)
  self.assertEqual(self.session_api(ck)[0],401)
 def test_phone_provision_idempotent(self):
  data=json.dumps([{'phone':'0900000202','temporary_password':'temp8888','months':1}])
  self.assertEqual(s.provision_phone_members(data),{'created':1,'existing':0,'verified':1})
  self.assertEqual(s.provision_phone_members(data),{'created':0,'existing':1,'verified':1})
  with s.connect() as c:
   u=c.execute("SELECT * FROM users WHERE account='0900000202'").fetchone();self.assertNotEqual(u['pw'],'temp8888');self.assertTrue(u['must_change'])
   c.execute('UPDATE users SET pw=?,must_change=0 WHERE id=?',(s.hashpw('changed123456'),u['id']))
  self.assertEqual(s.provision_phone_members(data),{'created':0,'existing':1,'verified':0})
 def test_session_api(self):
  self.assertEqual(self.session_api()[0],401);m,_=self.login('member');status,p=self.session_api(m);self.assertEqual(status,200);self.assertEqual(p['user_id'],self.member);self.assertEqual(p['role'],'member');self.assertTrue(0<p['expires_in']<=28800)
  with s.connect() as c:c.execute('UPDATE users SET expires=? WHERE id=?',(s.now()-1,self.member))
  self.assertEqual(self.session_api(m),(401,{'active':False}))
 def test_session_api_disabled(self):
  m,_=self.login('member');a,t=self.login('admin');self.assertEqual(self.req('toggle',a,csrf=t,id=self.member)[0],200);self.assertEqual(self.session_api(m)[0],401)
 def test_expiry_calendar(self):
  base=int(dt.datetime(2026,1,31,12,tzinfo=s.TZ).timestamp());self.assertEqual(s.fmt(s.expiry(base,1)),'2026/02/28 12:00');self.assertEqual(s.fmt(s.expiry(base,3)),'2026/04/30 12:00');self.assertEqual(s.fmt(s.expiry(base,6)),'2026/07/31 12:00');self.assertEqual(s.fmt(s.expiry(base,12)),'2027/01/31 12:00')
 def test_admin_create_and_member_denied(self):
  a,csrf=self.login('admin');self.assertEqual(self.req('create',a,csrf=csrf,account='0900000101',nickname='新會員',password='strongpassword',months=3)[0],200)
  m,t=self.login('member');self.assertEqual(self.req('create',m,csrf=t,account='x',nickname='x',password='x',months=1)[0],403)
  self.assertEqual(self.req('logout',m,csrf='wrong')[0],403)
 def test_expired_session_rejected(self):
  m,t=self.login('member')
  with s.connect() as c:c.execute('UPDATE users SET expires=? WHERE id=?',(s.now()-1,self.member))
  self.assertEqual(self.req('start',m,csrf=t)[0],401)
 def test_admin_renew_and_disable(self):
  a,t=self.login('admin');m,k=self.login('member')
  with s.connect() as c:old=c.execute('SELECT expires FROM users WHERE id=?',(self.member,)).fetchone()[0]
  self.assertEqual(self.req('renew',a,csrf=t,id=self.member,months=6)[0],200)
  with s.connect() as c:self.assertEqual(c.execute('SELECT expires FROM users WHERE id=?',(self.member,)).fetchone()[0],s.expiry(old,6))
  self.assertEqual(self.req('toggle',a,csrf=t,id=self.member)[0],200);self.assertEqual(self.req('start',m,csrf=k)[0],401)
 def test_password_reset_revokes(self):
  a,t=self.login('admin');m,k=self.login('member');self.assertEqual(self.req('reset',a,csrf=t,id=self.member,password='newpassword123')[0],200);self.assertEqual(self.req('start',m,csrf=k)[0],401)
 def test_rank_order_and_threshold(self):
  with s.connect() as c:
   b=s.add_user(c,'member2','B','longpassword123',3);z=s.add_user(c,'member3','C','longpassword123',3)
   for i in range(20):
    q=c.execute('INSERT INTO questions(symbol,day,bars,source) VALUES(?,?,?,?)',('2454',str(i),'[]','test')).lastrowid
    for user,net in [(self.member,100 if i<18 else -100),(b,1000 if i<10 else -100)]+([(z,99999)] if i==0 else []):c.execute('INSERT INTO attempts(user_id,question_id,idx,side,done,net) VALUES(?,?,0,\'long\',1,?)',(user,q,net))
   self.assertEqual([r['id'] for r in s.rank(c,'win')],[self.member,b]);self.assertEqual([r['id'] for r in s.rank(c,'profit')],[b,self.member]);self.assertEqual([r['id'] for r in s.rank(c,'reverse')],[b,self.member])
 def test_ranked_no_future_and_no_forged_pnl(self):
  with s.connect() as c:
   bars=[[541+i,'100','100','100','100',1000] for i in range(30)]+[[571,'101','101','101','101',1000],[810,'999','999','999','999',1000]]
   c.execute('INSERT INTO questions(symbol,day,bars,source) VALUES(?,?,?,?)',('2454','2026-01-05',json.dumps(bars),'test'))
  m,t=self.login('member');code,body,_=self.req('start',m,csrf=t);self.assertEqual(code,200);self.assertNotIn('>999<',body)
  self.assertEqual(self.req('long',m,csrf=t,entry='1',net='999999')[0],200);self.assertEqual(self.req('next',m,csrf=t)[0],200);self.assertEqual(self.req('close',m,csrf=t,net='999999')[0],200)
  with s.connect() as c:self.assertEqual(c.execute('SELECT net FROM attempts').fetchone()[0],s.net_pnl('long','100','101'))
  self.assertEqual(self.req('start',m,csrf=t)[0],400)
 def test_empty_pool(self):
  m,t=self.login('member');self.assertEqual(self.req('start',m,csrf=t)[0],400)
 def test_admin_password_change(self):
  a,t=self.login('admin');self.assertEqual(self.req('change_password',a,csrf=t,old_password='wrong',password='replacement123')[0],400)
  self.assertEqual(self.req('change_password',a,csrf=t,old_password='longpassword123',password='replacement123')[0],200);self.assertEqual(self.session_api(a)[0],401)
  self.assertEqual(self.req('login',account='admin',password='replacement123')[0],200)
 def test_all_plans(self):
  a,t=self.login('admin')
  for m in (1,3,6,12):
   start=s.now();self.assertEqual(self.req('create',a,csrf=t,account='09000001'+str(m).zfill(2),nickname='Plan',password='strongpassword',months=m)[0],200)
   with s.connect() as c:exp=c.execute('SELECT expires FROM users WHERE account=?',('09000001'+str(m).zfill(2),)).fetchone()[0]
   self.assertTrue(s.expiry(start,m)<=exp<=s.expiry(s.now(),m))
 def test_import_validation(self):
  path=os.path.join(self.tmp.name,'test.csv');fields=['symbol','date','time','open','high','low','close','volume_shares','quality','source']
  def write(times):
   with open(path,'w',newline='') as f:
    w=csv.writer(f);w.writerow(fields)
    for n in times:w.writerow(['2454','2026-01-05',f'{n//60:02}:{n%60:02}','100','100','100','100',1000,'verified','https://example.invalid/test'])
  write(list(range(541,806)));self.assertRaises(ValueError,s.import_questions,path)
  write(list(range(541,806))+[810]);self.assertEqual(s.import_questions(path),1)
  with s.connect() as c:self.assertEqual(c.execute('SELECT COUNT(*) FROM questions').fetchone()[0],1)
if __name__=='__main__':unittest.main(verbosity=2)
