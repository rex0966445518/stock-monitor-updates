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
 private WebView web;
 private EditText endpoint;
 private TextView status;
 private LinearLayout config;
 private String origin="";
 private boolean ready=false;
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
 @Override public void onCreate(Bundle state){
  super.onCreate(state);
  getWindow().setStatusBarColor(0xff090f1b);
  LinearLayout root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);root.setBackgroundColor(0xff101927);
  TextView title=new TextView(this);title.setText("AI 股市實戰操練神器｜會員整合測試版");title.setTextColor(0xffe9c36d);title.setTextSize(18);title.setPadding(16,18,16,10);root.addView(title);
  LinearLayout bar=new LinearLayout(this);Button settings=button("伺服器設定"),home=button("重新驗證"),logout=button("清除登入");bar.addView(settings,new LinearLayout.LayoutParams(0,-2,1));bar.addView(home,new LinearLayout.LayoutParams(0,-2,1));bar.addView(logout,new LinearLayout.LayoutParams(0,-2,1));root.addView(bar);
  config=new LinearLayout(this);config.setOrientation(LinearLayout.VERTICAL);config.setPadding(16,8,16,8);
  TextView hint=new TextView(this);hint.setText("請輸入自己管理的正式 HTTPS 會員伺服器網址。需要 V0.22 HTTPS 後端。私人操練與正式排行榜分開計分，不覆蓋 V0.20。");hint.setTextColor(Color.WHITE);config.addView(hint);
  endpoint=new EditText(this);endpoint.setSingleLine(true);endpoint.setHint("https://你的會員伺服器");endpoint.setInputType(17);endpoint.setTextColor(Color.WHITE);endpoint.setHintTextColor(0xffa0aec0);config.addView(endpoint);
  Button connect=button("連線會員中心");config.addView(connect);root.addView(config); Button practice=button("私人操練｜會員驗證");root.addView(practice);
  status=new TextView(this);status.setTextColor(0xffc7d5e6);status.setPadding(16,4,16,4);status.setText("尚未設定伺服器");root.addView(status);
  web=new WebView(this);root.addView(web,new LinearLayout.LayoutParams(-1,0,1));setContentView(root);
  WebSettings s=web.getSettings();s.setJavaScriptEnabled(false);s.setDomStorageEnabled(false);s.setAllowFileAccess(false);s.setAllowContentAccess(false);s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);s.setCacheMode(WebSettings.LOAD_NO_CACHE);s.setSaveFormData(false);WebView.setWebContentsDebuggingEnabled(false);
  CookieManager.getInstance().setAcceptCookie(true);CookieManager.getInstance().setAcceptThirdPartyCookies(web,false);
  web.setWebViewClient(new WebViewClient(){
   @Override public boolean shouldOverrideUrlLoading(WebView w,WebResourceRequest r){return !same(r.getUrl());}
   @Override public WebResourceResponse shouldInterceptRequest(WebView w,WebResourceRequest r){return same(r.getUrl())?null:blocked();}
   @Override public void onReceivedSslError(WebView w,SslErrorHandler h,android.net.http.SslError e){h.cancel();status.setText("TLS 憑證錯誤，已阻止連線");config.setVisibility(View.VISIBLE);}
   @Override public void onReceivedError(WebView w,WebResourceRequest r,WebResourceError e){if(r.isForMainFrame()){status.setText("連線失敗，請確認後端已部署且網址正確");config.setVisibility(View.VISIBLE);}}
   @Override public void onPageFinished(WebView w,String url){if(ready&&same(Uri.parse(url)))CookieManager.getInstance().flush();}
  });
  settings.setOnClickListener(v->config.setVisibility(config.getVisibility()==View.VISIBLE?View.GONE:View.VISIBLE));
  home.setOnClickListener(v->openHome());
  logout.setOnClickListener(v->{web.stopLoading();web.setVisibility(View.INVISIBLE);CookieManager.getInstance().removeAllCookies(ok->{CookieManager.getInstance().flush();web.clearHistory();openHome();});});
  connect.setOnClickListener(v->{try {String next=canonical(endpoint.getText().toString());ready=false;web.stopLoading();web.setVisibility(View.INVISIBLE);CookieManager.getInstance().removeAllCookies(ok->{CookieManager.getInstance().flush();origin=next;getPreferences(MODE_PRIVATE).edit().putString("origin",origin).apply();ready=true;config.setVisibility(View.GONE);openHome();});}catch(Exception e){status.setText("只接受 HTTPS 網域根網址，不接受帳密、參數或路徑");}});
  practice.setOnClickListener(v->{
   if(!ready){config.setVisibility(View.VISIBLE);return;}
   final String requested=origin;practice.setEnabled(false);status.setText("正在驗證會員");
   new Thread(()->{MemberAuth.Lease l=MemberAuth.check(requested);runOnUiThread(()->{
    if(isFinishing()||isDestroyed())return;practice.setEnabled(true);
    if(l==null||!ready||!requested.equals(origin)){status.setText("會員未登入、已到期或伺服器不相容。請先登入有效會員。");return;}
    android.content.Intent i=new android.content.Intent(this,PracticeActivity.class);i.putExtra("origin",requested);i.putExtra("member",l.id);startActivity(i);
   });}).start();
  });
  String saved=getPreferences(MODE_PRIVATE).getString("origin","");
  if(!saved.isEmpty())try{origin=canonical(saved);ready=true;endpoint.setText(origin);config.setVisibility(View.GONE);openHome();}catch(Exception e){ready=false;}
 }
 private void openHome(){if(!ready){config.setVisibility(View.VISIBLE);return;}web.setVisibility(View.VISIBLE);status.setText("會員中心｜"+origin+"｜權限由伺服器驗證");web.loadUrl(origin+"/");}
 @Override protected void onResume(){super.onResume();if(web!=null&&ready)openHome();}
 @Override public void onBackPressed(){new AlertDialog.Builder(this).setMessage("離開會員中心？").setNegativeButton("取消",null).setPositiveButton("離開",(d,w)->finish()).show();}
 @Override protected void onDestroy(){if(web!=null){web.stopLoading();web.destroy();}super.onDestroy();}
}
