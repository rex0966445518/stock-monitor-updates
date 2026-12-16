package tw.leiyunze.wick;
import android.app.*;
import android.content.*;
import android.content.pm.*;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import org.json.JSONObject;
import java.io.*;
import java.net.*;
import java.security.MessageDigest;
import java.util.*;
final class AppUpdater {
 private static final String BASE="https://github.com/rex0966445518/stock-monitor-updates/releases/download/wick-radar-pro-stable/";
 private final MainActivity a; private volatile boolean busy=false; private volatile String status="尚未檢查版本";
 boolean busy(){return busy;} String status(){return status;}
 AppUpdater(MainActivity a){this.a=a;}
 void start(){
  if(!UpdatePolicy.PACKAGE.equals(a.getPackageName())){show("這是獨立預覽版，與正式 Pro 分開。正式版固定簽章完成後需另行安裝；請保留原有 App 及資料。");return;}
  if(busy){show("正在檢查更新");return;}if(RadarService.active){show("請先停止盤中監控再更新");return;}
  busy=true;status="正在檢查專用 GitHub 版本";a.pool.execute(()->{try{run();}catch(Exception e){show("更新未完成："+(e instanceof UpdateError?e.getMessage():"連線或檔案驗證失敗"));}finally{busy=false;}});
 }
 private void show(String s){status=s;a.runOnUiThread(()->{if(!a.isFinishing()&&!a.isDestroyed())new AlertDialog.Builder(a).setTitle("一鍵更新").setMessage(s).setPositiveButton("確定",null).show();});}
 private static class UpdateError extends IOException{UpdateError(String s){super(s);}}
 private static HttpURLConnection open(String raw)throws Exception{
  URL u=new URL(raw);for(int i=0;i<5;i++){
   if(!"https".equals(u.getProtocol())||!UpdatePolicy.allowedHost(u.getHost())||u.getUserInfo()!=null||u.getPort()!=-1)throw new UpdateError("更新網址不符");
   HttpURLConnection c=(HttpURLConnection)u.openConnection();c.setInstanceFollowRedirects(false);c.setConnectTimeout(15000);c.setReadTimeout(30000);c.setRequestProperty("User-Agent","WickRadar-Updater/1");
   int status=c.getResponseCode();
   if(status==200)return c;
   String loc=c.getHeaderField("Location");c.disconnect();
   if(status==404)throw new UpdateError("尚未發布固定簽章更新版本；請保留現有 App 及資料，不要解除安裝");
   if((status==301||status==302||status==303||status==307||status==308)&&loc!=null){u=new URL(u,loc);continue;}
   throw new UpdateError("更新來源 HTTP "+status);
  }throw new UpdateError("更新轉址過多");
 }
 private static byte[] metadata()throws Exception{
  HttpURLConnection c=open(BASE+"wick-radar-pro-update.json");
  try(InputStream in=c.getInputStream();ByteArrayOutputStream out=new ByteArrayOutputStream()){byte[] buf=new byte[4096];int n;while((n=in.read(buf))!=-1){if(out.size()+n>32768)throw new UpdateError("版本資料過大");out.write(buf,0,n);}return out.toByteArray();}finally{c.disconnect();}
 }
 private static long version(PackageInfo p){return Build.VERSION.SDK_INT>=28?p.getLongVersionCode():p.versionCode;}
 private static int flags(){return Build.VERSION.SDK_INT>=28?PackageManager.GET_SIGNING_CERTIFICATES:PackageManager.GET_SIGNATURES;}
 private static Set<String> certs(PackageInfo p)throws Exception{
  Signature[] list=Build.VERSION.SDK_INT>=28?(p.signingInfo==null?null:p.signingInfo.getApkContentsSigners()):p.signatures;
  Set<String> out=new HashSet<>();if(list!=null)for(Signature s:list)out.add(hex(MessageDigest.getInstance("SHA-256").digest(s.toByteArray())));return out;
 }
 private static String hex(byte[] bytes){StringBuilder s=new StringBuilder();for(byte b:bytes)s.append(String.format(Locale.ROOT,"%02x",b&255));return s.toString();}
 // JSONObject.getLong coerces strings and truncates fractions. The published
 // manifest uses exact JSON integers; reject malformed metadata before even
 // reporting an installed version as up to date.
 static long[] validateManifest(JSONObject m)throws IOException{
  Object pkg=m.opt("package"),digest=m.opt("sha256");
  long next=QuoteRules.exactNonnegativeInteger(m.opt("versionCode")),size=QuoteRules.exactNonnegativeInteger(m.opt("size"));
  if(!(pkg instanceof String)||!UpdatePolicy.PACKAGE.equals(pkg))throw new UpdateError("更新套件名稱不符");
  if(!(digest instanceof String)||!UpdatePolicy.validManifest((String)pkg,0,next,(String)digest,size))throw new UpdateError("版本資料驗證失敗");
  return new long[]{next,size};
 }
 private void run()throws Exception{
  PackageManager pm=a.getPackageManager();PackageInfo current=pm.getPackageInfo(a.getPackageName(),flags());long installed=version(current);
  JSONObject m=new JSONObject(new String(metadata(),java.nio.charset.StandardCharsets.UTF_8));
  long[] numbers=validateManifest(m);
  String pkg=m.getString("package"),digest=m.getString("sha256");long next=numbers[0],size=numbers[1];
  if(next<=installed){show("目前已是最新版本，或正式發布版本尚未高於本機測試版");return;}
  if(!UpdatePolicy.validManifest(pkg,installed,next,digest,size))throw new UpdateError("版本資料驗證失敗");
  if(!pm.canRequestPackageInstalls()){
   a.runOnUiThread(()->{if(!a.isFinishing()&&!a.isDestroyed())new AlertDialog.Builder(a).setTitle("允許安裝更新").setMessage("請允許此 App 安裝來源套件，再回到 App 按一鍵更新。安裝時仍需確認。").setNegativeButton("取消",null).setPositiveButton("前往設定",(d,w)->{try{a.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,Uri.parse("package:"+a.getPackageName())));}catch(Exception e){show("請從系統設定允許此來源安裝");}}).show();});return;
  }
  File dir=new File(a.getCacheDir(),"verified-updates");if(!dir.isDirectory()&&!dir.mkdirs())throw new UpdateError("無法建立下載目錄");
  File temp=File.createTempFile("download-",".apk",dir);
  try{
   status="下載新版 APK：0%";HttpURLConnection c=open(BASE+"WickRadarPro.apk");MessageDigest md=MessageDigest.getInstance("SHA-256");long count=0;
   try(InputStream in=c.getInputStream();OutputStream out=new FileOutputStream(temp)){byte[] buf=new byte[8192];int n;while((n=in.read(buf))!=-1){count+=n;if(count>size)throw new UpdateError("APK 大小不符");md.update(buf,0,n);out.write(buf,0,n);status="下載新版 APK："+(count*100/size)+"%";}}finally{c.disconnect();}
   if(count!=size||!hex(md.digest()).equalsIgnoreCase(digest))throw new UpdateError("APK SHA-256 或大小不符");
   status="正在驗證套件、版本及簽章";
   PackageInfo candidate=pm.getPackageArchiveInfo(temp.getAbsolutePath(),flags());
   if(candidate==null||!pkg.equals(candidate.packageName)||version(candidate)!=next)throw new UpdateError("APK 套件或版本不符");
   if(!UpdatePolicy.sameSigner(certs(current),certs(candidate)))throw new UpdateError("APK 簽章不同，已安全停止。請保留現有 App，切勿解除安裝或清除資料；須取得與現有 App 相同簽章的新版。");
   File verified=new File(dir,"WickRadar-"+next+".apk");if(verified.exists()&&!verified.delete())throw new UpdateError("無法更新快取");if(!temp.renameTo(verified))throw new UpdateError("無法保存已驗證 APK");
   status="驗證成功，請確認 Android 安裝畫面";
   Uri uri=Uri.parse("content://"+a.getPackageName()+".verifiedupdates/"+verified.getName());
   a.runOnUiThread(()->{if(a.isFinishing()||a.isDestroyed())return;if(RadarService.active){show("請先停止監控，再按一鍵更新");return;}try{Intent i=new Intent(Intent.ACTION_VIEW).setDataAndType(uri,"application/vnd.android.package-archive").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);i.setClipData(ClipData.newRawUri("APK",uri));new AlertDialog.Builder(a).setTitle("保留資料並更新").setMessage("已驗證套件名稱、版本及相同簽章。將以覆蓋安裝更新，保留本機監控清單、歷史及加密 API。會員會話可能需要重新登入。請勿解除安裝或清除資料。").setNegativeButton("取消",(d,w)->status="已取消更新，原資料不變").setPositiveButton("繼續更新",(d,w)->{if(RadarService.active){show("請先停止監控，再按一鍵更新");return;}try{a.startActivity(i);}catch(Exception e){show("無法開啟安裝畫面；原資料不變");}}).show();}catch(Exception e){show("無法開啟安裝畫面");}});
  }finally{temp.delete();}
 }
}
