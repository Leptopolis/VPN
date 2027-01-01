#!/usr/bin/env python3
import urllib.request
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent / "android" / "assets" / "bin" / "arm64-v8a"
BASE.mkdir(parents=True, exist_ok=True)

XRAY_URL = "https://github.com/XTLS/Xray-core/releases/latest/download/Xray-android-arm64-v8a.zip"
TUN2SOCKS_URL = "https://github.com/xjasonlyu/tun2socks/releases/latest/download/tun2socks-android-arm64-v8a"

def fetch_xray():
    z = BASE / "xray.zip"
    urllib.request.urlretrieve(XRAY_URL, z)
    with zipfile.ZipFile(z) as zf:
        zf.extract("xray", BASE)
    z.unlink(missing_ok=True)
    (BASE / "xray").chmod(0o755)

def fetch_tun2socks():
    dest = BASE / "tun2socks"
    urllib.request.urlretrieve(TUN2SOCKS_URL, dest)
    dest.chmod(0o755)

if __name__ == "__main__":
    fetch_xray()
    fetch_tun2socks()
    print("Android binaries ready:", BASE)