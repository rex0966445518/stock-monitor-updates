"""Build a transport bundle from *signed bytes* or validate it on a clean runner.
No private signing material or API tokens are needed. Run from the checkout root.
"""
import hashlib, json, os, re, struct, subprocess, sys, zipfile
from pathlib import Path
APP='tw.rex.dailyblade.camp'
PIN='430964af655895965d167acef8fb6cc1b90f0823e66b7e24d19625d35530aae7'
LEGACY_CERT='4895e7462c7849f0e653c55c84e39295f35677a0386e8517fa6c6363b93a49c9'
LEGACY_SOURCE=Path('dailyblade-legion/DailyBlade-v1.7.1.apk')
LEGACY_HASH='62f2dba05d947d68b8ac732126681f78a226bc64c3046b09e1e8c365ba05257c'
MAX=64*1024*1024
LIVE=Path('dailyblade-camp')
INBOX=Path('dailyblade-camp-candidate')
CHUNK=2000000
URL='https://raw.githubusercontent.com/rex0966445518/stock-monitor-updates/main/dailyblade-camp/'
def check(ok,msg):
    if not ok: raise ValueError(msg)
def sha(data):
    return hashlib.sha256(data).hexdigest()
def version(v):
    check(isinstance(v,str) and re.fullmatch(r'(?:0|[1-9][0-9]{0,7})(?:\.(?:0|[1-9][0-9]{0,7})){2}',v),'Invalid version')
    return tuple(map(int,v.split('.')))
def load(path,limit=MAX):
    check(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=limit,'Bad input '+str(path))
    return path.read_bytes()
def inspect(apk):
    bt=Path(os.environ['BUILD_TOOLS'])
    data=load(apk)
    def cmd(tool,*args):
        return subprocess.check_output([str(bt/tool),*args,str(apk)],text=True,timeout=100)
    out=cmd('apksigner','verify','--print-certs')
    check(re.findall(r'certificate SHA-256 digest: ([a-fA-F0-9]+)',out)==[PIN],'Wrong Camp signing certificate')
    cmd('zipalign','-c','4')
    m=re.search(r"^package: name='([^']+)' versionCode='([0-9]+)' versionName='([^']+)'",cmd('aapt','dump','badging'),re.M)
    check(m and m[1]==APP,'Wrong package')
    code,ver=int(m[2]),m[3]
    version(ver)
    check(13<=code<=2100000000,'Invalid code')
    with zipfile.ZipFile(apk) as z:
        check(len(z.namelist())==len(set(z.namelist())),'Duplicate ZIP entries')
        dex=b''.join(z.read(n) for n in z.namelist() if re.fullmatch(r'classes[0-9]*\.dex',n))
        for marker in (URL,'lesson_update_checkpoint','daily-blade-v1','local_reminder',
                       'https://appassets.androidplatform.net/assets/index.html'):
            check(marker.encode() in dex,'Missing storage or update identifier '+marker)
        check(b'daily-blade-v1' in z.read('assets/game.js'),'Storage key changed')
        check(b'storeCheckpoint' in z.read('assets/updates.js'),'Update snapshot missing')
        check(not any(n.lower().endswith(('.p12','.pfx','.jks','.keystore','.key','.env')) for n in z.namelist()),'Private artifact')
    return dict(packageName=APP,versionCode=code,versionName=ver,file='DailyBlade-v'+ver+'.apk',size=len(data),sha256=sha(data))
def current():
    check(not LIVE.is_symlink(),'Unexpected update folder')
    # Bootstrap uses an exact public APK as a read-only compression dictionary.
    # It is never a valid Camp release or a substitute for the new certificate.
    if not LIVE.exists() or (LIVE.is_dir() and not any(LIVE.iterdir())):
        check(not LEGACY_SOURCE.parent.is_symlink() and sha(load(LEGACY_SOURCE))==LEGACY_HASH,'Missing or incorrect v1.7.1 transport base')
        signer=Path(os.environ['BUILD_TOOLS'])/'apksigner'
        out=subprocess.check_output([str(signer),'verify','--print-certs',str(LEGACY_SOURCE)],text=True,timeout=100)
        check(re.findall(r'certificate SHA-256 digest: ([a-fA-F0-9]+)',out)==[LEGACY_CERT],'Bad v1.7.1 base certificate')
        return dict(sha256=LEGACY_HASH,versionCode=12,versionName='1.7.1'),LEGACY_SOURCE
    raw=json.loads(load(LIVE/'latest.json',16384))
    ver=raw['versionName']
    version(ver)
    path=LIVE/('DailyBlade-v'+ver+'.apk')
    check(raw==inspect(path),'Current apk does not match latest.json')
    return raw,path
