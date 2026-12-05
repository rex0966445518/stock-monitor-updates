package tw.leiyunze.wick;
import java.util.Arrays;
class WeakSignalsTest {
 static WeakSignals.Sample a(double p,double avg,double open,double prev,double h,double l,long v,long t,long b,long k,String d){return new WeakSignals.Sample(p,avg,open,prev,h,l,v,t,t,t,b,k,d);}
 static void check(boolean x){if(!x)throw new AssertionError();}
 public static void main(String[] args){
  String d="2026-12-01";long t=1796088600000000L;
  WeakSignals.Sample prev=a(100,101,102,103,105,99,100,t-15000000,40,50,d);
  WeakSignals.Sample now=a(98,101,102,103,105,98,120,t,55,55,d);
  check(Arrays.equals(WeakSignals.evaluate(now,prev),new int[]{1,1,1,1,1,1,1,1}));
  check(Arrays.equals(WeakSignals.evaluate(now,null),new int[]{-1,1,1,1,-1,1,1,-1}));
  check(WeakSignals.evaluate(a(98,101,102,103,105,98,120,t,55,55,"2026-12-02"),prev)[0]==-1);
  check(WeakSignals.evaluate(a(98,101,102,103,105,98,90,t,55,55,d),prev)[0]==-1);
  check(WeakSignals.evaluate(a(98,101,102,103,105,98,120,t+61000000,55,55,d),prev)[7]==-1);
  check(WeakSignals.evaluate(a(98,101,102,103,105,98,120,t,80,55,d),prev)[7]==-1);
  check(WeakSignals.evaluate(a(98,101,102,103,105,98,120,t,39,55,d),prev)[7]==-1);
  check(WeakSignals.evaluate(a(98,101,102,103,105,98,120,t,45,65,d),prev)[7]==0);
  check(WeakSignals.evaluate(a(98,Double.NaN,102,103,97,98,120,t,55,55,d),prev)[1]==-1);
  check(WeakSignals.evaluate(a(98,101,102,103,97,98,120,t,55,55,d),prev)[5]==-1);
  check(WeakSignals.evaluate(a(98,101,102,103,98,98,120,t,55,55,d),prev)[6]==-1);
  check(Arrays.equals(WeakSignals.evaluate(a(98,101,102,103,105,98,0,t,55,55,d),prev),new int[]{-1,-1,-1,-1,-1,-1,-1,-1}));
  // Valid delta alone cannot certify malformed cumulative snapshots.
  WeakSignals.Sample impossible=a(100,101,102,103,105,99,100,t-15000000,95,90,d);
  check(WeakSignals.evaluate(a(98,101,102,103,105,98,120,t,110,95,d),impossible)[7]==-1);
  WeakSignals.Sample nearTotal=a(100,101,102,103,105,99,100,t-15000000,60,40,d);
  check(WeakSignals.evaluate(a(98,101,102,103,105,98,120,t,75,46,d),nearTotal)[7]==-1);
  // An opening auction may be excluded from the classified counters.
  check(WeakSignals.evaluate(a(98,101,102,103,105,98,120,t,52,54,d),prev)[7]==1);
  check(WeakSignals.evaluate(a(98,101,102,103,105,98,120,t,Long.MAX_VALUE,Long.MAX_VALUE,d),prev)[7]==-1);
  check(!WeakSignals.classifiedValid(a(98,101,102,103,105,98,Long.MAX_VALUE,t,Long.MAX_VALUE,1,d)));
  check(WeakSignals.classifiedValid(a(98,101,102,103,105,98,Long.MAX_VALUE,t,Long.MAX_VALUE-1,1,d)));
  // The service's accepted watermark must never move backwards within a session.
  check(WeakSignals.regressed(prev,now));
  check(WeakSignals.regressed(a(97,101,102,103,105,97,119,t+1,55,55,d),now));
  check(WeakSignals.regressed(a(97,101,102,103,105,97,120,t,55,55,d),now));
  check(WeakSignals.regressed(a(98,101,102,103,105,98,121,t,55,55,d),now));
  check(!WeakSignals.regressed(now,now));
  check(!WeakSignals.regressed(now,prev));
  check(!WeakSignals.regressed(now,null));
  check(!WeakSignals.regressed(a(98,101,102,103,105,98,1,t-1,0,0,"2026-12-02"),now));
  check(!WeakSignals.regressed(a(98,101,102,103,105,98,120,t+1,55,55,d),now));
  // A 15-second pair can still have an expired baseline when the newest
  // observation itself is already 46 seconds old.
  check(WeakSignals.baselineFresh(prev,t/1000+45000));
  check(!WeakSignals.baselineFresh(prev,t/1000+45001));
  check(WeakSignals.evaluateAt(now,prev,t/1000+45000)[0]==1);
  check(Arrays.equals(WeakSignals.evaluateAt(now,prev,t/1000+46000),new int[]{-1,1,1,1,-1,1,1,-1}));
  check(!WeakSignals.baselineFresh(null,t/1000));
  check(!WeakSignals.baselineFresh(now,t/1000-1));
  check(!WeakSignals.baselineFresh(a(98,101,102,103,105,98,120,t,55,55,"2026-12-02"),t/1000));
  check(!WeakSignals.baselineFresh(now,t/1000+60001));
  check(WeakSignals.baselineFresh(now,t/1000+60000));
  // The other timestamps may expire before the trade timestamp.
  WeakSignals.Sample olderTotal=new WeakSignals.Sample(100,101,102,103,105,99,100,t-15000000,t-16000000,t-15000000,40,50,d);
  WeakSignals.Sample olderUpdate=new WeakSignals.Sample(100,101,102,103,105,99,100,t-15000000,t-15000000,t-16000000,40,50,d);
  check(WeakSignals.baselineFresh(olderTotal,t/1000+44000));
  check(!WeakSignals.baselineFresh(olderTotal,t/1000+44001));
  check(!WeakSignals.baselineFresh(olderUpdate,t/1000+44001));
  check(WeakSignals.evaluateAt(now,olderTotal,t/1000+45000)[0]==-1);
  check(WeakSignals.evaluateAt(now,olderUpdate,t/1000+45000)[7]==-1);
  // A newer trade can be packaged with a replayed total or quote update clock.
  // All three clocks are individually fresh, but the accepted watermark must not regress.
  WeakSignals.Sample replayTotal=new WeakSignals.Sample(98,101,102,103,105,98,120,t,t-16000000,t,55,55,d);
  WeakSignals.Sample replayUpdate=new WeakSignals.Sample(98,101,102,103,105,98,120,t,t,t-16000000,55,55,d);
  check(WeakSignals.baselineFresh(replayTotal,t/1000));
  check(WeakSignals.baselineFresh(replayUpdate,t/1000));
  check(WeakSignals.regressed(replayTotal,prev));
  check(WeakSignals.regressed(replayUpdate,prev));
  check(WeakSignals.evaluateAt(replayTotal,prev,t/1000)[0]==-1);
  check(WeakSignals.evaluateAt(replayUpdate,prev,t/1000)[7]==-1);
  WeakSignals.Sample sameClocks=new WeakSignals.Sample(100,101,102,103,105,99,100,prev.trade,prev.totalTime,prev.updated,40,50,d);
  check(!WeakSignals.regressed(sameClocks,prev));
  System.out.println("48 experimental eight-signal, snapshot-order and baseline-age assertions passed (synthetic only)");
 }
}
