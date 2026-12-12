package tw.ray.stocktraining;
import android.webkit.CookieManager;
import java.net.*;
import java.io.*;
import javax.net.ssl.HttpsURLConnection;
import org.json.JSONObject;
import java.security.MessageDigest;
import java.nio.charset.StandardCharsets;
import android.os.SystemClock;
final class MemberAuth {
 static final class Lease {final long id,until; Lease(long i,long u){id=i;until=u;}}
 static Lease check(String origin) {
  HttpsURLConnection c=null;
  try {
   URI u=new URI(origin); if(!"https".equals(u.getScheme())||u.getHost()==null||u.getUserInfo()!=null||u.getQuery()!=null||u.getFragment()!=null||!u.getPath().isEmpty())return null;
   String cookie=CookieManager.getInstance().getCookie(origin+"/api/session"); if(cookie==null||cookie.isEmpty())return null;
   long start=SystemClock.elapsedRealtime();
   c=(HttpsURLConnection)new URL(origin+"/api/session").openConnection();
   c.setInstanceFollowRedirects(false);c.setConnectTimeout(6000);c.setReadTimeout(6000);c.setUseCaches(false);c.setRequestProperty("Cookie",cookie);c.setRequestProperty("Accept","application/json");
   if(c.getResponseCode()!=200)return null;
   ByteArrayOutputStream out=new ByteArrayOutputStream();
   try(InputStream in=c.getInputStream()){byte[] b=new byte[1024];int n;while((n=in.read(b))!=-1){out.write(b,0,n);if(out.size()>4096)return null;}}
   JSONObject j=new JSONObject(out.toString("UTF-8"));
   long id=j.getLong("user_id"),sec=j.getLong("expires_in");
   if(!j.getBoolean("active")||!"member".equals(j.getString("role"))||id<=0||sec<=0)return null;
   long until=start+Math.min(sec,30)*1000L;if(until<=SystemClock.elapsedRealtime())return null;
   return new Lease(id,until);
  }catch(Exception e){return null;}finally{if(c!=null)c.disconnect();}
 }
 static String privateHost(String origin,long id) throws Exception{
  byte[] bytes=MessageDigest.getInstance("SHA-256").digest((origin+"|"+id).getBytes(StandardCharsets.UTF_8));
  StringBuilder s=new StringBuilder("p-");for(int i=0;i<16;i++)s.append(String.format(java.util.Locale.ROOT,"%02x",bytes[i]&255));
  return s+".appassets.androidplatform.net";
 }
}
