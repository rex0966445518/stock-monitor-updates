"""Exercise the actual game assets in two APKs. Use only offline test data."""
import mimetypes, os, sys, json
from zipfile import ZipFile
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright
BASE='https://appassets.androidplatform.net/assets/'
STUB=r"""
let seed=1234;Math.random=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)/4294967296);
let ticks=0, idx=0, timers=new Map();
Object.defineProperty(performance,'now',{value:()=>ticks});
window.requestAnimationFrame=fn=>{timers.set(++idx,fn);return idx};
window.cancelAnimationFrame=id=>timers.delete(id);
window.tick=()=>{ticks+=50;const q=Array.from(timers.values());timers.clear();q.forEach(fn=>fn(ticks))};
window.calls=[];
window.Daily={
 speak(){},listen(){},silence(){},exitGame(){},gameMusic(){},quietGame(){},gameSound(){},
 readCheckpoint:()=>sessionStorage.getItem('saved')||'',
 storeCheckpoint:raw=>{if(window.full)return false;sessionStorage.setItem('saved',raw);return true},
 requestUpdate:local=>calls.push(local?'file':'online'),
 requestProgressFile:()=>{throw Error('No manual restore allowed')}
};
"""
FIXTURE=r"""wheel=>{
 for(let i=0;i<32;i++)record(i,i%7!==0);
 Object.assign(S,{coins:1000000.5,shields:1,haste:2,buff:[2,3,1],notes:{'0-1':'旅遊練習'},done:{'0-1':true},
  best:3,kills:99,bosses:3,remind:'07:30',cleared:4,zone:2,
  learned:[0,1,2],spell:2,owned:[0,1,39,67],weapon:67,paid:{67:142200},
  gear:{armor:[1,2,3,4,5],on:[1,2,0,4,5],ring:[1,0,1,2,0],bag:[[0,1,0,0,0]],pets:[1,2,7],pet:7},
  party:[1,7],guards:[1],training:{1:[2,1,1],2:[0,0,0],7:[1,2,0]},crew:[0,1,2,3,4],deployed:[0,1,2,3,4]});
 // Older Camp releases have no worker progression. A newer profile uses
 // distinct levels for all five workers so incorrect indexing is visible.
 if('crewLevels' in S){
    if(JSON.stringify(S.crewLevels)!==(typeof medic==='undefined'?'[1,1,1,1,1]':'[1,1,1,1,1,1]'))throw Error('Non-default worker levels');
    S.crewLevels=[2,4,3,6,7];
 }
 Object.assign(S.pref,{interval:25,autoFire:false,quizRead:false,music:false,sound:false});
 if('difficulty' in S.pref)S.pref.difficulty=2;
 if(typeof forge!=='undefined'){
    S.pills=[400,30,50];S.skyRank=12;S.weapon=98;
    S.owned.push(86,98);S.copies={86:1,98:1};S.bound={98:2};S.paid[86]=1096000;
    S.training[7]=[7,6,8];
 }
 if('wheelLevel' in S){
    S.wheelLevel=7;S.pillRanks[8]=[3,4,0];S.pillRank=10;
    S.cleared=13;S.zone=10;
 }
 if(typeof medic!=='undefined'){
    S.crew.push(5);S.deployed.push(5);S.crewLevels.push(4);
    S.pills.push(3);S.pillRanks[8].push(2);
 }
 if(typeof heroKit!=='undefined'){
    S.pills.push(7);S.pillRanks[8].push(3);
    S.heroKit.ammo=[3,4,6,7];S.heroKit.spells[2]={on:true,rate:3,power:9};
 }
 launch(ids(0,0),NAMES[0],0);
 // Allow construction and a complete first factory cycle at the new 5s rate.
 for(let n=0;n<200;n++)tick();
 R.camp.sites[2].lv=3;
 R.camp.sites[2].age=39;
 // Exercise multiple tracks above the old cap on a Camp release which has them.
 if(typeof industry!=='undefined'){
    for(const i of [1,2,3,4]) {
       const b=R.camp.sites[i];
       if(i!==2)b.lv=12+i;
       b.speed=14+i;
    }
 }
 if(typeof vaultLine!=='undefined'){
    const oldCash=S.coins;S.coins=24000.5;
    camp.show(2);$('vaultLine').click();$('vaultLine').click();
    if(!R.camp.vaultLine.paused||R.camp.vaultLine.built!==2||S.coins!==.5)throw Error('Vault fixture');
    S.coins=oldCash-24000;nextStage();
 }
 S.coins=typeof forge!=="undefined"?100000000.5:Math.floor(S.coins)+.5;
 if(typeof battlePace!=='undefined'){R.battleSpeed=5;R.hp=146}
 R.time=68;R.elapsed=18;R.spawned=1;
 if(wheel){
    R.defeated=[1];R.bosses=1;R.wheel={number:1,angle:72,x:0,y:0,coins:0};
    prizeWheel.show();$('haltWheel').click();
    if(R.wins[1]!==30000)throw Error('Reward missing');
 }else{
    R.bossState={x:0,y:-80,hp:533,max:2400,number:1,next:70,rage:true,frostUntil:0};
 }
 pauseMenu();settings(true);
 const initial=JSON.stringify(S);
 window.full=true;$('installNew').click();
 if(calls.length||$('installNew').disabled)throw Error('Update started without a backup');
 window.full=false;$('installNew').click();$('installNew').click();
 if(calls.join()!=='online'||Daily.readCheckpoint()!==initial||localStorage.getItem('daily-blade-v1')!==initial)
     throw Error('Snapshot mismatch or duplicate update');
 return JSON.parse(initial);
}"""
def ensure(yes,problem):
    if not yes:raise ValueError(problem)

