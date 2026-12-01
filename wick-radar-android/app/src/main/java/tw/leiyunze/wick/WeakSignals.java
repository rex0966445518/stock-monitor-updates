package tw.leiyunze.wick;
/** Experimental observations, not a calibrated probability or order instruction. */
final class WeakSignals {
 static final String[] LABELS={"價跌且累計量增加","低於均價","低於開盤","低於昨收","刷新當日低點","較日高回落至少1%","位於日內振幅下20%","區間內盤量占比至少60%"};
 static final int UNKNOWN=-1, NO=0, YES=1;
 static boolean pos(double x){return Double.isFinite(x)&&x>0;}
 static int below(double p,double ref){return pos(p)&&pos(ref)?(p<ref?YES:NO):UNKNOWN;}
 static final class Sample {
  final double price,avg,open,prev,high,low;
  final long vol,trade,bid,ask;
  final String day;
  Sample(double p,double a,double o,double pc,double h,double l,long v,long t,long b,long k,String d){price=p;avg=a;open=o;prev=pc;high=h;low=l;vol=v;trade=t;bid=b;ask=k;day=d;}
 }
 static int[] evaluate(Sample a,Sample b){
  int[] r=new int[8];java.util.Arrays.fill(r,UNKNOWN);
  if(a==null||!pos(a.price)||a.vol<=0)return r;
  r[1]=below(a.price,a.avg);r[2]=below(a.price,a.open);r[3]=below(a.price,a.prev);
  boolean range=pos(a.high)&&pos(a.low)&&a.high>=a.price&&a.low<=a.price;
  if(range){r[5]=(a.high-a.price)/a.high>=0.01-1e-12?YES:NO;if(a.high>a.low)r[6]=(a.price-a.low)/(a.high-a.low)<=0.2+1e-12?YES:NO;}
  boolean pair=b!=null&&a.day!=null&&a.day.equals(b.day)&&a.trade>b.trade&&a.trade-b.trade<=60000000L&&b.vol>0&&a.vol>=b.vol&&pos(b.price);
  if(pair){
   r[0]=QuoteRules.weak(a.price,a.vol,a.trade,b.price,b.vol,b.trade)?YES:NO;
   if(range&&pos(b.low)&&b.low<=b.price&&a.low<=b.low&&pos(b.high)&&b.high>=b.price&&a.high>=b.high)r[4]=a.low<b.low?YES:NO;
   long dv=a.vol-b.vol;
   if(dv>0&&a.bid>=0&&a.ask>=0&&b.bid>=0&&b.ask>=0&&a.bid>=b.bid&&a.ask>=b.ask){
    long db=a.bid-b.bid,da=a.ask-b.ask;
    if(db<=dv&&da<=dv-db&&db+da>0)r[7]=(double)db/(db+da)>=0.6?YES:NO;
   }
  }
  return r;
 }
 private WeakSignals(){}
}
