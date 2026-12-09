package com.rex.sixstocks;
import org.json.*;
import java.io.*;
import java.time.*;
import java.util.*;

/** Versioned daily records. Prices are never interpolated across missing bars. */
public class HistoryStore {
 static final String[] SYMBOLS={"VSH","7879.T","MQY","090360.KQ","009150.KS","6976.T","CING","2327.TW"};
 final File dir;
 public HistoryStore(File base){dir=new File(base,"history-v1");dir.mkdirs();}
 static LocalDate day(long t,ZoneId z){return Instant.ofEpochSecond(t).atZone(z).toLocalDate();}
 static double number(JSONArray a,int i){return a==null?Double.NaN:a.optDouble(i,Double.NaN);}
 static Object json(double d){return Double.isFinite(d)?d:JSONObject.NULL;}
 static int direction(double price,double base){if(!Double.isFinite(price)||!Double.isFinite(base)||base<=0)return 2;return Double.compare(price,base);}
 static String comparison(double p,double b,double yp,double yb){int a=direction(p,b),y=direction(yp,yb);return a==2||y==2?"缺資料":a==0||y==0?(a==0&&y==0?"皆平盤":"含平盤"):a==y?(a>0?"同漲":"同跌"):"反向";}
 static synchronized JSONObject readFile(File f){try{ByteArrayOutputStream b=new ByteArrayOutputStream();try(InputStream in=new FileInputStream(f)){byte[] buf=new byte[8192];int n;while((n=in.read(buf))!=-1)b.write(buf,0,n);}return new JSONObject(b.toString("UTF-8"));}catch(Exception e){return null;}}
 public JSONObject read(String symbol,LocalDate date){return readFile(new File(dir,symbol+"_"+date+".json"));}
 public synchronized Set<LocalDate> dates(){Set<LocalDate> out=new TreeSet<>();String[] files=dir.list();if(files!=null)for(String s:files)if(s.endsWith(".json"))try{out.add(LocalDate.parse(s.substring(s.lastIndexOf('_')+1,s.length()-5)));}catch(Exception ignored){}return out;}
 public JSONObject[] cycle(LocalDate date){JSONObject[] result=new JSONObject[8];for(int i=0;i<8;i++){if(!TradingDayPolicy.isUS(i))result[i]=read(SYMBOLS[i],date);else for(int n=1;n<=7;n++){result[i]=read(SYMBOLS[i],date.minusDays(n));if(result[i]!=null)break;}}return result;}
 static int count(JSONObject o){if(o==null)return 0;int n=0;JSONArray p=o.optJSONArray("prices");if(p!=null)for(int k=0;k<p.length();k++)if(Double.isFinite(number(p,k)))n++;return n;}
 public void save(JSONObject record)throws Exception{ synchronized(HistoryStore.class){
  File f=new File(dir,record.getString("symbol")+"_"+record.getString("date")+".json");JSONObject old=readFile(f);
  if(old!=null){JSONArray p=record.getJSONArray("prices"),prev=old.getJSONArray("prices");for(int h=0;h<8;h++)if(!Double.isFinite(number(p,h))&&Double.isFinite(number(prev,h)))p.put(h,prev.get(h));if(old.optLong("quote")>record.optLong("quote")){record.put("latest",old.opt("latest"));record.put("quote",old.optLong("quote"));} }
  String value=record.toString();if(old!=null&&old.toString().equals(value))return;
  File tmp=new File(f.getPath()+".tmp");try(FileOutputStream out=new FileOutputStream(tmp)){out.write(value.getBytes("UTF-8"));out.getFD().sync();}if(!tmp.renameTo(f))throw new IOException("歷史儲存失敗");
 }}
 public void capture(String symbol,MainActivity.Series a)throws Exception{
  int i=Arrays.asList(SYMBOLS).indexOf(symbol);ZoneId z=TradingDayPolicy.zone(i);JSONObject r=new JSONObject().put("schema",1).put("symbol",symbol).put("date",day(a.start,z).toString()).put("start",a.start).put("end",a.end).put("quote",a.quote).put("latest",json(a.latest)).put("previous",json(a.previous)).put("currency",a.currency).put("source","行情／每小時取樣");JSONArray p=new JSONArray(),t=new JSONArray();for(int h=0;h<8;h++){p.put(json(a.prices[h]));t.put(a.times[h]);}r.put("prices",p).put("times",t);save(r);
 }
 // Ingest actual trading dates from intraday bars; daily bars supply true open/close only.
 public int ingest(String symbol,JSONObject intra,JSONObject daily,long now)throws Exception{
  int index=Arrays.asList(SYMBOLS).indexOf(symbol);ZoneId zone=TradingDayPolicy.zone(index);JSONObject meta=intra.getJSONObject("meta");JSONArray ts=intra.optJSONArray("timestamp");if(ts==null)return 0;
  JSONObject q=intra.getJSONObject("indicators").getJSONArray("quote").getJSONObject(0);JSONArray close=q.getJSONArray("close"),open=q.getJSONArray("open");Map<LocalDate,List<Integer>> groups=new TreeMap<>();for(int k=0;k<ts.length();k++){LocalDate d=day(ts.getLong(k),zone);groups.computeIfAbsent(d,x->new ArrayList<>()).add(k);}
  Map<LocalDate,Integer> dailyIndex=new HashMap<>();JSONArray dt=daily.optJSONArray("timestamp");JSONObject dq=daily.getJSONObject("indicators").getJSONArray("quote").getJSONObject(0);if(dt!=null)for(int k=0;k<dt.length();k++)dailyIndex.put(day(dt.getLong(k),zone),k);
  int saved=0;for(Map.Entry<LocalDate,List<Integer>> entry:groups.entrySet()){
   LocalDate d=entry.getKey();long start=d.atTime(TradingDayPolicy.isUS(index)?LocalTime.of(9,30):LocalTime.of(9,0)).atZone(zone).toEpochSecond();long end=d.atTime(TradingDayPolicy.isUS(index)?LocalTime.of(16,0):index<6?LocalTime.of(15,30):LocalTime.of(13,30)).atZone(zone).toEpochSecond();
   long[] session=findSession(meta.opt("tradingPeriods"),d,zone);if(session!=null){start=session[0];end=session[1];}if(TradingDayPolicy.isKorea(index)&&Instant.ofEpochSecond(start).atZone(zone).toLocalTime().equals(LocalTime.of(9,0))&&Instant.ofEpochSecond(end).atZone(zone).toLocalTime().equals(LocalTime.of(15,0)))end+=1800;
   JSONArray prices=new JSONArray(),times=new JSONArray();for(int h=0;h<8;h++){prices.put(JSONObject.NULL);times.put(Math.min(start+h*3600,end));}
   Integer di=dailyIndex.get(d);double opening=di==null?Double.NaN:number(dq.optJSONArray("open"),di);if(!Double.isFinite(opening))for(int k:entry.getValue())if(ts.getLong(k)==start)opening=number(open,k);prices.put(0,json(opening));
   long last=0;double latest=Double.NaN;for(int k:entry.getValue()){long t=ts.getLong(k);double v=number(close,k);if(t>=start&&t<end&&t+300<=now&&Double.isFinite(v)){last=t+300;latest=v;}}
   if(!Double.isFinite(latest))continue;
   for(int h=1;h<8;h++){long point=times.getLong(h);if(start+(h-1)*3600>=end||point>now)continue;double v=Double.NaN;long actual=0;for(int k:entry.getValue()){long t=ts.getLong(k);if(t>=start&&t+300<=point&&Double.isFinite(number(close,k))){v=number(close,k);actual=t+300;}}if(point-actual<=300)prices.put(h,json(v));
    // A daily close is final only for a past session or a confirmed end-of-session quote.
    boolean confirmed=day(now,zone).isAfter(d)||(day(meta.optLong("regularMarketTime"),zone).equals(d)&&meta.optLong("regularMarketTime")>=end);
    if(point==end&&confirmed&&di!=null){double dc=number(dq.optJSONArray("close"),di);if(Double.isFinite(dc)){prices.put(h,dc);latest=dc;last=end;}}
   }
   JSONObject r=new JSONObject().put("schema",1).put("symbol",symbol).put("date",d.toString()).put("start",start).put("end",end).put("quote",last).put("latest",json(latest)).put("previous",JSONObject.NULL).put("currency",meta.optString("currency")).put("prices",prices).put("times",times).put("source","Yahoo 5分K／同日日K");save(r);saved++;
  }return saved;
 }
 static long[] findSession(Object o,LocalDate d,ZoneId zone){if(o instanceof JSONObject){JSONObject j=(JSONObject)o;if(j.has("start")&&j.has("end")&&day(j.optLong("start"),zone).equals(d))return new long[]{j.optLong("start"),j.optLong("end")};Object regular=j.opt("regular");if(regular!=null)return findSession(regular,d,zone);}if(o instanceof JSONArray){JSONArray a=(JSONArray)o;for(int i=0;i<a.length();i++){long[] r=findSession(a.opt(i),d,zone);if(r!=null)return r;}}return null;}
}
