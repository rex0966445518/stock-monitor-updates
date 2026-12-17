package tw.leiyunze.wick;
import android.app.Instrumentation;
import android.app.Activity;
import android.content.Context;
import android.content.SharedPreferences;
import android.os.Bundle;
import java.util.UUID;

public final class VaultSmoke extends Instrumentation {
 private static final String PREF="wick-radar-secret-v1";
 private static final String FIXTURE="test-fixture-not-a-real-api-key";
 private static final String SECOND="replacement-fixture-not-a-real-key";
 private Bundle args;
 private String archiveStage="not-started";
 private String upgradeStage="not-started";
 @Override public void onCreate(Bundle arguments){super.onCreate(arguments);args=arguments;start();}
 private static void check(boolean ok,String why){if(!ok)throw new AssertionError(why);}

 // Actual Android org.json parser and production status/volume helpers.
 // Synthetic fixtures: no API credentials or live market assertion.
 private void checkQuoteJson() throws Exception {
  check(!RadarService.blockedQuote(new org.json.JSONObject("{}")),"omitted optional status flags allowed");
  for(String flag:new String[]{"isTrial","isClose","isDelayedOpen","isDelayedClose","isLimitUpHalt","isLimitDownHalt"}){
   for(String value:new String[]{"true","null","0","1","\"false\"","\"unknown\"","{}","[]"}){
    check(RadarService.blockedQuote(new org.json.JSONObject("{\""+flag+"\":"+value+"}")),"unsafe status rejected: "+flag);
   }
   check(!RadarService.blockedQuote(new org.json.JSONObject("{\""+flag+"\":false}")),"boolean false accepted: "+flag);
  }
  for(String value:new String[]{"null","0","[]","{}","{\"isHalted\":null}","{\"isHalted\":\"false\"}","{\"isHalted\":true}"}){
   check(RadarService.blockedQuote(new org.json.JSONObject("{\"tradingHalt\":"+value+"}")),"unsafe trading halt rejected");
  }
  check(!RadarService.blockedQuote(new org.json.JSONObject("{\"tradingHalt\":{\"isHalted\":false}}")),"explicit resume accepted");
  check(RadarService.integer(new org.json.JSONObject("{\"v\":1685338200000000}"),"v")==1685338200000000L,"actual microsecond integer");
  check(RadarService.integer(new org.json.JSONObject("{\"v\":54538}"),"v")==54538L,"actual volume integer");
  for(String value:new String[]{"null","-1","1.0","1.5","9223372036854775808","\"54538\"","true"}){
   check(RadarService.integer(new org.json.JSONObject("{\"v\":"+value+"}"),"v")==-1L,"malformed integer rejected");
  }
 }
 // Exercise the production state transition methods without starting a
 // foreground service, using a network, or requiring a trading session.
 private void checkProbe() throws Exception {
  long now=java.time.ZonedDateTime.of(2026,12,4,10,0,0,0,QuoteRules.TAIPEI).toInstant().toEpochMilli(), t=(now-2000)*1000L;
  org.json.JSONObject q=new org.json.JSONObject().put("symbol","2330").put("type","EQUITY").put("market","TSE").put("date","2026-12-04").put("lastUpdated",t)
    .put("lastTrade",new org.json.JSONObject().put("price",100).put("size",1).put("time",t))
    .put("total",new org.json.JSONObject().put("tradeVolume",100).put("time",t));
  check(RadarService.probeOutcome(q,now).contains("驗證通過"),"valid quote probe");
  for(String field:new String[]{"symbol","type","market"})check(!RadarService.probeOutcome(new org.json.JSONObject(q.toString()).put(field,"bad"),now).contains("驗證通過"),"probe wrong identity "+field);
  check(!RadarService.probeOutcome(q,now+61000).contains("驗證通過"),"stale probe");
  check(!RadarService.probeOutcome(new org.json.JSONObject(q.toString()).put("date","2026-12-03"),now).contains("驗證通過"),"wrong probe date");
  check(!RadarService.probeOutcome(new org.json.JSONObject(q.toString()).put("isTrial",true),now).contains("驗證通過"),"trial probe");
  org.json.JSONObject bad=new org.json.JSONObject(q.toString());bad.getJSONObject("total").put("tradeVolume",0);
  check(!RadarService.probeOutcome(bad,now).contains("驗證通過"),"invalid probe volume");
  check(RadarService.probeFailure(new java.io.IOException("HTTP 401")).contains("身分驗證"),"401 classified");
  check(RadarService.probeFailure(new java.io.IOException("HTTP 403")).contains("權限"),"403 classified");
  check(RadarService.probeFailure(new java.io.IOException("HTTP 429")).contains("額度"),"429 classified");
  check(!RadarService.probeFailure(new java.io.IOException(FIXTURE)).contains(FIXTURE),"raw errors never leak");
  check(RadarService.reserveProbe(),"first probe reserved");
  try{
   check(!RadarService.reserveProbe(),"duplicate probe blocked");
   check(!RadarService.prepare(FIXTURE,"[]"),"monitor blocked during probe");
  }finally{RadarService.releaseProbe();}
  check(RadarService.reserveProbe(),"probe available after release");RadarService.releaseProbe();
 }
 private void checkUpdateManifest() throws Exception {
  org.json.JSONObject valid=new org.json.JSONObject().put("package",UpdatePolicy.PACKAGE).put("sha256","aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa").put("versionCode",221).put("size",56311);
  long[] parsed=AppUpdater.validateManifest(valid);
  check(parsed[0]==221&&parsed[1]==56311,"exact update manifest accepted");
  for(String field:new String[]{"versionCode","size"}){
   for(Object malformed:new Object[]{"221",221.5,221.0,true,org.json.JSONObject.NULL,-1,0}){
    org.json.JSONObject fixture=new org.json.JSONObject(valid.toString()).put(field,malformed);
    boolean rejected=false;
    try{AppUpdater.validateManifest(fixture);}catch(java.io.IOException expected){rejected=true;}
    check(rejected,"malformed update manifest integer rejected: "+field);
   }
   org.json.JSONObject missing=new org.json.JSONObject(valid.toString());missing.remove(field);
   boolean rejected=false;
   try{AppUpdater.validateManifest(missing);}catch(java.io.IOException expected){rejected=true;}
   check(rejected,"missing update manifest integer rejected: "+field);
  }
  // Test wire-format numbers too; JSONObject.put alone does not exercise parsing.
  for(String raw:new String[]{"221.0","2.21e2","9223372036854775808","\"221\""}){
   org.json.JSONObject fixture=new org.json.JSONObject("{\"package\":\""+UpdatePolicy.PACKAGE+"\",\"sha256\":\"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\",\"versionCode\":"+raw+",\"size\":56311}");
   boolean rejected=false;
   try{AppUpdater.validateManifest(fixture);}catch(java.io.IOException expected){rejected=true;}
   check(rejected,"malformed wire version rejected");
  }
  for(String field:new String[]{"package","sha256"}){
   org.json.JSONObject fixture=new org.json.JSONObject(valid.toString()).put(field,123);
   boolean rejected=false;
   try{AppUpdater.validateManifest(fixture);}catch(java.io.IOException expected){rejected=true;}
   check(rejected,"coerced update manifest text rejected: "+field);
  }
 }
 private void checkSnapshotBaseline() throws Exception {
  long now=java.time.ZonedDateTime.of(2026,12,4,10,0,0,0,QuoteRules.TAIPEI).toInstant().toEpochMilli();
  long trade=(now-46000)*1000L, baseline=(now-61000)*1000L;
  org.json.JSONObject row=new org.json.JSONObject().put("verified",true).put("day","2026-12-04").put("tradeUs",trade).put("totalUs",trade).put("updatedUs",trade).put("baselineUs",baseline).put("baselineTotalUs",baseline).put("baselineUpdatedUs",baseline).put("weak","3/8").put("signals",new org.json.JSONArray().put(1)).put("status","原三項轉弱觀察（非進場指令）");
  try{
   RadarService.publish(true,"fixture",new org.json.JSONObject().put("tse_2330",row));
   org.json.JSONObject valid=new org.json.JSONObject(RadarService.snapshotAt(now-1000)).getJSONObject("rows").getJSONObject("tse_2330");
   check(valid.getBoolean("verified")&&valid.has("weak")&&valid.has("signals"),"baseline exactly 60s still valid");
   // A queued alert must match the latest published observation at delivery.
   WeakSignals.Sample prior=new WeakSignals.Sample(101,102,103,100,105,99,100,baseline,baseline,baseline,40,60,"2026-12-04");
   check(RadarService.alertStillCurrent("tse_2330","2026-12-04",trade,trade,trade,prior,now-1000),"current alert can deliver");
   check(!RadarService.alertStillCurrent("tse_2330","2026-12-04",trade,trade,trade,prior,now),"expired alert baseline blocked");
   // A suppressed queued alert must not consume the five-minute cooldown.
   java.util.Map<String,Long> cooldown=new java.util.HashMap<>();
   check(!RadarService.claimAlert(cooldown,"tse_2330",1000,RadarService.alertStillCurrent("tse_2330","2026-12-04",trade,trade,trade,prior,now))&&cooldown.isEmpty(),"expired alert does not consume cooldown");
   check(!RadarService.claimAlert(cooldown,"tse_2330",1000,false)&&cooldown.isEmpty(),"no output available does not consume cooldown");
   check(RadarService.claimAlert(cooldown,"tse_2330",1000,RadarService.alertStillCurrent("tse_2330","2026-12-04",trade,trade,trade,prior,now-1000)),"first eligible alert can dispatch before five minutes uptime");
   check(!RadarService.claimAlert(cooldown,"tse_2330",300999,true)&&cooldown.get("tse_2330")==1000L,"cooldown blocks duplicate without extending window");
   check(!RadarService.claimAlert(cooldown,"tse_2330",999,true),"backward elapsed time rejected");
   check(RadarService.claimAlert(cooldown,"otc_3147",1001,true),"other symbol independent");
   check(RadarService.claimAlert(cooldown,"tse_2330",301000,true),"exact five-minute boundary dispatches");
   check(!RadarService.claimAlert(cooldown,"tse_2330",601000,false)&&cooldown.get("tse_2330")==301000L,"suppressed later alert preserves last dispatch time");
   check(RadarService.claimAlert(cooldown,"tse_2330",601001,true),"eligible alert after suppression dispatches");
   // Exercise both output adapters through the production cooldown path.
   java.util.Map<String,Long> attempts=new java.util.HashMap<>();
   java.util.concurrent.atomic.AtomicInteger outputs=new java.util.concurrent.atomic.AtomicInteger();
   java.util.function.BooleanSupplier accepted=()->{outputs.incrementAndGet();return true;};
   java.util.function.BooleanSupplier rejectedOutput=()->{outputs.incrementAndGet();return false;};
   java.util.function.BooleanSupplier broken=()->{outputs.incrementAndGet();throw new IllegalStateException("fixture output unavailable");};
   check(!RadarService.claimAlert(attempts,"tse_2330",1000,false,accepted,accepted)&&outputs.get()==0,"ineligible alert never invokes outputs");
   check(!RadarService.claimAlert(attempts,"tse_2330",1000,true,rejectedOutput,rejectedOutput)&&attempts.isEmpty()&&outputs.get()==2,"both rejected outputs do not claim cooldown");
   check(!RadarService.claimAlert(attempts,"tse_2330",1001,true,broken,broken)&&attempts.isEmpty()&&outputs.get()==4,"both throwing outputs do not claim cooldown");
   check(RadarService.claimAlert(attempts,"tse_2330",1002,true,broken,accepted)&&attempts.get("tse_2330")==1002L&&outputs.get()==6,"TTS exception still permits vibration");
   check(!RadarService.claimAlert(attempts,"tse_2330",1003,true,accepted,accepted)&&outputs.get()==6,"cooldown blocks both output calls");
   check(RadarService.claimAlert(attempts,"otc_3147",1003,true,accepted,broken)&&outputs.get()==8,"vibration exception still permits TTS");
   check(!RadarService.claimAlert(attempts,"tse_2330",301002,true,rejectedOutput,broken)&&attempts.get("tse_2330")==1002L&&outputs.get()==10,"failed later delivery preserves earlier successful timestamp");
   check(RadarService.claimAlert(attempts,"tse_2330",301003,true,accepted,accepted)&&outputs.get()==12,"both outputs attempted after unsuccessful dispatch");
   java.util.List<Integer> cleanupCalls=new java.util.ArrayList<>();
   RadarService.runCleanup(()->{cleanupCalls.add(1);throw new IllegalStateException("fixture TTS stop");},()->cleanupCalls.add(2),()->{cleanupCalls.add(3);throw new SecurityException("fixture release");},()->cleanupCalls.add(4));
   check(cleanupCalls.equals(java.util.Arrays.asList(1,2,3,4)),"cleanup exceptions do not skip subsequent service teardown steps");
   cleanupCalls.clear();RadarService.runCleanup(()->cleanupCalls.add(1),()->cleanupCalls.add(2));
   check(cleanupCalls.equals(java.util.Arrays.asList(1,2)),"successful cleanup steps run in order once");

   for(String field:new String[]{"tradeUs","totalUs","updatedUs","baselineUs","baselineTotalUs","baselineUpdatedUs"}){
    org.json.JSONObject replacement=new org.json.JSONObject(row.toString()).put(field,(field.startsWith("baseline")?baseline:trade)+1000);
    RadarService.publish(true,"fixture",new org.json.JSONObject().put("tse_2330",replacement));
    check(!RadarService.alertStillCurrent("tse_2330","2026-12-04",trade,trade,trade,prior,now-1000),"superseded alert blocked: "+field);
   }
   for(org.json.JSONObject replacement:new org.json.JSONObject[]{
    new org.json.JSONObject(row.toString()).put("verified",false),
    new org.json.JSONObject(row.toString()).put("status","報價更新")}){
    RadarService.publish(true,"fixture",new org.json.JSONObject().put("tse_2330",replacement));
    check(!RadarService.alertStillCurrent("tse_2330","2026-12-04",trade,trade,trade,prior,now-1000),"invalid or non-core row blocks queued alert");
   }
   RadarService.publish(false,"fixture stopped",new org.json.JSONObject().put("tse_2330",row));
   check(!RadarService.alertStillCurrent("tse_2330","2026-12-04",trade,trade,trade,prior,now-1000),"stopped monitor blocks queued alert");
   RadarService.publish(true,"fixture",new org.json.JSONObject().put("tse_2330",row));
   org.json.JSONObject stale=new org.json.JSONObject(RadarService.snapshotAt(now)).getJSONObject("rows").getJSONObject("tse_2330");
   check(stale.getBoolean("verified")&&!stale.has("weak")&&!stale.has("signals"),"fresh quote with stale baseline hides scoring");
   check(stale.getString("status").equals("比較基準已過期，等待重新評分"),"expired baseline status replaces old alert");
   org.json.JSONObject expired=new org.json.JSONObject(RadarService.snapshotAt(now+15000)).getJSONObject("rows").getJSONObject("tse_2330");
   check(!expired.getBoolean("verified")&&!expired.has("signals")&&!expired.has("weak"),"expired quote also hidden");
   // A corrupted snapshot must not coerce numeric strings or expose a score
   // for an unverified row, even if its quote timestamp would otherwise pass.
   for(String field:new String[]{"tradeUs","totalUs","updatedUs"}){
    org.json.JSONObject bad=new org.json.JSONObject(row.toString()).put(field,Long.toString(trade)).put("baselineUs",trade);
    RadarService.publish(true,"fixture",new org.json.JSONObject().put("tse_2330",bad));
    org.json.JSONObject rejected=new org.json.JSONObject(RadarService.snapshotAt(now)).getJSONObject("rows").getJSONObject("tse_2330");
    check(!rejected.getBoolean("verified")&&!rejected.has("weak")&&!rejected.has("signals"),"coerced timestamp rejected: "+field);
   }
   for(Object flag:new Object[]{false,"true"}){
    org.json.JSONObject bad=new org.json.JSONObject(row.toString()).put("verified",flag).put("baselineUs",trade);
    RadarService.publish(true,"fixture",new org.json.JSONObject().put("tse_2330",bad));
    org.json.JSONObject rejected=new org.json.JSONObject(RadarService.snapshotAt(now)).getJSONObject("rows").getJSONObject("tse_2330");
    check(!rejected.getBoolean("verified")&&!rejected.has("weak")&&!rejected.has("signals"),"unverified snapshot hides scoring");
    check("報價未驗證，禁止提示".equals(rejected.getString("status")),"unverified snapshot hides prior alert text");
   }
   // A fresh trade timestamp alone cannot certify an expired or missing baseline total/update.
   for(String field:new String[]{"baselineTotalUs","baselineUpdatedUs"}){
    for(Object value:new Object[]{baseline,org.json.JSONObject.NULL,Long.toString(trade)}){
     org.json.JSONObject bad=new org.json.JSONObject(row.toString()).put("baselineUs",trade).put("baselineTotalUs",trade).put("baselineUpdatedUs",trade).put(field,value);
     RadarService.publish(true,"fixture",new org.json.JSONObject().put("tse_2330",bad));
     org.json.JSONObject rejected=new org.json.JSONObject(RadarService.snapshotAt(now)).getJSONObject("rows").getJSONObject("tse_2330");
     check(rejected.getBoolean("verified")&&!rejected.has("weak")&&!rejected.has("signals")&&"比較基準已過期，等待重新評分".equals(rejected.getString("status")),"invalid baseline clock rejected: "+field);
    }
   }
   org.json.JSONObject noBaseline=new org.json.JSONObject(row.toString());
   noBaseline.remove("baselineUs");noBaseline.remove("baselineTotalUs");noBaseline.remove("baselineUpdatedUs");
   RadarService.publish(true,"fixture",new org.json.JSONObject().put("tse_2330",noBaseline));
   org.json.JSONObject noBaselineResult=new org.json.JSONObject(RadarService.snapshotAt(now)).getJSONObject("rows").getJSONObject("tse_2330");
   check(!noBaselineResult.has("weak")&&!noBaselineResult.has("signals"),"core alert without baseline rejected");
   RadarService.publish(false,"stopped fixture",new org.json.JSONObject().put("tse_2330",row));
   check(new org.json.JSONObject(RadarService.snapshotAt(now)).getJSONObject("rows").length()==0,"stopped snapshot cannot expose rows");
   for(String corrupted:new String[]{"{}","{","{\"running\":true,\"status\":7,\"rows\":{}}","{\"running\":true,\"status\":\"fixture\",\"rows\":{\"tse_2330\":7}}","{\"running\":false,\"rows\":{}}"}){
    RadarService.state=corrupted;
    org.json.JSONObject malformed=new org.json.JSONObject(RadarService.snapshotAt(now));
    check(malformed.isNull("running")&&malformed.getJSONObject("rows").length()==0,"malformed state is unknown, not stopped");
   }
  }finally{RadarService.publish(false,"監控已停止",new org.json.JSONObject());}
 }
 private void checkRadarStop() throws Exception {
  java.util.concurrent.atomic.AtomicReference<Throwable> failure=new java.util.concurrent.atomic.AtomicReference<>();
  runOnMainSync(()->{
   RadarService service=new RadarService();
   try{
    check(!RadarService.active,"no real service running during isolated test");
    org.json.JSONObject pending=new org.json.JSONObject().put("tse_2330",new org.json.JSONObject().put("price",100));
    check(service.publishActive("fixture running",pending),"initial publish accepted");
    org.json.JSONObject before=new org.json.JSONObject(RadarService.snapshot());
    check(before.getBoolean("running")&&before.getJSONObject("rows").length()==1,"running fixture visible");
    service.finish("fixture stopped");
    org.json.JSONObject stopped=new org.json.JSONObject(RadarService.snapshot());
    check(!stopped.getBoolean("running")&&stopped.getJSONObject("rows").length()==0,"stop immediately clears rows");
    check(!service.publishActive("late response",pending),"late response rejected");
    service.finish("second stop");
    org.json.JSONObject after=new org.json.JSONObject(RadarService.snapshot());
    check(!after.getBoolean("running")&&after.getJSONObject("rows").length()==0,"late response cannot restore state");
    check("fixture stopped".equals(after.getString("status")),"first stop reason preserved");
    check(!service.requireNotification(),"ended service rejects pending alert without accessing system permission");
    // Direct Android stopService (including key replacement/clear) can bypass
    // finish. The shared output teardown must still attempt both devices.
    java.util.List<Integer> silenced=new java.util.ArrayList<>();
    RadarService outputService=new RadarService(){
     @Override void stopVoiceOutput(){silenced.add(1);throw new IllegalStateException("fixture stop voice");}
     @Override void cancelVibrationOutput(){silenced.add(2);}
    };
    try{
     outputService.silenceOutputs();
     check(silenced.equals(java.util.Arrays.asList(1,2)),"direct teardown cancels vibration despite voice failure");
     silenced.clear();outputService.silenceOutputs();
     check(silenced.equals(java.util.Arrays.asList(1,2)),"repeated teardown remains independent");
    }finally{outputService.main.removeCallbacksAndMessages(null);outputService.executor.shutdownNow();}
    // Simulate a permission transition while a monitor is running, without
    // waiting for a quote or changing the actual OS permission in this test.
    final boolean[] allowed={true};
    final long session=java.time.ZonedDateTime.of(2026,12,4,10,0,0,0,QuoteRules.TAIPEI).toInstant().toEpochMilli();
    RadarService revoked=new RadarService(){
     @Override boolean notificationAllowed(){return allowed[0];}
     @Override long sessionClock(){return session;}
    };
    try{
     check(revoked.publishActive("fixture running",pending),"permission fixture running");
     revoked.permissionWatch.run();
     check(revoked.main.hasCallbacks(revoked.permissionWatch),"permission watch independently reschedules");
     allowed[0]=false;
     revoked.permissionWatch.run();
     org.json.JSONObject denied=new org.json.JSONObject(RadarService.snapshot());
     check(revoked.ended&&!denied.getBoolean("running")&&denied.getJSONObject("rows").length()==0,"revocation clears running state without network");
     check(!revoked.main.hasCallbacks(revoked.permissionWatch),"revocation cancels watchdog");
     check(!revoked.publishActive("late response",pending)&&!revoked.requireNotification(),"revocation blocks late state and pending alert");
     check(denied.getString("status").equals("通知權限或監控通知頻道已關閉，停止監控及語音震動"),"revocation reason visible");
    }finally{revoked.main.removeCallbacksAndMessages(null);revoked.executor.shutdownNow();}
    // Closing must stop a monitor even if its network worker is stalled.
    final long close=java.time.ZonedDateTime.of(2026,12,4,13,30,0,0,QuoteRules.TAIPEI).toInstant().toEpochMilli();
    final long[] clock={close-1};
    RadarService closing=new RadarService(){
     @Override boolean notificationAllowed(){return true;}
     @Override long sessionClock(){return clock[0];}
    };
    try{
     check(closing.publishActive("fixture closing",pending),"closing fixture running");
     closing.permissionWatch.run();
     check(!closing.ended&&closing.main.hasCallbacks(closing.permissionWatch),"watch continues before cutoff");
     clock[0]=close;
     closing.permissionWatch.run();
     org.json.JSONObject stoppedAtClose=new org.json.JSONObject(RadarService.snapshot());
     check(closing.ended&&!stoppedAtClose.getBoolean("running")&&stoppedAtClose.getJSONObject("rows").length()==0,"cutoff clears rows without network");
     check(!closing.main.hasCallbacks(closing.permissionWatch),"cutoff cancels watchdog");
     check(!closing.publishActive("late response",pending)&&!closing.requireNotification(),"cutoff blocks late state and alert");
     check("收盤或非交易時段，監控停止".equals(stoppedAtClose.getString("status")),"cutoff reason visible");
    }finally{closing.main.removeCallbacksAndMessages(null);closing.executor.shutdownNow();}
   }catch(Throwable e){failure.set(e);}
   finally{
    // This instance is deliberately not attached to Android's service manager.
    // Cancel its queued stopSelf callback before leaving the main thread.
    service.main.removeCallbacksAndMessages(null);
    service.executor.shutdownNow();
    RadarService.publish(false,"監控已停止",new org.json.JSONObject());
   }
  });
  if(failure.get()!=null)throw new AssertionError("radar stop state regression",failure.get());
 }

