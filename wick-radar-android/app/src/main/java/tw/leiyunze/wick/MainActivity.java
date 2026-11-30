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
 final Set<String> hosts=new HashSet<>(Arrays.asList("openapi.twse.com.tw","www.twse.com.tw","www.tpex.org.tw","opendata.tdcc.com.tw","api.fugle.tw"));
 @Override public void onCreate(Bundle b){super.onCreate(b);web=new WebView(this);setContentView(web);web.setBackgroundColor(0xff0b1420);WebSettings s=web.getSettings();s.setJavaScriptEnabled(true);s.setDomStorageEnabled(true);s.setAllowFileAccess(false);s.setAllowContentAccess(false);s.setAllowFileAccessFromFileURLs(false);s.setAllowUniversalAccessFromFileURLs(false);web.setWebViewClient(new WebViewClient(){@Override public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest r){return true;}});web.addJavascriptInterface(new Bridge(),"Native");web.loadUrl("file:///android_asset/index.html");tts=new TextToSpeech(this,status->{if(status==TextToSpeech.SUCCESS&&tts!=null){ready=tts.setLanguage(Locale.TAIWAN)>=0;}});}
 void reply(String id,boolean ok,String msg){runOnUiThread(()->{if(!isFinishing()&&!isDestroyed())web.evaluateJavascript("window.nativeReply("+JSONObject.quote(id)+","+ok+","+JSONObject.quote(msg)+")",null);});}
 class Bridge {
 @JavascriptInterface public void get(String id,String raw){pool.execute(()->{HttpURLConnection c=null;try{URL u=new URL(raw);if(!u.getProtocol().equals("https")||!hosts.contains(u.getHost())||u.getUserInfo()!=null||u.getPort()!=-1)throw new IOException("禁止網址");c=(HttpURLConnection)u.openConnection();c.setInstanceFollowRedirects(false);c.setConnectTimeout(12000);c.setReadTimeout(22000);c.setRequestProperty("User-Agent","Mozilla/5.0 WickRadar/2.0");c.setRequestProperty("Accept","application/json,text/csv,*/*");if(u.getHost().equals("api.fugle.tw")){if(!u.getPath().matches("/marketdata/v1\\.0/stock/intraday/quote/[0-9]{4}")||u.getQuery()!=null)throw new IOException("禁止行情端點");String key=quoteKey;if(key.isEmpty())throw new IOException("未設定 API 金鑰");c.setRequestProperty("X-API-KEY",key);}int status=c.getResponseCode();if(status!=200)throw new IOException("HTTP "+status);try(InputStream in=c.getInputStream();ByteArrayOutputStream out=new ByteArrayOutputStream()){byte[] buf=new byte[8192];int n;while((n=in.read(buf))!=-1){if(out.size()+n>25000000)throw new IOException("資料過大");out.write(buf,0,n);}reply(id,true,out.toString("UTF-8"));}}catch(Exception e){reply(id,false,String.valueOf(e.getMessage()));}finally{if(c!=null)c.disconnect();}});}
 @JavascriptInterface public boolean hasQuoteKey(){return !quoteKey.isEmpty();}
 @JavascriptInterface public void setupQuoteKey(){runOnUiThread(()->{android.widget.EditText input=new android.widget.EditText(MainActivity.this);input.setInputType(android.text.InputType.TYPE_CLASS_TEXT|android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD);input.setHint("富果免費 API 金鑰");new android.app.AlertDialog.Builder(MainActivity.this).setTitle("設定個人行情金鑰").setMessage("僅本次 App 執行期間保留在記憶體，不寫入檔案或 GitHub。").setView(input).setPositiveButton("設定",(dialog,which)->{quoteKey=input.getText().toString().trim();input.setText("");}).setNegativeButton("取消",null).setNeutralButton("清除",(dialog,which)->quoteKey="").show();});}
 @JavascriptInterface public void alert(String msg){runOnUiThread(()->{if(ready&&tts!=null)tts.speak(msg,TextToSpeech.QUEUE_ADD,null,Long.toString(System.currentTimeMillis()));Vibrator v=(Vibrator)getSystemService(VIBRATOR_SERVICE);if(v!=null&&v.hasVibrator())v.vibrate(VibrationEffect.createOneShot(350,VibrationEffect.DEFAULT_AMPLITUDE));});}
 @JavascriptInterface public void releases(){runOnUiThread(()->startActivity(new Intent(Intent.ACTION_VIEW,Uri.parse("https://github.com/rex0966445518/stock-monitor-updates/releases"))));}
 }
 @Override protected void onDestroy(){pool.shutdownNow();if(tts!=null)tts.shutdown();web.destroy();super.onDestroy();}
}
