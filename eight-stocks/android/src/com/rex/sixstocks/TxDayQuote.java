package com.rex.sixstocks;
import org.json.*;
final class TxDayQuote {
 static JSONObject select(JSONArray rows)throws Exception {
  JSONObject best=null;
  for(int i=0;i<rows.length();i++) {JSONObject r=rows.getJSONObject(i);String date=r.optString("Date"),month=r.optString("ContractMonth(Week)");
   if(!"TX".equals(r.optString("Contract"))||!"一般".equals(r.optString("TradingSession"))||!date.matches("[0-9]{8}")||!month.matches("[0-9]{6}")||!(r.optDouble("Last",0)>0))continue;
   if(best==null||date.compareTo(best.getString("Date"))>0||(date.equals(best.getString("Date"))&&month.compareTo(best.getString("ContractMonth(Week)"))<0))best=r;
  }if(best==null)throw new Exception("無日盤資料");return best;
 }
}
