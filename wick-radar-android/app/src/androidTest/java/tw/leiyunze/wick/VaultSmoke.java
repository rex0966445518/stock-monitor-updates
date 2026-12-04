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
 @Override public void onCreate(Bundle arguments){super.onCreate(arguments);args=arguments;start();}
 private static void check(boolean ok,String why){if(!ok)throw new AssertionError(why);}
 // Exercise the production state transition methods without starting a
 // foreground service, using a network, or requiring a trading session.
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
 @Override public void onStart(){
  Bundle out=new Bundle();String phase=args.getString("phase","");
  try{
   Context c=getTargetContext();
   SharedPreferences p=c.getSharedPreferences(PREF,Context.MODE_PRIVATE);
   if("write".equals(phase)){
    KeyVault.clear(c);check(KeyVault.load(c).isEmpty(),"initial clear");
    KeyVault.save(c,FIXTURE);check(FIXTURE.equals(KeyVault.load(c)),"write round trip");
    check(p.getString("ciphertext","").length()>0&&!p.getAll().toString().contains(FIXTURE),"no plaintext in preferences");
    String oldIv=p.getString("iv","");
    KeyVault.save(c,FIXTURE);check(!oldIv.equals(p.getString("iv","")),"fresh IV");
    KeyVault.save(c,SECOND);check(SECOND.equals(KeyVault.load(c)),"replace key");
   }else if("read".equals(phase)){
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
    checkRadarStop();
   }else throw new IllegalArgumentException("unknown phase");
   out.putString("stream","WICK_VAULT_PASS:"+phase+"\n"+("empty".equals(phase)?"WICK_RADAR_STATE_PASS:isolated-stop-late-publish\n":""));
   finish(Activity.RESULT_OK,out);
  }catch(Throwable e){out.putString("stream","WICK_VAULT_FAIL:"+phase+":"+e.getClass().getSimpleName()+"\n");finish(Activity.RESULT_CANCELED,out);}
 }
}
