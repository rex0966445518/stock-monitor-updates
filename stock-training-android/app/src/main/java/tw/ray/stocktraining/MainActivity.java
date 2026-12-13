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
 private static final String SERVER="https://membership-api-production-7cb6fd27.up.railway.app";
 private String origin=SERVER;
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
  web=new WebView(this);root.addView(web,new LinearLayout.LayoutParams(-1,0,1));
  Button more=button("⚙ 設定");more.setTextSize(12);more.setMinHeight(0);more.setMinimumHeight(0);more.setPadding(8,4,8,4);root.addView(more,new LinearLayout.LayoutParams(-1,-2));setContentView(root);
  WebSettings s=web.getSettings();s.setJavaScriptEnabled(true);s.setDomStorageEnabled(false);s.setAllowFileAccess(false);s.setAllowContentAccess(false);s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);s.setCacheMode(WebSettings.LOAD_NO_CACHE);s.setSaveFormData(false);WebView.setWebContentsDebuggingEnabled(false);
  CookieManager.getInstance().setAcceptCookie(true);CookieManager.getInstance().setAcceptThirdPartyCookies(web,false);
  web.setWebViewClient(new WebViewClient(){
   @Override public boolean shouldOverrideUrlLoading(WebView w,WebResourceRequest r){return !same(r.getUrl());}
   @Override public WebResourceResponse shouldInterceptRequest(WebView w,WebResourceRequest r){return same(r.getUrl())?null:blocked();}
   @Override public void onReceivedSslError(WebView w,SslErrorHandler h,android.net.http.SslError e){h.cancel();Toast.makeText(MainActivity.this,"TLS 憑證錯誤，已阻止連線",Toast.LENGTH_LONG).show();}
   @Override public void onReceivedError(WebView w,WebResourceRequest r,WebResourceError e){if(r.isForMainFrame()){Toast.makeText(MainActivity.this,"連線失敗，請從下方選單重新整理",Toast.LENGTH_LONG).show();}}
   @Override public void onPageFinished(WebView w,String url){if(ready&&same(Uri.parse(url)))CookieManager.getInstance().flush();}
  });
  
  more.setOnClickListener(v->{
   PopupMenu menu=new PopupMenu(this,more);
   menu.getMenu().add(0,4,0,"一鍵更新");menu.getMenu().add(0,1,1,"私人操練");menu.getMenu().add(0,5,2,"會員資料與排行榜");menu.getMenu().add(0,2,3,"重新整理");menu.getMenu().add(0,3,4,"登出／清除登入");menu.getMenu().add(0,6,5,"關於版本");
   menu.setOnMenuItemClickListener(item->{switch(item.getItemId()){
    case 1:openPrivate();return true;
    case 4:AppUpdater.check(this);return true;
    case 5:if(ready)web.loadUrl(origin+"/?screen=settings");return true;
    case 6:new AlertDialog.Builder(this).setTitle("關於").setMessage("AI 股市實戰操練神器 "+AppUpdater.currentVersion(this)+"\n非營利免費會員操練").setPositiveButton("關閉",null).show();return true;
    case 2:openHome();return true;
    case 3:new AlertDialog.Builder(this).setMessage("確定登出？正式操練及成績會保留。").setNegativeButton("取消",null).setPositiveButton("登出",(d,w)->clearLogin()).show();return true;
    default:return false;
   }});menu.show();
  });
  try{origin=canonical(SERVER);ready=true;openHome();}catch(Exception e){ready=false;}
 }
 private void clearLogin(){web.stopLoading();web.setVisibility(View.INVISIBLE);CookieManager.getInstance().removeAllCookies(ok->{CookieManager.getInstance().flush();web.clearHistory();openHome();});}
 private void openPrivate(){
  if(!ready)return;
  final String requested=origin;
  new Thread(()->{MemberAuth.Lease l=MemberAuth.check(requested);runOnUiThread(()->{
   if(isFinishing()||isDestroyed())return;
   if(l==null||!ready||!requested.equals(origin)){Toast.makeText(this,"請先登入有效會員，首次登入須完成密碼修改。",Toast.LENGTH_LONG).show();return;}
   web.stopLoading();android.content.Intent i=new android.content.Intent(this,PracticeActivity.class);i.putExtra("origin",requested);i.putExtra("member",l.id);startActivity(i);
  });}).start();
 }
 private void openHome(){if(!ready)return;web.setVisibility(View.VISIBLE);web.loadUrl(origin+"/");}
 @Override protected void onResume(){super.onResume();if(web!=null){web.onResume();if(ready)openHome();}}
 @Override protected void onPause(){if(web!=null)web.onPause();super.onPause();}
 @Override public void onBackPressed(){new AlertDialog.Builder(this).setMessage("離開會員中心？").setNegativeButton("取消",null).setPositiveButton("離開",(d,w)->finish()).show();}
 @Override protected void onDestroy(){if(web!=null){web.stopLoading();web.destroy();}super.onDestroy();}
}
