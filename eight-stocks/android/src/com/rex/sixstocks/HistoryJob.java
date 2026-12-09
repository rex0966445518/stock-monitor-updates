package com.rex.sixstocks;
import android.app.job.*;
public class HistoryJob extends JobService {
 Thread worker;
 public boolean onStartJob(JobParameters p){worker=new Thread(()->{HistorySync.sync(getApplicationContext(),false,s->{});jobFinished(p,false);});worker.start();return true;}
 public boolean onStopJob(JobParameters p){if(worker!=null)worker.interrupt();return true;}
}
