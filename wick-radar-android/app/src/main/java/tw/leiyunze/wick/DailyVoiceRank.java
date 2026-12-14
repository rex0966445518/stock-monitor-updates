package tw.leiyunze.wick;
import android.content.Context;
import android.content.SharedPreferences;
import org.json.*;
import java.util.*;

/** Local-only ledger. A completed utterance is recorded by RadarService, never by UI polling. */
final class DailyVoiceRank {
 static volatile boolean writeFailed=false;
 static SharedPreferences prefs(Context c){return c.getSharedPreferences("wick_daily_voice_rank",Context.MODE_PRIVATE);}
 static String day(long now){return QuoteRules.local(now).toLocalDate().toString();}
 static synchronized void record(SharedPreferences p,String date,String id,String name) throws JSONException {
  if(!date.matches("[0-9]{4}-[0-9]{2}-[0-9]{2}")||!id.matches("(tse|otc)_[0-9]{4}"))throw new JSONException("invalid rank event");
  JSONObject rows=new JSONObject(p.getString(date,"{}"));
  JSONObject old=rows.optJSONObject(id);
  long count=old==null?0:old.getLong("count");
  if(count<0||count>=Integer.MAX_VALUE)throw new JSONException("invalid rank count");
  rows.put(id,new JSONObject().put("id",id).put("name",name).put("count",count+1));
  if(!p.edit().putString(date,rows.toString()).commit())throw new JSONException("rank storage failed");
 }
 static synchronized String snapshot(SharedPreferences p,String date) throws JSONException {
  JSONObject rows=new JSONObject(p.getString(date,"{}"));
  ArrayList<JSONObject> sorted=new ArrayList<>();
  for(Iterator<String> it=rows.keys();it.hasNext();){
   String id=it.next();JSONObject row=rows.getJSONObject(id);
   if(!id.matches("(tse|otc)_[0-9]{4}")||!id.equals(row.getString("id"))||row.getLong("count")<=0)throw new JSONException("invalid rank row");
   sorted.add(row);
  }
  sorted.sort(Comparator.<JSONObject>comparingLong(x->x.optLong("count")).reversed().thenComparing(x->x.optString("id")));
  JSONArray list=new JSONArray();for(JSONObject x:sorted)list.put(x);
  return new JSONObject().put("date",date).put("rows",list).toString();
 }
 private DailyVoiceRank(){}
}
