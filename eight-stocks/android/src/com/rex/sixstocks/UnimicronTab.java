package com.rex.sixstocks;

import android.content.Intent;
import android.net.Uri;
import android.os.Handler;
import android.view.View;
import android.widget.*;
import java.time.*;

import java.util.Locale;
import java.util.concurrent.*;
import org.json.*;

final class UnimicronTab {
    private static final ZoneId TAIPEI = ZoneId.of("Asia/Taipei");
    private static final ZoneId NEW_YORK = ZoneId.of("America/New_York");
    private static final String[] SYMBOLS = {"NVDA","AVGO","^SOX","MSFT","GOOGL","AMZN","META"};
    private static final String[] NAMES = {"輝達","博通","費城半導體指數","微軟","Alphabet A","亞馬遜","Meta"};
    private final MainActivity app;
    final LinearLayout layout;
    private final ScrollView home, page;
    private final Button homeTab, watchTab;
    private final TextView price, timestamp;
    private final TextView[] prices = new TextView[7], dates = new TextView[7];
    private final boolean[] loading = new boolean[8];
    private final long[] retryAt = new long[8];
    private final Handler handler = new Handler();
    private final ExecutorService workers = Executors.newFixedThreadPool(4);
    private final Runnable tick = this::refresh;
    boolean selected;
    private boolean active;
    private long lastTrade;

