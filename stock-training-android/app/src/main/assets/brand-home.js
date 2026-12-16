(function(){
  'use strict';
  if(!document.getElementById('king-member-home')||document.getElementById('king-v033-hero'))return;
  var norm=function(t){return (t||'').replace(/[\s・·．。｜|]/g,'');};
  var scope=document.querySelector('main')||document.body;
  var leaves=Array.from(scope.querySelectorAll('*')).filter(function(el){
    return el.children.length===0&&norm(el.textContent)==='模擬動畫非實際獲利';
  });
  var target=null;
  for(var leaf of leaves){
    for(var e=leaf.parentElement;e&&e!==scope&&e!==document.body;e=e.parentElement){
      var t=norm(e.textContent);
      if(/歡迎|私人操練|正式操盤|排行榜|一鍵更新/.test(t)||e.querySelector('form,input,textarea,select,a[href]'))break;
      if(t.includes('未來當沖王')&&t.includes('模擬動畫非實際獲利')){target=e;break;}
    }
    if(target)break;
  }
  if(!target)return;
  var img=new Image();
  img.alt='未來當沖王：唐僧機器人觀看 K 線、買入、賣出、模擬獲利 +168000';
  img.width=351;img.height=261;
  img.style.cssText='display:block;width:100%;height:auto;border-radius:14px;';
  img.onload=function(){
    if(!target.isConnected||document.getElementById('king-v033-hero'))return;
    var card=document.createElement('section');card.id='king-v033-hero';
    card.style.cssText='box-sizing:border-box;width:100%;margin:0 0 14px;padding:9px;background:linear-gradient(140deg,#27162f,#101a2c);border:1px solid #57cbe5;border-radius:20px;overflow:hidden;text-align:center;';
    var sub=document.createElement('p');sub.textContent='AI 智能操練・短線實戰・雷允澤';sub.style.cssText='font-size:13px;color:#79dcef;margin:8px 0 4px;';
    var note=document.createElement('p');note.textContent='模擬動畫・非實際獲利';note.style.cssText='font-size:12px;color:#c3cde0;margin:4px 0 2px;';
    card.append(img,sub,note);target.replaceWith(card);
  };
  img.src=location.origin+'/__native_assets/monk-trading-v033.gif';
})();

(function(){
  var main=document.querySelector('main'), h=main&&main.querySelector(':scope > h1');
  if(h&&h.textContent.trim()==='AI 股市實戰操練神器')h.textContent='未來當沖王';
  var home=document.getElementById('member-home');
  if(!home)return;
  if(document.getElementById('future-king-theme'))return;
  var subtitle=main.querySelector(':scope > small');if(subtitle)subtitle.textContent='AI 智能實戰｜私人操練・正式排行';
  if(h)h.style.display='none';if(subtitle)subtitle.style.display='none';
  var style=document.createElement('style');style.id='future-king-theme';style.textContent=`
body{background:radial-gradient(ellipse at 10% 0%,#20164c 0%,#0c1730 40%,#080e1b 85%)!important}
main{padding:12px 12px 24px!important}
#member-home{padding:15px!important;background:linear-gradient(155deg,#111b35,#101525)!important;border:1px solid #42619b!important;border-radius:20px!important;box-shadow:0 0 16px #3869a733}
#member-home h2{font-size:clamp(19px,5vw,25px);color:#ffd783;margin:0 0 3px}
#member-home p{color:#bdcce4;margin:5px 0}
#member-home .hub{gap:12px;margin:12px 0}
#member-home .hub a{--accent:#ffbd4d;--glow:#704400;display:flex;min-height:132px;padding:13px 10px;border:1.5px solid var(--accent);border-radius:17px;background:linear-gradient(140deg,var(--glow),#10182d 65%);box-shadow:0 0 11px color-mix(in srgb,var(--accent) 27%,transparent),inset 0 0 16px #ffffff08;color:#f8fbff;overflow-wrap:anywhere}
#member-home .hub a:nth-child(2){--accent:#26e5ff;--glow:#075366}
#member-home .hub a:nth-child(3){--accent:#ff65c5;--glow:#60194d}
#member-home .hub a:nth-child(4){--accent:#bfa0ff;--glow:#3b246b}
#member-home .hub a span{font-size:34px;color:var(--accent);line-height:1.2;text-shadow:0 0 12px var(--accent)}
#member-home .hub a strong{font-size:clamp(17px,4.5vw,22px);color:#fff}
#member-home .hub a small{font-size:12px;color:#d3def3}
#future-king-update{display:block;border:1px solid #91f76a;border-radius:12px;padding:12px 8px;text-align:center;background:linear-gradient(110deg,#193b33,#142336);color:#b2ff84;text-decoration:none;font-weight:700;margin:10px 0;box-shadow:0 0 10px #91f76a26}
`;document.head.appendChild(style);
  var cards=home.querySelectorAll('.hub a');['▤','▥','♜','⚙'].forEach(function(icon,i){var s=cards[i]&&cards[i].querySelector('span');if(s)s.textContent=icon;});
  var update=document.createElement('a');update.id='future-king-update';update.href='/app/update';update.textContent='↻ 一鍵更新｜保留原有資料';var grid=home.querySelector('.hub');if(grid)grid.after(update);
})();