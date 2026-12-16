package tw.leiyunze.wick;
import android.content.Context;
import android.content.ContentValues;
import android.database.Cursor;
import android.database.sqlite.*;
import org.json.*;

/** On-device append-only history. No API credentials or raw network responses. */
final class MonitorHistory extends SQLiteOpenHelper {
 private static MonitorHistory instance;
 static volatile boolean writeFailed=false;
 static synchronized MonitorHistory get(Context c){
  if(instance==null)instance=new MonitorHistory(c.getApplicationContext(),"wick-monitor-history.db");
  return instance;
 }
 MonitorHistory(Context c,String name){super(c,name,null,1);}
 @Override public void onCreate(SQLiteDatabase db){
  db.execSQL("CREATE TABLE events (seq INTEGER PRIMARY KEY, day TEXT NOT NULL, at INTEGER NOT NULL, kind TEXT NOT NULL, symbol TEXT NOT NULL, payload TEXT NOT NULL)");
  db.execSQL("CREATE INDEX event_day ON events(day,seq)");
  db.execSQL("CREATE INDEX event_symbol ON events(day,symbol,seq)");
 }
 @Override public void onUpgrade(SQLiteDatabase db,int oldVersion,int newVersion){throw new IllegalStateException("unsupported history migration");}
 static boolean date(String d){try{return d!=null&&java.time.LocalDate.parse(d).toString().equals(d);}catch(Exception e){return false;}}
 long append(long at,String kind,String symbol,JSONObject data)throws JSONException{
  if(at<=0||!kind.matches("scan|start|stop|quote")||symbol==null||!symbol.matches("((tse|otc)_[0-9]{4})?"))throw new JSONException("invalid history event");
  ContentValues v=new ContentValues();
  v.put("day",DailyVoiceRank.day(at));v.put("at",at);v.put("kind",kind);v.put("symbol",symbol);v.put("payload",data.toString());
  return getWritableDatabase().insertOrThrow("events",null,v);
 }
 JSONObject page(String day,String kind,String code,int offset)throws JSONException{
  if(!date(day)||!kind.matches("all|scan|start|stop|quote")||!code.matches("([0-9]{4})?")||offset<0)throw new JSONException("invalid history query");
  String where="day=?";java.util.ArrayList<String> args=new java.util.ArrayList<>();args.add(day);
  if(!kind.equals("all")){where+=" AND kind=?";args.add(kind);}
  if(!code.isEmpty()){where+=" AND (symbol=? OR symbol=?)";args.add("tse_"+code);args.add("otc_"+code);}
  JSONArray rows=new JSONArray();boolean more=false;
  try(Cursor c=getReadableDatabase().query("events",new String[]{"at","kind","symbol","payload"},where,args.toArray(new String[0]),null,null,"seq DESC",offset+",41")){
   while(c.moveToNext()){
    if(rows.length()==40){more=true;break;}
    rows.put(new JSONObject().put("at",c.getLong(0)).put("kind",c.getString(1)).put("symbol",c.getString(2)).put("data",new JSONObject(c.getString(3))));
   }
  }
  return new JSONObject().put("date",day).put("rows",rows).put("more",more).put("writeFailed",writeFailed);
 }
}
