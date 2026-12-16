import hashlib, pathlib, tempfile, unittest
from package_update import manifest
CERT="a"*64
SIGN="Signer #1 certificate SHA-256 digest: "+CERT+"\n"
BADGE="package: name='tw.leiyunze.wick.pro' versionCode='213' versionName='2.0.0-dev14'\n"
class PackageTests(unittest.TestCase):
    def setUp(self):
        self.d=tempfile.TemporaryDirectory()
        self.apk=pathlib.Path(self.d.name)/"fixture.apk"
        self.apk.write_bytes(b"synthetic file")
    def tearDown(self):self.d.cleanup()
    def test_valid(self):
        m=manifest(self.apk,BADGE,SIGN,CERT,212)
        self.assertEqual(m["package"],"tw.leiyunze.wick.pro")
        self.assertEqual(m["versionCode"],213)
        self.assertEqual(m["size"],self.apk.stat().st_size)
        self.assertEqual(m["sha256"],hashlib.sha256(b"synthetic file").hexdigest())
    def test_wrong_cert(self):
        with self.assertRaises(ValueError):manifest(self.apk,BADGE,SIGN,"b"*64,212)
    def test_multiple_signers(self):
        with self.assertRaises(ValueError):manifest(self.apk,BADGE,SIGN+"Signer #2 certificate SHA-256 digest: "+"b"*64+"\n",CERT,212)
    def test_no_cert(self):
        with self.assertRaises(ValueError):manifest(self.apk,BADGE,"",CERT,212)
    def test_wrong_package(self):
        with self.assertRaises(ValueError):manifest(self.apk,BADGE.replace("tw.leiyunze.wick.pro","another.app"),SIGN,CERT,212)
    def test_no_downgrade(self):
        with self.assertRaises(ValueError):manifest(self.apk,BADGE,SIGN,CERT,213)
    def test_empty(self):
        self.apk.write_bytes(b"")
        with self.assertRaises(ValueError):manifest(self.apk,BADGE,SIGN,CERT,212)
if __name__=="__main__":unittest.main()
