const fs=require('fs'),os=require('os'),path=require('path'),assert=require('assert'),cp=require('child_process');
const dir=fs.mkdtempSync(path.join(os.tmpdir(),'wick-ui-'));
try{
 const assets=path.resolve(__dirname,'../app/src/main/assets');
 fs.copyFileSync(path.join(assets,'radar.js'),path.join(dir,'radar.js'));
 let html=fs.readFileSync(path.join(assets,'index.html'),'utf8');
 const stub='<script>localStorage.clear();window.testRunning=false;window.Native={monitorStatus:()=>JSON.stringify({running:window.testRunning,status:"fixture",rows:{}}),hasQuoteKey:()=>true};</script>';
 const checks='<script>'+"\ntry {\n let count=0;function check(ok,msg){if(!ok)throw Error(msg);count++}\n all=Array.from({length:22},(_,i)=>({code:String(1000+i),name:'fixture '+i,m:'tse',d:'20261130',o:10,h:12,l:9,c:11,v:2000000-i,ratio:1/3,multiple:1}));\n $('red').checked=false;$('green').checked=false;syncWick();render();\n const btn=i=>$('results').querySelector('[data-watch=\"tse_'+(1000+i)+'\"]');\n check(btn(0).textContent.includes('加入監控'),'initial add');\n for(let i=0;i<6;i++)btn(i).click();\n check(Object.keys(watch).length===6,'sixth add');\n check(btn(5).disabled&&btn(5).className==='joined'&&btn(5).textContent.includes('已加入'),'joined state');\n check($('watchCount').textContent.includes('6/20'),'visible count');\n check(JSON.parse(localStorage.getItem('watch'))['tse_1005'].code==='1005','persisted');\n $('addAll').click();\n check(Object.keys(watch).length===20,'batch cap');\n check(btn(20).disabled&&btn(20).textContent.includes('已滿'),'full state');\n $('watch').querySelector('button').click();\n check(Object.keys(watch).length===19,'removed');\n check(!btn(0).disabled&&btn(0).textContent.includes('加入監控'),'restored button');\n btn(20).click();check(Object.keys(watch).length===20,'readd');\n render();check(btn(20).className==='joined','rerender sync');\n $('watch').querySelector('button').click();\n window.testRunning=true;monitorStatus();\n check(btn(21).disabled&&btn(21).textContent.includes('停止監控'),'running lock');\n check($('watchEditHint').textContent.includes('運作中'),'running hint');\n window.testRunning=false;monitorStatus();check(!btn(21).disabled,'stop unlock');\n document.body.setAttribute('data-wick-ui-result','PASS:'+count);\n} catch(e) {document.body.setAttribute('data-wick-ui-result','FAIL:'+e.message)}\n"+'</script>';
 html=html.replace('<script src="radar.js"></script>',stub+'<script src="radar.js"></script>'+checks);
 fs.writeFileSync(path.join(dir,'index.html'),html);
 const chrome=process.env.CHROME_BIN||'google-chrome';
 const r=cp.spawnSync(chrome,['--headless','--no-sandbox','--disable-gpu','--disable-dev-shm-usage','--no-first-run','--user-data-dir='+path.join(dir,'chrome-profile'),'--dump-dom','file://'+path.join(dir,'index.html')],{encoding:'utf8',timeout:60000,maxBuffer:4000000});
 if(r.error)throw r.error;
 assert.equal(r.status,0,r.stderr);
 const result=r.stdout.match(/data-wick-ui-result="([^"]+)"/)?.[1];
 assert.equal(result,'PASS:14','Browser UI result: '+result);
 console.log('14 headless browser watch-list UI assertions passed (fixture data, not Android device)');
}finally{fs.rmSync(dir,{recursive:true,force:true})}