 // Exercise the shipped WebView, JavascriptInterface and native HTTPS path.
 // Public TDCC data only; no real API key, no trading signal or device claim.
 private String evaluate(MainActivity a,String js) throws Exception {
  return evaluate(a,js,4000,false);
 }
 private String evaluate(MainActivity a,String js,long timeoutMs,boolean readinessProbe) throws Exception {
  java.util.concurrent.CountDownLatch done=new java.util.concurrent.CountDownLatch(1);
  java.util.concurrent.atomic.AtomicReference<String> result=new java.util.concurrent.atomic.AtomicReference<>();
  runOnMainSync(()->a.web.evaluateJavascript(js,value->{result.set(value);done.countDown();}));
  if(!done.await(timeoutMs,java.util.concurrent.TimeUnit.MILLISECONDS)){
   // Only the side-effect-free readiness probe may retry a missing renderer callback.
   // Actual writes and retention reads must still receive a callback or fail.
   check(readinessProbe,"WebView evaluation timeout");
   return null;
  }
  return result.get();
 }
 private void awaitUpgradeWebView(MainActivity a)throws Exception{
  long deadline=android.os.SystemClock.elapsedRealtime()+30000;
  while(android.os.SystemClock.elapsedRealtime()<deadline){
   long remaining=deadline-android.os.SystemClock.elapsedRealtime();
   if(remaining<=0)break;
   String value=evaluate(a,"document.readyState==='complete' && typeof save==='function' && typeof watch==='object'",Math.min(4000L,remaining),true);
   if("true".equals(value))return;
   remaining=deadline-android.os.SystemClock.elapsedRealtime();
   if(remaining>0)android.os.SystemClock.sleep(Math.min(200L,remaining));
  }
  check(false,"upgrade WebView readiness timed out");
 }
 // On a clean API 34 install without -g, exercise the actual OS permission
 // denial and real foreground-service start, not a mocked permission result.
 // No key, trading session, quote request, or physical device is required.
 private void checkNotificationDenied(MainActivity a) throws Exception {
  check(android.os.Build.VERSION.SDK_INT>=33,"notification runtime permission test requires API 33+");
  check(a.checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)!=android.content.pm.PackageManager.PERMISSION_GRANTED,"clean install must not have notification permission");
  check(!a.getSystemService(android.app.NotificationManager.class).areNotificationsEnabled(),"system notifications must be disabled");
  check(!RadarService.active,"no monitor already running");
  android.content.Intent service=new android.content.Intent(a,RadarService.class);
  try{
   runOnMainSync(()->a.startForegroundService(service));
   long deadline=android.os.SystemClock.elapsedRealtime()+8000;
   while(android.os.SystemClock.elapsedRealtime()<deadline){
    org.json.JSONObject state=new org.json.JSONObject(RadarService.snapshot());
    if(!RadarService.active&&!state.getBoolean("running")&&state.getString("status").equals("通知權限或監控通知頻道已關閉，停止監控及語音震動")){
     check(state.getJSONObject("rows").length()==0,"permission denial must clear all rows");
     return;
    }
    android.os.SystemClock.sleep(100);
   }
   throw new AssertionError("actual service did not stop on denied notification permission");
  }finally{runOnMainSync(()->a.stopService(service));}
 }

 private void checkArchiveBridge() throws Exception {
  android.content.Intent intent=new android.content.Intent(getTargetContext(),MainActivity.class);
  intent.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
  archiveStage="activity-start";
  MainActivity a=(MainActivity)startActivitySync(intent);
  try{
   archiveStage="bridge-ready";
   long deadline=android.os.SystemClock.elapsedRealtime()+10000;
   boolean ready=false;
   while(android.os.SystemClock.elapsedRealtime()<deadline){
    if("true".equals(evaluate(a,"typeof discoverArchive==='function' && typeof Native.get==='function' && typeof window.nativeReply==='function'"))){ready=true;break;}
    android.os.SystemClock.sleep(200);
   }
   check(ready,"archive JS bridge not ready");
   archiveStage="notification-denied";
   checkNotificationDenied(a);
   archiveStage="js-dispatch";
   evaluate(a,"window.__wickArchiveSmoke='pending'; (async()=>{let stage='policy';try{"
     +"let denied=false;try{await request('https://api.github.com/repos/wirelessr/tdcc-opendata-archive/commits/main?unexpected=1')}catch(e){denied=String(e.message)==='禁止網址'};"
     +"if(!denied)throw Error('policy');"
     +"stage='official-fetch'; const raw=await request('https://opendata.tdcc.com.tw/getOD.ashx?id=1-5');"
     +"stage='official-parse'; const official=parseHoldings(raw);"
     +"const current=Object.keys(official).sort().at(-1);"
     +"stage='archive-discovery'; const picked=await discoverArchive(current);"
     +"stage='archive-fetch'; const historical=await request(picked.url);"
     +"stage='archive-parse'; const previous=archiveWeek(historical,picked.d);"
     +"stage='coverage'; if(Object.keys(previous).length<=1000)throw Error('coverage');"
     +"window.__wickArchiveSmoke='pass';"
     +"}catch(e){const m=String(e&&e.message||''); const kind=/^HTTP (403|404|429|500|502|503|504|520)$/.test(m)?m.replace('HTTP ','http-'):retryableRead(e)?'network-retryable':'validation-or-other';window.__wickArchiveSmoke='fail:'+stage+':'+kind}})(); true");
   archiveStage="js-wait";
   deadline=android.os.SystemClock.elapsedRealtime()+55000;
   while(android.os.SystemClock.elapsedRealtime()<deadline){
    String value=evaluate(a,"window.__wickArchiveSmoke");
    if("\"pass\"".equals(value))return;
    // Only fixed stage/category tokens may leave the public-network fixture.
    if(value!=null&&value.startsWith("\"fail:")){
     if(value.matches("\"fail:(policy|official-fetch|official-parse|archive-discovery|archive-fetch|archive-parse|coverage):(http-(403|404|429|500|502|503|504|520)|network-retryable|validation-or-other)\""))archiveStage=value.substring(1,value.length()-1);
     else archiveStage="js-failure-unclassified";
     throw new AssertionError("archive bridge public network or policy failed");
    }
    android.os.SystemClock.sleep(400);
   }
   throw new AssertionError("archive bridge public network timeout");
  }finally{runOnMainSync(a::finish);}
 }
 // Exercise the actual installed prior version, then a higher version of the
 // same app signed by the same ephemeral CI certificate. Emulator fixtures only.
 private void checkUpgradeStorage(boolean write)throws Exception{
  Context c=getTargetContext();
  upgradeStage="package-version";
  int version=c.getPackageManager().getPackageInfo(c.getPackageName(),0).versionCode;
  check("tw.leiyunze.wick.pro.preview".equals(c.getPackageName()),"upgrade fixture restricted to isolated preview");
  check(version==(write?1:2),"expected Pro preview fixture version");
  String day="2026-12-10",id="tse_2330";
  long at=java.time.ZonedDateTime.of(2026,12,10,10,0,0,0,QuoteRules.TAIPEI).toInstant().toEpochMilli();
  SharedPreferences rank=DailyVoiceRank.prefs(c),paper=MinuteShort.prefs(c);
  MonitorHistory hist=MonitorHistory.get(c);
  if(write){
   upgradeStage="key-write";KeyVault.save(c,FIXTURE);
   upgradeStage="rank-write";DailyVoiceRank.record(rank,day,id,"upgrade fixture");
   upgradeStage="paper-write";
   check(paper.edit().putString(day+"_"+id,"{\"state\":\"closed\",\"entry\":100,\"exit\":99,\"reason\":\"fixture\"}").commit(),"paper fixture saved");
   upgradeStage="history-write";
   hist.append(at,"quote",id,new org.json.JSONObject().put("verified",true).put("price",100));
  }else{
   upgradeStage="key-read";
   check(FIXTURE.equals(KeyVault.load(c)),"keystore survived upgrade");
   upgradeStage="rank-read";
   check(new org.json.JSONObject(DailyVoiceRank.snapshot(rank,day)).getJSONArray("rows").getJSONObject(0).getInt("count")==1,"rank survived upgrade");
   upgradeStage="paper-read";
   org.json.JSONObject savedPaper=MinuteShort.load(paper,day,id);
   check("closed".equals(savedPaper.getString("state"))&&savedPaper.getDouble("entry")==100&&savedPaper.getDouble("exit")==99&&"fixture".equals(savedPaper.getString("reason")),"paper survived upgrade");
   upgradeStage="history-read";
   org.json.JSONArray savedHistory=hist.page(day,"quote","2330",0).getJSONArray("rows");
   check(savedHistory.length()==1&&savedHistory.getJSONObject(0).getLong("at")==at&&savedHistory.getJSONObject(0).getJSONObject("data").getBoolean("verified")&&savedHistory.getJSONObject(0).getJSONObject("data").getDouble("price")==100,"history survived upgrade");
  }
  upgradeStage="webview-start";
  android.content.Intent intent=new android.content.Intent(c,MainActivity.class).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
  MainActivity a=(MainActivity)startActivitySync(intent);
  try{
   upgradeStage="webview-ready";
   awaitUpgradeWebView(a);
   if(write){
    upgradeStage="watch-write";
    check("true".equals(evaluate(a,"watch={tse_2330:{code:'2330',name:'fixture',m:'tse',d:'20261210',close:100}};save();JSON.parse(localStorage.getItem('watch')).tse_2330.code==='2330'")),"watch saved");
    android.os.SystemClock.sleep(1500);
   }else{
    upgradeStage="watch-read";
    check("true".equals(evaluate(a,"watch.tse_2330?.code==='2330' && watch.tse_2330?.close===100")),"watch survived actual replacement");
    upgradeStage="watch-cleanup";
    evaluate(a,"watch={};save();true");
   }
  }finally{runOnMainSync(a::finish);}
  upgradeStage="fixture-cleanup";
  if(!write){KeyVault.clear(c);rank.edit().remove(day).commit();paper.edit().remove(day+"_"+id).commit();}
 }
 @Override public void onStart(){
  Bundle out=new Bundle();String phase=args.getString("phase","");
  String stage="keystore";
  try{
   Context c=getTargetContext();
   SharedPreferences p=c.getSharedPreferences(PREF,Context.MODE_PRIVATE);
   if("upgrade-write".equals(phase)||"upgrade-read".equals(phase)){stage="upgrade-storage";checkUpgradeStorage("upgrade-write".equals(phase));}else if("write".equals(phase)){
    SharedPreferences rankFixture=c.getSharedPreferences("wick_rank_test_fixture",Context.MODE_PRIVATE);
    check(rankFixture.edit().clear().commit(),"rank fixture clear");
    DailyVoiceRank.record(rankFixture,"2026-12-11","tse_2330","A");
    DailyVoiceRank.record(rankFixture,"2026-12-11","otc_3147","B");
    DailyVoiceRank.record(rankFixture,"2026-12-11","otc_3147","B");
    KeyVault.clear(c);check(KeyVault.load(c).isEmpty(),"initial clear");
    KeyVault.save(c,FIXTURE);check(FIXTURE.equals(KeyVault.load(c)),"write round trip");
    check(p.getString("ciphertext","").length()>0&&!p.getAll().toString().contains(FIXTURE),"no plaintext in preferences");
    String oldIv=p.getString("iv","");
    KeyVault.save(c,FIXTURE);check(!oldIv.equals(p.getString("iv","")),"fresh IV");
    KeyVault.save(c,SECOND);check(SECOND.equals(KeyVault.load(c)),"replace key");
   }else if("read".equals(phase)){
    SharedPreferences rankFixture=c.getSharedPreferences("wick_rank_test_fixture",Context.MODE_PRIVATE);
    org.json.JSONArray rankRows=new org.json.JSONObject(DailyVoiceRank.snapshot(rankFixture,"2026-12-11")).getJSONArray("rows");
    check(rankRows.length()==2&&rankRows.getJSONObject(0).getString("id").equals("otc_3147")&&rankRows.getJSONObject(0).getInt("count")==2,"rank order and persistence across process");
    check(new org.json.JSONObject(DailyVoiceRank.snapshot(rankFixture,"2026-12-14")).getJSONArray("rows").length()==0,"new day empty");
    DailyVoiceRank.record(rankFixture,"2026-12-14","tse_2330","A");
    check(new org.json.JSONObject(DailyVoiceRank.snapshot(rankFixture,"2026-12-14")).getJSONArray("rows").getJSONObject(0).getInt("count")==1,"new day starts at one");
    check(new org.json.JSONObject(DailyVoiceRank.snapshot(rankFixture,"2026-12-11")).getJSONArray("rows").getJSONObject(0).getInt("count")==2,"old day remains intact");
    long start=java.time.ZonedDateTime.of(2026,12,14,9,15,0,0,QuoteRules.TAIPEI).toInstant().toEpochMilli();
    DailyVoiceRank.record(rankFixture,"2026-12-14","tse_2330","A",start,100.0,start-1000);
    DailyVoiceRank.observe(rankFixture,"2026-12-14","tse_2330",99.5,start+30000);
    org.json.JSONObject detail=new org.json.JSONObject(DailyVoiceRank.snapshot(rankFixture,"2026-12-14",start+30000)).getJSONArray("rows").getJSONObject(0);
    check(detail.getInt("count")==2&&detail.getJSONArray("events").length()==1&&detail.getJSONObject("stats").getInt("intradayHits")==1,"hit and legacy exclusion");
    DailyVoiceRank.record(rankFixture,"2026-12-14","tse_2330","A",start+120000,100.0,start+119000);
    DailyVoiceRank.observe(rankFixture,"2026-12-14","tse_2330",101.0,start+720000);
    detail=new org.json.JSONObject(DailyVoiceRank.snapshot(rankFixture,"2026-12-14",start+780000)).getJSONArray("rows").getJSONObject(0);
    check(detail.getJSONArray("events").getJSONObject(1).getString("intraday").equals("unknown"),"gap unknown");
    org.json.JSONArray closeFixture=new org.json.JSONArray().put(new org.json.JSONObject().put("id","tse_2330").put("price",99));
    check(DailyVoiceRank.close(rankFixture,"2026-12-14",closeFixture,start)==0,"no early close");
    check(DailyVoiceRank.close(rankFixture,"2026-12-14",closeFixture,start+5*3600000L)==1,"official close fixture");
    detail=new org.json.JSONObject(DailyVoiceRank.snapshot(rankFixture,"2026-12-14",start+5*3600000L)).getJSONArray("rows").getJSONObject(0);
    check(detail.getJSONObject("stats").getInt("closeHits")==2&&detail.getJSONObject("stats").getInt("closeN")==2,"close success excludes legacy");
    check(rankFixture.edit().clear().commit(),"rank fixture cleanup");
    check(MemberSession.leaseSeconds(new org.json.JSONObject().put("active",true).put("role","member").put("expires_in",3600))==3600,"member lease fixture");
    check(MemberSession.leaseSeconds(new org.json.JSONObject().put("active",true).put("role","admin").put("expires_in",3600))==0,"admin not member");
    check(MemberSession.leaseSeconds(new org.json.JSONObject().put("active",false).put("role","member").put("expires_in",3600))==0,"expired denied");
    check(MemberSession.leaseSeconds(new org.json.JSONObject().put("active",true).put("role","member").put("expires_in",0))==0,"zero lease denied");
    check(MemberSession.validRadarStatus(new org.json.JSONObject().put("ready",true).put("mode","personal").put("max_requests_per_minute",12)),"personal radar fixture");
    check(!MemberSession.validRadarStatus(new org.json.JSONObject().put("ready",true).put("mode","shared").put("max_requests_per_minute",12)),"shared radar denied");
    check(!MemberSession.validRadarStatus(new org.json.JSONObject().put("ready",false).put("mode","personal").put("max_requests_per_minute",12)),"unauthorized radar denied");
    check(MemberSession.allowedPath("/api/radar/quote/2330")&&!MemberSession.allowedPath("/api/radar/quote/2330?url=bad")&&!MemberSession.allowedPath("/api/radar/quote/../../secret"),"radar path allowlist");
    android.content.SharedPreferences paperFixture=c.getSharedPreferences("wick-paper-test",Context.MODE_PRIVATE);
    check(paperFixture.edit().clear().commit(),"clear paper fixture");
    long barStart=java.time.ZonedDateTime.of(2026,12,14,9,0,0,0,QuoteRules.TAIPEI).toInstant().toEpochMilli();
    long decision=barStart+35*60000L+10000;
    org.json.JSONArray bars=new org.json.JSONArray();
    for(int i=0;i<36;i++){
     double px=100-i*.05;
     bars.put(new org.json.JSONObject().put("date",QuoteRules.local(barStart+i*60000L).toOffsetDateTime().toString()).put("open",px+.1).put("high",px+.2).put("low",px-.1).put("close",px).put("volume",i==34?200:100));
    }
    org.json.JSONObject candleFixture=new org.json.JSONObject().put("date","2026-12-14").put("symbol","2330").put("market","TSE").put("type","EQUITY").put("timeframe","1").put("data",bars);
    MinuteShort.Indicator computed=MinuteShort.parse(candleFixture,"2330","tse","2026-12-14",decision);
    check(computed!=null&&computed.end==barStart+35*60000L&&computed.ratio==2.0,"completed candle and volume ratio");
    org.json.JSONArray fewer=new org.json.JSONArray();for(int i=0;i<34;i++)fewer.put(bars.getJSONObject(i));
    candleFixture.put("data",fewer);
    check(MinuteShort.parse(candleFixture,"2330","tse","2026-12-14",decision)==null,"insufficient warmup");
    MinuteShort.Indicator bearish=new MinuteShort.Indicator(decision-10000,-.4,-.2,-.2,-.1,2,101,100);
    long tr=decision*1000L-1000000L;
    WeakSignals.Sample entrySample=new WeakSignals.Sample(100,101,102,102,103,98,1000,tr,tr,tr,500,400,"2026-12-14");
    org.json.JSONObject paper=MinuteShort.view(paperFixture,"tse_2330",entrySample,bearish,decision);
    check(paper.optString("action").equals("entry"),"paper entry");
    MinuteShort.Indicator futureBar=new MinuteShort.Indicator(decision,-.4,-.2,-.2,-.1,2,101,100);
    check(MinuteShort.view(paperFixture,"tse_2303",entrySample,futureBar,decision).optString("action").isEmpty(),"quote before candle close cannot enter");
    check(!futureBar.usableAt(decision,tr),"candle closes after quote timestamp");
    check(!bearish.usableAt(decision+121000,tr),"expired candle cannot trigger");
    MinuteShort.Indicator oldRebound=new MinuteShort.Indicator(decision-10000,-.2,-.1,-.1,-.2,2,101,100);
    check(MinuteShort.view(paperFixture,"tse_2330",entrySample,oldRebound,decision).optString("action").isEmpty(),"same pre-entry candle cannot trigger reversal cover");
    check(MinuteShort.view(paperFixture,"tse_2330",entrySample,bearish,decision).optString("action").isEmpty(),"no duplicate entry");
    long next=decision+30000,tr2=next*1000L-1000000L;
    WeakSignals.Sample coverSample=new WeakSignals.Sample(98.9,101,102,102,103,98,1100,tr2,tr2,tr2,550,420,"2026-12-14");
    paper=MinuteShort.view(paperFixture,"tse_2330",coverSample,bearish,next);
    check(paper.optString("action").equals("cover")&&paper.optString("reason").equals("停利")&&paper.getDouble("gross")==1100.0,"paper profit cover");
    MinuteShort.view(paperFixture,"tse_2317",entrySample,bearish,decision);
    WeakSignals.Sample stopSample=new WeakSignals.Sample(100.6,101,102,102,103,98,1100,tr2,tr2,tr2,550,420,"2026-12-14");
    paper=MinuteShort.view(paperFixture,"tse_2317",stopSample,bearish,next);
    check(paper.optString("action").equals("cover")&&paper.optString("reason").equals("停損"),"paper stop cover");
    check(paperFixture.edit().clear().commit(),"paper fixture cleanup");
    check(RadarService.batchEnd(0,48)==12&&RadarService.nextBatch(36,48)==0&&RadarService.batchEnd(36,43)==43,"batch rotation covers full watchlist");
    check(RadarService.batchSize(MemberSession.SERVER_RADAR)==2&&RadarService.batchEnd(0,48,2)==2&&RadarService.batchEnd(46,47,2)==47,"server quota group fixture");
    MonitorHistory hist=new MonitorHistory(c,"wick-history-test.db");
    try{
     long stamp=start;
     hist.append(stamp,"quote","tse_2330",new org.json.JSONObject().put("verified",true).put("price",100));
     hist.append(stamp,"quote","otc_3147",new org.json.JSONObject().put("verified",false));
     check(hist.page("2026-12-14","quote","2330",0).getJSONArray("rows").length()==1,"history symbol query");
     check(hist.page("2026-12-15","all","",0).getJSONArray("rows").length()==0,"history date isolation");
    }finally{hist.close();c.deleteDatabase("wick-history-test.db");}
    check(SECOND.equals(KeyVault.load(c)),"key survives separate process");
    String saved=p.getString("ciphertext","");
    check(p.edit().putString("ciphertext","AAAA").commit(),"corrupt fixture");
    boolean rejected=false;try{KeyVault.load(c);}catch(Exception expected){rejected=true;}
    check(rejected,"corrupted ciphertext rejected");
    check(p.edit().putString("ciphertext",saved).commit(),"restore fixture");
    check(SECOND.equals(KeyVault.load(c)),"restored ciphertext decrypts");
    KeyVault.clear(c);check(KeyVault.load(c).isEmpty()&&p.getAll().isEmpty(),"clear persisted key");
   }else if("empty".equals(phase)){
    check(KeyVault.load(c).isEmpty()&&p.getAll().isEmpty(),"clear survives separate process");
    stage="quote-json";checkQuoteJson();stage="quote-probe";checkProbe();
    stage="update-manifest";checkUpdateManifest();
    stage="snapshot-baseline";checkSnapshotBaseline();
    stage="radar-stop";checkRadarStop();
    stage="archive-bridge";checkArchiveBridge();
   }else throw new IllegalArgumentException("unknown phase");
   out.putString("stream","WICK_VAULT_PASS:"+phase+"\n"+("empty".equals(phase)?"WICK_RADAR_STATE_PASS:isolated-stop-late-publish\nWICK_ARCHIVE_BRIDGE_PASS:public-https-webview\nWICK_NOTIFICATION_PASS:os-denied-service-start\n":""));
   finish(Activity.RESULT_OK,out);
  }catch(Throwable e){
   // Only fixed stage labels and source locations; never log exception messages,
   // preferences, request URLs, credentials or any live payload.
   StringBuilder detail=new StringBuilder("WICK_VAULT_FAIL:").append(phase).append(":").append(e.getClass().getSimpleName()).append("\nWICK_FAILURE_STAGE:").append(stage).append("\n");
   if("archive-bridge".equals(stage))detail.append("WICK_ARCHIVE_STAGE:").append(archiveStage).append("\n");
   if("upgrade-storage".equals(stage))detail.append("WICK_UPGRADE_STAGE:").append(upgradeStage).append("\n");
   for(Throwable failure=e;failure!=null;failure=failure.getCause()){
    for(StackTraceElement frame:failure.getStackTrace()){
     if(VaultSmoke.class.getName().equals(frame.getClassName())&&!("upgrade-storage".equals(stage)&&"check".equals(frame.getMethodName()))){
      detail.append("WICK_FAILURE_LOCATION:").append(frame.getMethodName()).append(":").append(frame.getLineNumber()).append("\n");break;
     }
    }
   }
   out.putString("stream",detail.toString());finish(Activity.RESULT_CANCELED,out);
  }
 }
}
