"""Build update metadata only after actual APK signer/package/version verification."""
import argparse, hashlib, json, pathlib, re, subprocess

PACKAGE = "tw.leiyunze.wick.pro"

def certificate_set(output):
    matches = re.findall(r"^Signer #\d+ certificate SHA-256 digest:\s*([a-fA-F0-9]{64})\s*$", output, re.M)
    if not matches:
        raise ValueError("no APK signer digest")
    return {m.lower() for m in matches}

def manifest(apk, badging, signing, expected_cert, minimum_version):
    expected_cert = expected_cert.strip().lower()
    if not re.fullmatch(r"[a-f0-9]{64}", expected_cert):
        raise ValueError("missing or invalid pinned certificate")
    if certificate_set(signing) != {expected_cert}:
        raise ValueError("APK certificate does not match the pinned signer")
    match = re.search(r"^package: name='([^']+)' versionCode='(\d+)' versionName='([^']+)'", badging, re.M)
    if not match or match[1] != PACKAGE or int(match[2]) <= minimum_version:
        raise ValueError("APK package or version invalid")
    size = apk.stat().st_size
    if not 0 < size <= 100 * 1024 * 1024:
        raise ValueError("APK size invalid")
    with apk.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    return {"package": PACKAGE, "versionCode": int(match[2]), "versionName": match[3], "sha256": digest, "size": size}

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--apk", type=pathlib.Path, required=True)
    p.add_argument("--sdk-tools", type=pathlib.Path, required=True)
    p.add_argument("--expected-cert", required=True)
    p.add_argument("--minimum-version", type=int, default=0)
    p.add_argument("--output", type=pathlib.Path, required=True)
    args = p.parse_args()
    signing = subprocess.check_output([str(args.sdk_tools/"apksigner"), "verify", "--verbose", "--print-certs", str(args.apk)], text=True)
    badging = subprocess.check_output([str(args.sdk_tools/"aapt"), "dump", "badging", str(args.apk)], text=True)
    result = manifest(args.apk, badging, signing, args.expected_cert, args.minimum_version)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print("Verified update metadata:", json.dumps(result, ensure_ascii=False))
if __name__ == "__main__":
    main()
