package tw.leiyunze.wick;
import android.os.SystemClock;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import org.json.JSONObject;

/** Existing CSRF-protected member service. Credentials stay in native memory. */
final class MemberSession {
 static final String ORIGIN="https://membership-api-production-7cb6fd27.up.railway.app";
 private static long generation=0;
 private static volatile String sid="";
 private static volatile long expires=0,checkedUntil=0;
 private static volatile String message="請登入會員";
 // Internal routing marker only, not a credential and never transmitted.
 static final String SERVER_RADAR="@member-radar-personal";
 private static volatile boolean radarAuthorized=false;
 private static volatile String radarMessage="登入會員後自動檢查富果授權";
 static boolean radarReady(){return allowed()&&radarAuthorized;}
 static String radarStatus(){return allowed()?radarMessage:"登入會員後自動檢查富果授權";}
 static boolean validRadarStatus(JSONObject j){
  return Boolean.TRUE.equals(j.opt("ready"))&&"personal".equals(j.opt("mode"))&&QuoteRules.exactNonnegativeInteger(j.opt("max_requests_per_minute"))==12;
 }
 static boolean allowedPath(String path){return path.equals("/")||path.equals("/api/session")||path.equals("/api/radar/status")||path.matches("/api/radar/(quote|candles)/[0-9]{4}");}
 private static void checkRadar(String token,long rev){
  boolean ok=false;String note="會員後台尚未授權本人富果連線";
  try{Response r=http("/api/radar/status","GET","sid="+token,null);
   ok=r.code==200&&validRadarStatus(new JSONObject(r.body));
   if(ok)note="富果後台自動接入｜本人授權已確認，尚未驗證即時行情";
   else if(r.code!=200)note="後台行情授權暫時無法確認（HTTP "+r.code+"）";
  }catch(Exception ex){note="後台行情授權查詢失敗";}
  synchronized(MemberSession.class){if(generation==rev&&sid.equals(token)&&allowed()){radarAuthorized=ok;radarMessage=note;}}
 }
 static JSONObject radarFetch(String symbol,boolean candles)throws Exception{
  final String token;final long rev;
  synchronized(MemberSession.class){if(!radarReady()||!symbol.matches("[0-9]{4}"))throw new IOException("HTTP 403");token=sid;rev=generation;}
  Response r=http("/api/radar/"+(candles?"candles/":"quote/")+symbol,"GET","sid="+token,null);
  synchronized(MemberSession.class){
   if(generation!=rev||!sid.equals(token)||!allowed())throw new IOException("HTTP 401");
   if(r.code==401||r.code==403){radarAuthorized=false;radarMessage="富果後台權限失效（HTTP "+r.code+"）";}
  }
  if(r.code!=200)throw new IOException("HTTP "+r.code);
  return new JSONObject(r.body);
 }
 static boolean allowed(){long n=SystemClock.elapsedRealtime();return !sid.isEmpty()&&n<expires&&n<checkedUntil;}
 static String status(){
  if(!allowed())return message.equals("會員有效")?"會員驗證已到期，請重新登入":message;
  long s=Math.max(0,(expires-SystemClock.elapsedRealtime())/1000);
  return "會員有效｜本次授權剩餘 "+(s/3600)+" 小時 "+((s%3600)/60)+" 分鐘";
 }
 static synchronized void logout(){generation++;sid="";expires=0;checkedUntil=0;radarAuthorized=false;radarMessage="登入會員後自動檢查富果授權";message="已登出會員（本機會話）";}
 static synchronized long begin(){logout();message="正在驗證會員";return generation;}
 static class Response {int code;String body,csrf="",sid="";}
 static Response http(String path,String method,String cookie,String form)throws Exception{
  if(!allowedPath(path))throw new IOException("invalid route");
  HttpURLConnection c=(HttpURLConnection)new URL(ORIGIN+path).openConnection();
  try{
   c.setInstanceFollowRedirects(false);c.setConnectTimeout(6000);c.setReadTimeout(path.startsWith("/api/radar/")?20000:8000);c.setRequestMethod(method);
   if(!cookie.isEmpty())c.setRequestProperty("Cookie",cookie);
   if(form!=null){byte[] b=form.getBytes(StandardCharsets.UTF_8);c.setDoOutput(true);c.setRequestProperty("Origin",ORIGIN);c.setRequestProperty("Content-Type","application/x-www-form-urlencoded");c.setFixedLengthStreamingMode(b.length);try(OutputStream out=c.getOutputStream()){out.write(b);}}
   Response r=new Response();r.code=c.getResponseCode();
   for(java.util.Map.Entry<String,java.util.List<String>> h:c.getHeaderFields().entrySet()){
    if(h.getKey()==null||!h.getKey().equalsIgnoreCase("Set-Cookie"))continue;
    for(String v:h.getValue()){
     String first=v.split(";",2)[0];
     if(first.matches("__Host-login_csrf=[A-Za-z0-9_-]{43}"))r.csrf=first.substring(first.indexOf('=')+1);
     if(first.matches("sid=[A-Za-z0-9_-]{43}"))r.sid=first.substring(4);
    }
   }
   try(InputStream in=r.code<400?c.getInputStream():c.getErrorStream()){
    if(in==null){r.body="";return r;}
    ByteArrayOutputStream out=new ByteArrayOutputStream();byte[] b=new byte[4096];int n;
    while((n=in.read(b))!=-1){if(out.size()+n>2000000)throw new IOException("response too large");out.write(b,0,n);}
    r.body=out.toString("UTF-8");
   }return r;
  }finally{c.disconnect();}
 }
 static String enc(String v)throws Exception{return URLEncoder.encode(v,"UTF-8");}
 static long leaseSeconds(JSONObject j){
  Object n=j.opt("expires_in");
  if(!Boolean.TRUE.equals(j.opt("active"))||!"member".equals(j.opt("role"))||!(n instanceof Number))return 0;
  double d=((Number)n).doubleValue();
  return Double.isFinite(d)&&d==Math.rint(d)&&d>0&&d<=28800?(long)d:0;
 }
 private static synchronized void deny(long rev,String reason){
  if(generation!=rev)return;
  sid="";expires=0;checkedUntil=0;radarAuthorized=false;radarMessage="會員授權失效";message=reason;
 }
 private static synchronized void accept(String token,long rev,long seconds,long checkedAt){
  if(generation!=rev)return;
  long deadline=checkedAt+seconds*1000L;
  if(seconds<=0||deadline<=SystemClock.elapsedRealtime()){deny(rev,"會員已到期、停用或尚未完成密碼設定");return;}
  sid=token;expires=deadline;checkedUntil=Math.min(expires,checkedAt+90000L);message="會員有效";
 }
 static void login(String account,String password,long rev){
  try{
   if(!account.matches("09[0-9]{8}")||password.isEmpty()||password.length()>128)throw new IOException("credentials");
   Response get=http("/","GET","",null);
   if(get.code!=200||get.csrf.isEmpty())throw new IOException("login unavailable");
   Response post=http("/","POST","__Host-login_csrf="+get.csrf,"op=login&login_csrf="+enc(get.csrf)+"&account="+enc(account)+"&password="+enc(password));
   if(post.code!=200||post.sid.isEmpty()){deny(rev,"登入失敗：帳密、期限或伺服器限制");return;}
   long checkedAt=SystemClock.elapsedRealtime();
   Response verify=http("/api/session","GET","sid="+post.sid,null);
   accept(post.sid,rev,verify.code==200?leaseSeconds(new JSONObject(verify.body)):0,checkedAt);
   if(allowed())checkRadar(post.sid,rev);
  }catch(Exception ex){deny(rev,"會員登入無法驗證，請檢查帳號及網路");}
 }
 private static final java.util.concurrent.atomic.AtomicBoolean checking=new java.util.concurrent.atomic.AtomicBoolean();
 static void refresh(){
  final String token;final long rev,now=SystemClock.elapsedRealtime();
  synchronized(MemberSession.class){
   token=sid;rev=generation;
   if(token.isEmpty())return;
   if(now>=expires){deny(rev,"會員或登入期限已到期");return;}
   if(now+30000L<checkedUntil||!checking.compareAndSet(false,true))return;
  }
  try{Response r=http("/api/session","GET","sid="+token,null);accept(token,rev,r.code==200?leaseSeconds(new JSONObject(r.body)):0,now);if(allowed())checkRadar(token,rev);}
  catch(Exception ex){deny(rev,"會員連線失敗，請重新登入");}
  finally{checking.set(false);}
 }
 private MemberSession(){}
}
