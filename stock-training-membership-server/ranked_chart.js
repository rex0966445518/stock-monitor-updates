/* Formal chart renderer shares the private practice drawing and viewport algorithms.
 * The only input is server-authorized, already-revealed OHLCV; scores/actions remain on the server.
 */
(()=>{'use strict';
const $=id=>document.getElementById(id),time=m=>String(Math.floor(m/60)).padStart(2,'0')+':'+String(m%60).padStart(2,'0'),fprice=p=>Number(p).toLocaleString('en-US',{maximumFractionDigits:4,useGrouping:false});
function dynDefaultView(period){return {count:period==='1'?52:period==='5'?45:35,end:0,follow:true};}
function dynBounds(total,view){
 if(total<=0)return {start:0,end:0,count:0};
 const count=Math.min(total,Math.max(Math.min(8,total),Math.round(view.count)));
 const end=view.follow?total:Math.max(count,Math.min(total,Math.round(view.end)));
 return {start:end-count,end,count};
}
function dynZoomView(total,view,scale,anchor=.5){
 if(total<=0||!Number.isFinite(scale)||scale<=0)return view;
 const old=dynBounds(total,view),count=Math.max(Math.min(8,total),Math.min(total,Math.round(old.count/scale)));
 const a=Math.max(0,Math.min(1,anchor)),end=view.follow?total:Math.max(count,Math.min(total,Math.round(old.start+old.count*a+count*(1-a))));
 return {count,end,follow:end===total};
}
function dynPanView(total,view,delta){
 const b=dynBounds(total,view),end=Math.max(b.count,Math.min(total,Math.round(b.end-delta)));
 return {count:view.count,end,follow:end===total};
}

let dynView=dynDefaultView('1'),dynShownCount=0,dynPlotWidth=1,dynPointers=new Map(),dynGesture=null,dynExpanded=false,dynQ=null,dynPeriod='1',busy=false,halted=false,timer=null,root=null,meta=null;
const dynReviewBars=q=>q.d.bars;
function dynIndicators(bars){
 const rsi=[],dif=[],dea=[],hist=[];let gain=0,loss=0,e12=null,e26=null,signal=null,sum12=0,sum26=0,sumSignal=0,signalCount=0;
 const rsiValue=()=>loss===0?(gain===0?50:100):100-100/(1+gain/loss);
 for(let i=0;i<bars.length;i++){
  const c=bars[i].c;let r=null,d=null,s=null;
  if(i>0){const change=c-bars[i-1].c,up=Math.max(0,change),down=Math.max(0,-change);if(i<=14){gain+=up;loss+=down;if(i===14){gain/=14;loss/=14;r=rsiValue();}}else{gain=(gain*13+up)/14;loss=(loss*13+down)/14;r=rsiValue();}}
  if(i<12){sum12+=c;if(i===11)e12=sum12/12;}else e12+=(c-e12)*2/13;
  if(i<26){sum26+=c;if(i===25)e26=sum26/26;}else e26+=(c-e26)*2/27;
  if(e12!==null&&e26!==null){d=e12-e26;if(signal===null){sumSignal+=d;signalCount++;if(signalCount===9)signal=sumSignal/9;}else signal+=(d-signal)*2/10;s=signal;}
  rsi.push(r);dif.push(d);dea.push(s);hist.push(s===null?null:d-s);
 }
 return {rsi,dif,dea,hist};
}
function dynIndicatorCanvas(id){
 const c=$(id),r=c.getBoundingClientRect(),W=r.width,H=r.height;
 if(!W||!H)return null;
 const dpr=Math.min(3,window.devicePixelRatio||1);c.width=Math.round(W*dpr);c.height=Math.round(H*dpr);
 const g=c.getContext('2d');g.scale(dpr,dpr);return {g,W,H};
}
function dynDrawIndicators(all,view,shadeIndex){
 const {rsi,dif,dea,hist}=dynIndicators(all),end=view.end-1;
 const fmtI=v=>Number.isFinite(v)?v.toFixed(2):'—';
 $('dynRsiValue').textContent=fmtI(rsi[end]);
 $('dynDifValue').textContent='DIF '+fmtI(dif[end]);
 $('dynDeaValue').textContent='DEA '+fmtI(dea[end]);
 $('dynHistValue').textContent='柱 '+fmtI(hist[end]);$('dynHistValue').className=Number.isFinite(hist[end])?(hist[end]>=0?'pos':'neg'):'';
 const shown=all.slice(view.start,view.end),first=shown[0],last=shown.at(-1);
 $('dynIndicatorTime').textContent=first&&last?(first.label||time(first.m))+' — '+(last.label||time(last.m))+' ｜ '+(dynPeriod==='D'?'日K':dynPeriod+'分K'):'等待題目';
 for(const id of ['dynRsi','dynMacd']){
  const p=dynIndicatorCanvas(id);if(!p)continue;const {g,W,H}=p,L=7,R=73,T=7,B=H-8,dx=(W-L-R)/view.count,x=i=>L+(i-view.start+.5)*dx;
  if(shadeIndex!==null){const cut=Math.max(L,Math.min(W-R,L+(shadeIndex-view.start+1)*dx));g.fillStyle='rgba(129,203,255,.09)';g.fillRect(cut,T,W-R-cut,B-T);}
  function guide(y,text,color='#263449'){g.strokeStyle=color;g.lineWidth=1;g.setLineDash([3,4]);g.beginPath();g.moveTo(L,y);g.lineTo(W-R,y);g.stroke();g.setLineDash([]);g.font='11px system-ui';g.textAlign='left';g.fillStyle='#9aabc0';g.fillText(text,W-R+4,Math.max(11,Math.min(H-3,y+4)));}
  function series(values,y,color){g.strokeStyle=color;g.lineWidth=1.6;g.beginPath();let started=false;for(let i=view.start;i<view.end;i++){const v=values[i];if(!Number.isFinite(v)){started=false;continue;}if(started)g.lineTo(x(i),y(v));else{g.moveTo(x(i),y(v));started=true;}}g.stroke();}
  function clipped(fn){g.save();g.beginPath();g.rect(L,T,W-L-R,B-T);g.clip();fn();g.restore();}
  function waiting(text){g.font='11px system-ui';g.fillStyle='#9aabc0';g.textAlign='left';g.fillText(text,L+6,T+12);}
  if(id==='dynRsi'){
   const y=v=>B-v/100*(B-T);
   for(const v of [70,50,30])guide(y(v),String(v),v===50?'#263449':'#5b4c76');
   clipped(()=>series(rsi,y,'#c9a5ff'));if(!Number.isFinite(rsi[end]))waiting('需至少15根K線');
  }else{
   const visible=[...dif.slice(view.start,view.end),...dea.slice(view.start,view.end),...hist.slice(view.start,view.end)].filter(Number.isFinite),lim=Math.max(.01,...visible.map(Math.abs))*1.12,y=v=>(T+B)/2-v/lim*(B-T)/2,zero=y(0);
   guide(zero,'0','#65758a');guide(y(lim),fmtI(lim));guide(y(-lim),fmtI(-lim));
   clipped(()=>{for(let i=view.start;i<view.end;i++){const v=hist[i];if(!Number.isFinite(v))continue;const Y=y(v),w=Math.max(1,dx*.65);g.fillStyle=v>=0?'#ff687a':'#38d7a0';g.globalAlpha=.72;g.fillRect(x(i)-w/2,Math.min(Y,zero),w,Math.max(1,Math.abs(Y-zero)));}g.globalAlpha=1;series(dif,y,'#e6bd72');series(dea,y,'#80b6ff');});
   if(!Number.isFinite(dea[end]))waiting('DIF需26根；訊號線需34根');
  }
 }
}
function dynDraw(){
 if(!dynQ)return;const q=dynQ,known=dynReviewBars(q),canvas=$('dynChart'),box=canvas.getBoundingClientRect(),W=box.width,H=box.height;if(!W||!H)return;
 const dpr=Math.min(3,window.devicePixelRatio||1);canvas.width=Math.round(W*dpr);canvas.height=Math.round(H*dpr);const g=canvas.getContext('2d');g.scale(dpr,dpr);
 let all=q.shown;
 dynShownCount=all.length;const view=dynBounds(all.length,dynView),a=all.slice(view.start,view.end);if(!a.length)return;
 $('dynViewStatus').textContent=(q.done?'全日檢討':dynView.follow?'跟盤中':'查看歷史')+'｜'+view.count+'/'+all.length+' 根';$('dynLive').classList.toggle('selected',dynView.follow);
 const L=8,R=74,T=24,B=H*.73,V=H*.91,hi=Math.max(...a.map(b=>b.h)),lo=Math.min(...a.map(b=>b.l)),pad=Math.max((hi-lo)*.11,.1),mx=hi+pad,mn=lo-pad,y=p=>T+(mx-p)/(mx-mn)*(B-T),dx=(W-L-R)/a.length,x=i=>L+(i+.5)*dx;dynPlotWidth=Math.max(1,W-L-R);
 g.font='12px system-ui';g.textAlign='left';g.textBaseline='alphabetic';for(let k=0;k<5;k++){const p=mx-(mx-mn)*k/4,Y=y(p);g.strokeStyle='#263449';g.setLineDash([3,4]);g.beginPath();g.moveTo(L,Y);g.lineTo(W-R,Y);g.stroke();g.setLineDash([]);g.fillStyle='#9aabc0';g.fillText(p.toFixed(2),W-R+4,Y+4);}
 let shadeIndex=null;if(q.done&&dynPeriod!=='D'){const exitM=q.d.bars[q.i].m,idx=all.findIndex(b=>dynPeriod==='5'?Math.ceil((b.m-540)/5)===Math.ceil((exitM-540)/5):b.m===exitM),cut=Math.max(L,Math.min(W-R,x(idx-view.start)+dx/2));if(idx>=0&&cut<W-R){shadeIndex=idx;g.fillStyle='rgba(129,203,255,.09)';g.fillRect(cut,T,W-R-cut,V-T);}if(idx>=view.start&&idx<view.end){const X=x(idx-view.start);g.strokeStyle='#eef4ff';g.setLineDash([4,4]);g.beginPath();g.moveTo(X,T);g.lineTo(X,V);g.stroke();g.setLineDash([]);}}
 const maxV=Math.max(1,...a.map(b=>b.v));a.forEach((b,i)=>{const X=x(i),w=Math.max(1,Math.min(26,dx*.74));g.fillStyle=g.strokeStyle=b.c>=b.o?'#ff687a':'#38d7a0';g.beginPath();g.moveTo(X,y(b.h));g.lineTo(X,y(b.l));g.stroke();g.fillRect(X-w/2,Math.min(y(b.o),y(b.c)),w,Math.max(1,Math.abs(y(b.c)-y(b.o))));g.globalAlpha=.65;g.fillRect(X-w/2,V-b.v/maxV*(V-B-8),w,b.v/maxV*(V-B-8));g.globalAlpha=1;});
 g.save();g.beginPath();g.rect(L,T,W-L-R,B-T);g.clip();
 for(const [n,color] of [[5,'#e6bd72'],[10,'#80b6ff']]){g.strokeStyle=color;g.lineWidth=1.2;g.beginPath();let started=false;for(let i=0;i<a.length;i++){const idx=view.start+i;if(idx<n-1)continue;const v=all.slice(idx-n+1,idx+1).reduce((s,b)=>s+b.c,0)/n;if(!started){g.moveTo(x(i),y(v));started=true;}else g.lineTo(x(i),y(v));}g.stroke();}g.restore();
 g.fillStyle='#9aabc0';g.textAlign='center';g.font='11px system-ui';for(const i of new Set([0,Math.floor((a.length-1)/2),a.length-1]))g.fillText(a[i].label||time(a[i].m),Math.max(27,Math.min(W-R-26,x(i))),H-7);
 function priceLine(p,color,text){if(p<mn||p>mx)return;const Y=y(p);g.strokeStyle=color;g.lineWidth=1;g.setLineDash([5,4]);g.beginPath();g.moveTo(L,Y);g.lineTo(W-R,Y);g.stroke();g.setLineDash([]);}
 function badge(text,X,Y,color,dark){g.font='bold 12px system-ui';g.textAlign='left';const w=g.measureText(text).width+12;X=Math.max(L,Math.min(W-w-3,X));Y=Math.max(2,Math.min(H-23,Y));g.fillStyle=color;g.fillRect(X,Y,w,20);g.fillStyle=dark?'#0b1320':'#fff';g.fillText(text,X+6,Y+14);}
 if(q.position){
 const p=q.position,color=p.side==='long'?'#ff687a':'#38d7a0';
 priceLine(p.price,color);
 const marks=[[p.time,p.price,color,false,p.side==='long'?'買入':'現賣沖']];if(q.result)marks.push([q.result.exitTime,q.result.exit,'#eef4ff',true,p.side==='long'?'賣出':'買回']);
 const labels=[];
 for(const [m,price,c,exit,label] of marks){const idx=dynPeriod==='D'?all.length-1:dynPeriod==='5'?all.findIndex(b=>Math.ceil((b.m-540)/5)===Math.ceil((m-540)/5)):all.findIndex(b=>b.m===m),i=idx-view.start;if(idx<0||i<0||i>=a.length||price<mn||price>mx)continue;const X=x(i),Y=y(price);g.strokeStyle=c;g.setLineDash([3,4]);g.beginPath();g.moveTo(X,T);g.lineTo(X,V);g.stroke();g.setLineDash([]);g.fillStyle=c;g.beginPath();if(exit){g.moveTo(X,Y-5);g.lineTo(X+5,Y);g.lineTo(X,Y+5);g.lineTo(X-5,Y);g.closePath();}else g.arc(X,Y,5,0,2*Math.PI);g.fill();const txt=label+' '+fprice(price);g.font='bold 12px system-ui';const labelWidth=g.measureText(txt).width+12;let labelX=Math.max(L,Math.min(W-R-labelWidth,X+6)),labelY=Math.max(2,Y-25);if(labels.some(l=>Math.abs(l.y-labelY)<22&&labelX<l.x+l.w&&labelX+labelWidth>l.x))labelY=Math.min(B-20,Y+8);labels.push({x:labelX,y:labelY,w:labelWidth});badge(txt,labelX,labelY,c,true);}
 }
 const price=known.at(-1).c,liveColor='#81cbff';priceLine(price,liveColor);
 const inRange=price>=mn&&price<=mx,Y=Math.max(T,Math.min(B,y(price)));
 badge((!inRange?(price>mx?'↑':'↓'):'')+fprice(price),W-R+1,Y-10,liveColor,true);
 dynDrawIndicators(all,view,shadeIndex);
}

function dynTouchSnapshot(){
 const a=[...dynPointers.values()];if(!a.length){dynGesture=null;return;}
 const rect=a[0].canvas.getBoundingClientRect(),center=a.length>=2?(a[0].x+a[1].x)/2:a[0].x;
 dynGesture={total:dynShownCount,view:{...dynView},x:center,anchor:Math.max(0,Math.min(1,(center-rect.left-8)/dynPlotWidth)),dist:a.length>=2?Math.max(5,Math.hypot(a[0].x-a[1].x,a[0].y-a[1].y)):0};
}

function stop(){clearTimeout(timer);timer=null;}
function schedule(){stop();if(busy||halted||document.hidden||dynPointers.size)return;const b=$('rank-first')||$('rank-step');if(!b)return;const d=b.id==='rank-first'?0:Number(b.form.elements.auto_delay?.value);if(b.id!=='rank-first'&&![.5,1,2.5,5].includes(d))return;timer=setTimeout(()=>{if(!document.hidden&&!busy&&!dynPointers.size)submit(b.form);},d*1000);}
function refreshStatus(msg){let el=$('rank-client-status');if(!el&&root){el=document.createElement('div');el.id='rank-client-status';el.setAttribute('role','status');root.prepend(el);}if(el)el.textContent=msg;}
function mapBars(rows){return rows.map(r=>({m:Number(r[0]),o:Number(r[1]),h:Number(r[2]),l:Number(r[3]),c:Number(r[4]),v:Number(r[5])}));}
function make(tag,id,label){const e=document.createElement(tag);if(id)e.id=id;if(label)e.textContent=label;return e;}
function control(id,label,click){const e=make('button',id,label);e.type='button';e.addEventListener('click',click);return e;}
function canvasIn(panel,id){const old=panel.querySelector('svg');const c=make('canvas',id);c.setAttribute('aria-label',old?.getAttribute('aria-label')||'行情圖');panel.append(c);return c;}
function setFull(on){dynExpanded=on;root?.classList.toggle('rank-full',on);document.body.classList.toggle('rank-full-body',on);if($('dynFull'))$('dynFull').textContent=on?'關閉大圖':'大圖模式';if(dynQ)dynDraw();}
function bindPanel(panel){
 panel.addEventListener('pointerdown',e=>{if(!dynQ||busy)return;e.preventDefault();stop();dynPointers.set(e.pointerId,{x:e.clientX,y:e.clientY,canvas:panel});try{panel.setPointerCapture(e.pointerId);}catch(_){}dynTouchSnapshot();});
 panel.addEventListener('pointermove',e=>{if(!dynPointers.has(e.pointerId)||!dynGesture)return;e.preventDefault();dynPointers.set(e.pointerId,{x:e.clientX,y:e.clientY,canvas:panel});const a=[...dynPointers.values()],s=dynGesture;
 if(a.length>=2&&s.dist){const distance=Math.max(5,Math.hypot(a[0].x-a[1].x,a[0].y-a[1].y));dynView=dynZoomView(s.total,s.view,distance/s.dist,s.anchor);}
 else if(a.length===1){const count=dynBounds(s.total,s.view).count;dynView=dynPanView(s.total,s.view,(a[0].x-s.x)/dynPlotWidth*count);}
 dynDraw();});
 for(const ev of ['pointerup','pointercancel','lostpointercapture'])panel.addEventListener(ev,e=>{if(dynPointers.delete(e.pointerId)){dynTouchSnapshot();if(!dynPointers.size)schedule();}});
 panel.addEventListener('wheel',e=>{if(!dynQ||busy)return;e.preventDefault();const r=panel.getBoundingClientRect();dynView=dynZoomView(dynShownCount,dynView,Math.exp(-Math.max(-100,Math.min(100,e.deltaY))*.007),(e.clientX-r.left-8)/dynPlotWidth);dynDraw();},{passive:false});
}
function mount(reset=false){
 root=document.querySelector('.ranked-trade');dynPointers.clear();dynGesture=null;
 const payload=root?.querySelector('[data-rank-payload]');if(!payload){dynQ=null;meta=null;setFull(false);schedule();return;}
 const prior=meta;meta=JSON.parse(payload.dataset.rankPayload);dynPeriod=meta.period;
 const bars=mapBars(meta.bars),shown=mapBars(meta.shown);
 if(dynPeriod==='D')shown[0].label=meta.done?'當日完整':'當日截至目前';
 dynQ={d:{bars},shown,i:meta.idx,done:meta.done,position:meta.entry?{side:meta.side,time:meta.entry[0],price:Number(meta.entry[4])}:null,result:meta.exit&&meta.entry?{exitTime:meta.exit[0],exit:Number(meta.exit[4])}:null};
 if(reset||!prior||prior.id!==meta.id||prior.period!==meta.period||prior.done!==meta.done){dynView=dynDefaultView(dynPeriod);if(meta.done||meta.view==='all')dynView.count=shown.length;else if(meta.view==='30')dynView.count=30;}
 const tools=root.querySelector('.rank-tools');const links=[...tools.querySelectorAll('a')];links.slice(3).forEach(a=>a.hidden=true);
 const redraw=()=>dynDraw();
 const plus=control('dynPlus','＋',()=>{dynView=dynZoomView(dynShownCount,dynView,1.4);redraw();});
 const minus=control('dynMinus','－',()=>{dynView=dynZoomView(dynShownCount,dynView,1/1.4);redraw();});
 plus.setAttribute('aria-label','放大K線');minus.setAttribute('aria-label','縮小K線');
 tools.append(minus,plus,control('dynLive','回到最新',()=>{dynView={...dynView,follow:true,end:dynShownCount};redraw();}),control('dynFull','大圖模式',()=>setFull(!dynExpanded)),control('dynReviewAll','全圖',()=>{dynView={count:dynShownCount,end:dynShownCount,follow:true};redraw();}),make('small','dynViewStatus'));
 const chart=root.querySelector('.rank-chart'),rsi=root.querySelector('.rank-indicator:not(.macd)'),macd=root.querySelector('.rank-indicator.macd');
 const rhead=rsi.querySelector('.rank-indicator-head'),mhead=macd.querySelector('.rank-indicator-head');rhead.replaceChildren(make('strong',null,'RSI(14)'),make('span','dynRsiValue','—'),make('small',null,'30 / 50 / 70'));
 mhead.replaceChildren(make('strong',null,'MACD(12,26,9)'),make('span','dynDifValue','DIF —'),make('span','dynDeaValue','DEA —'),make('span','dynHistValue','柱 —'));
 macd.append(make('small','dynIndicatorTime'));
 const canvases=[canvasIn(chart,'dynChart'),canvasIn(rsi,'dynRsi'),canvasIn(macd,'dynMacd')];canvases.forEach(bindPanel);
 root.classList.add('rank-interactive');setFull(dynExpanded);schedule();
}
async function navigate(url,body=null){
 if(busy||halted)return;busy=true;stop();dynPointers.clear();dynGesture=null;
 const oldScroll=window.scrollY,oldInner=root?.scrollTop||0;
 try{
  const response=await fetch(url,{method:body?'POST':'GET',body:body||undefined,credentials:'same-origin',cache:'no-store'});
  const next=new DOMParser().parseFromString(await response.text(),'text/html').querySelector('.ranked-trade');
  if(!response.ok||!next)throw Error('request');
  if(!root)throw Error('missing trade');
  root.replaceWith(document.importNode(next,true));mount();if(dynExpanded)root.scrollTop=oldInner;else window.scrollTo(0,oldScroll);
 }catch(e){refreshStatus('操作結果尚未確認，請重新整理正式操盤（不會自動重送下單）。');const link=make('a',null,'重新整理正式操盤');link.href='/?screen=trade';$('rank-client-status')?.append(' ',link);halted=true;busy=false;return;}
 busy=false;schedule();
}
function submit(form){const params=new URLSearchParams(new FormData(form));navigate('/',params);}
document.addEventListener('submit',e=>{if(!e.target.closest('.ranked-trade'))return;e.preventDefault();submit(e.target);});
document.addEventListener('click',e=>{const a=e.target.closest('.rank-tools a');if(!a||!a.closest('.ranked-trade'))return;e.preventDefault();navigate(a.href);});
document.addEventListener('visibilitychange',schedule);window.addEventListener('pagehide',stop);window.addEventListener('resize',()=>{if(dynQ)dynDraw();});
mount(true);
})();
