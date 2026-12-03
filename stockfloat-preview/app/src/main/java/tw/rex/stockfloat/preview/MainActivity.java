package tw.rex.stockfloat.preview;
import android.app.*; import android.os.*; import android.content.*; import android.net.Uri; import android.provider.Settings; import android.widget.*; import android.graphics.Color; import android.text.InputType;
public class MainActivity extends Activity {
 EditText codes,interval; Switch voice,names; android.content.SharedPreferences p;
 @Override public void onCreate(Bundle b){super.onCreate(b);p=getSharedPreferences("config",0);
 LinearLayout box=new LinearLayout(this);box.setOrientation(1);box.setPadding(32,40,32,24);box.setBackgroundColor(0xff101216);
 ScrollView s=new ScrollView(this);s.addView(box);setContentView(s);
 TextView title=new TextView(this);title.setText("股票小助理｜V1.0.14 測試版");title.setTextColor(0xffffd65a);title.setTextSize(24);box.addView(title);
 TextView note=new TextView(this);note.setText("雷允澤設計\n獨立安裝・不覆蓋舊版\n支援上市／上櫃代碼自動嘗試，顯示來源與最後成交時間。");note.setTextColor(Color.LTGRAY);box.addView(note);
 codes=new EditText(this);codes.setHint("股號以逗號分隔");codes.setText(p.getString("codes","8042,2454,00631L,3711,2408"));box.addView(codes);
 interval=new EditText(this);interval.setInputType(InputType.TYPE_CLASS_NUMBER);interval.setHint("每次查詢秒數（最少5）");interval.setText(""+p.getInt("interval",5));box.addView(interval);
 voice=new Switch(this);voice.setText("語音播報");voice.setChecked(p.getBoolean("voice",false));box.addView(voice);
 names=new Switch(this);names.setText("播報股名");names.setChecked(p.getBoolean("names",true));box.addView(names);
 button(box,"授權浮窗",()->startActivity(new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION,Uri.parse("package:"+getPackageName()))));
 button(box,"開始／重新連線",()->{if(!Settings.canDrawOverlays(this)){Toast.makeText(this,"請先授權浮窗",0).show();return;}String c=codes.getText().toString().trim();if(QuoteEngine.codes(c).isEmpty()){Toast.makeText(this,"請輸入有效台股代碼",0).show();return;}int n=5;try{n=Integer.parseInt(interval.getText().toString());}catch(Exception ignored){}p.edit().putString("codes",c).putInt("interval",Math.max(5,Math.min(60,n))).putBoolean("voice",voice.isChecked()).putBoolean("names",names.isChecked()).apply();startForegroundService(new Intent(this,FloatService.class));});
 button(box,"停止浮窗",()->stopService(new Intent(this,FloatService.class)));
 TextView disclaimer=new TextView(this);disclaimer.setText("測試版只提供股票報價與浮窗語音，不含正式版全部功能；公開來源可能延遲、限流。過期行情不播報。");box.addView(disclaimer);
 if(Build.VERSION.SDK_INT>=33 && checkSelfPermission("android.permission.POST_NOTIFICATIONS")!=android.content.pm.PackageManager.PERMISSION_GRANTED)requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"},1);
 }
 void button(LinearLayout b,String t,Runnable r){Button x=new Button(this);x.setText(t);x.setOnClickListener(v->r.run());b.addView(x);}
}
