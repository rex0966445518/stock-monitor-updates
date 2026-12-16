package tw.leiyunze.wick;
import android.app.Activity;
import android.os.Bundle;
import android.os.Vibrator;
import android.os.VibrationEffect;
import android.content.Intent;
import android.net.Uri;
import android.webkit.*;
import android.speech.tts.TextToSpeech;
import org.json.JSONObject;
import org.json.JSONArray;
import java.net.*;
import java.io.*;
import java.util.*;
import java.util.concurrent.*;
public class MainActivity extends Activity {
 private volatile String quoteKey=""; private volatile String keyStatus="尚未設定 API"; private long keyRevision=0,probeSequence=0; private AppUpdater updater; WebView web; TextToSpeech tts; boolean ready=false; ExecutorService pool=Executors.newFixedThreadPool(3);
 final Set<String> hosts=new HashSet<>(Arrays.asList("openapi.twse.com.tw","www.twse.com.tw","www.tpex.org.tw","opendata.tdcc.com.tw"));
 @Override public void onCreate(Bundle b){super.onCreate(b);updater=new AppUpdater(this);try{quoteKey=KeyVault.load(this);if(!quoteKey.isEmpty())keyStatus="已自動載入加密 API，無須再次輸入（尚未驗證本次行情）";}catch(Exception e){keyStatus="無法讀取舊金鑰，請重新設定";}web=new WebView(this);setContentView(web);web.setBackgroundColor(0xff0b1420);WebSettings s=web.getSettings();s.setJavaScriptEnabled(true);s.setDomStorageEnabled(true);s.setAllowFileAccess(false);s.setAllowContentAccess(false);s.setAllowFileAccessFromFileURLs(false);s.setAllowUniversalAccessFromFileURLs(false);web.setWebViewClient(new WebViewClient(){@Override public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest r){return true;}});web.addJavascriptInterface(new Bridge(),"Native");web.loadUrl("file:///android_asset/index.html");tts=new TextToSpeech(this,status->{if(status==TextToSpeech.SUCCESS&&tts!=null){ready=tts.setLanguage(Locale.TAIWAN)>=0;}});}
 void reply(String id,boolean ok,String msg){runOnUiThread(()->{if(!isFinishing()&&!isDestroyed())web.evaluateJavascript("window.nativeReply("+JSONObject.quote(id)+","+ok+","+JSONObject.quote(msg)+")",null);});}
 // Only read the named public archive, exact API routes and immutable SHA paths.
 static boolean allowedArchiveUrl(String raw){
  return "https://api.github.com/repos/wirelessr/tdcc-opendata-archive/commits/main".equals(raw)
    ||raw.matches("https://api[.]github[.]com/repos/wirelessr/tdcc-opendata-archive/contents/snapshots/20[0-9]{2}[?]ref=[0-9a-f]{40}")
    ||raw.matches("https://raw[.]githubusercontent[.]com/wirelessr/tdcc-opendata-archive/[0-9a-f]{40}/snapshots/20[0-9]{2}/20[0-9]{2}-[0-9]{2}-[0-9]{2}[.]csv");
 }
 class Bridge {
 @JavascriptInterface public void get(String id,String raw){pool.execute(()->{HttpURLConnection c=null;try{URL u=new URL(raw);if(!u.getProtocol().equals("https")||!(hosts.contains(u.getHost())||allowedArchiveUrl(raw))||u.getUserInfo()!=null||u.getPort()!=-1)throw new IOException("禁止網址");c=(HttpURLConnection)u.openConnection();c.setInstanceFollowRedirects(false);c.setConnectTimeout(12000);c.setReadTimeout(22000);c.setRequestProperty("User-Agent","Mozilla/5.0 WickRadar/2.0");c.setRequestProperty("Accept","application/json,text/csv,*/*");int status=c.getResponseCode();if(status!=200)throw new IOException("HTTP "+status);try(InputStream in=c.getInputStream();ByteArrayOutputStream out=new ByteArrayOutputStream()){byte[] buf=new byte[8192];int n;while((n=in.read(buf))!=-1){if(out.size()+n>25000000)throw new IOException("資料過大");out.write(buf,0,n);}reply(id,true,out.toString("UTF-8"));}}catch(Exception e){reply(id,false,String.valueOf(e.getMessage()));}finally{if(c!=null)c.disconnect();}});}
 @JavascriptInterface public boolean memberAllowed(){return MemberSession.allowed();}
 @JavascriptInterface public String memberStatus(){return MemberSession.status();}
 @JavascriptInterface public void memberRefresh(){if(MemberSession.allowed())pool.execute(MemberSession::refresh);}
 @JavascriptInterface public void memberLogout(){MemberSession.logout();runOnUiThread(()->stopService(new Intent(MainActivity.this,RadarService.class)));}
 @JavascriptInterface public void memberLogin(){runOnUiThread(()->{
  android.widget.LinearLayout panel=new android.widget.LinearLayout(MainActivity.this);panel.setOrientation(android.widget.LinearLayout.VERTICAL);
  android.widget.EditText account=new android.widget.EditText(MainActivity.this);account.setInputType(android.text.InputType.TYPE_CLASS_PHONE);account.setHint("會員手機號碼");panel.addView(account);
  android.widget.EditText password=new android.widget.EditText(MainActivity.this);password.setInputType(android.text.InputType.TYPE_CLASS_TEXT|android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD);password.setHint("會員密碼");panel.addView(password);
  new android.app.AlertDialog.Builder(MainActivity.this).setTitle("會員登入").setMessage("共用股市操練會員中心；期限由伺服器驗證，不保存密碼。").setView(panel).setPositiveButton("登入",(d,w)->{
   String a=account.getText().toString().trim(),p=password.getText().toString();password.setText("");
   long rev=MemberSession.begin();pool.execute(()->MemberSession.login(a,p,rev));
  }).setNegativeButton("取消",null).show();
 });}
 String radarSource(){return MemberSession.radarReady()?MemberSession.SERVER_RADAR:quoteKey;}
 @JavascriptInterface public boolean hasQuoteKey(){return !radarSource().isEmpty();}
 @JavascriptInterface public boolean autoRadarReady(){return MemberSession.radarReady();}
 @JavascriptInterface public String quoteKeyStatus(){
  if(MemberSession.radarReady())return MemberSession.radarStatus()+(keyStatus.startsWith("後台測試")?"｜"+keyStatus:"");
  if(quoteKey.isEmpty())return MemberSession.radarStatus();
  return keyStatus+"｜本機備援";
 }
 @JavascriptInterface public void setupQuoteKey(){runOnUiThread(()->{
  android.widget.EditText input=new android.widget.EditText(MainActivity.this);input.setInputType(android.text.InputType.TYPE_CLASS_TEXT|android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD);input.setHint("輸入新的富果 API 金鑰");
  new android.app.AlertDialog.Builder(MainActivity.this).setTitle("設定個人行情金鑰").setMessage(keyStatus+"。使用 Android Keystore 加密保存，僅在本機使用。").setView(input)
  .setPositiveButton("儲存",(dialog,which)->{String next=input.getText().toString().trim();input.setText("");if(MemberSession.SERVER_RADAR.equals(next)){android.widget.Toast.makeText(MainActivity.this,"無效金鑰",0).show();return;}if(next.isEmpty()){android.widget.Toast.makeText(MainActivity.this,"未輸入新金鑰，保留原設定",0).show();return;}try{KeyVault.save(MainActivity.this,next);stopService(new Intent(MainActivity.this,RadarService.class));quoteKey=next;keyRevision++;keyStatus="API 已加密儲存，下次開啟自動載入（尚未驗證連線）";}catch(Exception e){keyStatus="新金鑰儲存失敗，保留原設定";}android.widget.Toast.makeText(MainActivity.this,keyStatus,1).show();})
  .setNegativeButton("取消",null).setNeutralButton("清除",(dialog,which)->{stopService(new Intent(MainActivity.this,RadarService.class));quoteKey="";keyRevision++;try{KeyVault.clear(MainActivity.this);keyStatus="已清除 API";}catch(Exception e){keyStatus="清除失敗，請至系統設定清除 App 資料";}android.widget.Toast.makeText(MainActivity.this,keyStatus,1).show();}).show();
 });}
 // Test only the user's locally stored credential against one fixed public symbol.
 // No raw response, credential, or exception text crosses the JavaScript bridge.
 @JavascriptInterface public void testQuoteKey(){runOnUiThread(()->{
  if(!MemberSession.allowed()){android.widget.Toast.makeText(MainActivity.this,"請先登入有效會員",0).show();return;}
  if(radarSource().isEmpty()){android.widget.Toast.makeText(MainActivity.this,"尚無已授權的後台行情；請確認會員授權",0).show();return;}
  if(!RadarService.reserveProbe()){android.widget.Toast.makeText(MainActivity.this,"請先停止監控或等候上次測試完成",0).show();return;}
  final String credential=radarSource();final long revision=keyRevision,sequence=++probeSequence;
  final String prefix=MemberSession.SERVER_RADAR.equals(credential)?"後台測試":"API 已儲存";
  keyStatus=prefix+"｜正在測試 2330 台積電行情（單次請求）";
  try{
   new Thread(()->{
    String outcome;
    try{JSONObject q=RadarService.fetchQuote("2330",credential);long now=System.currentTimeMillis();outcome=RadarService.probeOutcome(q,now)+"｜測試時間 "+QuoteRules.local(now).toLocalDateTime().withNano(0).toString().replace('T',' ');}
    catch(Exception e){outcome=RadarService.probeFailure(e);}
    finally{RadarService.releaseProbe();}
    final String reported=outcome;
    runOnUiThread(()->{if(!isFinishing()&&!isDestroyed()&&keyRevision==revision&&probeSequence==sequence)keyStatus=prefix+"｜"+reported;});
   },"wick-quote-probe").start();
  }catch(RuntimeException e){RadarService.releaseProbe();keyStatus="API 已儲存｜無法啟動測試，請重試";}
 });}
 @JavascriptInterface public void checkUpdate(){runOnUiThread(()->updater.start());}
 @JavascriptInterface public String updateStatus(){return updater.status();}
 @JavascriptInterface public boolean updateBusy(){return updater.busy();}
 @JavascriptInterface public void alert(String msg){runOnUiThread(()->{if(ready&&tts!=null)tts.speak(msg,TextToSpeech.QUEUE_ADD,null,Long.toString(System.currentTimeMillis()));Vibrator v=(Vibrator)getSystemService(VIBRATOR_SERVICE);if(v!=null&&v.hasVibrator())v.vibrate(VibrationEffect.createOneShot(350,VibrationEffect.DEFAULT_AMPLITUDE));});}
 @JavascriptInterface public void startMonitor(String rows){runOnUiThread(()->{try{if(android.os.Build.VERSION.SDK_INT>=33&&checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)!=android.content.pm.PackageManager.PERMISSION_GRANTED){requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS},42);RadarService.notice("請允許通知，再按開始監控");return;}if(!getSystemService(android.app.NotificationManager.class).areNotificationsEnabled()){RadarService.notice("請在系統設定啟用通知");return;}if(!MemberSession.allowed()){RadarService.notice("請先登入有效會員");return;}String source=radarSource();if(source.isEmpty()){RadarService.notice("尚無已授權的富果行情來源");return;}if(RadarService.prepare(source,rows))startForegroundService(new Intent(MainActivity.this,RadarService.class));}catch(Exception e){RadarService.notice("無法啟動監控，請重新開啟 App");}});}
 @JavascriptInterface public void stopMonitor(){runOnUiThread(()->{stopService(new Intent(MainActivity.this,RadarService.class));RadarService.notice("監控已停止");});}
 @JavascriptInterface public String monitorStatus(){return RadarService.snapshot();}
 @JavascriptInterface public int saveRankClose(String date,String payload){
  try{
   if(payload==null||payload.length()>500000)return -1;
   return DailyVoiceRank.close(DailyVoiceRank.prefs(MainActivity.this),date,new JSONArray(payload),System.currentTimeMillis());
  }catch(Exception e){return -1;}
 }
 @JavascriptInterface public boolean saveScanHistory(String payload){
  try{
   if(payload==null||payload.length()>6000000)return false;
   JSONObject data=new JSONObject(payload);
   if(data.optJSONArray("matches")==null||data.optJSONObject("options")==null)return false;
   MonitorHistory.get(MainActivity.this).append(System.currentTimeMillis(),"scan","",data);
   return true;
  }catch(Exception e){MonitorHistory.writeFailed=true;return false;}
 }
 @JavascriptInterface public String historyPage(String date,String kind,String code,int offset){
  try{return MonitorHistory.get(MainActivity.this).page(date,kind,code,offset).toString();}
  catch(Exception e){return "{\"error\":true}";}
 }
 @JavascriptInterface public String historyRank(String date){
  try{
   if(!MonitorHistory.date(date)||date.compareTo(DailyVoiceRank.day(System.currentTimeMillis()))>0)throw new IllegalArgumentException("date");
   return DailyVoiceRank.snapshot(DailyVoiceRank.prefs(MainActivity.this),date);
  }catch(Exception e){return "{\"error\":true}";}
 }
 @JavascriptInterface public String dailyVoiceRank(){
  try{
   if(DailyVoiceRank.writeFailed)throw new IllegalStateException("rank storage error");
   return DailyVoiceRank.snapshot(DailyVoiceRank.prefs(MainActivity.this),DailyVoiceRank.day(System.currentTimeMillis()));
  }catch(Exception e){return "{\"error\":true}";}
 }
 @JavascriptInterface public void releases(){runOnUiThread(()->startActivity(new Intent(Intent.ACTION_VIEW,Uri.parse("https://github.com/rex0966445518/stock-monitor-updates/releases"))));}
 }
 @Override protected void onDestroy(){pool.shutdownNow();if(tts!=null)tts.shutdown();web.destroy();super.onDestroy();}
}
