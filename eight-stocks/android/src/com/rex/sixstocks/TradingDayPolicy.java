package com.rex.sixstocks;
import java.time.*;
public final class TradingDayPolicy {
 public static boolean isUS(int index){return index==0||index==2||index==6;}
 public static boolean isJapan(int index){return index==1||index==5;}
 public static boolean isKorea(int index){return index==3||index==4;}
 public static LocalDate cycle(Instant now){ZonedDateTime tw=now.atZone(ZoneId.of("Asia/Taipei"));LocalDate day=tw.toLocalDate();Instant usOpen=day.atTime(9,30).atZone(ZoneId.of("America/New_York")).toInstant();return !now.isBefore(usOpen)?day.plusDays(1):day;}
 public static LocalDate expected(int index,LocalDate cycle){return isUS(index)?cycle.minusDays(1):cycle;}
 public static ZoneId zone(int index){return ZoneId.of(isUS(index)?"America/New_York":isKorea(index)?"Asia/Seoul":isJapan(index)?"Asia/Tokyo":"Asia/Taipei");}
 public static boolean matches(int index,long epoch,LocalDate cycle){return Instant.ofEpochSecond(epoch).atZone(zone(index)).toLocalDate().equals(expected(index,cycle));}
}
