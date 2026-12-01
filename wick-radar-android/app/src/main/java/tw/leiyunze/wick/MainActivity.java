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
import java.net.*;
import java.io.*;
import java.util.*;
import java.util.concurrent.*;
public class MainActivity extends Activity {
 private volatile String quoteKey=""; WebView web; TextToSpeech tts; boolean ready=false; ExecutorService pool=Executors.newFixedThreadPool(3);
 final Set<String> hosts=new HashSet<>(Arrays.asList("openapi.twse.com.tw","www.twse.com.tw","www.tpex.org.tw","opendata.tdcc.com.tw"));
 @Override public void onCreate(Bundle b){super.onCreate(b);web=new WebView(this);setContentView(web);web.setBackgroundColor(0xff0b1420);WebSettings s=web.getSettings();s.setJavaScriptEnabled(true);s.setDomStorageEnabled(true);s.setAllowFileAccess(false);s.setAllowContentAccess(false);s.setAllowFileAccessFromFileURLs(false);s.setAllowUniversalAccessFromFileURLs(false);web.setWebViewClient(new WebViewClient(){@Override public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest r){return true;}});web.addJavascriptInterface(new Bridge(),"Native");web.loadUrl("file:///android_asset/index.html");tts=new TextToSpeech(this,status->{if(status==TextToSpeech.SUCCESS&&tts!=null){ready=tts.setLanguage(Locale.TAIWAN)>=0;}});}
 void reply(String id,boolean ok,String msg){runOnUiThread(()->{if(!isFinishing()&&!isDestroyed())web.evaluateJavascript("window.nativeReply("+JSONObject.quote(id)+","+ok+","+JSONObject.quote(msg)+")",null);});}
 class Bridge {
 @JavascriptInterface public void get(String id,String raw){pool.execute(()->{HttpURLConnection c=null;try{URL u=new URL(raw);if(!u.getProtocol().equals("https")||!(hosts.contains(u.getHost())||"https://raw.githubusercontent.com/wirelessr/tdcc-opendata-archive/147fc2697f3e63cf95e3249b18530777830f27bb/snapshots/2026/2026-11-20.csv".equals(raw)||"https://raw.githubusercontent.com/wirelessr/tdcc-opendata-archive/ca7c30917ec8002e5e93e18da631e1914249e472/snapshots/2026/2026-11-27.csv".equals(raw))||u.getUserInfo()!=null||u.getPort()!=-1)throw new IOException("禁止網址");c=(HttpURLConnection)u.openConnection();c.setInstanceFollowRedirects(false);c.setConnectTimeout(12000);c.setReadTimeout(22000);c.setRequestProperty("User-Agent","Mozilla/5.0 WickRadar/2.0");c.setRequestProperty("Accept","application/json,text/csv,*/*");int status=c.getResponseCode();if(status!=200)throw new IOException("HTTP "+status);try(InputStream in=c.getInputStream();ByteArrayOutputStream out=new ByteArrayOutputStream()){byte[] buf=new byte[8192];int n;while((n=in.read(buf))!=-1){if(out.size()+n>25000000)throw new IOException("資料過大");out.write(buf,0,n);}reply(id,true,out.toString("UTF-8"));}}catch(Exception e){reply(id,false,String.valueOf(e.getMessage()));}finally{if(c!=null)c.disconnect();}});}
 @JavascriptInterface public boolean hasQuoteKey(){return !quoteKey.isEmpty();}
 @JavascriptInterface public void setupQuoteKey(){runOnUiThread(()->{android.widget.EditText input=new android.widget.EditText(MainActivity.this);input.setInputType(android.text.InputType.TYPE_CLASS_TEXT|android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD);input.setHint("富果免費 API 金鑰");new android.app.AlertDialog.Builder(MainActivity.this).setTitle("設定個人行情金鑰").setMessage("僅本次 App 執行期間保留在記憶體，不寫入檔案或 GitHub。").setView(input).setPositiveButton("設定",(dialog,which)->{stopService(new Intent(MainActivity.this,RadarService.class));quoteKey=input.getText().toString().trim();input.setText("");}).setNegativeButton("取消",null).setNeutralButton("清除",(dialog,which)->{stopService(new Intent(MainActivity.this,RadarService.class));quoteKey="";}).show();});}
 @JavascriptInterface public void alert(String msg){runOnUiThread(()->{if(ready&&tts!=null)tts.speak(msg,TextToSpeech.QUEUE_ADD,null,Long.toString(System.currentTimeMillis()));Vibrator v=(Vibrator)getSystemService(VIBRATOR_SERVICE);if(v!=null&&v.hasVibrator())v.vibrate(VibrationEffect.createOneShot(350,VibrationEffect.DEFAULT_AMPLITUDE));});}
 @JavascriptInterface public void startMonitor(String rows){runOnUiThread(()->{try{if(android.os.Build.VERSION.SDK_INT>=33&&checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)!=android.content.pm.PackageManager.PERMISSION_GRANTED){requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS},42);RadarService.notice("請允許通知，再按開始監控");return;}if(!getSystemService(android.app.NotificationManager.class).areNotificationsEnabled()){RadarService.notice("請在系統設定啟用通知");return;}if(quoteKey.isEmpty()){RadarService.notice("尚未設定金鑰");return;}if(RadarService.prepare(quoteKey,rows))startForegroundService(new Intent(MainActivity.this,RadarService.class));}catch(Exception e){RadarService.notice("無法啟動監控，請重新開啟 App");}});}
 @JavascriptInterface public void stopMonitor(){runOnUiThread(()->{stopService(new Intent(MainActivity.this,RadarService.class));RadarService.notice("監控已停止");});}
 @JavascriptInterface public String monitorStatus(){return RadarService.snapshot();}
 @JavascriptInterface public void releases(){runOnUiThread(()->startActivity(new Intent(Intent.ACTION_VIEW,Uri.parse("https://github.com/rex0966445518/stock-monitor-updates/releases"))));}
 }
 @Override protected void onDestroy(){pool.shutdownNow();if(tts!=null)tts.shutdown();web.destroy();super.onDestroy();}
}
