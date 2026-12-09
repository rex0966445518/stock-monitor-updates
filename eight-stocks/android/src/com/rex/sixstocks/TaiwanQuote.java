package com.rex.sixstocks;
import org.json.*;
import java.time.*;
public final class TaiwanQuote {
 public static JSONObject parse(JSONObject body,String symbol,LocalDate expected)throws Exception {
  JSONArray rows=body.getJSONArray("msgArray");String code=symbol.split("\\.")[0];JSONObject r=null;
  for(int i=0;i<rows.length();i++)if(code.equals(rows.getJSONObject(i).optString("c")))r=rows.getJSONObject(i);
  if(r==null)throw new Exception("證交所尚無此股資料");
  LocalDate day=LocalDate.parse(r.getString("d"),java.time.format.DateTimeFormatter.BASIC_ISO_DATE);
  if(!day.equals(expected))throw new Exception("證交所尚未提供今日行情");
  double price=number(r.optString("z"));long stamp=r.optLong("tlong",0)/1000;
  if(!Double.isFinite(price)){JSONObject trade=r.optJSONObject("trade");if(trade!=null){price=number(trade.optString("z"));stamp=day.atTime(LocalTime.parse(trade.getString("t"))).atZone(ZoneId.of("Asia/Taipei")).toEpochSecond();}}
  if(!Double.isFinite(price)||stamp<=0)throw new Exception("證交所尚無有效成交價");
  double previous=number(r.optString("y")),opening=number(r.optString("o"));if(!Double.isFinite(previous))throw new Exception("缺少前收價");
  long start=day.atTime(9,0).atZone(ZoneId.of("Asia/Taipei")).toEpochSecond(),end=day.atTime(13,30).atZone(ZoneId.of("Asia/Taipei")).toEpochSecond();
  JSONObject m=new JSONObject().put("regularMarketPrice",price).put("previousClose",previous).put("regularMarketTime",stamp).put("currency","TWD").put("exchangeTimezoneName","Asia/Taipei").put("source","臺灣證交所").put("currentTradingPeriod",new JSONObject().put("regular",new JSONObject().put("start",start).put("end",end)));
  if(Double.isFinite(opening))m.put("regularMarketOpen",opening);
  return new JSONObject().put("meta",m).put("timestamp",new JSONArray());
 }
 static double number(String s){try{double v=Double.parseDouble(s);return v>0?v:Double.NaN;}catch(Exception e){return Double.NaN;}}
}
