package com.rex.sixstocks;
import java.time.*;import java.util.*;import org.json.*;
final class RecentDays {
 static class Day {LocalDate date;double open,close;Day(LocalDate d,double o,double c){date=d;open=o;close=c;}double percent(){return Double.isFinite(open)&&open>0&&Double.isFinite(close)?(close/open-1)*100:Double.NaN;}int direction(){return !Double.isFinite(percent())?2:Double.compare(close,open);}}
 static List<Day> parse(JSONObject data,long now)throws Exception{
  JSONObject m=data.getJSONObject("meta");ZoneId zone=ZoneId.of(m.getString("exchangeTimezoneName"));LocalDate today=Instant.ofEpochSecond(now).atZone(zone).toLocalDate();JSONObject regular=m.getJSONObject("currentTradingPeriod").getJSONObject("regular");long end=regular.getLong("end"),quote=m.optLong("regularMarketTime");LocalDate endDate=Instant.ofEpochSecond(end).atZone(zone).toLocalDate();boolean todayClosed=endDate.equals(today)&&now>=end&&quote>=end&&Instant.ofEpochSecond(quote).atZone(zone).toLocalDate().equals(today);
  JSONArray ts=data.getJSONArray("timestamp");JSONObject q=data.getJSONObject("indicators").getJSONArray("quote").getJSONObject(0);JSONArray opens=q.getJSONArray("open"),closes=q.getJSONArray("close");TreeMap<LocalDate,Day> days=new TreeMap<>(Collections.reverseOrder());for(int k=0;k<ts.length();k++){LocalDate d=Instant.ofEpochSecond(ts.getLong(k)).atZone(zone).toLocalDate();if(d.isAfter(today)||d.equals(today)&&!todayClosed)continue;days.put(d,new Day(d,opens.optDouble(k,Double.NaN),closes.optDouble(k,Double.NaN)));}List<Day> out=new ArrayList<>();for(Day d:days.values()){out.add(d);if(out.size()==5)break;}return out;
 }
}
