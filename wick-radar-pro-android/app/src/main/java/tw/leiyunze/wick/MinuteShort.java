package tw.leiyunze.wick;
import android.content.*;
import org.json.*;
import java.util.*;
import java.time.*;

/** Experimental one-minute MACD/volume rule; simulated positions, not broker orders. */
final class MinuteShort {
 static final double TARGET=.01,STOP=.005;
 static final int WARMUP=35;
 static final class Indicator{
  final long end;final double dif,dea,hist,previous,ratio,barOpen,barClose;
  Indicator(long end,double dif,double dea,double hist,double previous,double ratio,double o,double c){this.end=end;this.dif=dif;this.dea=dea;this.hist=hist;this.previous=previous;this.ratio=ratio;barOpen=o;barClose=c;}
  boolean fresh(long now){return end<=now&&now-end<=120000L;}
  boolean usableAt(long now,long quoteUs){return fresh(now)&&quoteUs/1000L>=end;}
  boolean entry(){return hist<0&&hist<previous&&ratio>=1.5&&barClose<barOpen;}
  boolean rebound(){return hist>previous;}
 }
 static double pos(JSONObject j,String k)throws JSONException{Object v=j.opt(k);if(!(v instanceof Number)||!Double.isFinite(((Number)v).doubleValue())||((Number)v).doubleValue()<=0)throw new JSONException("invalid candle");return ((Number)v).doubleValue();}
 static Indicator parse(JSONObject q,String code,String market,String day,long now)throws JSONException{
  if(!code.equals(q.optString("symbol"))||!day.equals(q.optString("date"))||!"EQUITY".equals(q.optString("type"))||!(market.equals("tse")?"TSE":"OTC").equals(q.optString("market"))||!"1".equals(q.optString("timeframe")))throw new JSONException("candle identity");
  JSONArray a=q.getJSONArray("data");if(a.length()>300)throw new JSONException("candle count");
  ArrayList<Long> starts=new ArrayList<>();ArrayList<Double> closes=new ArrayList<>(),opens=new ArrayList<>(),volumes=new ArrayList<>();
  long prev=-1;
  for(int i=0;i<a.length();i++){
   JSONObject b=a.getJSONObject(i);long t;
   try{t=OffsetDateTime.parse(b.getString("date")).toInstant().toEpochMilli();}catch(Exception ex){throw new JSONException("candle date");}
   if(!QuoteRules.local(t).toLocalDate().toString().equals(day)||t%60000!=0||!QuoteRules.trading(t)||t<=prev||t>now)throw new JSONException("candle order/date");
   prev=t;if(t+65000L>now)continue;
   double o=pos(b,"open"),h=pos(b,"high"),l=pos(b,"low"),c=pos(b,"close"),v=pos(b,"volume");
   if(l>Math.min(o,c)||h<Math.max(o,c)||v!=Math.rint(v))throw new JSONException("candle range/volume");
   if(!starts.isEmpty()&&t-starts.get(starts.size()-1)!=60000L){starts.clear();closes.clear();opens.clear();volumes.clear();}
   starts.add(t);opens.add(o);closes.add(c);volumes.add(v);
  }
  int n=starts.size();if(n<WARMUP)return null;
  double fast=closes.get(0),slow=fast,signal=0,hist=0,last=0,dif=0;
  for(int i=1;i<n;i++){double c=closes.get(i);fast+=(c-fast)*2/13;slow+=(c-slow)*2/27;dif=fast-slow;signal+=(dif-signal)*2/10;last=hist;hist=dif-signal;}
  double avg=0;for(int i=n-6;i<n-1;i++)avg+=volumes.get(i)/5;
  Indicator result=new Indicator(starts.get(n-1)+60000L,dif,signal,hist,last,volumes.get(n-1)/avg,opens.get(n-1),closes.get(n-1));
  return result.fresh(now)?result:null;
 }
 static SharedPreferences prefs(Context c){return c.getSharedPreferences("wick-paper-short-v1",Context.MODE_PRIVATE);}
 static JSONObject load(SharedPreferences p,String day,String id)throws JSONException{return new JSONObject(p.getString(day+"_"+id,"{}"));}
 static JSONObject view(SharedPreferences prefs,String id,WeakSignals.Sample s,Indicator m,long now)throws JSONException{
  JSONObject p=load(prefs,s.day,id);boolean open="open".equals(p.optString("state")),closed="closed".equals(p.optString("state"));
  String action="";
  boolean fresh=QuoteRules.fresh(now,s.day,s.trade,s.totalTime,s.updated,false);
  boolean usable=m!=null&&m.usableAt(now,s.trade);
  if(fresh){
   if(open){
    double entry=p.getDouble("entry"),ret=(entry-s.price)/entry;
    String reason=ret<=-STOP?"停損":ret>=TARGET?"停利":!QuoteRules.local(now).toLocalTime().isBefore(LocalTime.of(13,20))?"收盤前風控":usable&&m.end>p.optLong("entryAt",Long.MAX_VALUE)&&m.rebound()?"MACD 空方動能減弱":"";
    if(!reason.isEmpty()){p.put("state","closed").put("exit",s.price).put("exitAt",now).put("reason",reason);action="cover";}
   }else if(!closed&&usable&&m.entry()&&s.price<s.avg&&s.price<s.open&&QuoteRules.local(now).toLocalTime().isBefore(LocalTime.of(13,20))){
    p.put("state","open").put("entry",s.price).put("entryAt",now);action="entry";
   }
  }
  if(!action.isEmpty()&&!prefs.edit().putString(s.day+"_"+id,p.toString()).commit())throw new JSONException("paper state save failed");
  JSONObject out=new JSONObject(p.toString()).put("action",action);
  if(usable)out.put("macd",m.hist).put("dif",m.dif).put("dea",m.dea).put("ratio",m.ratio).put("barEnd",m.end);
  if(p.has("entry")&&(fresh||"closed".equals(p.optString("state")))){
   double entry=p.getDouble("entry"),mark="closed".equals(p.optString("state"))?p.getDouble("exit"):s.price;
   out.put("gross",Math.round((entry-mark)*1000.0*100)/100.0).put("pct",(entry-mark)/entry*100);
  }
  return out;
 }
 private MinuteShort(){}
}
