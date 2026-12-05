package tw.leiyunze.wick;
import java.time.*;
public final class QuoteRules {
 static final ZoneId TAIPEI=ZoneId.of("Asia/Taipei");
 static final LocalTime OPEN=LocalTime.of(9,0), CLOSE=LocalTime.of(13,30), EARLY=LocalTime.of(8,55);
 static ZonedDateTime local(long ms){return Instant.ofEpochMilli(ms).atZone(TAIPEI);}
 static boolean weekday(ZonedDateTime t){return t.getDayOfWeek().getValue()<=5;}
 static boolean canRun(long ms){ZonedDateTime t=local(ms);return weekday(t)&&!t.toLocalTime().isBefore(EARLY)&&t.toLocalTime().isBefore(CLOSE);}
 static boolean trading(long ms){ZonedDateTime t=local(ms);return canRun(ms)&&!t.toLocalTime().isBefore(OPEN);}
 static boolean fresh(long now,String day,long trade,long total,long updated,boolean blocked){
  if(blocked||!trading(now)||!local(now).toLocalDate().toString().equals(day))return false;
  for(long x:new long[]{trade,total,updated}){
   if(x<1000000000000000L||x>=10000000000000000L||now*1000L-x<0||now*1000L-x>60000000L)return false;
   if(!trading(x/1000)||!local(x/1000).toLocalDate().toString().equals(day))return false;
  }
  return true;
 }
 // Android's JSON tokenizer returns Integer/Long for exact decimal integer
 // literals. Reject floating-point and coerced values: a rounded double can
 // compare equal to a long even when the original value was fractional or
 // outside the signed 64-bit range.
 static long exactNonnegativeInteger(Object value){
  if(!(value instanceof Integer)&&!(value instanceof Long))return -1;
  long n=((Number)value).longValue();
  return n>=0?n:-1;
 }
 static boolean validTradeVolume(long cumulative,long lastSize){
  return cumulative>0&&lastSize>0&&lastSize<=cumulative;
 }
 static boolean weak(double price,long vol,long trade,double oldPrice,long oldVol,long oldTrade){
  return Double.isFinite(price)&&Double.isFinite(oldPrice)&&price>0&&oldPrice>0&&price<oldPrice&&vol>oldVol&&oldVol>0&&trade>oldTrade&&trade-oldTrade<=60000000L;
 }
 private QuoteRules(){}
}
