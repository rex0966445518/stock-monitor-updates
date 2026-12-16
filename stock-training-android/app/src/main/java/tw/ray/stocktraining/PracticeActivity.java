package tw.ray.stocktraining;
import android.app.*;
import android.os.*;
import android.content.*;
import android.net.Uri;
import android.webkit.*;
import android.view.*;
import android.widget.Toast;
import java.io.*;
import java.net.*;
import java.util.*;
import javax.net.ssl.HttpsURLConnection;

public class PracticeActivity extends Activity {
 private WebView web; private android.widget.ImageView practiceMonk; private android.widget.LinearLayout mascotBar; private ValueCallback<Uri[]> picker; private byte[] pending;
 private String HOST,HOME,origin; private long member;
 private volatile long leaseUntil=0; private boolean foreground=false,loaded=false,checking=false; private int generation=0;
 private final Handler gate=new Handler(Looper.getMainLooper());
 private boolean allowed(){return leaseUntil>SystemClock.elapsedRealtime();}
 private final Runnable poll=()->verifyMember();
 private final Runnable deadline=()->{if(!allowed())deny();};
 private void deny(){leaseUntil=0;MonkMascot.stop(practiceMonk);if(mascotBar!=null)mascotBar.setVisibility(View.GONE);if(web!=null){web.setVisibility(View.INVISIBLE);web.onPause();}Toast.makeText(this,"會員權限失效或無法確認，返回登入中心。",Toast.LENGTH_LONG).show();finish();}
 private void verifyMember(){
  if(!foreground||checking||isFinishing())return;
  checking=true;final int g=generation;new Thread(()->{MemberAuth.Lease l=MemberAuth.check(origin);runOnUiThread(()->{
   if(g!=generation||!foreground||isFinishing()||isDestroyed())return;
   checking=false;
   if(l==null||l.id!=member){deny();return;}
   leaseUntil=l.until;gate.removeCallbacks(deadline);gate.postDelayed(deadline,Math.max(0,leaseUntil-SystemClock.elapsedRealtime()));
   if(!loaded){loaded=true;web.loadUrl(HOME);}
   web.onResume();web.setVisibility(View.VISIBLE);mascotBar.setVisibility(View.VISIBLE);MonkMascot.start(practiceMonk);
   gate.removeCallbacks(poll);gate.postDelayed(poll,Math.max(100,Math.min(10000,leaseUntil-SystemClock.elapsedRealtime()-1000)));
  });}).start();
 }
 @Override protected void onResume(){super.onResume();foreground=true;generation++;checking=false;verifyMember();}
 @Override protected void onPause(){foreground=false;generation++;checking=false;leaseUntil=0;gate.removeCallbacksAndMessages(null);MonkMascot.stop(practiceMonk);if(mascotBar!=null)mascotBar.setVisibility(View.GONE);if(web!=null){web.setVisibility(View.INVISIBLE);web.onPause();}super.onPause();}
 @Override public void onCreate(Bundle state){
  super.onCreate(state);
  origin=getIntent().getStringExtra("origin");member=getIntent().getLongExtra("member",0);
  try{if(origin==null||member<=0)throw new IllegalArgumentException();HOST=MemberAuth.privateHost(origin,member);HOME="https://"+HOST+"/index.html";}catch(Exception e){finish();return;}
  getWindow().setStatusBarColor(0xff090f1b);
  getWindow().setNavigationBarColor(0xff090f1b);
  android.widget.LinearLayout root=new android.widget.LinearLayout(this);root.setOrientation(android.widget.LinearLayout.VERTICAL);root.setBackgroundColor(0xff090f1b);practiceMonk=MonkMascot.image(this);mascotBar=MonkMascot.strip(this,practiceMonk,"未來當沖王・私人操練");mascotBar.setVisibility(View.GONE);root.addView(mascotBar,new android.widget.LinearLayout.LayoutParams(-1,-2));web=new WebView(this);web.setVisibility(View.INVISIBLE);root.addView(web,new android.widget.LinearLayout.LayoutParams(-1,0,1f));setContentView(root);
  WebSettings s=web.getSettings(); s.setJavaScriptEnabled(true); s.setDomStorageEnabled(true);
  s.setAllowFileAccess(false); s.setAllowContentAccess(true); s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
  WebView.setWebContentsDebuggingEnabled(false);
  web.addJavascriptInterface(new Exporter(),"AndroidExport");
  web.setWebViewClient(new WebViewClient(){
   @Override public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest r){return true;}
   @Override public WebResourceResponse shouldInterceptRequest(WebView v,WebResourceRequest r){
    Uri u=r.getUrl();
    if(!allowed())return response(401,"Membership required","{}");
    if(!"https".equals(u.getScheme())||!HOST.equals(u.getHost())||!"GET".equals(r.getMethod()))return response(403,"Forbidden","{}");
    if("/index.html".equals(u.getPath()))try{return new WebResourceResponse("text/html","UTF-8",getAssets().open("index.html"));}catch(IOException e){return response(500,"Asset error","{}");}
    if("/fugle/status".equals(u.getPath())||(u.getPath()!=null&&u.getPath().matches("/fugle/(candles|ticker)/[0-9A-Z]{4,8}")))return fugle(r);
    return response(404,"Not found","{}");
   }
  });
  web.setWebChromeClient(new WebChromeClient(){
   @Override public boolean onShowFileChooser(WebView w,ValueCallback<Uri[]> cb,FileChooserParams p){
    if(picker!=null)picker.onReceiveValue(null);picker=cb;
    Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT);i.setType("*/*");i.addCategory(Intent.CATEGORY_OPENABLE);
    try{startActivityForResult(i,101);return true;}catch(Exception e){picker.onReceiveValue(null);picker=null;return false;}
   }
  });
 }

 private static WebResourceResponse response(int code,String reason,String body){
  return new WebResourceResponse("application/json","UTF-8",code,reason,Collections.singletonMap("Cache-Control","no-store"),new ByteArrayInputStream(body.getBytes(java.nio.charset.StandardCharsets.UTF_8)));
 }
 private WebResourceResponse fugle(WebResourceRequest r){
  HttpsURLConnection c=null;
  try{
   Uri u=r.getUrl(); String q=u.getEncodedQuery();
   if(q!=null&&q.length()>1500)return response(400,"Invalid query","{}");
   if(!"https://membership-api-production-7cb6fd27.up.railway.app".equals(origin))return response(403,"Unexpected server","{}");
   String cookie=android.webkit.CookieManager.getInstance().getCookie(origin+"/api/market/status");
   if(cookie==null||cookie.isEmpty())return response(401,"Membership required","{}");
   URL url=new URL(origin+"/api/market"+u.getPath().substring("/fugle".length())+(q==null?"":"?"+q));
   c=(HttpsURLConnection)url.openConnection();c.setInstanceFollowRedirects(false);c.setConnectTimeout(15000);c.setReadTimeout(30000);c.setUseCaches(false);c.setRequestProperty("Cookie",cookie);c.setRequestProperty("Accept","application/json");
   int status=c.getResponseCode();if(status>=300&&status<400)return response(502,"Unexpected redirect","{}");
   if(status<200||status>=600)return response(502,"Invalid status","{}");
   InputStream raw=status>=400?c.getErrorStream():c.getInputStream();
   if(raw==null)return response(status,"Upstream response","{}");
   ByteArrayOutputStream b=new ByteArrayOutputStream();
   try(InputStream in=raw){byte[] buf=new byte[8192];int n;while((n=in.read(buf))!=-1){b.write(buf,0,n);if(b.size()>20*1024*1024)return response(502,"Response too large","{}");}}
   return new WebResourceResponse("application/json","UTF-8",status,"Upstream response",Collections.singletonMap("Cache-Control","no-store"),new ByteArrayInputStream(b.toByteArray()));
  }catch(Exception e){return response(503,"Network unavailable","{}");}finally{if(c!=null)c.disconnect();}
 }
 class Exporter {
  @JavascriptInterface public void checkUpdate(){if(allowed())runOnUiThread(()->{if(allowed())AppUpdater.check(PracticeActivity.this);});}
  @JavascriptInterface public void returnFormal(){if(allowed())runOnUiThread(()->{if(allowed())finish();});}
  @JavascriptInterface public void saveCsv(String name,String body){
   if(!allowed()||body==null||body.length()>60*1024*1024)return;
   runOnUiThread(()->{if(!allowed())return;if(pending!=null){Toast.makeText(PracticeActivity.this,"請先完成目前匯出",Toast.LENGTH_SHORT).show();return;}
    pending=("\ufeff"+body).getBytes(java.nio.charset.StandardCharsets.UTF_8);
    Intent i=new Intent(Intent.ACTION_CREATE_DOCUMENT);i.addCategory(Intent.CATEGORY_OPENABLE);i.setType("text/csv");i.putExtra(Intent.EXTRA_TITLE,name==null?"training.csv":name.replaceAll("[/\\\\]","_"));
    try{startActivityForResult(i,102);}catch(Exception e){pending=null;Toast.makeText(PracticeActivity.this,"無法開啟儲存視窗",Toast.LENGTH_SHORT).show();}
   });
  }
 }
 @Override protected void onActivityResult(int req,int result,Intent data){
  super.onActivityResult(req,result,data);
  if(req==101&&picker!=null){picker.onReceiveValue(result==RESULT_OK&&data!=null?WebChromeClient.FileChooserParams.parseResult(result,data):null);picker=null;}
  if(req==102){byte[] bytes=pending;pending=null;if(result==RESULT_OK&&data!=null&&bytes!=null)try(OutputStream out=getContentResolver().openOutputStream(data.getData())){if(out==null)throw new IOException();out.write(bytes);Toast.makeText(this,"CSV 已儲存",Toast.LENGTH_SHORT).show();}catch(Exception e){Toast.makeText(this,"CSV 儲存失敗",Toast.LENGTH_SHORT).show();}}
 }
 @Override public void onBackPressed(){new AlertDialog.Builder(this).setMessage("離開操練軟件？").setNegativeButton("繼續練習",null).setPositiveButton("離開",(d,w)->finish()).show();}
 @Override protected void onDestroy(){gate.removeCallbacksAndMessages(null);generation++;MonkMascot.stop(practiceMonk);if(web!=null){web.removeJavascriptInterface("AndroidExport");web.destroy();}super.onDestroy();}
}
