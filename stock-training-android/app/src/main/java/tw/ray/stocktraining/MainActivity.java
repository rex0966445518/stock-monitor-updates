package tw.ray.stocktraining;

import android.app.Activity;
import android.app.AlertDialog;
import android.os.Bundle;
import android.net.Uri;
import android.graphics.Color;
import android.view.View;
import android.webkit.*;
import android.widget.*;
import java.io.ByteArrayInputStream;
import java.net.URI;
import java.util.Collections;

public class MainActivity extends Activity {
 private WebView web; private LinearLayout hero, tradeMascotBar; private ImageView heroMonk, tradeMonk;
 private static final String SERVER="https://membership-api-production-7cb6fd27.up.railway.app";
 private String origin=SERVER;
 private boolean ready=false,loginChecked=false,atHome=false,checkingPrivate=false;
 private static String canonical(String input) throws Exception {
  URI u=new URI(input.trim());
  if(!"https".equalsIgnoreCase(u.getScheme())||u.getHost()==null||u.getUserInfo()!=null||u.getQuery()!=null||u.getFragment()!=null||!(u.getPath().isEmpty()||u.getPath().equals("/")))throw new IllegalArgumentException();
  int p=u.getPort();
  if(p==0||p>65535)throw new IllegalArgumentException();
  return "https://"+u.getHost().toLowerCase(java.util.Locale.ROOT)+(p==-1||p==443?"":":"+p);
 }
 private boolean same(Uri u){
  try {return ready && origin.equals(canonical(u.getScheme()+"://"+u.getEncodedAuthority()));}catch(Exception e){return false;}
 }
 private WebResourceResponse blocked(){return new WebResourceResponse("text/plain","UTF-8",403,"Forbidden",Collections.singletonMap("Cache-Control","no-store"),new ByteArrayInputStream(new byte[0]));}
 private Button button(String t){Button b=new Button(this);b.setText(t);b.setAllCaps(false);return b;}
 private int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
 private LinearLayout createHero(){
  LinearLayout box=new LinearLayout(this);box.setOrientation(LinearLayout.HORIZONTAL);box.setGravity(android.view.Gravity.CENTER_VERTICAL);box.setPadding(dp(10),dp(10),dp(10),dp(10));
  android.graphics.drawable.GradientDrawable bg=new android.graphics.drawable.GradientDrawable(android.graphics.drawable.GradientDrawable.Orientation.TL_BR,new int[]{0xff43152e,0xff221338,0xff0a1020});bg.setCornerRadius(dp(18));bg.setStroke(dp(1),0xff38cfea);box.setBackground(bg);
  ImageView monk=MonkMascot.image(this);heroMonk=monk;box.addView(monk,new LinearLayout.LayoutParams(dp(104),dp(104)));
  LinearLayout copy=new LinearLayout(this);copy.setOrientation(LinearLayout.VERTICAL);copy.setPadding(dp(10),0,0,0);
  TextView title=new TextView(this);title.setText("未來當沖王");title.setTextColor(0xffffd67c);title.setTextSize(27);title.setTypeface(android.graphics.Typeface.DEFAULT,android.graphics.Typeface.BOLD);title.setShadowLayer(dp(5),0,0,0xffc47b20);copy.addView(title);
  TextView sub=new TextView(this);sub.setText("AI 智能操練・短線實戰");sub.setTextColor(0xff63e8ff);sub.setTextSize(13);copy.addView(sub);
  TextView detail=new TextView(this);detail.setText("雷允澤｜V"+AppUpdater.currentVersion(this));detail.setTextColor(0xffc4cce3);detail.setTextSize(11);copy.addView(detail);
  box.addView(copy,new LinearLayout.LayoutParams(0,-2,1f));box.setVisibility(View.GONE);return box;
 }
 private void brandHome(WebView w){try(java.io.InputStream in=getAssets().open("brand-home.js")){w.evaluateJavascript(new java.util.Scanner(in,"UTF-8").useDelimiter("\\A").next(),null);}catch(java.io.IOException ignored){}}
 @Override public void onCreate(Bundle state){
  super.onCreate(state);
  getWindow().setStatusBarColor(0xff090f1b);
  LinearLayout root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);root.setBackgroundColor(0xff101927);
  hero=createHero();LinearLayout.LayoutParams heroParams=new LinearLayout.LayoutParams(-1,-2);heroParams.setMargins(dp(10),dp(8),dp(10),0);root.addView(hero,heroParams);tradeMonk=MonkMascot.image(this);tradeMascotBar=MonkMascot.strip(this,tradeMonk,"未來當沖王・正式操盤");tradeMascotBar.setVisibility(View.GONE);root.addView(tradeMascotBar,new LinearLayout.LayoutParams(-1,-2));web=new WebView(this);root.addView(web,new LinearLayout.LayoutParams(-1,0,1f));setContentView(root);
  WebSettings s=web.getSettings();s.setJavaScriptEnabled(true);s.setDomStorageEnabled(false);s.setAllowFileAccess(false);s.setAllowContentAccess(false);s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);s.setCacheMode(WebSettings.LOAD_NO_CACHE);s.setSaveFormData(false);WebView.setWebContentsDebuggingEnabled(false);
  CookieManager.getInstance().setAcceptCookie(true);CookieManager.getInstance().setAcceptThirdPartyCookies(web,false);
  web.setWebViewClient(new WebViewClient(){
   @Override public boolean shouldOverrideUrlLoading(WebView w,WebResourceRequest r){
    Uri u=r.getUrl();if(!same(u))return true;
    if(!r.isForMainFrame()||!"GET".equals(r.getMethod()))return false;
    if(u.getQuery()!=null||u.getFragment()!=null)return false;
    String path=u.getPath();if("/app/private".equals(path)){openPrivate();return true;}
    if("/app/update".equals(path)){AppUpdater.check(MainActivity.this);return true;}
    if("/app/changelog".equals(path)){AppUpdater.showHistory(MainActivity.this);return true;}
    if("/app/about".equals(path)){new AlertDialog.Builder(MainActivity.this).setTitle("關於版本及作者").setMessage("未來當沖王 "+AppUpdater.currentVersion(MainActivity.this)+"\n作者：雷允澤\n非營利免費會員操練").setPositiveButton("關閉",null).show();return true;}
    return false;
   }
   @Override public WebResourceResponse shouldInterceptRequest(WebView w,WebResourceRequest r){
    Uri u=r.getUrl();if(!same(u))return blocked();
    if("/__native_assets/monk-trading-v033.gif".equals(u.getPath()) && u.getQuery()==null && "GET".equals(r.getMethod()) && !r.isForMainFrame()){
     try{return new WebResourceResponse("image/gif",null,200,"OK",Collections.singletonMap("Cache-Control","no-store"),getAssets().open("monk-trading-v033.gif"));}
     catch(java.io.IOException e){return blocked();}
    }
    return null;
   }
   @Override public void onReceivedSslError(WebView w,SslErrorHandler h,android.net.http.SslError e){h.cancel();Toast.makeText(MainActivity.this,"TLS 憑證錯誤，已阻止連線",Toast.LENGTH_LONG).show();}
   @Override public void onReceivedError(WebView w,WebResourceRequest r,WebResourceError e){if(r.isForMainFrame()){Toast.makeText(MainActivity.this,"連線失敗，請返回首頁重試",Toast.LENGTH_LONG).show();}}
   @Override public void onPageStarted(WebView w,String url,android.graphics.Bitmap favicon){if(hero!=null)hero.setVisibility(View.GONE);if(tradeMascotBar!=null)tradeMascotBar.setVisibility(View.GONE);MonkMascot.stop(heroMonk);MonkMascot.stop(tradeMonk);}
   @Override public void onPageFinished(WebView w,String url){
    if(!ready||!same(Uri.parse(url)))return;CookieManager.getInstance().flush();
    w.evaluateJavascript("(function(){return document.getElementById('king-member-home')?'server-home':document.getElementById('member-home')?'home':document.querySelector('.ranked-trade')?'trade':document.querySelector('input[name=login_csrf]')?'login':'other'})()",value->{
     if(isFinishing()||isDestroyed())return;
     atHome="\"home\"".equals(value)||"\"server-home\"".equals(value);hero.setVisibility("\"home\"".equals(value)?View.VISIBLE:View.GONE);tradeMascotBar.setVisibility("\"trade\"".equals(value)?View.VISIBLE:View.GONE);MonkMascot.start(heroMonk);MonkMascot.start(tradeMonk);brandHome(w);
     if("\"login\"".equals(value)){loginChecked=false;}
     if(atHome&&!loginChecked){loginChecked=true;AppUpdater.checkAutomatic(MainActivity.this);}
    });
   }
  });
  
  try{origin=canonical(SERVER);ready=true;web.loadUrl(origin+"/?screen=login");}catch(Exception e){ready=false;}
 }
 private void openPrivate(){
  if(!ready||checkingPrivate)return;checkingPrivate=true;
  final String requested=origin;
  new Thread(()->{MemberAuth.Lease l=MemberAuth.check(requested);runOnUiThread(()->{
   checkingPrivate=false;if(isFinishing()||isDestroyed())return;
   if(l==null||!ready||!requested.equals(origin)){Toast.makeText(this,"請先登入有效會員，首次登入須完成密碼修改。",Toast.LENGTH_LONG).show();return;}
   web.stopLoading();android.content.Intent i=new android.content.Intent(this,PracticeActivity.class);i.putExtra("origin",requested);i.putExtra("member",l.id);startActivity(i);
  });}).start();
 }
 private void openHome(){if(!ready)return;web.setVisibility(View.VISIBLE);web.loadUrl(origin+"/");}
 @Override protected void onResume(){super.onResume();if(web!=null)web.onResume();MonkMascot.start(heroMonk);MonkMascot.start(tradeMonk);}
 @Override protected void onPause(){MonkMascot.stop(heroMonk);MonkMascot.stop(tradeMonk);if(web!=null)web.onPause();super.onPause();}
 @Override public void onBackPressed(){if(!atHome&&loginChecked){openHome();return;}new AlertDialog.Builder(this).setMessage("離開會員中心？").setNegativeButton("取消",null).setPositiveButton("離開",(d,w)->finish()).show();}
 @Override protected void onDestroy(){MonkMascot.stop(heroMonk);MonkMascot.stop(tradeMonk);if(web!=null){web.stopLoading();web.destroy();}super.onDestroy();}
}