    UnimicronTab(MainActivity activity, ScrollView dashboard) {
        app = activity;
        home = dashboard;
        layout = column();
        layout.setBackgroundColor(app.bg);
        LinearLayout tabs = new LinearLayout(app);
        layout.addView(tabs);
        homeTab = tab(tabs, "總覽", false);
        watchTab = tab(tabs, "欣興 3037", true);
        homeTab.setEnabled(false);
        layout.addView(home);
        page = new ScrollView(app);
        layout.addView(page);
        page.setVisibility(View.GONE);
        LinearLayout body = column();
        int pad = app.dp(14);
        body.setPadding(pad,pad,pad,pad);
        page.addView(body);
        app.add(body,"欣興 3037",24,-1);
        LinearLayout live = tile(body);
        app.add(live,"最新成交價 · 新台幣",14,app.muted);
        price = app.add(live,"—",26,-1);
        timestamp = app.add(live,"等待行情",13,app.muted);
        Button chart = new Button(app);
        chart.setText("TradingView 走勢圖");
        chart.setOnClickListener(v -> {
            try { app.startActivity(new Intent(Intent.ACTION_VIEW,Uri.parse("https://tw.tradingview.com/symbols/TWSE-3037/"))); }
            catch (android.content.ActivityNotFoundException e) { Toast.makeText(app,"找不到瀏覽器",Toast.LENGTH_SHORT).show(); }
        });
        live.addView(chart);
        app.add(body,"台股開盤前 · 美股收盤",19,-1);
        app.add(body,"正常盤收盤價與較前收漲跌幅，美股休市沿用最近交易日。",13,app.muted);
        LinearLayout row = null;
        for (int i=0;i<SYMBOLS.length;i++) {
            if (i%2==0) { row=new LinearLayout(app); body.addView(row); }
            LinearLayout card=tile(row);
            card.setLayoutParams(new LinearLayout.LayoutParams(0,-2,1));
            app.add(card,SYMBOLS[i].replace("^","")+" · "+NAMES[i],15,-1);
            prices[i]=app.add(card,"—",17,-1);
            dates[i]=app.add(card,"等待行情",12,app.muted);
            if (i==6) row.addView(new View(app),new LinearLayout.LayoutParams(0,1,1));
        }
    }
    private LinearLayout column() { LinearLayout box=new LinearLayout(app); box.setOrientation(1); return box; }
    private LinearLayout tile(LinearLayout parent) {
        LinearLayout box=column(); app.sectionStyle(box); parent.addView(box); return box;
    }
    private Button tab(LinearLayout parent,String title,boolean open) {
        Button button=new Button(app); button.setText(title);
        parent.addView(button,new LinearLayout.LayoutParams(0,-2,1));
        button.setOnClickListener(v -> {
            selected=open;
            page.setVisibility(open?View.VISIBLE:View.GONE);
            home.setVisibility(open?View.GONE:View.VISIBLE);
            homeTab.setEnabled(open); watchTab.setEnabled(!open);
            if(open) refresh(); else { handler.removeCallbacks(tick); app.refresh(); }
        });
        return button;
    }
    void resume() { active=true; if(selected) refresh(); }
    void pause() { active=false; handler.removeCallbacks(tick); }
    void close() { pause(); workers.shutdownNow(); }
    private void refresh() {
        handler.removeCallbacks(tick);
        if(!active || !selected) return;
        handler.postDelayed(tick,5000);
        long now=System.currentTimeMillis();
        for(int i=0;i<8;i++) if(!loading[i] && now>=retryAt[i]) {
            final int slot=i;
            loading[i]=true;
            workers.execute(() -> {
                String[] data=null;
                try { data=slot==0?localQuote():usClose(slot-1,Instant.now()); } catch(Exception ignored) {}
                final String[] result=data;
                handler.post(() -> {
                    if(app.isDestroyed()) return;
                    loading[slot]=false;
                    retryAt[slot]=System.currentTimeMillis()+(slot==0?5000:result==null?30000:60000);
                    TextView value=slot==0?price:prices[slot-1], date=slot==0?timestamp:dates[slot-1];
                    if(result==null) {
                        if(!date.getText().toString().contains("更新失敗"))
                            date.append(" · 更新失敗，稍後重試");
                    } else {
                        value.setText(result[0]); date.setText(result[1]);
                        value.setTextColor("up".equals(result[2])?app.red:"down".equals(result[2])?app.green:-1);
                    }
                });
            });
        }
    }
    private String[] localQuote() throws Exception {
        JSONObject m=app.fetchUnimicron().getJSONObject("meta");
        if(!"3037.TW".equals(m.getString("symbol"))) throw new IllegalArgumentException();
        long time=m.getLong("regularMarketTime");
        double last=m.getDouble("regularMarketPrice");
        if(time<=0 || time>Instant.now().getEpochSecond()+60 || !(last>0)) throw new IllegalArgumentException();
        if(time<lastTrade) throw new IllegalArgumentException();
        lastTrade=time;
        String source=m.optString("source","Yahoo Finance · 可能延遲");
        return new String[]{app.num(last), app.time(time,"yyyy/MM/dd HH:mm:ss")+" 台北時間\n"+source+" · 最近成交", ""};
    }
    static String[] usClose(int i, Instant now) throws Exception {
        JSONObject bars=MainActivity.fetchYahooInterval(SYMBOLS[i].replace("^","%5E"),"1d","1mo");
        JSONObject meta=bars.getJSONObject("meta");
        if(!SYMBOLS[i].equals(meta.getString("symbol"))) throw new IllegalArgumentException();
        JSONArray times=bars.getJSONArray("timestamp");
        JSONArray closes=bars.getJSONObject("indicators").getJSONArray("quote").getJSONObject(0).getJSONArray("close");
        LocalDate target=now.atZone(TAIPEI).toLocalDate();
        // During the Taiwan session retain its opening snapshot. At night, monitor the next opening.
        if(now.atZone(TAIPEI).toLocalTime().isAfter(LocalTime.of(13,30))) target=target.plusDays(1);
        Instant opening=target.atTime(9,0).atZone(TAIPEI).toInstant();
        Instant cutoff=now.isBefore(opening)?now:opening;
        for(int k=times.length()-1;k>0;k--) {
            LocalDate day=Instant.ofEpochSecond(times.getLong(k)).atZone(NEW_YORK).toLocalDate();
            if(day.atTime(16,0).atZone(NEW_YORK).toInstant().isAfter(cutoff)) continue;
            double last=closes.optDouble(k), prev=closes.optDouble(k-1);
            if(!(last>0 && prev>0)) throw new IllegalArgumentException();
            return new String[]{String.format(Locale.US,"%,.2f  %+.2f%%",last,100*(last/prev-1)),
                day+" 美東 · "+(i==2?"指數點":"USD"),last>prev?"up":last<prev?"down":""};
        }
        throw new IllegalArgumentException();
    }
}
