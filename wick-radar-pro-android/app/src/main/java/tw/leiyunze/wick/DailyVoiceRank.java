package tw.leiyunze.wick;
import android.content.Context;
import android.content.SharedPreferences;
import org.json.*;
import java.util.*;

/** Local ledger. Count completed speech once; observations are verified sampled trades, not fills. */
final class DailyVoiceRank {
 static volatile boolean writeFailed=false;
 static final long WINDOW=600000L,GAP=60000L;
 static SharedPreferences prefs(Context c){return c.getSharedPreferences("wick_daily_voice_rank",Context.MODE_PRIVATE);}
 static String day(long now){return QuoteRules.local(now).toLocalDate().toString();}
 static boolean validDate(String date){return date!=null&&date.matches("[0-9]{4}-[0-9]{2}-[0-9]{2}");}
 static boolean validId(String id){return id!=null&&id.matches("(tse|otc)_[0-9]{4}");}
 static boolean validPrice(double p){return Double.isFinite(p)&&p>0;}
 static JSONObject load(SharedPreferences p,String date)throws JSONException{return new JSONObject(p.getString(date,"{}"));}
 static void save(SharedPreferences p,String date,JSONObject rows)throws JSONException{
  if(!p.edit().putString(date,rows.toString()).commit())throw new JSONException("rank storage failed");
 }
 static JSONArray events(JSONObject row){JSONArray a=row.optJSONArray("events");return a==null?new JSONArray():a;}
 static synchronized void record(SharedPreferences p,String date,String id,String name)throws JSONException{
  record(p,date,id,name,0,Double.NaN,0);
 }
 static synchronized void record(SharedPreferences p,String date,String id,String name,long start,double price,long quoteAt)throws JSONException{
  if(!validDate(date)||!validId(id))throw new JSONException("invalid rank event");
  JSONObject rows=load(p,date),row=rows.optJSONObject(id);
  if(row==null)row=new JSONObject().put("id",id).put("count",0);
  long count=row.getLong("count");
  if(count<0||count>=Integer.MAX_VALUE)throw new JSONException("invalid rank count");
  JSONArray a=events(row);
  // Old dev24 counts lack per-event metadata. Preserve them, never fabricate prices.
  if(start>0&&QuoteRules.trading(start)&&date.equals(day(start))&&validPrice(price)&&quoteAt>0&&quoteAt<=start&&start-quoteAt<=GAP&&date.equals(day(quoteAt))){
   a.put(new JSONObject().put("at",start).put("price",price).put("quoteAt",quoteAt)
    .put("lastAt",start).put("gap",false).put("intraday","pending"));
   if(row.optLong("markAt",0)<=quoteAt)row.put("mark",price).put("markAt",quoteAt);
  }
  row.put("name",name).put("count",count+1).put("events",a);
  rows.put(id,row);save(p,date,rows);
 }
 // Caller must pass an independently validated, non-regressing, fresh trade.
 static synchronized void observe(SharedPreferences p,String date,String id,double price,long tradeAt)throws JSONException{
  if(!validDate(date)||!validId(id)||!validPrice(price)||tradeAt<=0||!date.equals(day(tradeAt))||!QuoteRules.trading(tradeAt))return;
  JSONObject rows=load(p,date),row=rows.optJSONObject(id);if(row==null)return;
  if(tradeAt<=row.optLong("markAt",0))return;
  row.put("mark",price).put("markAt",tradeAt);
  JSONArray a=events(row);
  for(int i=0;i<a.length();i++){
   JSONObject e=a.getJSONObject(i);
   if(!"pending".equals(e.optString("intraday")))continue;
   long start=e.getLong("at"),end=start+WINDOW,last=e.getLong("lastAt");
   if(tradeAt<=start||tradeAt<=last)continue;
   if(tradeAt<=end&&price<=e.getDouble("price")*0.995+1e-9){
    e.put("intraday","hit").put("hitAt",tradeAt).put("hitPrice",price);continue;
   }
   boolean gap=e.optBoolean("gap")||tradeAt-last>GAP;
   if(tradeAt<=end)e.put("lastAt",tradeAt).put("gap",gap);
   if(tradeAt>=end)e.put("intraday",!gap&&end-last<=GAP?"miss":"unknown");
  }
  row.put("events",a);save(p,date,rows);
 }
 // Official OHLCV is applied only to the exact session and only after that session ends.
 static synchronized int close(SharedPreferences p,String date,JSONArray quotes,long now)throws JSONException{
  if(!validDate(date)||date.compareTo(day(now))>0||
    (date.equals(day(now))&&QuoteRules.local(now).toLocalTime().isBefore(QuoteRules.CLOSE)))return 0;
  JSONObject rows=load(p,date);int changed=0;
  HashSet<String> seen=new HashSet<>();
  for(int i=0;i<quotes.length();i++){
   JSONObject q=quotes.getJSONObject(i);String id=q.optString("id");double price=q.optDouble("price",Double.NaN);
   if(!validId(id)||!validPrice(price)||!seen.add(id))throw new JSONException("invalid close");
   JSONObject row=rows.optJSONObject(id);if(row==null)continue;
   row.put("closePrice",price);
   JSONArray a=events(row);
   for(int j=0;j<a.length();j++){
    JSONObject e=a.getJSONObject(j);
    e.put("close",price<e.getDouble("price")?"hit":"miss");
   }
   row.put("events",a);changed++;
  }
  if(changed>0)save(p,date,rows);
  return changed;
 }
 static void totals(JSONObject row,JSONObject counts,long now)throws JSONException{
  JSONArray a=events(row);
  for(int i=0;i<a.length();i++){
   JSONObject e=a.getJSONObject(i);
   String state=e.optString("intraday");
   if("pending".equals(state)&&now>=e.getLong("at")+WINDOW+GAP)state="unknown";
   if("hit".equals(state)||"miss".equals(state)){
    counts.put("intradayN",counts.optInt("intradayN")+1);
    if("hit".equals(state))counts.put("intradayHits",counts.optInt("intradayHits")+1);
   }
   String close=e.optString("close");
   if("hit".equals(close)||"miss".equals(close)){
    counts.put("closeN",counts.optInt("closeN")+1);
    if("hit".equals(close))counts.put("closeHits",counts.optInt("closeHits")+1);
   }
  }
 }
 static synchronized String snapshot(SharedPreferences p,String date)throws JSONException{
  return snapshot(p,date,System.currentTimeMillis());
 }
 static synchronized String snapshot(SharedPreferences p,String date,long now)throws JSONException{
  JSONObject rows=load(p,date);
  ArrayList<JSONObject> sorted=new ArrayList<>();HashMap<String,JSONObject> histories=new HashMap<>();
  for(Iterator<String> it=rows.keys();it.hasNext();){
   String id=it.next();JSONObject row=rows.getJSONObject(id);
   if(!validId(id)||!id.equals(row.getString("id"))||row.getLong("count")<=0)throw new JSONException("invalid rank row");
   JSONObject stats=new JSONObject();totals(row,stats,now);row.put("stats",stats);
   JSONArray a=events(row);
   for(int i=0;i<a.length();i++){JSONObject e=a.getJSONObject(i);if("pending".equals(e.optString("intraday"))&&now>=e.getLong("at")+WINDOW+GAP)e.put("intraday","unknown");}
   row.put("events",a);
   JSONObject hist=new JSONObject();totals(row,hist,now);histories.put(id,hist);
   sorted.add(row);
  }
  for(String key:p.getAll().keySet()){
   if(!validDate(key)||key.compareTo(date)>=0)continue;
   JSONObject prior=load(p,key);
   for(Map.Entry<String,JSONObject> en:histories.entrySet()){
    JSONObject old=prior.optJSONObject(en.getKey());if(old!=null)totals(old,en.getValue(),now);
   }
  }
  for(JSONObject row:sorted)row.put("history",histories.get(row.getString("id")));
  sorted.sort(Comparator.<JSONObject>comparingLong(x->x.optLong("count")).reversed().thenComparing(x->x.optString("id")));
  JSONArray list=new JSONArray();for(JSONObject x:sorted)list.put(x);
  return new JSONObject().put("date",date).put("rows",list).toString();
 }
 private DailyVoiceRank(){}
}
