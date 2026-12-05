package tw.leiyunze.wick;
/** Experimental observations, not a calibrated probability or order instruction. */
final class WeakSignals {
 static final String[] LABELS={"價跌且累計量增加","低於均價","低於開盤","低於昨收","刷新當日低點","較日高回落至少1%","位於日內振幅下20%","區間已分類成交量內盤占比至少60%"};
 static final int UNKNOWN=-1, NO=0, YES=1;
 static boolean pos(double x){return Double.isFinite(x)&&x>0;}
 static int below(double p,double ref){return pos(p)&&pos(ref)?(p<ref?YES:NO):UNKNOWN;}
 static final class Sample {
  final double price,avg,open,prev,high,low;
  final long vol,trade,totalTime,updated,bid,ask;
  final String day;
  Sample(double p,double a,double o,double pc,double h,double l,long v,long t,long totalTime,long updated,long b,long k,String d){price=p;avg=a;open=o;prev=pc;high=h;low=l;vol=v;trade=t;this.totalTime=totalTime;this.updated=updated;bid=b;ask=k;day=d;}
 }
 // Opening auction volume may be unclassified. The two classified cumulative
 // counters must nevertheless fit inside total volume for each snapshot.
 // Use subtraction to avoid overflow on malformed upstream integer values.
 static boolean classifiedValid(Sample s){return s.vol>0&&s.bid>=0&&s.ask>=0&&s.bid<=s.vol&&s.ask<=s.vol-s.bid;}
 // Reject out-of-order cumulative snapshots even when individually fresh.
 // A same-microsecond change in price or volume is ambiguous without a
 // verified sequence; do not promote it to the accepted watermark.
 static boolean regressed(Sample a,Sample b){
  return a!=null&&b!=null&&a.day!=null&&a.day.equals(b.day)&&
   (a.trade<b.trade||a.totalTime<b.totalTime||a.updated<b.updated||a.vol<b.vol||(a.trade==b.trade&&(a.vol!=b.vol||Double.compare(a.price,b.price)!=0)));
 }
 // Both observations must still be fresh at the decision time. Merely
 // limiting the distance between their timestamps can admit a stale baseline.
 static boolean baselineFresh(Sample b,long now){
  return b!=null&&QuoteRules.fresh(now,b.day,b.trade,b.totalTime,b.updated,false);
 }
 static int[] evaluateAt(Sample a,Sample b,long now){
  return evaluate(a,baselineFresh(b,now)?b:null);
 }
 static int[] evaluate(Sample a,Sample b){
  int[] r=new int[8];java.util.Arrays.fill(r,UNKNOWN);
  if(a==null||!pos(a.price)||a.vol<=0)return r;
  r[1]=below(a.price,a.avg);r[2]=below(a.price,a.open);r[3]=below(a.price,a.prev);
  boolean range=pos(a.high)&&pos(a.low)&&a.high>=a.price&&a.low<=a.price;
  if(range){r[5]=(a.high-a.price)/a.high>=0.01-1e-12?YES:NO;if(a.high>a.low)r[6]=(a.price-a.low)/(a.high-a.low)<=0.2+1e-12?YES:NO;}
  boolean pair=b!=null&&!regressed(a,b)&&a.day!=null&&a.day.equals(b.day)&&a.trade>b.trade&&a.trade-b.trade<=60000000L&&b.vol>0&&a.vol>=b.vol&&pos(b.price);
  if(pair){
   r[0]=QuoteRules.weak(a.price,a.vol,a.trade,b.price,b.vol,b.trade)?YES:NO;
   if(range&&pos(b.low)&&b.low<=b.price&&a.low<=b.low&&pos(b.high)&&b.high>=b.price&&a.high>=b.high)r[4]=a.low<b.low?YES:NO;
   long dv=a.vol-b.vol;
   if(dv>0&&classifiedValid(a)&&classifiedValid(b)&&a.bid>=b.bid&&a.ask>=b.ask){
    long db=a.bid-b.bid,da=a.ask-b.ask;
    if(db<=dv&&da<=dv-db&&db+da>0)r[7]=(double)db/(db+da)>=0.6?YES:NO;
   }
  }
  return r;
 }
 private WeakSignals(){}
}
