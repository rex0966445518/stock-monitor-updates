package com.rex.sixstocks;
import android.content.*;import android.app.job.*;import org.json.*;
import java.util.concurrent.atomic.AtomicBoolean;
public class HistorySync {
 static final AtomicBoolean running=new AtomicBoolean(false);
 interface Progress{void update(String message);}
 static void schedule(Context c){JobScheduler s=(JobScheduler)c.getSystemService(Context.JOB_SCHEDULER_SERVICE);s.schedule(new JobInfo.Builder(846,new ComponentName(c,HistoryJob.class)).setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).setPersisted(true).setPeriodic(6*60*60*1000L).build());}
 static void sync(Context c,boolean force,Progress progress){
  if(!running.compareAndSet(false,true)){progress.update("歷史補抓進行中，完成後重新選取日期");return;}
  android.content.SharedPreferences prefs=c.getSharedPreferences("history",0);
  try{long last=prefs.getLong("lastSuccess-v58",0);if(!force&&System.currentTimeMillis()-last<6*3600000L){progress.update("歷史已保存；可按補抓更新");return;}
   HistoryStore store=new HistoryStore(c.getFilesDir());int ok=0,records=0;
   for(String symbol:HistoryStore.SYMBOLS){if(Thread.currentThread().isInterrupted())break;try{JSONObject intra=MainActivity.fetchYahooInterval(symbol,"5m","1mo");JSONObject daily=MainActivity.fetchYahooInterval(symbol,"1d","1mo");int n=store.ingest(symbol,intra,daily,System.currentTimeMillis()/1000);if(n>0){ok++;records+=n;}}catch(Exception ignored){}progress.update("歷史補抓："+ok+" / 8 支成功，"+records+" 筆日紀錄");}
   if(ok==8)prefs.edit().putLong("lastSuccess-v58",System.currentTimeMillis()).apply();
   progress.update("補抓完成："+ok+" / 8 支，"+records+" 筆日紀錄"+(ok<8?"；其餘來源缺資料或連線失敗，可稍後重試":""));
  }finally{running.set(false);}
 }
}
