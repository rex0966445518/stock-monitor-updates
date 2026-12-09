package com.rex.sixstocks;
import org.json.*;import java.time.*;
/** A post-market observation is always compared with the same session's regular close. */
final class AfterHoursQuote {
 final String date;final double price,base;final long time;
 AfterHoursQuote(String d,double p,double b,long t){date=d;price=p;base=b;time=t;}
 static boolean isUS(String symbol){return !symbol.startsWith("^")&&symbol.indexOf('.')<0;}
 static AfterHoursQuote parse(String symbol,JSONObject r,long now)throws Exception{
  JSONObject m=r.getJSONObject("meta");if(!symbol.equals(m.optString("symbol"))||!"America/New_York".equals(m.optString("exchangeTimezoneName")))return null;
  ZoneId zone=ZoneId.of("America/New_York");long regularTime=m.getLong("regularMarketTime");LocalDate day=Instant.ofEpochSecond(regularTime).atZone(zone).toLocalDate();
  JSONObject periods=m.getJSONObject("currentTradingPeriod"),regular=periods.getJSONObject("regular"),post=periods.getJSONObject("post");
  LocalTime closing=Instant.ofEpochSecond(regular.getLong("end")).atZone(zone).toLocalTime(),postClosing=Instant.ofEpochSecond(post.getLong("end")).atZone(zone).toLocalTime();
  long end=day.atTime(closing).atZone(zone).toEpochSecond(),postEnd=day.atTime(postClosing).atZone(zone).toEpochSecond();
  JSONObject historical=m.optJSONObject("tradingPeriods");if(historical!=null){JSONObject rp=periodOn(historical.optJSONArray("regular"),day,zone),pp=periodOn(historical.optJSONArray("post"),day,zone);if(rp!=null)end=rp.getLong("end");if(pp!=null)postEnd=pp.getLong("end");}
  double base=m.optDouble("regularMarketPrice",Double.NaN);if(now<end||regularTime<end-60||postEnd<=end||!Double.isFinite(base)||base<=0)return null;
  JSONArray ts=r.optJSONArray("timestamp");JSONObject ind=r.optJSONObject("indicators");if(ts==null||ind==null)return null;JSONArray closes=ind.getJSONArray("quote").getJSONObject(0).getJSONArray("close");
  long best=0;double price=Double.NaN;for(int i=0;i<ts.length();i++){long t=ts.optLong(i);double p=closes.optDouble(i,Double.NaN);if(t>=end&&t<postEnd&&t>regularTime&&t<=now&&t>=best&&Double.isFinite(p)&&p>0){best=t;price=p;}}
  return best==0?null:new AfterHoursQuote(day.toString(),price,base,best);
 }
 static JSONObject periodOn(JSONArray rows,LocalDate day,ZoneId zone){if(rows==null)return null;for(int i=0;i<rows.length();i++){JSONArray row=rows.optJSONArray(i);if(row==null)continue;for(int j=0;j<row.length();j++){JSONObject p=row.optJSONObject(j);if(p!=null&&Instant.ofEpochSecond(p.optLong("start")).atZone(zone).toLocalDate().equals(day))return p;}}return null;}
 boolean matches(long regularStamp,long now){return time<=now&&date.equals(Instant.ofEpochSecond(regularStamp).atZone(ZoneId.of("America/New_York")).toLocalDate().toString());}
 JSONObject json()throws Exception{return new JSONObject().put("date",date).put("price",price).put("base",base).put("time",time);}
 static AfterHoursQuote fromJSON(JSONObject o)throws Exception{AfterHoursQuote q=new AfterHoursQuote(o.getString("date"),o.getDouble("price"),o.getDouble("base"),o.getLong("time"));if(!Double.isFinite(q.price)||!Double.isFinite(q.base)||q.price<=0||q.base<=0)throw new Exception("invalid post-market cache");return q;}
}
