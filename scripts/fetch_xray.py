import os, sys, zipfile, urllib.request, platform
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent / "desktop" / "xray"
BASE.mkdir(parents=True, exist_ok=True)

def main():
    system = platform.system().lower()
    arch = platform.machine().lower()
    if system == "linux":
        asset = "Xray-linux-64.zip"
        target = "xray"
    elif system == "windows":
        asset = "Xray-windows-64.zip"
        target = "xray.exe"
    else:
        raise SystemExit("Unsupported OS for desktop fetch")

    url = f"https://github.com/XTLS/Xray-core/releases/latest/download/{asset}"
    zip_path = BASE / asset
    print("Downloading", url)
    urllib.request.urlretrieve(url, zip_path)
    with zipfile.ZipFile(zip_path) as z:
        z.extract(target, BASE)
    zip_path.unlink()
    exe = BASE / target
    if system != "windows":
        exe.chmod(0o755)
    if system == "windows":
        # wintun.dll тоже нужен
        wintun_url = "https://www.wintun.net/builds/wintun-0.14.1.zip"
        # при необходимости распаковать wintun/bin/amd64/wintun.dll в BASE
    print("OK:", exe)

if __name__ == "__main__":
    main()