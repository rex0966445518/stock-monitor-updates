package tw.ray.stocktraining;
import android.app.*;
import android.content.*;
import android.content.pm.*;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import android.widget.Toast;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;
import java.util.regex.*;
import org.json.*;
import javax.net.ssl.HttpsURLConnection;

final class AppUpdater {
 private static final String REPO="rex0966445518/stock-monitor-updates";
 private static final String PREFIX="stock-training-membership-v0.";
 private static final Pattern TAG=Pattern.compile("^stock-training-membership-v0\\.([0-9]{1,5})-preview$");
 private static final int MAX_APK=80*1024*1024;
 private static boolean busy=false;
 static String currentVersion(Activity a){try{return a.getPackageManager().getPackageInfo(a.getPackageName(),0).versionName;}catch(Exception e){return "未知";}}
 private static long version(PackageInfo i){return Build.VERSION.SDK_INT>=28?i.getLongVersionCode():i.versionCode;}
 private static String hex(byte[] v){StringBuilder b=new StringBuilder();for(byte x:v)b.append(String.format(Locale.ROOT,"%02x",x&255));return b.toString();}
 private static Set<String> certs(PackageInfo p)throws Exception{
  android.content.pm.Signature[] sig=Build.VERSION.SDK_INT>=28?p.signingInfo.getApkContentsSigners():p.signatures;
  Set<String> result=new HashSet<>();if(sig!=null)for(android.content.pm.Signature x:sig)result.add(hex(MessageDigest.getInstance("SHA-256").digest(x.toByteArray())));
  return result;
 }
 private static int signFlags(){return Build.VERSION.SDK_INT>=28?PackageManager.GET_SIGNING_CERTIFICATES:PackageManager.GET_SIGNATURES;}
 private static HttpsURLConnection connect(String initial)throws Exception{
  URL url=new URL(initial);
  for(int n=0;n<5;n++){
   String host=url.getHost().toLowerCase(Locale.ROOT);
   if(!"https".equals(url.getProtocol())||url.getUserInfo()!=null||(url.getPort()!=-1&&url.getPort()!=443)||!Arrays.asList("api.github.com","github.com","release-assets.githubusercontent.com","objects.githubusercontent.com","github-releases.githubusercontent.com").contains(host))throw new IOException("不安全的更新網址");
   HttpsURLConnection c=(HttpsURLConnection)url.openConnection();c.setConnectTimeout(15000);c.setReadTimeout(25000);c.setInstanceFollowRedirects(false);c.setRequestProperty("User-Agent","StockTraining-Android");c.setRequestProperty("Accept",host.equals("api.github.com")?"application/vnd.github+json":"application/octet-stream");
   int status=c.getResponseCode();if(status>=300&&status<400){String next=c.getHeaderField("Location");c.disconnect();if(next==null)throw new IOException("下載轉址失敗");url=new URL(url,next);continue;}
   if(status!=200){c.disconnect();throw new IOException("更新服務 HTTP "+status);}return c;
  }throw new IOException("下載轉址過多");
 }
 private static byte[] read(String url,int max)throws Exception{
  HttpsURLConnection c=connect(url);try(InputStream in=c.getInputStream();ByteArrayOutputStream out=new ByteArrayOutputStream()){
   byte[] buf=new byte[8192];int n;while((n=in.read(buf))!=-1){if(out.size()+n>max)throw new IOException("更新資料過大");out.write(buf,0,n);}return out.toByteArray();
  }finally{c.disconnect();}
 }
 private static final class Release{int code;String tag,apk,sha;}
 private static Release find(long installed)throws Exception{
  Release best=null;
  // Only the membership preview release series, never other APK projects in the repo.
  JSONArray list=new JSONArray(new String(read("https://api.github.com/repos/"+REPO+"/releases?per_page=100",8*1024*1024),StandardCharsets.UTF_8));
  for(int i=0;i<list.length();i++){
   JSONObject r=list.getJSONObject(i);if(r.optBoolean("draft")||r.isNull("published_at"))continue;
   String tag=r.optString("tag_name");Matcher m=TAG.matcher(tag);if(!m.matches())continue;
   int code=Integer.parseInt(m.group(1));if(code<=installed||(best!=null&&code<=best.code))continue;
   JSONArray assets=r.optJSONArray("assets");if(assets==null)continue;String apk=null,sha=null;
   String prefix="https://github.com/"+REPO+"/releases/download/"+tag+"/";
   for(int a=0;a<assets.length();a++){JSONObject asset=assets.getJSONObject(a);String name=asset.optString("name"),url=asset.optString("browser_download_url");if(!url.equals(prefix+name))continue;
    if(name.equals(tag+".apk"))apk=url;if(name.equals("SHA256SUMS.txt"))sha=url;
   }
   if(apk!=null&&sha!=null){best=new Release();best.code=code;best.tag=tag;best.apk=apk;best.sha=sha;}
  }return best;
 }
 static void check(Activity a){check(a,false);}
 static void checkAutomatic(Activity a){check(a,true);}
 private static void check(Activity a,boolean automatic){
  if(busy)return;busy=true;
  ProgressDialog p=automatic?null:ProgressDialog.show(a,"一鍵更新","正在檢查版本…",true,false);
  new Thread(()->{try{
    Release r=find(version(a.getPackageManager().getPackageInfo(a.getPackageName(),0)));
    a.runOnUiThread(()->{busy=false;if(a.isFinishing()||a.isDestroyed())return;if(p!=null)p.dismiss();if(r==null){if(automatic)return;new AlertDialog.Builder(a).setTitle("版本檢查").setMessage("目前已是最新版本 "+currentVersion(a)).setPositiveButton("確定",null).show();return;}
     new AlertDialog.Builder(a).setTitle("發現新版 "+r.tag.substring(PREFIX.length())).setMessage("目前版本 "+currentVersion(a)+"。下載後驗證檔案、套件及原簽章，僅允許覆蓋安裝以保留資料。簽章不符請勿解除安裝。").setNegativeButton("取消",null).setPositiveButton("下載並安裝",(d,w)->download(a,r)).show();});
   }catch(Exception e){a.runOnUiThread(()->{busy=false;if(!a.isFinishing()&&!a.isDestroyed()){if(p!=null)p.dismiss();if(!automatic)Toast.makeText(a,"檢查更新失敗，請稍後重試。",Toast.LENGTH_LONG).show();}});}
  }).start();
 }
 static void showHistory(Activity a){
  if(busy)return;busy=true;ProgressDialog p=ProgressDialog.show(a,"更新日誌","正在取得 GitHub 版本紀錄…",true,false);
  new Thread(()->{try{
    JSONArray releases=new JSONArray(new String(read("https://api.github.com/repos/"+REPO+"/releases?per_page=100",8*1024*1024),StandardCharsets.UTF_8));
    TreeMap<Integer,String> history=new TreeMap<>(Collections.reverseOrder());
    for(int i=0;i<releases.length();i++){
     JSONObject r=releases.getJSONObject(i);if(r.optBoolean("draft")||r.isNull("published_at"))continue;
     Matcher m=TAG.matcher(r.optString("tag_name"));if(!m.matches())continue;
     int v=Integer.parseInt(m.group(1));String date=r.optString("published_at");if(date.length()>=10)date=date.substring(0,10);
     String body=r.optString("body");if(body.length()>1800)body=body.substring(0,1800)+"…";
     history.put(v,"V0."+v+"  |  "+date+"\n"+r.optString("name")+"\n"+body);
    }
    StringBuilder text=new StringBuilder();for(String item:history.values())text.append(item).append("\n\n────────────\n\n");
    String msg=text.length()==0?"尚無已發布的版本紀錄":text.toString();
    a.runOnUiThread(()->{busy=false;if(a.isFinishing()||a.isDestroyed())return;p.dismiss();new AlertDialog.Builder(a).setTitle("更新日誌").setMessage(msg).setPositiveButton("關閉",null).show();});
   }catch(Exception e){a.runOnUiThread(()->{busy=false;if(a.isFinishing()||a.isDestroyed())return;p.dismiss();Toast.makeText(a,"無法取得更新日誌，請稍後重試",Toast.LENGTH_LONG).show();});}
  }).start();
 }
 private static void download(Activity a,Release r){
  if(busy)return;
  if(!a.getPackageManager().canRequestPackageInstalls()){
   new AlertDialog.Builder(a).setTitle("允許安裝更新").setMessage("Android 需要允許此 App 安裝更新。設定完成後回到 App，再按一次一鍵更新。").setNegativeButton("取消",null).setPositiveButton("開啟系統設定",(d,w)->{try{a.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,Uri.parse("package:"+a.getPackageName())));}catch(Exception e){Toast.makeText(a,"無法開啟安裝設定",Toast.LENGTH_LONG).show();}}).show();return;
  }
  busy=true;ProgressDialog p=ProgressDialog.show(a,"一鍵更新","下載並驗證 APK…",true,false);
  new Thread(()->{
   File apk=null;
   try{
    String hashes=new String(read(r.sha,4096),StandardCharsets.UTF_8);String wanted=null;
    for(String line:hashes.split("\\r?\\n")){String[] v=line.trim().split("\\s+",2);if(v.length==2&&v[1].replaceFirst("^\\*","").equals(r.tag+".apk")&&v[0].matches("[0-9a-fA-F]{64}"))wanted=v[0].toLowerCase(Locale.ROOT);}
    if(wanted==null)throw new IOException("缺少 APK 校驗碼");
    File dir=new File(a.getCacheDir(),"updates");if(!dir.exists()&&!dir.mkdirs())throw new IOException("無法建立更新暫存區");
    apk=new File(dir,"update.apk");if(apk.exists()&&!apk.delete())throw new IOException("暫存清除失敗");
    MessageDigest md=MessageDigest.getInstance("SHA-256");HttpsURLConnection c=connect(r.apk);
    try(InputStream in=c.getInputStream();FileOutputStream out=new FileOutputStream(apk)){byte[] buf=new byte[16384];int n,total=0;while((n=in.read(buf))!=-1){total+=n;if(total>MAX_APK)throw new IOException("APK 過大");md.update(buf,0,n);out.write(buf,0,n);}out.getFD().sync();}finally{c.disconnect();}
    if(!wanted.equals(hex(md.digest())))throw new IOException("APK 校驗失敗");
    PackageManager pm=a.getPackageManager();PackageInfo current=pm.getPackageInfo(a.getPackageName(),signFlags()),next=pm.getPackageArchiveInfo(apk.getAbsolutePath(),signFlags());
    if(next==null||!a.getPackageName().equals(next.packageName)||version(next)!=r.code||version(next)<=version(current))throw new IOException("APK 套件或版本不符");
    Set<String> old=certs(current),fresh=certs(next);if(old.isEmpty()||!old.equals(fresh))throw new IOException("新版與目前安裝的簽章不同，不能安全覆蓋安裝。請勿解除安裝或清除成績，需先統一正式簽章。");
    a.runOnUiThread(()->{busy=false;if(a.isFinishing()||a.isDestroyed())return;p.dismiss();try{Uri u=Uri.parse("content://"+a.getPackageName()+".updates/update.apk");Intent i=new Intent(Intent.ACTION_VIEW).setDataAndType(u,"application/vnd.android.package-archive").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);i.setClipData(ClipData.newRawUri("APK",u));a.startActivity(i);}catch(Exception e){Toast.makeText(a,"無法啟動 Android 安裝程式",Toast.LENGTH_LONG).show();}});
   }catch(Exception e){if(apk!=null)apk.delete();String msg=e instanceof IOException?e.getMessage():"更新驗證失敗";a.runOnUiThread(()->{busy=false;if(a.isFinishing()||a.isDestroyed())return;p.dismiss();new AlertDialog.Builder(a).setTitle("更新未安裝").setMessage(msg).setPositiveButton("確定",null).show();});}
  }).start();
 }
}
