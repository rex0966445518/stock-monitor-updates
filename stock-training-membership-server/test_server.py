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
  code,body,cookie=self.req('login',account=account,password='longpassword123');self.assertEqual(code,200)
  if not re.search('name="csrf" value="([^"]+)',body):body=self.settings_body(cookie)
  return cookie,re.search('name="csrf" value="([^"]+)',body)[1]
 def screen_body(self,cookie,path):
  conn=http.client.HTTPConnection('127.0.0.1',self.http.server_port,timeout=5)
  conn.request('GET',path,headers={'Cookie':cookie});r=conn.getresponse();body=r.read().decode();conn.close();self.assertEqual(r.status,200);return body
 def settings_body(self,cookie):
  conn=http.client.HTTPConnection('127.0.0.1',self.http.server_port,timeout=5)
  conn.request('GET','/?screen=settings',headers={'Cookie':cookie});r=conn.getresponse();body=r.read().decode();conn.close();self.assertEqual(r.status,200);return body
 def session_api(self,cookie=''):
  conn=http.client.HTTPConnection('127.0.0.1',self.http.server_port,timeout=5);conn.request('GET','/api/session',headers={'Cookie':cookie});r=conn.getresponse();out=(r.status,json.loads(r.read()));conn.close();return out
 def market_api(self,path,cookie=''):
  conn=http.client.HTTPConnection('127.0.0.1',self.http.server_port,timeout=5);conn.request('GET',path,headers={'Cookie':cookie});r=conn.getresponse();out=(r.status,json.loads(r.read()));conn.close();return out
 def test_webview_null_origin_login_and_change(self):
  code,body,ck=self.req('login',account='member',password='longpassword123',_origin='null',_site='same-origin')
  self.assertEqual(code,200);self.assertTrue(ck.startswith('sid='))
  token=re.search('name="csrf" value="([^"]+)',self.settings_body(ck))[1]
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
   p='/api/market/ticker/2454'
   self.assertEqual(self.market_api(p+'?extra=evil',m)[0],400)
   for _ in range(8):self.assertEqual(self.market_api(p,m)[0],200)
   self.assertEqual(self.market_api(p,m)[0],429);self.assertEqual(fetch.call_count,8)
   self.assertTrue(fetch.call_args.args[0].startswith('https://api.fugle.tw/marketdata/'))
 def test_market_extended_ranges_and_personal_quota(self):
  d='2026-12-12'
  start=(dt.date.fromisoformat(d)-dt.timedelta(days=199)).isoformat()
  self.assertIn('timeframe=D',s.market_request('/api/market/candles/3037','from='+start+'&to='+d+'&timeframe=D'))
  day21=(dt.date.fromisoformat(d)-dt.timedelta(days=20)).isoformat()
  self.assertIn('timeframe=1',s.market_request('/api/market/candles/3037','from='+day21+'&to='+d+'&timeframe=1'))
  self.assertRaises(ValueError,s.market_request,'/api/market/candles/3037','from='+start+'&to='+d+'&timeframe=1')
  with s.connect() as c:
   for _ in range(12):self.assertTrue(s.market_quota(c,self.member,personal=True))
   self.assertFalse(s.market_quota(c,self.member,personal=True))
 def test_personal_owner_private_access_and_revocation(self):
  from unittest.mock import patch
  with s.connect() as c:
   owner=s.add_user(c,'0900000991','Owner','longpassword123',1)
   other=s.add_user(c,'0900000992','Other','longpassword123',1)
  date='2025-12-01';path='/api/market/candles/3037?from='+date+'&to='+date+'&timeframe=D'
  payload={'symbol':'3037','timeframe':'D','data':[{'date':date,'open':100,'high':101,'low':99,'close':100,'volume':100}]}
  with patch.dict(os.environ,{'FUGLE_MEMBER_DATA_AUTHORIZED':'0','FUGLE_API_KEY':'fixture-only'}),patch.object(s,'market_fetch',return_value=(200,payload)) as fetch:
   a,t=self.login('admin');m,mt=self.login('0900000991');b,_=self.login('0900000992')
   self.assertEqual(self.market_api('/api/market/status',m),(200,{'ready':False}))
   self.assertEqual(self.req('set_personal_owner',m,csrf=mt,owner_account='0900000991',owner_confirm='yes',admin_password='longpassword123')[0],403)
   self.assertEqual(self.req('set_personal_owner',a,csrf=t,owner_account='0900000991',owner_confirm='yes',admin_password='bad')[0],400)
   self.assertEqual(self.req('set_personal_owner',a,csrf=t,owner_account='0900000991',admin_password='longpassword123')[0],400)
   self.assertEqual(self.req('set_personal_owner',a,csrf=t,owner_account='0900000991',owner_confirm='yes',admin_password='longpassword123')[0],200)
   self.assertEqual(self.market_api('/api/market/status',m),(200,{'ready':True,'mode':'personal'}))
   self.assertEqual(self.market_api('/api/market/status',b),(200,{'ready':False}))
   self.assertEqual(self.market_api(path,b)[0],403)
   status,data=self.market_api(path,m);self.assertEqual(status,200);self.assertEqual(data['data'],payload['data']);self.assertEqual(fetch.call_count,1)
   with s.connect() as c:self.assertEqual(c.execute('SELECT COUNT(*) FROM market_day_cache').fetchone()[0],0)
   self.assertEqual(self.req('set_personal_owner',a,csrf=t,owner_account='',admin_password='longpassword123')[0],200)
   self.assertEqual(self.market_api(path,m)[0],403);self.assertEqual(fetch.call_count,1)
 def test_radar_personal_owner_and_shared_quota(self):
  from unittest.mock import patch
  with s.connect() as c:
   owner=s.add_user(c,'0900000981','Radar owner','longpassword123',1)
   other=s.add_user(c,'0900000982','Other','longpassword123',1)
  payload={'symbol':'2330','date':'2026-12-15','market':'TSE','type':'EQUITY','lastTrade':{'price':100,'size':1,'time':1797296400000000},'total':{'tradeVolume':20}}
  with patch.dict(os.environ,{'FUGLE_MEMBER_DATA_AUTHORIZED':'0','FUGLE_API_KEY':'fixture-only'}),patch.object(s,'radar_fetch',return_value=(200,payload)) as fetch:
   a,t=self.login('admin');m,_=self.login('0900000981');b,_=self.login('0900000982')
   self.assertEqual(self.market_api('/api/radar/status')[0],401)
   self.assertEqual(self.market_api('/api/radar/status',m)[1]['ready'],False)
   self.assertEqual(self.req('set_personal_owner',a,csrf=t,owner_account='0900000981',owner_confirm='yes',admin_password='longpassword123')[0],200)
   self.assertEqual(self.market_api('/api/radar/status',m),(200,{'ready':True,'mode':'personal','max_requests_per_minute':12}))
   self.assertEqual(self.market_api('/api/radar/quote/2330',b)[0],403)
   self.assertEqual(self.market_api('/api/radar/quote/2330?url=bad',m)[0],400)
   self.assertEqual(self.market_api('/api/radar/quote/2330',m),(200,payload))
   self.assertIn('/intraday/quote/2330',fetch.call_args.args[0])
   self.assertEqual(self.market_api('/api/radar/candles/2330',m)[0],200)
   self.assertIn('/intraday/candles/2330?timeframe=1&sort=asc',fetch.call_args.args[0])
   for _ in range(10):self.assertEqual(self.market_api('/api/radar/quote/2330',m)[0],200)
   self.assertEqual(self.market_api('/api/radar/quote/2330',m)[0],429)
   self.assertEqual(fetch.call_count,12)
   self.assertEqual(self.req('set_personal_owner',a,csrf=t,owner_account='',admin_password='longpassword123')[0],200)
   self.assertEqual(self.market_api('/api/radar/quote/2330',m)[0],403)
 def test_central_cache_overlap_and_two_members(self):
  from unittest.mock import patch
  with s.connect() as c:s.add_user(c,'member2','M2','longpassword123',1)
  def fake(url):
   p=urllib.parse.urlsplit(url);q=urllib.parse.parse_qs(p.query);sym=p.path.rsplit('/',1)[-1];tf=q['timeframe'][0]
   days=s.market_days(dt.date.fromisoformat(q['from'][0]),dt.date.fromisoformat(q['to'][0]))
   return 200,{'symbol':sym,'timeframe':tf,'data':[{'date':d,'open':100,'high':102,'low':99,'close':101,'volume':100000} for d in days]}
  with patch.dict(os.environ,{'FUGLE_MEMBER_DATA_AUTHORIZED':'1','FUGLE_API_KEY':'fixture-only'}),patch.object(s,'market_fetch',side_effect=fake) as fetch:
   a,_=self.login('member');b,_=self.login('member2')
   path=lambda x,y:'/api/market/candles/3037?from='+x+'&to='+y+'&timeframe=D&sort=asc'
   status,r=self.market_api(path('2025-12-01','2025-12-03'),a);self.assertEqual(status,200);self.assertEqual(len(r['data']),3);self.assertEqual(fetch.call_count,1)
   status,r=self.market_api(path('2025-12-02','2025-12-04'),b);self.assertEqual(status,200);self.assertEqual(r['cache']['hit_days'],2);self.assertEqual(fetch.call_count,2)
   self.assertIn('from=2025-12-04&to=2025-12-04',fetch.call_args.args[0])
   status,r=self.market_api(path('2025-12-01','2025-12-04'),a);self.assertEqual(status,200);self.assertEqual(r['cache']['upstream_requests'],0)
   self.assertEqual(fetch.call_count,2)
   with s.connect() as c:self.assertEqual(c.execute('SELECT COUNT(*) FROM market_day_cache').fetchone()[0],4)
   s.init()
   self.assertEqual(self.market_api(path('2025-12-01','2025-12-04'),b)[1]['cache']['hit_days'],4)
   self.assertEqual(fetch.call_count,2)
 def test_central_cache_derive_5m_and_partial_retry(self):
  from unittest.mock import patch
  day='2025-12-01'
  bars=[{'date':day+'T'+f'{m//60:02}:{m%60:02}:00+08:00','open':100,'high':101,'low':99,'close':100,'volume':2} for m in sorted(s.GRID1)]
  p=lambda tf:'/api/market/candles/3037?from='+day+'&to='+day+'&timeframe='+tf+'&sort=asc'
  with patch.dict(os.environ,{'FUGLE_MEMBER_DATA_AUTHORIZED':'1','FUGLE_API_KEY':'fixture-only'}),patch.object(s,'market_fetch',return_value=(200,{'symbol':'3037','timeframe':'1','data':bars})) as fetch:
   m,_=self.login('member')
   self.assertEqual(self.market_api(p('1'),m)[0],200)
   status,r=self.market_api(p('5'),m);self.assertEqual(status,200);self.assertEqual(r['cache']['derived_days'],1);self.assertEqual(len(r['data']),54);self.assertEqual(r['data'][0]['volume'],10);self.assertEqual(r['data'][-1]['volume'],2)
   self.assertEqual(fetch.call_count,1)
   with s.connect() as c:
    s.cache_put(c,'3037',day,'1',bars[:-1],{},'test')
    q=c.execute("SELECT quality,retry_at FROM market_day_cache WHERE symbol='3037' AND tf='1'").fetchone();self.assertEqual(q['quality'],'partial_unconfirmed');self.assertLessEqual(q['retry_at'],s.now()+21600)
    c.execute("UPDATE market_day_cache SET retry_at=0 WHERE tf='1'")
   self.assertEqual(self.market_api(p('1'),m)[0],200);self.assertEqual(fetch.call_count,2)
 def test_central_cache_concurrent_dedup_and_invalid_response(self):
  from unittest.mock import patch
  import time
  day='2025-12-01'
  def fake(url):
   time.sleep(.15)
   return 200,{'symbol':'3037','timeframe':'D','data':[{'date':day,'open':100,'high':101,'low':99,'close':100,'volume':100}]}
  url=s.market_request('/api/market/candles/3037','from='+day+'&to='+day+'&timeframe=D')
  with patch.dict(os.environ,{'FUGLE_MEMBER_DATA_AUTHORIZED':'1','FUGLE_API_KEY':'fixture-only'}),patch.object(s,'market_fetch',side_effect=fake) as fetch:
   outputs=[];threads=[threading.Thread(target=lambda:outputs.append(s.cached_market(url,self.member))) for _ in range(2)]
   for th in threads:th.start()
   for th in threads:th.join()
   self.assertEqual(len(outputs),2);self.assertTrue(all(x[0]==200 for x in outputs));self.assertEqual(fetch.call_count,1)
   invalid=s.market_request('/api/market/candles/2454','from='+day+'&to='+day+'&timeframe=D')
   self.assertEqual(s.cached_market(invalid,self.member)[0],502)
   with s.connect() as c:self.assertIsNone(s.cache_get(c,'2454',day,'D'))
 def test_central_cache_permission_and_storage(self):
  from unittest.mock import patch
  day='2025-12-01';url=s.market_request('/api/market/candles/3037','from='+day+'&to='+day+'&timeframe=D')
  with patch.dict(os.environ,{'FUGLE_MEMBER_DATA_AUTHORIZED':'0','FUGLE_API_KEY':'fixture-only'}),patch.object(s,'market_fetch') as fetch:
   self.assertEqual(s.cached_market(url,self.member)[0],403);fetch.assert_not_called()
  with patch.dict(os.environ,{'FUGLE_MEMBER_DATA_AUTHORIZED':'1','FUGLE_API_KEY':'fixture-only'}),patch.object(s,'storage_available',return_value=False),patch.object(s,'market_fetch') as fetch:
   self.assertEqual(s.cached_market(url,self.member)[0],507);fetch.assert_not_called()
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
  code,body,ck=self.req('login',account='0900000201',password='replacement123');self.assertEqual(code,200);body=self.settings_body(ck);self.assertIn('修改密碼',body);self.assertEqual(self.session_api(ck)[0],200)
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
 def test_admin_save_exact_member_expiry(self):
  a,t=self.login('admin');m,k=self.login('member')
  page=self.screen_body(a,'/')
  self.assertIn('name="expires_at"',page);self.assertIn('儲存使用期限',page)
  future=(dt.datetime.now(s.TZ)+dt.timedelta(days=30)).replace(second=0,microsecond=0)
  value=future.strftime('%Y-%m-%dT%H:%M');expected=int(future.timestamp())
  self.assertEqual(self.req('set_expiry',m,csrf=k,id=self.member,expires_at=value)[0],403)
  self.assertEqual(self.req('set_expiry',a,csrf='wrong',id=self.member,expires_at=value)[0],403)
  self.assertEqual(self.req('set_expiry',a,csrf=t,id=self.admin,expires_at=value)[0],400)
  code,body,_=self.req('set_expiry',a,csrf=t,id=self.member,expires_at=value)
  self.assertEqual(code,200);self.assertIn('已儲存使用期限',body);self.assertIn(s.fmt(expected),body)
  with s.connect() as c:
   self.assertEqual(c.execute('SELECT expires FROM users WHERE id=?',(self.member,)).fetchone()[0],expected)
   self.assertEqual(c.execute("SELECT COUNT(*) FROM audit WHERE action='set_expiry' AND target=?",(self.member,)).fetchone()[0],1)
  self.assertIn('value="'+value+'"',self.screen_body(a,'/'))
  self.assertEqual(self.req('set_expiry',a,csrf=t,id=self.member,expires_at='2026-02-30T00:00')[0],400)
  with s.connect() as c:self.assertEqual(c.execute('SELECT expires FROM users WHERE id=?',(self.member,)).fetchone()[0],expected)
  past=(dt.datetime.now(s.TZ)-dt.timedelta(days=1)).strftime('%Y-%m-%dT%H:%M')
  self.assertEqual(self.req('set_expiry',a,csrf=t,id=self.member,expires_at=past)[0],200)
  self.assertEqual(self.session_api(m)[0],401)
 def test_password_reset_revokes(self):
  a,t=self.login('admin');m,k=self.login('member');self.assertEqual(self.req('reset',a,csrf=t,id=self.member,password='newpassword123')[0],200);self.assertEqual(self.req('start',m,csrf=k)[0],401)
 def test_rank_order_and_threshold(self):
  with s.connect() as c:
   b=s.add_user(c,'member2','B','longpassword123',3);z=s.add_user(c,'member3','C','longpassword123',3)
   for i in range(20):
    q=c.execute('INSERT INTO questions(symbol,day,bars,source) VALUES(?,?,?,?)',('2454',str(i),'[]','test')).lastrowid
    for user,net in [(self.member,100 if i<18 else -100),(b,1000 if i<10 else -100)]+([(z,99999)] if i==0 else []):c.execute('INSERT INTO attempts(user_id,question_id,idx,side,done,net,finished) VALUES(?,?,0,\'long\',1,?,?)',(user,q,net,s.now()))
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
  path=os.path.join(self.tmp.name,'test.csv');fields=['symbol','date','time','open','high','low','close','volume_shares','quality','source','limit_status','limit_up','limit_down','limit_source']
  times=list(range(541,806))+[810]
  def write(day='2026-01-05',grid=times,up=0,down=0,status='limited',source='https://example.invalid/limits',auction=100):
   with open(path,'w',newline='') as f:
    w=csv.writer(f);w.writerow(fields)
    for i,n in enumerate(grid):
     price=auction if n==810 else 110 if i<up else 90 if i<up+down else 100
     w.writerow(['2454',day,f'{n//60:02}:{n%60:02}',price,price,price,price,1000,'verified','https://example.invalid/test',status,110 if status=='limited' else '',90 if status=='limited' else '',source])
  write(grid=times[:-1]);self.assertRaises(ValueError,s.import_questions,path)
  write(source='');self.assertRaises(ValueError,s.import_questions,path)
  write(status='unknown');self.assertRaises(ValueError,s.import_questions,path)
  write(up=238,auction=110);self.assertEqual(s.import_questions(path),1)
  self.assertEqual(s.import_questions(path),0)
  write(day='2026-01-06',up=239);self.assertEqual(s.import_questions(path),0)
  write(day='2026-01-07',down=265);self.assertEqual(s.import_questions(path),0)
  write(day='2026-01-08',up=120,down=119);self.assertEqual(s.import_questions(path),0)
  write(day='2026-01-09',status='unrestricted');self.assertEqual(s.import_questions(path),1)
  write(day='2026-01-12',auction=111);self.assertRaises(ValueError,s.import_questions,path)
  with s.connect() as c:
   self.assertEqual(s.ranked_counts(c)[:2],(2,2))
   r=c.execute('SELECT minutes,upper_minutes,lower_minutes FROM question_limit_checks ORDER BY question_id LIMIT 1').fetchone()
   self.assertEqual(tuple(r),(265,238,0))
 def test_ranked_batch_gate_and_conversion(self):
  from unittest.mock import patch
  import ranked_ingest as ri
  with patch.dict(os.environ,{'FUGLE_NONCOMMERCIAL_RANKED_AUTHORIZED':'0','TRAINING_RANKED_INGEST_AUTHORIZED':'1','FUGLE_API_KEY':'fixture-only'}),patch.object(s,'market_fetch') as fetch:
   self.assertEqual(ri.run_batch()['status'],'authorization_required');fetch.assert_not_called()
  day='2026-01-05'
  ref=dict(symbol='2454',date=day,open='100',high='100',low='100',close='100',volume_shares='266001',daily_source='https://example.invalid/daily',limit_status='limited',limit_up='110',limit_down='90',limit_source='https://example.invalid/limit')
  one=[dict(date=f'{day}T{n//60:02}:{n%60:02}:00+08:00',open=100,high=100,low=100,close=100,volume=1) for n in sorted(s.GRID1)]
  five=s.derived5(one);daily=[dict(date=day,open=100,high=100,low=100,close=100,volume=266001)]
  rows=ri.convert_day(ref,one,five,daily)
  self.assertEqual((len(rows),rows[0]['time'],rows[-1]['time'],rows[0]['volume_shares']),(266,'09:01','13:30',1000))
  self.assertRaises(ValueError,ri.convert_day,ref,one[:-1],five,daily)
  self.assertRaises(ValueError,ri.convert_day,ref,one,five[:-1],daily)
  with patch.dict(os.environ,{'FUGLE_NONCOMMERCIAL_RANKED_AUTHORIZED':'1','TRAINING_RANKED_INGEST_AUTHORIZED':'1','FUGLE_API_KEY':'fixture-only'}):
   self.assertEqual(ri.run_batch(os.path.join(self.tmp.name,'missing.csv'))['status'],'official_reference_manifest_missing')
   manifest=os.path.join(self.tmp.name,'reference.csv')
   with open(manifest,'w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=ri.REFERENCE);w.writeheader();w.writerow(ref)
   with patch.object(ri,'fetch_day',side_effect=[one,five,daily]):
    self.assertEqual(ri.run_batch(manifest)['added'],1)
   self.assertEqual(ri.run_batch(manifest)['added'],0)
 def test_daily_gap_independent_exact_match_and_dedup(self):
  import ranked_ingest as ri
  from unittest.mock import patch
  day='2026-04-28'
  report=dict(stat='OK',title='115年04月 2454 個股日成交資訊',fields=['日期','成交股數','開盤價','最高價','最低價','收盤價'],data=[['115/04/28','266,001','100','101','99','100']])
  daily=[dict(date=day,open=100,high=101,low=99,close=100,volume=266001)]
  with patch.object(ri,'enabled',return_value=True),patch.object(ri,'recent_research_candidates',return_value=[day]),patch.object(s,'CORE',{'2454'}),patch.object(ri,'official_json',return_value=report) as official,patch.object(ri,'fetch_day',return_value=daily) as fetch,patch.object(ri,'official_reference',side_effect=AssertionError('no limit lookup')):
   result=ri.run_daily_gap_batch()
   self.assertEqual((result['daily_added'],result['research_added'],result['added'],result['attempted']),(1,0,0,1))
   self.assertEqual(result['outcomes'][0]['status'],'daily_gap_saved')
   official.assert_called_once_with(ri.DAILY_URL,{'date':'20260428','stockNo':'2454','response':'json'})
   fetch.assert_called_once_with('2454',day,'D')
   self.assertEqual(ri.run_daily_gap_batch()['attempted'],0)
  with s.connect() as c:
   self.assertEqual(c.execute('SELECT COUNT(*) FROM research_verified_daily').fetchone()[0],1)
   self.assertEqual(c.execute('SELECT COUNT(*) FROM questions').fetchone()[0],0)
   self.assertEqual(c.execute('SELECT COUNT(*) FROM research_complete_minutes').fetchone()[0],0)
 def test_daily_gap_mismatch_cooldown_and_authorization(self):
  import ranked_ingest as ri
  from unittest.mock import patch
  day='2026-04-28'
  report=dict(stat='OK',title='115年04月 2454 個股日成交資訊',fields=['日期','成交股數','開盤價','最高價','最低價','收盤價'],data=[['115/04/28','266,001','100','101','99','100']])
  daily=[dict(date=day,open=100,high=101,low=99,close=100,volume=266000)]
  with patch.object(ri,'enabled',return_value=True),patch.object(ri,'recent_research_candidates',return_value=[day]),patch.object(s,'CORE',{'2454'}),patch.object(ri,'official_json',return_value=report),patch.object(ri,'fetch_day',return_value=daily):
   result=ri.run_daily_gap_batch()
   self.assertEqual(result['daily_added'],0)
   self.assertEqual(result['outcomes'][0]['status'],'daily_reference_mismatch')
   self.assertEqual(ri.run_daily_gap_batch()['attempted'],0)
  with s.connect() as c:
   self.assertIsNone(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='research_verified_daily'").fetchone())
   self.assertEqual(c.execute('SELECT COUNT(*) FROM questions').fetchone()[0],0)
  with patch.object(ri,'enabled',return_value=False),patch.object(ri,'official_json',side_effect=AssertionError('no request')):
   self.assertEqual(ri.run_daily_gap_batch()['status'],'authorization_required')
  self.assertRaises(ValueError,ri.parse_daily_reference,'3661',day,report)
  self.assertRaises(ValueError,ri.parse_daily_reference,'2454','2026-04-29',report)
 def test_ranked_gap_diagnostic_and_separate_verified_daily_archive(self):
  import ranked_ingest as ri
  from unittest.mock import patch
  day='2026-01-05'
  ref=dict(symbol='2454',date=day,open='100',high='100',low='100',close='100',volume_shares='266001',daily_source='https://example.invalid/daily',limit_status='limited',limit_up='110',limit_down='90',limit_source='https://example.invalid/limit')
  one=[dict(date=f'{day}T{n//60:02}:{n%60:02}:00+08:00',open=100,high=100,low=100,close=100,volume=1) for n in sorted(s.GRID1)]
  five=s.derived5(one);daily=[dict(date=day,open=100,high=100,low=100,close=100,volume=266001)]
  partial=[x for x in one if 'T09:01:' not in x['date']]
  gap=ri.minute_gap_diagnostic(partial,'1')
  self.assertEqual((gap['expected'],gap['received'],gap['missing_times']),(266,265,['09:01']))
  self.assertRaises(ValueError,ri.convert_day,ref,partial,five,daily)
  with patch.object(ri,'enabled',return_value=True):
   self.assertFalse(ri.persist_verified_daily(ref,[dict(daily[0],volume=1)]))
   self.assertTrue(ri.persist_verified_daily(ref,daily))
   self.assertTrue(ri.persist_verified_daily(ref,daily))
  with s.connect() as c:
   self.assertEqual(c.execute('SELECT COUNT(*) FROM research_verified_daily').fetchone()[0],1)
   self.assertEqual(c.execute('SELECT COUNT(*) FROM questions').fetchone()[0],0)
   self.assertEqual(c.execute('SELECT volume_shares,quality FROM research_verified_daily').fetchone()[0],266001)
 def test_sparse_bucket_evidence_does_not_certify_incomplete_day(self):
  import ranked_ingest as ri
  day='2026-06-01'
  one=[dict(date=f'{day}T{n//60:02}:{n%60:02}:00+08:00',open=100,high=100,low=100,close=100,volume=1) for n in sorted(s.GRID1)]
  five=s.derived5(one)
  sparse=[r for r in one if 'T09:01:' not in r['date']]
  mismatch=ri.sparse_bucket_evidence(sparse,five)
  self.assertEqual(mismatch['volume_mismatch_buckets'],1)
  self.assertEqual(mismatch['matching_sparse_missing_minutes'],0)
  five[0]['volume']-=1
  matched=ri.sparse_bucket_evidence(sparse,five)
  self.assertEqual(matched['matching_sparse_buckets'],1)
  self.assertEqual(matched['matching_sparse_missing_minutes'],1)
  self.assertEqual(s.market_quality(sparse,'1'),'partial_unconfirmed')
  five[0]['high']=101
  self.assertEqual(ri.sparse_bucket_evidence(sparse,five)['ohlc_mismatch_buckets'],1)
 def test_sparse_research_archive_never_counts_as_ranked(self):
  import ranked_ingest as ri
  from unittest.mock import patch
  day='2026-06-01'
  ref=dict(symbol='2454',date=day,open='100',high='100',low='100',close='100',volume_shares='266001',daily_source='https://example.invalid/daily',limit_status='limited',limit_up='110',limit_down='90',limit_source='https://example.invalid/limit')
  one=[dict(date=f'{day}T{n//60:02}:{n%60:02}:00+08:00',open=100,high=100,low=100,close=100,volume=1) for n in sorted(s.GRID1)]
  five=s.derived5(one);daily=[dict(date=day,open=100,high=100,low=100,close=100,volume=266001)]
  sparse=[r for r in one if 'T09:01:' not in r['date']]
  with patch.object(ri,'enabled',return_value=True):
   self.assertFalse(ri.persist_sparse_research(ref,sparse,five,daily))
   five[0]['volume']-=1
   self.assertTrue(ri.persist_verified_daily(ref,daily))
   self.assertTrue(ri.persist_sparse_research(ref,sparse,five,daily))
   self.assertTrue(ri.persist_sparse_research(ref,sparse,five,daily))
   self.assertRaises(ValueError,ri.convert_day,ref,sparse,five,daily)
   report=ri.export_verified_history()
   self.assertEqual((report['sparse_research_days'],report['sparse_observed_1m_rows'],report['sparse_observed_5m_rows'],report['sparse_missing_minutes'],report['minute_rows']),(1,265,54,1,0))
   with s.connect() as c:self.assertEqual(c.execute('SELECT COUNT(*) FROM questions').fetchone()[0],0)
   folder=os.path.join(self.tmp.name,'verified_history')
   with open(os.path.join(folder,'research_sparse_1m_start_stamped.csv'),encoding='utf-8-sig') as f:rows=list(csv.DictReader(f))
   self.assertEqual(len(rows),265);self.assertNotIn('09:01',[r['time'] for r in rows])
   with open(os.path.join(folder,'research_sparse_missing_minutes.csv'),encoding='utf-8-sig') as f:missing=list(csv.DictReader(f))
   self.assertEqual(missing[0]['time'],'09:01')
  with patch.object(ri,'enabled',return_value=False):self.assertRaises(PermissionError,ri.persist_sparse_research,ref,sparse,five,daily)
 def test_private_verified_export(self):
  import ranked_ingest as ri
  from unittest.mock import patch
  day='2026-01-05'
  ref=dict(symbol='2454',date=day,open='100',high='100',low='100',close='100',volume_shares='266001',daily_source='https://example.invalid/daily',limit_status='limited',limit_up='110',limit_down='90',limit_source='https://example.invalid/limit')
  one=[dict(date=f'{day}T{n//60:02}:{n%60:02}:00+08:00',open=100,high=100,low=100,close=100,volume=1) for n in sorted(s.GRID1)]
  five=s.derived5(one);daily=[dict(date=day,open=100,high=100,low=100,close=100,volume=266001)]
  with patch.object(ri,'enabled',return_value=True):
   self.assertTrue(ri.persist_verified_daily(ref,daily))
   path=os.path.join(self.tmp.name,'import.csv')
   with open(path,'w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=ri.FIELDS);w.writeheader();w.writerows(ri.convert_day(ref,one,five,daily))
   self.assertEqual(s.import_questions(path),1)
   report=ri.export_verified_history()
   self.assertEqual((report['daily_rows'],report['minute_rows'],report['distinct_daily_evidence_total']),(1,266,1))
   folder=os.path.join(self.tmp.name,'verified_history')
   with open(os.path.join(folder,'ranked_verified_1m_close_stamped.csv'),encoding='utf-8-sig') as f:rows=list(csv.DictReader(f))
   self.assertEqual((rows[0]['time'],rows[-1]['time'],rows[0]['volume_shares']),('09:01','13:30','1000'))
   self.assertEqual(os.stat(os.path.join(folder,'research_verified_daily.csv')).st_mode&0o777,0o600)
  with patch.object(ri,'enabled',return_value=False):self.assertRaises(PermissionError,ri.export_verified_history)
 def test_independent_complete_research_archive_and_export(self):
  import ranked_ingest as ri
  from unittest.mock import patch
  day='2026-01-05'
  ref=dict(symbol='2454',date=day,open='100',high='100',low='100',close='100',volume_shares='266001',daily_source='https://example.invalid/daily',limit_status='limited',limit_up='110',limit_down='90',limit_source='https://example.invalid/limit')
  one=[dict(date=f'{day}T{n//60:02}:{n%60:02}:00+08:00',open=100,high=100,low=100,close=100,volume=1) for n in sorted(s.GRID1)]
  five=s.derived5(one);daily=[dict(date=day,open=100,high=100,low=100,close=100,volume=266001)]
  with patch.object(ri,'enabled',return_value=True),patch.object(ri,'recent_research_candidates',return_value=[day]),patch.object(s,'CORE',{'2454'}):
   self.assertRaises(ValueError,ri.persist_complete_research,ref,one[:-1],five,daily)
   with patch.object(ri,'official_reference',return_value=ref),patch.object(ri,'fetch_day',side_effect=[daily,one,five]):
    result=ri.run_research_batch()
    self.assertEqual((result['added'],result['research_added']),(0,1))
   with patch.object(ri,'fetch_day') as fetch:
    self.assertEqual(ri.run_research_batch()['attempted'],0)
    fetch.assert_not_called()
   self.assertFalse(ri.persist_complete_research(ref,one,five,daily))
   report=ri.export_verified_history()
   self.assertEqual((report['research_complete_days'],report['research_complete_1m_rows'],report['research_complete_5m_rows'],report['minute_rows'],report['all_distinct_complete_days']),(1,266,54,0,1))
   self.assertEqual(report['recent_candidate_complete_by_symbol'],{'2454':1})
   self.assertEqual(report['recent_candidate_daily_by_symbol'],{'2454':1})
   with s.connect() as c:self.assertEqual(c.execute('SELECT COUNT(*) FROM questions').fetchone()[0],0)
   folder=os.path.join(self.tmp.name,'verified_history')
   with open(os.path.join(folder,'research_complete_1m_start_stamped.csv'),encoding='utf-8-sig') as f:rows=list(csv.DictReader(f))
   self.assertEqual((rows[0]['time'],rows[-1]['time'],rows[0]['volume_shares']),('09:00','13:30','1000'))
  with patch.object(ri,'enabled',return_value=False):
   self.assertEqual(ri.run_research_batch()['status'],'authorization_required')
 def test_old_sparse_recheck_preserves_snapshot_and_promotes_only_complete(self):
  import ranked_ingest as ri
  from unittest.mock import patch
  day='2026-06-01'
  ref=dict(symbol='2454',date=day,open='100',high='100',low='100',close='100',volume_shares='266001',daily_source='https://example.invalid/daily',limit_status='limited',limit_up='110',limit_down='90',limit_source='https://example.invalid/limit')
  one=[dict(date=f'{day}T{n//60:02}:{n%60:02}:00+08:00',open=100,high=100,low=100,close=100,volume=1) for n in sorted(s.GRID1)]
  five=s.derived5(one);daily=[dict(date=day,open=100,high=100,low=100,close=100,volume=266001)]
  sparse=[r for r in one if 'T09:01:' not in r['date']]
  sparse_five=[dict(r) for r in five];sparse_five[0]['volume']-=1
  with patch.object(ri,'enabled',return_value=True),patch.object(ri,'recent_research_candidates',return_value=[day]),patch.object(s,'CORE',{'2454'}):
   self.assertTrue(ri.persist_sparse_research(ref,sparse,sparse_five,daily))
   with s.connect() as c:c.execute('UPDATE research_sparse_minutes SET checked=?',(s.now()-8*86400,))
   with patch.object(ri,'official_reference',return_value=ref),patch.object(ri,'fetch_day',side_effect=[daily,sparse,sparse_five]):
    result=ri.run_research_batch()
    self.assertEqual((result['attempted'],result['research_added'],result['sparse_recheck']),(1,0,True))
    self.assertEqual(result['outcomes'][0]['status'],'research_sparse_still_incomplete')
   with patch.object(ri,'fetch_day') as fetch:
    self.assertEqual(ri.run_research_batch()['attempted'],0)
    fetch.assert_not_called()
   with s.connect() as c:
    c.execute('UPDATE research_history_audit SET checked=?',(s.now()-8*86400,))
    self.assertEqual(c.execute('SELECT COUNT(*) FROM research_sparse_minutes').fetchone()[0],1)
   with patch.object(ri,'official_reference',return_value=ref),patch.object(ri,'fetch_day',side_effect=[daily,one,five]):
    result=ri.run_research_batch()
    self.assertEqual((result['attempted'],result['research_added'],result['added']),(1,1,0))
   with s.connect() as c:
    self.assertEqual(c.execute('SELECT COUNT(*) FROM research_sparse_minutes').fetchone()[0],1)
    self.assertEqual(c.execute('SELECT COUNT(*) FROM research_complete_minutes').fetchone()[0],1)
    self.assertEqual(c.execute('SELECT COUNT(*) FROM questions').fetchone()[0],0)
   with patch.object(ri,'fetch_day') as fetch:
    self.assertEqual(ri.run_research_batch()['attempted'],0)
    fetch.assert_not_called()
 def test_sparse_recheck_reserves_one_slot_alongside_fresh(self):
  import ranked_ingest as ri
  from unittest.mock import patch
  day='2026-06-01';fresh='2026-06-02'
  ref=dict(symbol='2454',date=day,open='100',high='100',low='100',close='100',volume_shares='266001',daily_source='https://example.invalid/daily',limit_status='limited',limit_up='110',limit_down='90',limit_source='https://example.invalid/limit')
  one=[dict(date=f'{day}T{n//60:02}:{n%60:02}:00+08:00',open=100,high=100,low=100,close=100,volume=1) for n in sorted(s.GRID1)]
  five=s.derived5(one);daily=[dict(date=day,open=100,high=100,low=100,close=100,volume=266001)]
  sparse=[r for r in one if 'T09:01:' not in r['date']]
  sparse_five=[dict(r) for r in five];sparse_five[0]['volume']-=1
  with patch.object(ri,'enabled',return_value=True),patch.object(ri,'recent_research_candidates',return_value=[fresh,day]),patch.object(s,'CORE',{'2454'}):
   self.assertTrue(ri.persist_sparse_research(ref,sparse,sparse_five,daily))
   with s.connect() as c:
    ri.research_tables(c)
    old=s.now()-2*86400
    c.execute('UPDATE research_sparse_minutes SET checked=?',(old,))
    c.execute('INSERT INTO research_history_audit VALUES(?,?,?,?)',('2454',day,'research_sparse_saved',old))
   with patch.object(ri,'official_reference',side_effect=[ref,ValueError('official_limit_unavailable')]),patch.object(ri,'fetch_day',side_effect=[daily,sparse,sparse_five]),patch.object(ri.time,'sleep'):
    result=ri.run_research_batch(max_days=2)
   self.assertEqual((result['attempted'],result['research_added'],result['sparse_recheck']),(2,0,True))
   self.assertEqual([x['date'] for x in result['outcomes']],[day,fresh])
   self.assertEqual(result['outcomes'][0]['status'],'research_sparse_still_incomplete')
   with patch.object(ri,'fetch_day') as fetch:
    result=ri.run_research_batch()
    self.assertEqual((result['attempted'],result['sparse_eligible']),(0,0))
    fetch.assert_not_called()
 def test_daily_volume_delta_diagnostic_does_not_accept_mismatch(self):
  import ranked_ingest as ri
  from unittest.mock import patch
  day='2026-04-28'
  ref=dict(symbol='2454',date=day,open='100',high='101',low='99',close='100',volume_shares='266001')
  daily=[dict(date=day,open=100,high=101,low=99,close=100,volume=266000)]
  with patch.object(ri,'enabled',return_value=True),patch('builtins.print') as log:
   self.assertFalse(ri.persist_verified_daily(ref,daily))
   payload=json.loads(log.call_args.args[0].split(' ',1)[1])
   self.assertEqual(payload['official_volume_shares'],266001)
   self.assertEqual(payload['volume_delta_shares'],-1)
   self.assertEqual(payload['mismatch_fields'],['volume_shares'])
 def test_research_recent_calendar_window_and_ranked_dedup(self):
  import ranked_ingest as ri
  from unittest.mock import patch
  days=ri.recent_research_candidates(dt.date(2026,12,14))
  self.assertEqual((len(days),len(set(days)),days[0]),(250,250,'2026-12-11'))
  self.assertNotIn('2026-10-26',days)
  day='2026-01-05'
  ref=dict(symbol='2454',date=day,open='100',high='100',low='100',close='100',volume_shares='266001',daily_source='https://example.invalid/daily',limit_status='limited',limit_up='110',limit_down='90',limit_source='https://example.invalid/limit')
  one=[dict(date=f'{day}T{n//60:02}:{n%60:02}:00+08:00',open=100,high=100,low=100,close=100,volume=1) for n in sorted(s.GRID1)]
  five=s.derived5(one);daily=[dict(date=day,open=100,high=100,low=100,close=100,volume=266001)]
  with patch.object(ri,'enabled',return_value=True),patch.object(ri,'recent_research_candidates',return_value=[day]),patch.object(s,'CORE',{'2454'}):
   path=os.path.join(self.tmp.name,'research-ranked.csv')
   with open(path,'w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=ri.FIELDS);w.writeheader();w.writerows(ri.convert_day(ref,one,five,daily))
   self.assertEqual(s.import_questions(path),1)
   with patch.object(ri,'fetch_day') as fetch:
    self.assertEqual(ri.run_research_batch()['attempted'],0)
    fetch.assert_not_called()
   self.assertEqual(ri.export_verified_history()['all_distinct_complete_days'],1)
 def test_official_reference_exact_date_and_symbol(self):
  import ranked_ingest as ri
  day='2026-01-05'
  d={'title':'115年01月 2454 聯發科 各日成交資訊','fields':['日期','成交股數','開盤價','最高價','最低價','收盤價'],'data':[['115/01/05','266,001','100','101','99','100']]}
  l={'date':'20260105','fields':['證券代號','本日漲停價','本日跌停價'],'data':[['2454','110','90']]}
  r=ri.parse_reference('2454',day,d,l);self.assertEqual((r['volume_shares'],r['limit_up'],r['limit_down']),('266001','110','90'))
  grouped=dict(l,fields=['證券代號','證券名稱','漲停價','開盤競價基準','跌停價','開盤競價基準'],data=[['2454','聯發科','110','100','90','100']])
  self.assertEqual(ri.parse_reference('2454',day,d,grouped)['limit_up'],'110')
  ambiguous=dict(grouped,fields=['證券代號','證券名稱','漲停價','漲停價','跌停價','開盤競價基準'])
  self.assertRaises(ValueError,ri.parse_reference,'2454',day,d,ambiguous)
  self.assertRaises(ValueError,ri.parse_reference,'2454',day,d,dict(l,date='20260106'))
  self.assertRaises(ValueError,ri.parse_reference,'2454',day,dict(d,title='115年01月 2330 台積電'),l)
 def test_ranked_candidate_market_day_skips_confirmed_closures(self):
  import ranked_ingest as ri
  for day in ('2026-10-23','2026-10-26','2026-10-24','2026-02-12','2026-12-25'):
   self.assertFalse(ri.candidate_market_day(dt.date.fromisoformat(day)))
  for day in ('2026-10-22','2026-10-27','2026-12-14','2025-10-23'):
   self.assertTrue(ri.candidate_market_day(dt.date.fromisoformat(day)))
 def test_00631l_split_suspension_window(self):
  import ranked_ingest as ri
  day=dt.date(2026,12,15)
  normal=ri.recent_research_candidates(day,symbol='2454')
  etf=ri.recent_research_candidates(day,symbol='00631L')
  self.assertEqual((len(normal),len(etf),len(set(etf))),(250,250,250))
  self.assertEqual(set(normal)-set(etf),{'2026-03-25','2026-03-26','2026-03-27','2026-03-30'})
  self.assertEqual(set(etf)-set(normal),{'2025-11-26','2025-11-27','2025-11-28','2025-12-01'})
  self.assertIn('2026-03-24',etf)
  self.assertIn('2026-03-31',etf)
  self.assertFalse(ri.candidate_market_day(dt.date(2026,3,25),'00631L'))
  self.assertTrue(ri.candidate_market_day(dt.date(2026,3,25),'2454'))
  counts={sym:50 for sym in s.ranked_symbols()}
  counts['00631L']=0
  candidates=list(ri.ranked_candidates(dt.date(2026,3,31),counts,set(),set(),days=8))
  self.assertIn(('00631L','2026-03-31'),candidates)
  self.assertNotIn(('00631L','2026-03-25'),candidates)
 def test_ranked_fallback_priority_and_caps(self):
  from unittest.mock import patch
  import ranked_ingest as ri
  day=dt.date(2026,1,5)
  with patch.object(s,'CORE',{'2454'}),patch.object(s,'RANKED_FALLBACK',{'2330'}):
   self.assertEqual(list(ri.ranked_candidates(day,{},set(),set(),days=1)),[('2454','2026-01-05'),('2330','2026-01-05')])
   self.assertEqual(list(ri.ranked_candidates(day,{'2454':50},set(),set(),days=1)),[('2330','2026-01-05')])
   self.assertEqual(list(ri.ranked_candidates(day,{},set(),{('2454','2026-01-05')},days=1)),[('2330','2026-01-05')])
   self.assertEqual(list(ri.ranked_candidates(day,{'2454':50,'2330':50},set(),set(),days=1)),[])
   self.assertEqual(s.CORE,{'2454'})
   self.assertEqual(s.ranked_symbols(),{'2454','2330'})
 def test_ranked_fallback_same_validation_and_import(self):
  from unittest.mock import patch
  import ranked_ingest as ri
  day='2026-01-05'
  ref=dict(symbol='2330',date=day,open='100',high='100',low='100',close='100',volume_shares='266001',daily_source='https://example.invalid/daily',limit_status='limited',limit_up='110',limit_down='90',limit_source='https://example.invalid/limit')
  one=[dict(date=f'{day}T{n//60:02}:{n%60:02}:00+08:00',open=100,high=100,low=100,close=100,volume=1) for n in sorted(s.GRID1)]
  five=s.derived5(one);daily=[dict(date=day,open=100,high=100,low=100,close=100,volume=266001)]
  self.assertRaises(ValueError,ri.convert_day,ref,one[:-1],five,daily)
  self.assertRaises(ValueError,ri.convert_day,dict(ref,symbol='9999'),one,five,daily)
  manifest=os.path.join(self.tmp.name,'fallback.csv')
  with open(manifest,'w',newline='',encoding='utf-8') as f:
   w=csv.DictWriter(f,fieldnames=ri.REFERENCE);w.writeheader();w.writerow(ref)
  with patch.dict(os.environ,{'FUGLE_NONCOMMERCIAL_RANKED_AUTHORIZED':'1','TRAINING_RANKED_INGEST_AUTHORIZED':'1','FUGLE_API_KEY':'fixture-only'}),patch.object(ri,'fetch_day',side_effect=[one,five,daily]):
   self.assertEqual(ri.run_batch(manifest)['added'],1)
   self.assertEqual(ri.run_batch(manifest)['added'],0)
  with s.connect() as conn:
   self.assertEqual(s.ranked_counts(conn)[:2],(1,1))
   self.assertEqual(conn.execute('SELECT symbol FROM questions').fetchone()[0],'2330')
 def test_ranked_accelerated_worker_backoff(self):
  import ranked_ingest as ri
  self.assertEqual(ri.batch_delay({'status':'ok','attempted':2,'added':2}),60)
  self.assertEqual(ri.batch_delay({'status':'ok','attempted':2,'added':0}),60)
  self.assertEqual(ri.batch_delay({'status':'ok','attempted':1,'outcomes':[{'status':'upstream_429'}]}),300)
  self.assertEqual(ri.batch_delay({'status':'official_reference_unavailable'}),300)
  self.assertEqual(ri.batch_delay({'status':'ok','attempted':1,'outcomes':[{'status':'upstream_403'}]}),3600)
  self.assertEqual(ri.batch_delay({'status':'target_reached'}),3600)
  self.assertEqual(ri.batch_delay({'status':'authorization_required'}),3600)
 def test_ranked_compact_layout_and_review(self):
  bars=[[541+i,'100','101','99','100',1000] for i in range(40)]+[[810,'999','999','999','999',1000]]
  with s.connect() as c:c.execute('INSERT INTO questions(symbol,day,bars,source) VALUES(?,?,?,?)',('2454','2026-01-05',json.dumps(bars),'test'))
  m,t=self.login('member');code,body,_=self.req('start',m,csrf=t,period='5',view='30',speed='1')
  self.assertEqual(code,200)
  for label in ('RSI(14)','MACD(12,26,9)','買入做多','現賣沖','賣出平倉','買回平倉','ranked-replay.js','目前預估淨損益'):
   self.assertIn(label,body)
  self.assertNotIn('999',body.split('<div class="rank-chart">')[1].split('</svg>')[0])
  self.assertNotIn('2026-01-05',body)
  with s.connect() as c:a=s.attempt(c,self.member);aid=str(a['id']);idx=str(a['idx'])
  self.assertEqual(self.req('long',m,csrf=t,expected_attempt=aid,expected_idx=idx)[0],200)
  self.assertEqual(self.req('next',m,csrf=t,expected_attempt=aid,expected_idx=idx)[0],200)
  self.assertEqual(self.req('next',m,csrf=t,expected_attempt=aid,expected_idx=idx)[0],400)
  code,body,_=self.req('close',m,csrf=t,period='D')
  self.assertEqual(code,200);self.assertIn('2026-01-05',body);self.assertIn('全日走勢已公開',body);self.assertIn('本題已實現淨損益',body)
  self.assertEqual(len(s.rank_bars(bars[:31],'5')),7)
  self.assertEqual(s.rank_bars(bars[:31],'D')[0][2],'101')
 def test_ranked_full_review_and_exact_trade_markers(self):
  for side,entry_label,exit_label in [('long','買入','賣出'),('short','現賣沖','買回')]:
   bars=[[541+i,'100','102','99','101',1000] for i in range(269)]+[[810,'103','104','102','103',1000]]
   day='2026-01-06' if side=='long' else '2026-01-07'
   with s.connect() as c:c.execute('INSERT INTO questions(symbol,day,bars,source) VALUES(?,?,?,?)',('2454',day,json.dumps(bars),'test'))
   m,t=self.login('member')
   self.assertEqual(self.req('start',m,csrf=t,period='5',view='30')[0],200)
   self.assertEqual(self.req(side,m,csrf=t,period='5',view='30')[0],200)
   code,body,_=self.req('next',m,csrf=t,period='5',view='30')
   self.assertEqual(code,200)
   live=body.split('<div class="rank-chart">')[1].split('</svg>')[0]
   self.assertNotIn('13:30',live)
   code,body,_=self.req('close',m,csrf=t,period='5',view='30')
   self.assertEqual(code,200)
   chart=body.split('<div class="rank-chart">')[1].split('</svg>')[0]
   self.assertIn('09:01',chart);self.assertIn('13:30',chart)
   self.assertIn(f'data-trade-minute="570" data-trade-label="{entry_label}"',chart)
   self.assertIn(f'data-trade-minute="571" data-trade-label="{exit_label}"',chart)
   self.assertIn('09:30｜101 元',body);self.assertIn('09:31｜101 元',body)
   self.assertIn('本題已實現淨損益',body)
   body=self.screen_body(m,'/?screen=trade')
   self.assertIn('data-trade-minute="570"',body)
   body=self.screen_body(m,'/?screen=trade&period=1&view=30')
   chart=body.split('<div class="rank-chart">')[1].split('</svg>')[0]
   self.assertNotIn('data-trade-minute="570"',chart)
   self.assertNotIn('data-trade-minute="571"',chart)
   body=self.screen_body(m,'/?screen=trade&period=5&view=all')
   self.assertIn('data-trade-minute="570"',body);self.assertIn('data-trade-minute="571"',body)
 def test_ranked_interactive_payload_causal_and_review(self):
  import html,re
  bars=[[541+i,'100','101','99','100',1000] for i in range(40)]+[[810,'999','999','999','999',1000]]
  with s.connect() as c:c.execute('INSERT INTO questions(symbol,day,bars,source) VALUES(?,?,?,?)',('2454','2026-01-05',json.dumps(bars),'test'))
  m,t=self.login('member')
  def payload(body):return json.loads(html.unescape(re.search(r'data-rank-payload="([^"]+)"',body).group(1)))
  code,body,_=self.req('start',m,csrf=t,period='1',speed='5')
  self.assertEqual(code,200);d=payload(body);self.assertFalse(d['done']);self.assertEqual(d['bars'],bars[:30]);self.assertEqual(d['shown'],bars[:30]);self.assertIsNone(d['exit'])
  self.assertNotIn('999',json.dumps(d));self.assertNotIn('2026-01-05',json.dumps(d))
  self.assertEqual(self.req('short',m,csrf=t)[0],200)
  code,body,_=self.req('next',m,csrf=t,period='5',speed='1')
  d=payload(body);self.assertEqual(d['bars'],bars[:31]);self.assertEqual(d['shown'],s.rank_bars(bars[:31],'5'));self.assertEqual(d['entry'],bars[29]);self.assertIsNone(d['exit'])
  code,body,_=self.req('close',m,csrf=t,period='5',view='30')
  d=payload(body);self.assertTrue(d['done']);self.assertEqual(d['bars'],bars);self.assertEqual(d['shown'],bars);self.assertEqual(d['period'],'1');self.assertEqual(d['exit'],bars[30])
  script=self.screen_body(m,'/ranked-replay.js')
  for name in ('dynZoomView','dynPanView','dynDrawIndicators','pointerdown','pointermove','dynFull','dynLive','fetch('):self.assertIn(name,script)
 def test_ranked_three_speeds_and_first_entry(self):
  bars=[[541+i,'100','101','99','100',1000] for i in range(40)]+[[810,'999','999','999','999',1000]]
  with s.connect() as c:c.execute('INSERT INTO questions(symbol,day,bars,source) VALUES(?,?,?,?)',('2454','2026-01-05',json.dumps(bars),'test'))
  m,t=self.login('member')
  body=self.screen_body(m,'/?screen=trade')
  self.assertIn('id="rank-first"',body);self.assertIn('ranked-replay.js',body)
  for speed,label in [('2.5','2倍'),('1','5倍'),('0.5','10倍')]:
   self.assertEqual(s.rank_speed(speed),speed)
   code,body,_=self.req('start',m,csrf=t,speed=speed)
   self.assertEqual(code,200);self.assertIn(label,body);self.assertIn('name="auto_delay" value="'+speed+'"',body)
   self.assertNotIn('2026-01-05',body)
  self.assertEqual(s.rank_speed('0.01'),'0')
  with s.connect() as c:self.assertEqual(s.attempt(c,self.member)['idx'],29)
 def test_ranked_settings_separate_from_trade(self):
  m,t=self.login('member')
  code,body,_=self.req(cookie=m)
  self.assertEqual(code,200);self.assertIn('screen=settings',body);self.assertNotIn('勝率榜',body);self.assertNotIn('帳號及密碼管理',body)
  conn=http.client.HTTPConnection('127.0.0.1',self.http.server_port,timeout=5)
  conn.request('GET','/?screen=settings',headers={'Cookie':m});r=conn.getresponse();body=r.read().decode();conn.close()
  self.assertEqual(r.status,200)
  for label in ('帳號及密碼管理','返回首頁','更新日誌','使用期限'):self.assertIn(label,body)
  self.assertNotIn('勝率榜',body)
  ranks=self.screen_body(m,'/?screen=rankings')
  for label in ('勝率榜','收益榜','反指標榜','追溯歷史榜單'):self.assertIn(label,ranks)
  self.assertNotIn('rank-first',body)
 def test_monthly_rankings_boundary_and_history(self):
  from unittest.mock import patch
  stamp=lambda y,m,d,h=0: int(dt.datetime(y,m,d,h,tzinfo=s.TZ).timestamp())
  with patch.object(s,'now',return_value=stamp(2026,12,14)):
   with s.connect() as c:
    for i in range(40):
     q=c.execute('INSERT INTO questions(symbol,day,bars,source) VALUES(?,?,?,?)',('2454',str(i),'[]','test')).lastrowid
     when=stamp(2026,11,30,23) if i<20 else stamp(2026,12,1)
     c.execute("INSERT INTO attempts(user_id,question_id,idx,side,done,net,finished) VALUES(?,?,0,'long',1,?,?)",(self.member,q,100 if i<20 else -50,when))
    self.assertEqual(s.rank(c,'profit','2026-11')[0]['net'],2000)
    self.assertEqual(s.rank(c,'profit')[0]['net'],-1000)
    self.assertEqual(s.rank(c,'win','2026-11')[0]['wins'],20)
    self.assertEqual(s.rank(c,'reverse')[0]['wins'],0)
    self.assertEqual(s.rank_months(c),['2026-12','2026-11'])
   m,_=self.login('member')
   body=self.screen_body(m,'/?screen=rankings&month=2026-11&kind=profit')
   self.assertIn('2,000',body);self.assertNotIn('-1,000',body)
   home=self.screen_body(m,'/')
   for label in ('私人操練','正式操盤','排行榜','設定'):self.assertIn(label,home)
   self.assertNotIn('rank-first',home)
 def test_king_neon_login_and_local_mascot(self):
  import xml.etree.ElementTree as ET
  code,body,ck=self.req()
  self.assertEqual(code,200)
  for label in ('未來當沖王','id="king-login"','class="king-live-scene"','autocomplete="current-password"','name="login_csrf"','placeholder="手機號碼"','模擬動畫・非實際獲利'):
   self.assertIn(label,body)
  for label in ('<header class="brand">','會員／管理員登入','手機號碼／admin','管理員請輸入 admin','/brand/monk_trade_loop.webp'):
   self.assertNotIn(label,body)
  self.assertIn('&lt;script&gt;',s.king_login_page('fixture','<script>'))
  scene=ET.fromstring(s.KING_LIVE_SCENE)
  self.assertEqual(scene.tag,'{http://www.w3.org/2000/svg}svg')
  for motion in ('kt-reach','kt-elbow','kt-finger','kt-head-turn','kt-eyes','kt-market','kt-ripple-buy','kt-ripple-sell','kt-profit','kt-coins'):
   self.assertIn('@keyframes '+motion,s.KING_LIVE_SCENE)
  self.assertIn('prefers-reduced-motion:reduce',s.KING_LIVE_SCENE)
  self.assertNotIn('monk_trade_loop.webp',s.KING_LIVE_SCENE)
  self.assertIn('+168000',s.KING_LIVE_SCENE)
  self.assertEqual(self.req('login',account='member',password='longpassword123')[0],200)
 def test_home_trading_loop_preserves_navigation(self):
  ck,_=self.login('member')
  body=self.screen_body(ck,'/')
  self.assertIn('id="king-home-banner"',body)
  self.assertIn('id="king-member-home"',body)
  self.assertNotIn('id="member-home"',body)
  self.assertEqual(body.count('class="king-live-scene"'),1)
  self.assertNotIn('/brand/monk_trade_loop.webp',body)
  for path in ('/app/private','/?screen=trade','/?screen=rankings','/?screen=settings','/app/update'):
   self.assertIn('href="'+path+'"',body)
  self.assertIn('模擬動畫・非實際獲利',body)
 def test_research_gap_logs_fresh_failure_and_keeps_question_bank(self):
  import ranked_ingest as ri
  import contextlib,io
  from unittest.mock import patch
  day='2026-01-08'
  sym='3661'
  ref=dict(symbol=sym,date=day,open='100',high='100',low='100',close='100',volume_shares='266001',daily_source='https://example.invalid/daily',limit_status='limited',limit_up='110',limit_down='90',limit_source='https://example.invalid/limit')
  one=[dict(date=f'{day}T{n//60:02}:{n%60:02}:00+08:00',open=100,high=100,low=100,close=100,volume=1) for n in sorted(s.GRID1)]
  five=s.derived5(one)
  sparse=[r for r in one if 'T09:01:' not in r['date']]
  daily=[dict(date=day,open=100,high=100,low=100,close=100,volume=266001)]
  out=io.StringIO()
  with patch.object(ri,'enabled',return_value=True),patch.object(ri,'recent_research_candidates',return_value=[day]),patch.object(s,'CORE',{sym}),patch.object(ri,'official_reference',return_value=ref),patch.object(ri,'fetch_day',side_effect=[daily,sparse,five]),contextlib.redirect_stdout(out):
   result=ri.run_research_batch(max_days=1)
  self.assertEqual((result['attempted'],result['added'],result['research_added']),(1,0,0))
  self.assertEqual(result['outcomes'][0]['status'],'incomplete')
  lines=[line for line in out.getvalue().splitlines() if line.startswith('RESEARCH_GAP_DIAGNOSTIC ')]
  self.assertEqual(len(lines),1)
  payload=json.loads(lines[0].split(' ',1)[1])
  self.assertEqual((payload['symbol'],payload['date'],payload['one']['missing_times']),(sym,day,['09:01']))
  self.assertEqual(payload['bucket_evidence']['volume_mismatch_buckets'],1)
  with s.connect() as c:
   self.assertEqual(c.execute('SELECT COUNT(*) FROM questions').fetchone()[0],0)
   self.assertEqual(c.execute('SELECT COUNT(*) FROM research_complete_minutes').fetchone()[0],0)
   self.assertEqual(c.execute('SELECT status FROM research_history_audit WHERE symbol=? AND day=?',(sym,day)).fetchone()[0],'incomplete')
 def test_research_gap_diagnostic_failure_is_redacted(self):
  import ranked_ingest as ri
  import contextlib,io
  from unittest.mock import patch
  out=io.StringIO()
  with patch.object(ri,'minute_gap_diagnostic',side_effect=ValueError('synthetic-sensitive-marker')),contextlib.redirect_stdout(out):
   ri.emit_research_gap('3661','2026-01-08','incomplete',[],[])
  self.assertNotIn('synthetic-sensitive-marker',out.getvalue())
  self.assertTrue(out.getvalue().startswith('RESEARCH_GAP_DIAGNOSTIC_ERROR '))
  self.assertEqual(json.loads(out.getvalue().split(' ',1)[1])['error_type'],'ValueError')
if __name__=='__main__':unittest.main(verbosity=2)
