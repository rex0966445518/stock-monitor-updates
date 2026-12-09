package com.rex.sixstocks;
import java.time.*;
import org.json.*;
public final class OpeningPrice {
 public static double fromDaily(JSONObject intraday,JSONObject daily)throws Exception{
  JSONObject meta=intraday.getJSONObject("meta");ZoneId zone=ZoneId.of(meta.getString("exchangeTimezoneName"));
  LocalDate day=Instant.ofEpochSecond(meta.getLong("regularMarketTime")).atZone(zone).toLocalDate();
  JSONArray times=daily.getJSONArray("timestamp"),opens=daily.getJSONObject("indicators").getJSONArray("quote").getJSONObject(0).getJSONArray("open");
  for(int i=0;i<times.length()&&i<opens.length();i++)if(Instant.ofEpochSecond(times.getLong(i)).atZone(zone).toLocalDate().equals(day)&&!opens.isNull(i)){double value=opens.getDouble(i);if(Double.isFinite(value)&&value>0)return value;}
  return Double.NaN;
 }
}
