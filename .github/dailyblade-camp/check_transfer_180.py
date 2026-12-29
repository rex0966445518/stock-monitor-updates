from progress import *
def check(browser,old,new,coins):
    def launch(archive):
        ctx=browser.new_context(viewport={'width':390,'height':830},service_workers='block')
        p=ctx.new_page()
        def serve(route):
            url=route.request.url
            name=urlparse(url).path.lstrip('/')
            if not url.startswith(BASE) or '..' in name or name not in archive.namelist(): return route.abort()
            route.fulfill(status=200,content_type=mimetypes.guess_type(name)[0] or 'application/octet-stream',
                headers={'cache-control':'no-store'},body=archive.read(name))
        p.route("**/*",serve)
        p.add_init_script(STUB+";window.Daily.requestProgressFile=write=>calls.push(write?'export':'import');")
        p.goto(BASE+'index.html')
        return ctx,p
    ctx,oldpage=launch(old)
    before=oldpage.evaluate(FIXTURE,False)
    oldpage.evaluate("v=>{S.coins=v;save()}",coins)
    before['coins']=max(3000000,coins)
    raw=oldpage.evaluate("""()=>{home();settings();$('backupProgress').click();if(!calls.includes('export'))throw Error('No export');return JSON.stringify({format:'dailyblade/1',progress:JSON.parse(Daily.readCheckpoint())})}""")
    ensure(json.loads(raw)['progress']['coins']==coins,'Exported balance')
    ctx.close()
    ctx,p=launch(new)
    ev=p.evaluate
    ev("settings();$('restoreProgress').click()")
    ev('raw=>nativeProgressFile(raw)',raw)
    ensure(ev("!!$('acceptRestore')"),ev('ui.innerText.slice(-130)'))
    ev("$('acceptRestore').click();$('confirmRestore').click()")
    p.reload()
    now=ev('S')
    fields=['start','right','attempts','best','notes','done','cards','coins','gear','crew','deployed','party','training','paid','owned','weapon','cleared','zone','shields','haste','spell','learned','buff']
    for k in fields:
        retained(before[k],now[k],k)
    ensure(not now.get('run'),'Incomplete battle should not be imported')
    ensure(ev('!legacyReady()'),'Unexpected second import')
    print('PASS separate v1.7.1 to Camp backup import',len(fields),'fields, balance',coins,'->',now['coins'])
    ctx.close()
with ZipFile(sys.argv[1]) as old,ZipFile(sys.argv[2]) as new,sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'),headless=True)
    for amount in (1000000.5,3000000,3874521.5):check(b,old,new,amount)
    b.close()
