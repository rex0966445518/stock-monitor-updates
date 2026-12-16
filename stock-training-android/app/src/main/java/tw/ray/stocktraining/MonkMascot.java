package tw.ray.stocktraining;
import android.content.Context;
import android.view.View;
import android.view.animation.Animation;
import android.view.animation.AnimationSet;
import android.view.animation.ScaleAnimation;
import android.view.animation.TranslateAnimation;
import android.view.animation.AccelerateDecelerateInterpolator;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.view.Gravity;
final class MonkMascot {
 private MonkMascot(){}
 static int dp(Context c,int n){return Math.round(n*c.getResources().getDisplayMetrics().density);}
 static ImageView image(Context c){
  ImageView v=new ImageView(c);v.setImageResource(R.drawable.monk_robot);
  v.setScaleType(ImageView.ScaleType.FIT_CENTER);v.setContentDescription("唐僧機器人");v.setClickable(false);v.setFocusable(false);return v;
 }
 static void start(ImageView v){
  if(v==null||!v.isShown()||v.getAnimation()!=null)return;
  if(android.os.Build.VERSION.SDK_INT>=26&&!android.animation.ValueAnimator.areAnimatorsEnabled())return;
  float rise=dp(v.getContext(),2);
  TranslateAnimation bob=new TranslateAnimation(0,0,0,-rise);
  ScaleAnimation breath=new ScaleAnimation(1f,1.035f,1f,1.035f,Animation.RELATIVE_TO_SELF,.5f,Animation.RELATIVE_TO_SELF,.5f);
  for(Animation a:new Animation[]{bob,breath}){a.setDuration(1700);a.setRepeatMode(Animation.REVERSE);a.setRepeatCount(Animation.INFINITE);a.setInterpolator(new AccelerateDecelerateInterpolator());}
  AnimationSet set=new AnimationSet(false);set.addAnimation(bob);set.addAnimation(breath);v.startAnimation(set);
 }
 static void stop(ImageView v){if(v!=null)v.clearAnimation();}
 static LinearLayout strip(Context c,ImageView v,String label){
  LinearLayout bar=new LinearLayout(c);bar.setOrientation(LinearLayout.HORIZONTAL);bar.setGravity(Gravity.CENTER_VERTICAL);bar.setPadding(dp(c,9),dp(c,2),dp(c,9),dp(c,2));bar.setBackgroundColor(0xff171331);
  bar.addView(v,new LinearLayout.LayoutParams(dp(c,36),dp(c,36)));
  TextView t=new TextView(c);t.setText(label);t.setTextSize(12);t.setTextColor(0xffe9c77b);t.setPadding(dp(c,8),0,0,0);bar.addView(t);
  return bar;
 }
}
