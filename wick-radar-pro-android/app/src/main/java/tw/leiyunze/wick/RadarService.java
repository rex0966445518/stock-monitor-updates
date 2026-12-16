package tw.leiyunze.wick;
import android.app.*;
import android.content.*;
import android.os.*;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import org.json.*;
import java.io.*;
import java.net.*;
import java.util.*;
import java.util.concurrent.*;
public class RadarService extends Service {
 static final String CHANNEL="wick_radar_service", ACTION_STOP="tw.leiyunze.wick.pro.STOP";
 static final int ID=203, WATCH_MAX=20000, BATCH_SIZE=12;
 static volatile String state="{\"running\":false,\"status\":\"停止\",\"rows\":{}}";
 static volatile boolean active=false;
 static String stagedKey="",stagedRows="";
 // Single probe and monitor are mutually exclusive. Serialize network calls
 // across service recreation as well, so Stop/Test cannot bypass pacing.
 private static boolean probeBusy=false;
 private static final Object NETWORK_LOCK=new Object();
 private static long lastNetworkStart=-1;
 static synchronized boolean reserveProbe(){
  if(probeBusy||active||!stagedKey.isEmpty())return false;
  probeBusy=true;return true;
 }
 static synchronized void releaseProbe(){probeBusy=false;}
 static synchronized boolean prepare(String key,String rows) throws JSONException {
  if(active||!stagedKey.isEmpty())return false;
  if(probeBusy){notice("API 連線測試進行中，完成後再開始監控");return false;}
  if(!QuoteRules.canRun(System.currentTimeMillis())){notice("可於交易日 08:55–13:30 啟動");return false;}
  JSONArray a=new JSONArray(rows);if(a.length()<1||a.length()>WATCH_MAX)throw new JSONException("監控數量");
  Set<String> seen=new HashSet<>();for(int i=0;i<a.length();i++){JSONObject s=a.getJSONObject(i);String code=s.getString("code"),m=s.getString("m");if(!code.matches("[0-9]{4}")||!(m.equals("tse")||m.equals("otc"))||!seen.add(m+"_"+code))throw new JSONException("標的格式");}
  stagedKey=key;stagedRows=rows;return true;
 }
 static synchronized void notice(String msg){if(!active){stagedKey="";stagedRows="";publish(false,msg,new JSONObject());}}
 static String snapshot(){return snapshotAt(System.currentTimeMillis());}
 static String snapshotAt(long now){
  try{
   JSONObject s=new JSONObject(state),rows=s.getJSONObject("rows");int freshCount=0,reported=0;
   if(!(s.opt("running") instanceof Boolean)||!(s.opt("status") instanceof String))throw new JSONException("monitor metadata");
   if(!s.getBoolean("running")){s.put("rows",new JSONObject());return s.toString();}
   for(Iterator<String> it=rows.keys();it.hasNext();){JSONObject r=rows.getJSONObject(it.next());
    if(!Boolean.TRUE.equals(r.opt("verified"))){
     // Never leave a prior alert message visible on an unverified row.
     if(r.has("weak")||r.has("signals")||"原三項轉弱觀察（非進場指令）".equals(r.opt("status")))r.put("status","報價未驗證，禁止提示");
     r.put("verified",false);r.remove("weak");r.remove("signals");r.remove("paper");continue;
    }reported++;
    // Use the same exact integer policy as the network parser; never coerce a
    // string or floating point timestamp into an apparently fresh quote.
    if(QuoteRules.fresh(now,r.optString("day"),integer(r,"tradeUs"),integer(r,"totalUs"),integer(r,"updatedUs"),false)){
     freshCount++;
     JSONObject paper=r.optJSONObject("paper");
     if(paper!=null&&paper.has("barEnd")){
      long barEnd=integer(paper,"barEnd");
      if(barEnd<=0||barEnd>integer(r,"tradeUs")/1000L||barEnd>now||now-barEnd>120000L){
       for(String k:new String[]{"macd","dif","dea","ratio","barEnd"})paper.remove(k);
       if("entry".equals(paper.optString("action"))||"MACD 空方動能減弱".equals(paper.optString("reason")))paper.remove("action");
      }
     }
     // A quote may remain fresh after its older comparison baseline expires.
     // Do not keep showing a previously computed momentum observation.
     if(r.has("baselineUs")||r.has("baselineTotalUs")||r.has("baselineUpdatedUs")||"原三項轉弱觀察（非進場指令）".equals(r.opt("status"))){
      if(!QuoteRules.fresh(now,r.optString("day"),integer(r,"baselineUs"),integer(r,"baselineTotalUs"),integer(r,"baselineUpdatedUs"),false)){
       r.remove("weak");r.remove("signals");r.put("status","比較基準已過期，等待重新評分");
      }
     }
    }
    else{r.put("verified",false).put("status","報價已超時／收盤，禁止提示");r.remove("weak");r.remove("signals");r.remove("paper");}
   }
   if(s.optBoolean("running")&&reported>0&&freshCount<reported)s.put("status",s.optString("status")+"｜目前有效 "+freshCount+" 檔（部分報價已過期）");
   return s.toString();
  // A malformed snapshot does not establish that the service stopped.
  // The WebView treats a non-boolean running flag as unknown and leaves Stop available.
  }catch(JSONException e){return "{\"running\":null,\"status\":\"監控狀態格式錯誤，禁止提示\",\"rows\":{}}";}
 }
 static void publish(boolean run,String msg,JSONObject rows){try{state=new JSONObject().put("running",run).put("status",msg).put("rows",rows).toString();}catch(JSONException ignored){}}
 long lastRequestStart=-1;
 int batchStart=0,batchPass=0;
 boolean historySession=false;
 static int batchEnd(int start,int count){return batchEnd(start,count,BATCH_SIZE);}
 static int batchEnd(int start,int count,int size){return Math.min(start+size,count);}
 static int batchSize(String route){return MemberSession.SERVER_RADAR.equals(route)?2:BATCH_SIZE;}
 static int nextBatch(int start,int count){int end=batchEnd(start,count);return end>=count?0:end;}
 void historyEvent(String kind,String id,JSONObject row){
  if(!historySession)return;
  try{MonitorHistory.get(this).append(System.currentTimeMillis(),kind,id,row);}
  catch(Exception e){MonitorHistory.writeFailed=true;}
 }
 void historyStop(String reason){
  if(!historySession)return;
  try{historyEvent("stop","",new JSONObject().put("reason",reason));}catch(JSONException ignored){}
  historySession=false;
 }
 final Map<String,WeakSignals.Sample> old=new HashMap<>();
 final Map<String,MinuteShort.Indicator> indicators=new HashMap<>();
 final Map<String,Long> candleAttempt=new HashMap<>();
 MinuteShort.Indicator minuteIndicator(String id,String code,String market,long now)throws InterruptedException{
  MinuteShort.Indicator m=indicators.get(id);long last=candleAttempt.getOrDefault(id,0L);
  if(now-last<60000L)return m!=null&&m.fresh(now)?m:null;
  candleAttempt.put(id,now);
  try{
   JSONObject candles=fetchMarket(code,key,true);long received=System.currentTimeMillis();
   m=MinuteShort.parse(candles,code,market,DailyVoiceRank.day(received),received);
   if(m==null)indicators.remove(id);else indicators.put(id,m);return m;
  }catch(InterruptedException ex){throw ex;}catch(Exception ex){indicators.remove(id);if("HTTP 429".equals(ex.getMessage())||"HTTP 401".equals(ex.getMessage())||"HTTP 403".equals(ex.getMessage()))finish("富果分K權限或額度受限："+ex.getMessage());return null;}
 }
 void paperAlert(String id,String name,String day,long trade,String action,String reason){
  main.post(()->{
   long now=System.currentTimeMillis();
   if(!requireNotification()||!MemberSession.allowed()||!QuoteRules.trading(now))return;
   try{
    JSONObject state=new JSONObject(snapshotAt(now)),r=state.getJSONObject("rows").getJSONObject(id);
    if(!state.getBoolean("running")||!r.optBoolean("verified")||!day.equals(r.optString("day"))||integer(r,"tradeUs")!=trade||!action.equals(r.getJSONObject("paper").optString("action")))return;
    JSONObject paper=r.getJSONObject("paper");
    boolean indicatorRequired="entry".equals(action)||"MACD 空方動能減弱".equals(reason);
    long barEnd=paper.optLong("barEnd",-1);
    if(indicatorRequired&&(barEnd<=0||barEnd>trade/1000||barEnd>now||now-barEnd>120000L))return;
    String msg=name+("entry".equals(action)?" 模擬做空進場訊號":" 模擬買回訊號 "+reason);
    Notification n=new Notification.Builder(this,"wick_paper_signals").setSmallIcon(android.R.drawable.ic_menu_view).setContentTitle("做空雷達｜模擬訊號").setContentText(msg+"｜"+r.optDouble("price")).setAutoCancel(true).build();
    getSystemService(NotificationManager.class).notify(3000+Math.floorMod(id.hashCode(),100000),n);
    if("entry".equals(action))queueRankedVoice(id,name,day,r.getDouble("price"),trade/1000,msg);
    else if(voiceReady&&tts!=null)tts.speak(msg,TextToSpeech.QUEUE_ADD,null,UUID.randomUUID().toString());
    Vibrator v=(Vibrator)getSystemService(VIBRATOR_SERVICE);if(v!=null&&v.hasVibrator())v.vibrate(VibrationEffect.createOneShot(350,VibrationEffect.DEFAULT_AMPLITUDE));
   }catch(Exception ignored){}
  });
 }
 // Retain the last accepted watermark across transient failures, while old
 // is cleared so a signal cannot bridge an invalid snapshot.
 final Map<String,WeakSignals.Sample> lastAccepted=new HashMap<>();
 // Accessed only by the serialized main-thread delivery path.
 final Map<String,Long> alertTimes=new HashMap<>();
 final Handler main=new Handler(Looper.getMainLooper());
 // A blocked HTTPS request must not keep the monitor running after
 // notification revocation or the regular-session cutoff.
 final Runnable permissionWatch=new Runnable(){public void run(){watchTick();}};
 long sessionClock(){return System.currentTimeMillis();}
 synchronized void watchTick(){
  if(!requireNotification())return;
  if(historySession&&!MemberSession.allowed()){finish("會員授權到期或驗證失敗，停止監控");return;}
  if(!QuoteRules.canRun(sessionClock())){finish("收盤或非交易時段，監控停止");return;}
  main.removeCallbacks(permissionWatch);
  main.postDelayed(permissionWatch,1000);
 }
 final ScheduledExecutorService executor=Executors.newSingleThreadScheduledExecutor();
 volatile boolean ended=false; String key="";JSONArray symbols;TextToSpeech tts;volatile boolean voiceReady=false;PowerManager.WakeLock wake;String finalStatus="監控已停止";
 private static final class VoiceEvent {
  final String id,name,day;final double price;final long quoteAt;volatile long start;
  VoiceEvent(String id,String name,String day,double price,long quoteAt){this.id=id;this.name=name;this.day=day;this.price=price;this.quoteAt=quoteAt;}
 }
 private final ConcurrentMap<String,VoiceEvent> voiceEvents=new ConcurrentHashMap<>();
 private int registerVoiceListener(){
  return tts.setOnUtteranceProgressListener(new UtteranceProgressListener(){
   @Override public void onStart(String utteranceId){VoiceEvent event=voiceEvents.get(utteranceId);if(event!=null&&event.start==0)event.start=System.currentTimeMillis();}
   @Override public void onDone(String utteranceId){
    VoiceEvent event=voiceEvents.remove(utteranceId);
    if(event!=null)try{DailyVoiceRank.record(DailyVoiceRank.prefs(RadarService.this),event.day,event.id,event.name,event.start,event.price,event.quoteAt);}
    catch(Exception e){DailyVoiceRank.writeFailed=true;}
   }
   @Override public void onError(String utteranceId){voiceEvents.remove(utteranceId);}
   @Override public void onStop(String utteranceId,boolean interrupted){voiceEvents.remove(utteranceId);}
  });
 }
 private boolean queueRankedVoice(String id,String name,String day,double price,long quoteAt){return queueRankedVoice(id,name,day,price,quoteAt,name+" 價格轉弱，成交量增加，請觀察");}
 private boolean queueRankedVoice(String id,String name,String day,double price,long quoteAt,String message){
  if(!voiceReady||tts==null)return false;
  String utterance=UUID.randomUUID().toString();
  voiceEvents.put(utterance,new VoiceEvent(id,name,day,price,quoteAt));
  boolean accepted=false;
  try{
   accepted=tts.speak(message,TextToSpeech.QUEUE_FLUSH,null,utterance)==TextToSpeech.SUCCESS;
   return accepted;
  }finally{if(!accepted)voiceEvents.remove(utterance);}
 }
 @Override public IBinder onBind(Intent i){return null;}
 @Override public void onCreate(){super.onCreate();NotificationManager nm=getSystemService(NotificationManager.class);nm.createNotificationChannel(new NotificationChannel(CHANNEL,"做空雷達監控狀態",NotificationManager.IMPORTANCE_LOW));nm.createNotificationChannel(new NotificationChannel("wick_paper_signals","模擬做空與買回訊號",NotificationManager.IMPORTANCE_HIGH));tts=new TextToSpeech(this,status->{if(status==TextToSpeech.SUCCESS&&tts!=null)voiceReady=tts.setLanguage(Locale.TAIWAN)>=0&&registerVoiceListener()==TextToSpeech.SUCCESS;});}
 // A background monitor must remain visible to the user. A channel can be
 // disabled independently of the app-wide notification permission.
 boolean notificationAllowed(){
  if(Build.VERSION.SDK_INT>=33&&checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)!=android.content.pm.PackageManager.PERMISSION_GRANTED)return false;
  NotificationManager nm=getSystemService(NotificationManager.class);
  if(nm==null||!nm.areNotificationsEnabled())return false;
  NotificationChannel channel=nm.getNotificationChannel(CHANNEL);
  return channel!=null&&channel.getImportance()!=NotificationManager.IMPORTANCE_NONE;
 }
 boolean requireNotification(){
  if(ended)return false;
  if(notificationAllowed())return true;
  finish("通知權限或監控通知頻道已關閉，停止監控及語音震動");
  return false;
 }
 Notification notification(String text){
  PendingIntent open=PendingIntent.getActivity(this,0,new Intent(this,MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP),PendingIntent.FLAG_UPDATE_CURRENT|PendingIntent.FLAG_IMMUTABLE);
  PendingIntent stop=PendingIntent.getService(this,1,new Intent(this,RadarService.class).setAction(ACTION_STOP),PendingIntent.FLAG_UPDATE_CURRENT|PendingIntent.FLAG_IMMUTABLE);
  return new Notification.Builder(this,CHANNEL).setSmallIcon(android.R.drawable.ic_menu_view).setContentTitle("空雷大師 Pro｜監控").setContentText(text).setContentIntent(open).setOngoing(true).setOnlyAlertOnce(true).addAction(new Notification.Action.Builder(android.R.drawable.ic_menu_close_clear_cancel,"停止監控",stop).build()).build();
 }
 @Override public int onStartCommand(Intent i,int flags,int startId){
  if(i!=null&&ACTION_STOP.equals(i.getAction())){finish("使用者停止");return START_NOT_STICKY;}
  if(active)return START_NOT_STICKY;
  startForeground(ID,notification("正在啟動免費行情監控"));
  synchronized(RadarService.class){key=stagedKey;String rows=stagedRows;stagedKey="";stagedRows="";try{symbols=new JSONArray(rows);}catch(Exception e){symbols=null;}active=true;}
  if(!requireNotification())return START_NOT_STICKY;
  if(!MemberSession.allowed()){finish("會員授權未驗證");return START_NOT_STICKY;}
  if(key.isEmpty()||symbols==null||!QuoteRules.canRun(System.currentTimeMillis())){finish("金鑰或交易時段不符");return START_NOT_STICKY;}
  try{wake=getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,"WickRadar:Session");wake.setReferenceCounted(false);wake.acquire(4*60*60*1000L+40*60*1000L);}catch(Exception e){finish("無法啟動熄屏服務");return START_NOT_STICKY;}
  historySession=true;
  try{historyEvent("start","",new JSONObject().put("symbols",symbols));}catch(JSONException ignored){}
  if(publishActive("背景服務啟動，等待第一輪",new JSONObject())){main.postDelayed(permissionWatch,1000);executor.execute(this::round);}return START_NOT_STICKY;
 }
 // Serialize active status publication with stopping: a worker returning
 // from a request must not restore a running/verified snapshot after stop.
 synchronized boolean publishActive(String msg,JSONObject rows){
  if(ended)return false;
  publish(true,msg,rows);return true;
 }
 synchronized void finish(String reason){
  if(ended)return;
  finalStatus=reason;ended=true;historyStop(reason);
  publish(false,reason,new JSONObject());
  main.removeCallbacks(permissionWatch);
   main.post(()->{silenceOutputs();stopSelf();});
 }
 // Both the explicit stop and Android-driven destruction (including API key changes)
 // must silence existing outputs; the latter can bypass finish entirely.
 void stopVoiceOutput(){if(tts!=null)tts.stop();}
 void cancelVibrationOutput(){Vibrator v=(Vibrator)getSystemService(VIBRATOR_SERVICE);if(v!=null)v.cancel();}
 void silenceOutputs(){runCleanup(this::stopVoiceOutput,this::cancelVibrationOutput);}
 // A failing device output must not prevent other cleanup or service stop.
 static void runCleanup(Runnable... actions){
  for(Runnable action:actions)try{action.run();}catch(RuntimeException ignored){}
 }
 void schedule(long seconds){if(!ended)try{executor.schedule(this::round,seconds,TimeUnit.SECONDS);}catch(RejectedExecutionException ignored){}}
 JSONObject query(String symbol) throws Exception{return fetchQuote(symbol,key);}
 static JSONObject fetchQuote(String symbol,String key) throws Exception{return fetchMarket(symbol,key,false);}
 static JSONObject fetchMarket(String symbol,String key,boolean candles) throws Exception{
  if(!symbol.matches("[0-9]{4}")||key.isEmpty())throw new IOException("invalid quote request");
  synchronized(NETWORK_LOCK){
  boolean serverRoute=MemberSession.SERVER_RADAR.equals(key);
  if(lastNetworkStart>=0){long wait=(serverRoute?8000:2000)-(SystemClock.elapsedRealtime()-lastNetworkStart);if(wait>0)Thread.sleep(wait);}
  if(Thread.currentThread().isInterrupted())throw new InterruptedException();
  lastNetworkStart=SystemClock.elapsedRealtime();
  if(serverRoute)return MemberSession.radarFetch(symbol,candles);
  HttpURLConnection c=(HttpURLConnection)new URL("https://api.fugle.tw/marketdata/v1.0/stock/intraday/"+(candles?"candles/":"quote/")+symbol+(candles?"?timeframe=1&sort=asc":"")).openConnection();
  try{c.setInstanceFollowRedirects(false);c.setConnectTimeout(6000);c.setReadTimeout(8000);c.setRequestProperty("X-API-KEY",key);c.setRequestProperty("Accept","application/json");c.setRequestProperty("User-Agent","WickRadar/2.0");int status=c.getResponseCode();if(status!=200)throw new IOException("HTTP "+status);try(InputStream in=c.getInputStream();ByteArrayOutputStream out=new ByteArrayOutputStream()){byte[] b=new byte[4096];int n;while((n=in.read(b))!=-1){if(out.size()+n>1000000)throw new IOException("response too large");out.write(b,0,n);}return new JSONObject(out.toString("UTF-8"));}}finally{c.disconnect();}
  }
 }
 // A successful HTTP response is not proof of a usable real-time quote.
 // Use exactly the production date, timestamp, status and volume rules.
 static String probeOutcome(JSONObject q,long now){
  if(!"2330".equals(q.opt("symbol"))||!"EQUITY".equals(q.opt("type"))||!"TSE".equals(q.opt("market")))return "HTTP 200，但標的或市場格式不符；未通過行情驗證";
  JSONObject t=q.optJSONObject("lastTrade"),v=q.optJSONObject("total");
  if(t==null||v==null||!Double.isFinite(positive(t,"price"))||!QuoteRules.validTradeVolume(integer(v,"tradeVolume"),integer(t,"size")))return "HTTP 200，但價格或成交量欄位缺失／矛盾；未通過行情驗證";
  if(!QuoteRules.fresh(now,q.optString("date"),integer(t,"time"),integer(v,"time"),integer(q,"lastUpdated"),blockedQuote(q)))return "HTTP 200，來源已回應；非交易時段、資料過期、試撮或時間異常，未通過即時行情驗證";
  return "2330 單次即時行情驗證通過（非持續監控）";
 }
 static String probeFailure(Exception e){
  String msg=e.getMessage();
  if("HTTP 401".equals(msg))return "HTTP 401：金鑰未通過身分驗證";
  if("HTTP 403".equals(msg))return "HTTP 403：行情存取權限被拒絕";
  if("HTTP 429".equals(msg))return "HTTP 429：請求速率或額度受限，請稍後手動重試";
  if(e instanceof java.net.SocketTimeoutException)return "連線逾時，未通過驗證";
  if(e instanceof org.json.JSONException)return "回應格式錯誤，未通過驗證";
  if(msg!=null&&msg.matches("HTTP [1-5][0-9]{2}"))return msg+"：來源回應異常，未通過驗證";
  return "網路、TLS 或來源錯誤，未通過驗證";
 }
 static double positive(JSONObject j,String k){Object v=j.opt(k);if(!(v instanceof Number))return Double.NaN;double n=((Number)v).doubleValue();return Double.isFinite(n)&&n>0?n:Double.NaN;}
 static long integer(JSONObject j,String k){return QuoteRules.exactNonnegativeInteger(j.opt(k));}
 // Optional status flags may be absent; present values must be real booleans.
 // A malformed trading status is not evidence that normal trading is allowed.
 static boolean blockedQuote(JSONObject q){
  for(String flag:new String[]{"isTrial","isClose","isDelayedOpen","isDelayedClose","isLimitUpHalt","isLimitDownHalt"}){
   if(q.has(flag)&&!Boolean.FALSE.equals(q.opt(flag)))return true;
  }
  if(q.has("tradingHalt")){
   JSONObject halt=q.optJSONObject("tradingHalt");
   if(halt==null||!Boolean.FALSE.equals(halt.opt("isHalted")))return true;
  }
  return false;
 }
 // A queued main-thread alert may outlive the quote that generated it.
 // Require the current published row to still certify the exact observation.
 static boolean alertStillCurrent(String id,String day,long trade,long total,long updated,WeakSignals.Sample baseline,long now){
  if(!QuoteRules.fresh(now,day,trade,total,updated,false)||!WeakSignals.baselineFresh(baseline,now))return false;
  try{
   JSONObject state=new JSONObject(snapshotAt(now));
   if(!Boolean.TRUE.equals(state.opt("running")))return false;
   JSONObject row=state.getJSONObject("rows").getJSONObject(id);
   return Boolean.TRUE.equals(row.opt("verified"))&&"原三項轉弱觀察（非進場指令）".equals(row.opt("status"))&&day.equals(row.opt("day"))&&
    integer(row,"tradeUs")==trade&&integer(row,"totalUs")==total&&integer(row,"updatedUs")==updated&&
    integer(row,"baselineUs")==baseline.trade&&integer(row,"baselineTotalUs")==baseline.totalTime&&integer(row,"baselineUpdatedUs")==baseline.updated;
  }catch(JSONException e){return false;}
 }
 // Only a successful submission to at least one output consumes cooldown.
 // The monotonic clock is independent of wall-clock adjustments.
 static boolean claimAlert(Map<String,Long> times,String id,long elapsed,boolean eligible){
  return claimAlert(times,id,elapsed,eligible,()->true,()->false);
 }
 static boolean attemptOutput(java.util.function.BooleanSupplier output){
  try{return output.getAsBoolean();}catch(RuntimeException ignored){return false;}
 }
 static boolean claimAlert(Map<String,Long> times,String id,long elapsed,boolean eligible,
                           java.util.function.BooleanSupplier voice,java.util.function.BooleanSupplier vibration){
  if(!eligible||elapsed<0)return false;
  Long last=times.get(id);
  if(last!=null&&(elapsed<last||elapsed-last<300000L))return false;
  // Attempt both independently: a failing TTS engine must not suppress vibration.
  boolean spoke=attemptOutput(voice), vibrated=attemptOutput(vibration);
  if(!spoke&&!vibrated)return false;
  times.put(id,elapsed);return true;
 }
 void speak(String id,String name,String day,long trade,long total,long updated,WeakSignals.Sample baseline){
  main.post(()->deliverAlert(id,name,day,trade,total,updated,baseline));
 }
 synchronized void deliverAlert(String id,String name,String day,long trade,long total,long updated,WeakSignals.Sample baseline){
  long now=System.currentTimeMillis();
  if(!requireNotification()||!MemberSession.allowed()||!alertStillCurrent(id,day,trade,total,updated,baseline,now))return;
  double price=Double.NaN;try{price=positive(new JSONObject(snapshotAt(now)).getJSONObject("rows").getJSONObject(id),"price");}catch(JSONException ignored){}
  final double alertPrice=price;
  claimAlert(alertTimes,id,SystemClock.elapsedRealtime(),true,
   ()->queueRankedVoice(id,name,day,alertPrice,trade/1000),
   ()->{Vibrator v=(Vibrator)getSystemService(VIBRATOR_SERVICE);
    if(v==null||!v.hasVibrator())return false;
    v.vibrate(VibrationEffect.createOneShot(350,VibrationEffect.DEFAULT_AMPLITUDE));return true;});
 }
 void round(){
  if(!requireNotification())return;MemberSession.refresh();if(!MemberSession.allowed()){finish("會員授權到期或驗證失敗");return;}long now=System.currentTimeMillis();if(!QuoteRules.canRun(now)){finish("收盤或非交易時段，監控停止");return;}
  if(!QuoteRules.trading(now)){old.clear();lastAccepted.clear();if(publishActive("等待 09:00 正常交易",new JSONObject()))schedule(15);return;}
  JSONObject output=new JSONObject();try{output=new JSONObject(state).getJSONObject("rows");}catch(JSONException ignored){}
  int end=batchEnd(batchStart,symbols.length(),batchSize(key));
  for(int idx=batchStart;idx<end;idx++){
   if(ended)return;if(!QuoteRules.trading(System.currentTimeMillis())){finish("收盤，監控停止");return;}
   JSONObject s=symbols.optJSONObject(idx);String code=s.optString("code"),market=s.optString("m"),id=market+"_"+code;JSONObject r=new JSONObject();Runnable pendingAlert=null;
   try{
    long elapsed=SystemClock.elapsedRealtime();
    if(lastRequestStart>=0){long wait=2000-(elapsed-lastRequestStart);if(wait>0)Thread.sleep(wait);}
    if(ended||!QuoteRules.trading(System.currentTimeMillis())){if(!ended)finish("收盤，監控停止");return;}
    if(!requireNotification())return;
    MemberSession.refresh();if(!MemberSession.allowed()){finish("會員授權到期或驗證失敗");return;}
    MinuteShort.Indicator indicator=minuteIndicator(id,code,market,System.currentTimeMillis());
    if(ended||!MemberSession.allowed()||!QuoteRules.trading(System.currentTimeMillis())){if(!ended)finish("會員授權或交易時段失效");return;}
    lastRequestStart=SystemClock.elapsedRealtime();
    JSONObject q=query(code);now=System.currentTimeMillis();if(!requireNotification())return;if(!MemberSession.allowed()){finish("會員授權到期或驗證失敗");return;}
    if(!QuoteRules.trading(now)){finish("收盤或非交易時段，監控停止");return;}
    if(!code.equals(q.optString("symbol"))||!"EQUITY".equals(q.optString("type"))||!(market.equals("tse")?"TSE":"OTC").equals(q.optString("market")))throw new IOException("標的或市場不符");
    JSONObject t=q.getJSONObject("lastTrade"),total=q.getJSONObject("total");double p=positive(t,"price"),avg=positive(q,"avgPrice"),open=positive(q,"openPrice");long vol=integer(total,"tradeVolume"),lastSize=integer(t,"size"),trade=integer(t,"time"),totalTime=integer(total,"time"),updated=integer(q,"lastUpdated");String d=q.optString("date");
    if(!Double.isFinite(p)||!QuoteRules.validTradeVolume(vol,lastSize))throw new IOException("價格或成交量缺失／矛盾");
    boolean blocked=blockedQuote(q);
    boolean fresh=QuoteRules.fresh(now,d,trade,totalTime,updated,blocked);
    r.put("price",p).put("volume",vol);if(trade>=1000000000000000L&&trade<10000000000000000L)r.put("time",QuoteRules.local(trade/1000).toLocalTime().toString());
    if(!fresh){old.remove(id);r.put("status","過期／試撮／暫停，禁止提示");}
    else{
     WeakSignals.Sample sample=new WeakSignals.Sample(p,avg,open,positive(q,"previousClose"),positive(q,"highPrice"),positive(q,"lowPrice"),vol,trade,totalTime,updated,integer(total,"tradeVolumeAtBid"),integer(total,"tradeVolumeAtAsk"),d);
     if(WeakSignals.regressed(sample,lastAccepted.get(id))){
      old.remove(id);r.put("status","成交時間倒退或累計量矛盾，禁止提示");
     }else{
     lastAccepted.put(id,sample);
     try{DailyVoiceRank.observe(DailyVoiceRank.prefs(this),d,id,p,trade/1000);}catch(Exception e){DailyVoiceRank.writeFailed=true;}
     r.put("verified",true).put("day",d).put("tradeUs",trade).put("totalUs",totalTime).put("updatedUs",updated);if(Double.isFinite(avg))r.put("avg",avg);if(Double.isFinite(open))r.put("open",open);if(Double.isFinite(sample.prev)&&sample.prev>0)r.put("prevClose",sample.prev);
     WeakSignals.Sample baseline=old.get(id);if(WeakSignals.baselineFresh(baseline,now))r.put("baselineUs",baseline.trade).put("baselineTotalUs",baseline.totalTime).put("baselineUpdatedUs",baseline.updated);int[] scores=WeakSignals.evaluateAt(sample,baseline,now);int yes=0,known=0;JSONArray detail=new JSONArray();
     for(int k=0;k<scores.length;k++){if(scores[k]>=0)known++;if(scores[k]==1)yes++;detail.put(new JSONObject().put("label",WeakSignals.LABELS[k]).put("state",scores[k]));}
     boolean core=scores[0]==1&&scores[1]==1&&scores[2]==1;
     r.put("signals",detail).put("weak",yes+"/8（可判定 "+known+" 項）").put("status",core?"原三項轉弱觀察（非進場指令）":"報價更新");
     JSONObject paper=MinuteShort.view(MinuteShort.prefs(this),id,sample,indicator,now);
     r.put("paper",paper);
     String action=paper.optString("action"),reason=paper.optString("reason");
     if(!action.isEmpty())pendingAlert=()->paperAlert(id,s.optString("name",code),d,trade,action,reason);
     else if(core){pendingAlert=()->speak(id,s.optString("name",code),d,trade,totalTime,updated,baseline);}
     old.put(id,sample);
     }
    }
   }catch(InterruptedException e){Thread.currentThread().interrupt();return;}catch(Exception e){old.remove(id);String msg=e.getMessage()==null?"來源錯誤":e.getMessage();if(msg.matches("HTTP (401|403|429)")){try{r.put("verified",false).put("status","金鑰、權限或速率受限："+msg);historyEvent("quote",id,r);}catch(JSONException ignored){}finish("金鑰、權限或速率受限："+msg);return;}try{r.put("verified",false).put("status","報價失敗，禁止提示");r.remove("weak");r.remove("signals");}catch(Exception ignored){}}
   historyEvent("quote",id,r);
   try{output.put(id,r);}catch(JSONException ignored){}
   if(ended)return;
   String summary="富果分組輪詢｜"+(idx+1)+"/"+symbols.length()+"｜第 "+(batchPass+1)+"/2 輪｜"+QuoteRules.local(System.currentTimeMillis()).toLocalTime().withNano(0)+"｜每次至少"+(MemberSession.SERVER_RADAR.equals(key)?"8":"2")+"秒";
   if(!publishActive(summary,output))return;
   if(pendingAlert!=null)pendingAlert.run();
   if(idx==end-1)main.post(()->{if(requireNotification())getSystemService(NotificationManager.class).notify(ID,notification(summary));});
  }
  if(++batchPass>=2){batchPass=0;batchStart=end>=symbols.length()?0:end;}
  if(!ended)schedule(1);
 }
 @Override public void onDestroy(){synchronized(this){ended=true;historyStop(finalStatus);publish(false,finalStatus,new JSONObject());}main.removeCallbacksAndMessages(null);key="";voiceReady=false;silenceOutputs();runCleanup(()->executor.shutdownNow(),()->{if(wake!=null&&wake.isHeld())wake.release();},()->{if(tts!=null)tts.shutdown();});voiceEvents.clear();synchronized(RadarService.class){active=false;stagedKey="";stagedRows="";publish(false,finalStatus,new JSONObject());}stopForeground(STOP_FOREGROUND_REMOVE);super.onDestroy();}
}