def retained(old,new,where='progress'):
    if isinstance(old,dict):
        ensure(isinstance(new,dict),where)
        for key,value in old.items():
            ensure(key in new,where+'.'+key+' missing')
            retained(value,new[key],where+'.'+key)
    elif isinstance(old,list):
        ensure(isinstance(new,list) and len(old)==len(new),where)
        for i,v in enumerate(old):retained(v,new[i],where+'['+str(i)+']')
    else:
        ensure(old==new and isinstance(old,bool)==isinstance(new,bool),where+' changed')

def run(browser,old,new,case):
    ctx=browser.new_context(viewport={'width':390,'height':830},service_workers='block')
    p=ctx.new_page()
    archive=old
    errors=[]
    p.on('pageerror',lambda err:errors.append(str(err)))
    def serve(route):
        url=route.request.url
        name=urlparse(url).path.lstrip('/')
        if not url.startswith(BASE) or '..' in name or name not in archive.namelist():return route.abort()
        route.fulfill(status=200,content_type=mimetypes.guess_type(name)[0] or 'application/octet-stream',
            headers={'cache-control':'no-store'},body=archive.read(name))
    p.route('**/*',serve)
    p.add_init_script(STUB)
    p.goto(BASE+'index.html')
    ev=p.evaluate
    wheel=case=='wheel'
    # Preserve both claimed and unclaimed Camp supplies. Spending below 3M must
    # never trigger another payment when an installed Camp app is updated.
    claimed=case in ('normal','newer')
    if claimed:ev("$('claimCampCredit').click()")
    before=ev(FIXTURE,wheel)
    if old.filename==new.filename:
        retained([2,4,3,6,7,4],before.get('crewLevels'),'advanced worker fixture')
    ensure(before['campCredit']==claimed,'Invalid credit state')
    ensure(before['run']['bankIncome']>0 and before['coins']%1==.5 and before['run']['camp']['troops'],'Incomplete test state')
    if case=='fallback':ev("localStorage.clear()")
    if case=='newer':
        before=ev("()=>{S.notes['0-1']='更新檢查之後的筆記'; S.coins+=19;save();return S}")
    archive=new
    p.reload()
    import copy
    expected=copy.deepcopy(before)
    levels=expected.setdefault('crewLevels',[1]*5)
    if len(levels)==5:levels.append(1)
    for row in [expected['pills'],*expected['pillRanks']]:
        if len(row) in (3,4):row.extend([0]*(5-len(row)))
    expected.setdefault('heroKit',dict(ammo=[0]*4,spells=[dict(on=False,rate=0,power=0) for _ in range(5)]))
    ensure(ev('getStats().stride')==(1041 if 'heroKit' in before else 0),'Flying pill migration')
    retained(expected,ev('S'))
    retained(expected,ev("JSON.parse(localStorage.getItem('daily-blade-v1'))"))
    ensure(ev("getStats().guard")== (975 if 5 in before['deployed'] else 0),'Unexpected pill reduction')
    retained(levels,ev('S.crewLevels'),'worker levels')
    retained(levels,ev("JSON.parse(localStorage.getItem('daily-blade-v1')).crewLevels"),'saved worker levels')
    ensure(ev("pageName==='home'&&!!S.run&&!document.querySelector('.homeTransfer')"),'Migration prompt')
    ensure(ev("!!$('claimCampCredit')") != claimed,'Unexpected supply prompt')
    ensure(ev('S.wheelLevel')==before.get('wheelLevel',1),'Wheel level mismatch')
    if 'wheelLevel' in before:
        ensure(ev("S.zone===10 && S.cleared===13 && S.pillRank===10 && pills.stats().atk===42000 && pills.stats().def===2300"), 'Advanced progress')
    ev("resumeRun()")
    ensure(ev("R.battleSpeed")==before['run'].get('battleSpeed',1),'Battle speed reset')
    if 'skyRank' in before:
        ensure(ev("getStats().maxHp===1100 && R.hp===146 && forge.count(98)===2 && forge.salable(98)===0 && forge.salable(86)===2 && getStats().gun.sky===12 && legion.pet(7).shots===9"),'Forge or training migration')
    else:
        ensure(ev("!S.skyRank && getStats().maxHp===100 && forge.count(67)===1 && forge.salable(67)===1"),'Legacy attributes changed')
    ensure(ev('R.difficulty')==before['run'].get('difficulty',1),'Changed difficulty on resume')
    if 'vaultLine' in before['run']['camp']:
        retained(before['run']['camp']['vaultLine'],ev('R.camp.vaultLine'),'saved construction plan')
    ensure(ev('R.time===68 && R.camp.sites[2].lv===3 && R.camp.sites[2].age===39 && !S.pref.autoFire'),'Battle reset')
    ev('camp.prepare();camp.prepare()')
    retained(before['run']['camp']['troops'],ev('R.camp.troops'),'resumed troops')
    sites=before['run']['camp']['sites']
    moved=max(5,*map(int,sites))+1
    for key,site in sites.items():
        if key=='5' and site['kind']!=5:key=str(moved)
        after=ev("key=>R.camp.sites[key]",key)
        ensure(after.get('foreman')==levels[site['kind']],'Missing worker level on resumed site '+key)
        for k in ['lv','speed','hp','age','kind','capacity','x','y','build','bank','cd']:
            if k in site:retained(site[k],after.get(k),'resumed site '+key+'.'+k)
    ensure(ev("S.coins")==before['coins'],'Coins changed while resuming')
    if wheel:
        ensure(ev("stage==='wheel' && R.wheel.coins===30000 && !!$('haltWheel').hidden"),'Reward reset')
        ev("$('haltWheel').click();$('leaveWheel').click();pauseMenu()")
        ensure(ev('S.coins')==before['coins'],'Duplicate wheel payment')
    else:
        ensure(ev("stage==='play'&&R.bossState.hp===533&&R.bossState.max===2400"),'Boss health reset')
        ev("tick();pauseMenu()")
        ensure(ev('R.time>68'),'Cannot resume')
    # A fresh battle keeps permanent levels but discards the old temporary
    # purchases. Opening the next battle must not re-charge the player.
    coins=ev('S.coins')
    ev("launch(ids(0,0),NAMES[0],0);restartBattle()")
    ensure(ev('R.difficulty')==before['pref'].get('difficulty',1),'Changed next difficulty')
    ensure(ev('R.battleSpeed===1 && R.hp===getStats().maxHp'),'New battle speed or health')
    ensure(ev('!R.camp.vaultLine'),'Stale perimeter on restart')
    ensure(ev('S.coins')==coins,'Unexpected price for inherited levels')
    retained(levels,ev('S.crewLevels'),'next battle worker levels')
    retained(before['crew'],ev('S.crew'),'worker ownership')
    retained(before['deployed'],ev('S.deployed'),'worker deployment')
    for i in before['deployed']:
        level=levels[i]
        b=ev("i=>R.camp.sites[i]",i)
        ensure((b['foreman'],b['lv'],b['speed'])==(level,level,level if i else 1),'New site inheritance '+str(i))
    ensure(not errors,str(errors[:2]))
    print('PASS',case, len(before),'profile fields,',len(before['run']),'battle fields, workers',levels)
    p.unroute_all(behavior='wait')
    ctx.close()

if __name__=='__main__':
    with ZipFile(sys.argv[1]) as old,ZipFile(sys.argv[2]) as new,sync_playwright() as pw:
        b=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'),headless=True)
        for case in ['normal','fallback','newer','wheel']:run(b,old,new,case)
        b.close()
