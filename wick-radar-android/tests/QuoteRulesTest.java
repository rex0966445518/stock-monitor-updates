package tw.leiyunze.wick;
import java.time.*;
class QuoteRulesTest {
 public static void main(String[] args){long now=Instant.parse("2026-12-01T01:30:10Z").toEpochMilli(),t=(now-3000)*1000;
 check(QuoteRules.fresh(now,"2026-12-01",t,t,t,false));check(!QuoteRules.fresh(now,"2026-11-30",t,t,t,false));check(!QuoteRules.fresh(now,"2026-12-01",t,t,t,true));check(!QuoteRules.fresh(now+90000,"2026-12-01",t,t,t,false));check(!QuoteRules.fresh(now,"2026-12-01",t,t,now*1000+1,false));check(!QuoteRules.fresh(now,"2026-12-01",t/1000,t,t,false));check(QuoteRules.weak(99,200,t,100,150,t-15000000));check(!QuoteRules.weak(99,149,t,100,150,t-15000000));check(!QuoteRules.weak(99,200,t,100,150,t-61000000));check(!QuoteRules.weak(100,200,t,100,150,t));check(!QuoteRules.canRun(Instant.parse("2026-12-01T05:30:00Z").toEpochMilli()));check(!QuoteRules.canRun(Instant.parse("2026-12-05T01:30:00Z").toEpochMilli()));check(QuoteRules.canRun(Instant.parse("2026-12-01T00:55:00Z").toEpochMilli()));long open=Instant.parse("2026-12-01T01:00:05Z").toEpochMilli(),openTrade=(open-1000)*1000,preOpen=(open-10000)*1000;
 check(!QuoteRules.fresh(open,"2026-12-01",openTrade,preOpen,openTrade,false));
 check(!QuoteRules.fresh(open,"2026-12-01",openTrade,openTrade,preOpen,false));
 check(QuoteRules.fresh(open,"2026-12-01",openTrade,openTrade,openTrade,false));
 check(!QuoteRules.weak(99,200,t,100,0,t-15000000));
 check(!QuoteRules.fresh(Instant.parse("2026-12-01T05:30:00Z").toEpochMilli(),"2026-12-01",t,t,t,false));
 check(!QuoteRules.fresh(now+61000,"2026-12-01",t,t,t,false));
 System.out.println("19 native quote freshness / volume / session assertions passed");}
 static void check(boolean ok){if(!ok)throw new AssertionError();}
}