def increase(old,new):
    check(new['versionCode']>old['versionCode'] and version(new['versionName'])>version(old['versionName']),'Reused or lower version')
    if old['sha256']==LEGACY_HASH:
        check((new['versionCode'],new['versionName'])==(13,'1.8.0'),'First Camp release must be version 1.8.0 (13)')
    target=LIVE/new['file']
    check(not target.exists() and not target.is_symlink(),'Existing APK must not be replaced')
    return target
def pack(apk):
    old,path=current()
    new=inspect(apk)
    increase(old,new)
    # Reference unchanged compressed sections of the previously signed file.
    src,dst=load(path),load(apk)
    with zipfile.ZipFile(path) as z:oldfiles={i.filename:i for i in z.infolist()}
    def start(data,e):
        a,b=struct.unpack_from('<HH',data,e.header_offset+26)
        return e.header_offset+30+a+b
    pieces,patch=[],bytearray()
    cursor=0
    def literal(end):
        if cursor<end:
            pieces.append([0,len(patch),end-cursor])
            patch.extend(dst[cursor:end])
    with zipfile.ZipFile(apk) as z:
        for e in sorted(z.infolist(),key=lambda k:k.header_offset):
            other=oldfiles.get(e.filename)
            size=e.compress_size
            if size<4096 or not other or other.compress_size!=size:continue
            a,b=start(src,other),start(dst,e)
            if b<cursor or src[a:a+size]!=dst[b:b+size]:continue
            literal(b)
            pieces.append([1,a,size])
            cursor=b+size
    literal(len(dst))
    check(b''.join((patch,src)[kind][a:a+n] for kind,a,n in pieces)==dst,'Transport verification')
    INBOX.mkdir()
    for i in range(0,len(patch),CHUNK):
        (INBOX/f'part-{i//CHUNK:02d}.bin').write_bytes(patch[i:i+CHUNK])
    (INBOX/'index.json').write_text(json.dumps(dict(base=old['sha256'],target=new['sha256'],size=len(patch),
                                             patch=sha(patch),ranges=pieces),separators=(',',':'))+'\n')
    print('Verified candidate. Release branch: dailyblade-camp-publish-v'+new['versionName'])
def assemble(branch):
    old,path=current()
    check(INBOX.is_dir() and not INBOX.is_symlink(),'Missing candidate')
    spec=json.loads(load(INBOX/'index.json',1024*1024))
    check(spec['base']==old['sha256'],'Online version changed, rebuild bundle')
    size=spec['size']
    check(type(size) is int and 0<size<=MAX,'Patch length')
    names=[f'part-{i//CHUNK:02d}.bin' for i in range(0,size,CHUNK)]
    check({p.name for p in INBOX.iterdir()}==set(names+['index.json']),'Unexpected candidate files')
    patch=b''.join(load(INBOX/name,CHUNK) for name in names)
    check(len(patch)==size and sha(patch)==spec['patch'],'Truncated transport')
    source=(patch,load(path))
    body=bytearray()
    for kind,a,n in spec['ranges']:
        check(all(type(i) is int for i in (kind,a,n)) and kind in (0,1) and a>=0 and n>0 and
              a+n<=len(source[kind]) and len(body)+n<=MAX,'Invalid range')
        body.extend(source[kind][a:a+n])
    check(sha(body)==spec['target'],'Assembled bytes differ')
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        f=Path(d)/'candidate.apk'
        f.write_bytes(body)
        new=inspect(f)
    target=increase(old,new)
    check(branch=='dailyblade-camp-publish-v'+new['versionName'],'Wrong branch')
    LIVE.mkdir(exist_ok=True)
    with target.open('xb') as f:f.write(body)
    with (LIVE/'latest.json').open('w') as f:f.write(json.dumps(new,indent=2)+'\n')
    check(current()[0]==new,'Staged pair does not verify')
    print(new['file'])
if __name__=='__main__':
    if len(sys.argv)==2 and sys.argv[1]=='check': print(current()[1])
    elif len(sys.argv)==3 and sys.argv[1]=='pack':pack(Path(sys.argv[2]))
    elif len(sys.argv)==3 and sys.argv[1]=='assemble':assemble(sys.argv[2])
    else:raise SystemExit('Expected check, pack SIGNED_APK, or assemble BRANCH')
