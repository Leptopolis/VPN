#!/usr/bin/env python3
"""
Downloads Android ARM64 binaries (xray + tun2socks) and places them into
android/libs/arm64-v8a/ as libxray.so and libtun2socks.so.
"""

from __future__ import annotations

import json
import shutil
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIB_DIR = ROOT / "android" / "libs" / "arm64-v8a"
LIB_DIR.mkdir(parents=True, exist_ok=True)

XRAY_ZIP_URL = (
    "https://github.com/XTLS/Xray-core/releases/latest/download/"
    "Xray-android-arm64-v8a.zip"
)
TUN2SOCKS_API = "https://api.github.com/repos/xjasonlyu/tun2socks/releases/latest"
TUN2SOCKS_FALLBACK = (
    "https://github.com/xjasonlyu/tun2socks/releases/latest/download/"
    "tun2socks-linux-arm64"
)

USER_AGENT = "vless-reality-vpn-builder/1.0"


def download(url: str, dest: Path) -> None:
    print(f"[fetch] Downloading {url}")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as resp, open(dest, "wb") as f:
        shutil.copyfileobj(resp, f)
    if dest.stat().st_size == 0:
        raise RuntimeError(f"Downloaded empty file: {dest}")


def fetch_xray() -> Path:
    dest_bin = LIB_DIR / "libxray.so"
    zip_path = LIB_DIR / "xray.zip"

    download(XRAY_ZIP_URL, zip_path)
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
        target = "xray" if "xray" in names else next(
            (n for n in names if n.endswith("/xray") or n == "xray"), None
        )
        if not target:
            raise RuntimeError(f"xray binary not found in archive: {names}")
        with zf.open(target) as src, open(dest_bin, "wb") as dst:
            shutil.copyfileobj(src, dst)

    zip_path.unlink(missing_ok=True)
    dest_bin.chmod(0o755)
    print(f"[fetch] Xray ready: {dest_bin} ({dest_bin.stat().st_size} bytes)")
    return dest_bin


def _find_tun2socks_asset() -> str:
    try:
        req = urllib.request.Request(
            TUN2SOCKS_API, headers={"User-Agent": USER_AGENT}
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        assets = data.get("assets", [])
        names = [a["name"] for a in assets]

        # 1. Explicit Android arm64 asset (if ever added)
        for name in names:
            lower = name.lower()
            if "android" in lower and "arm64" in lower:
                return next(a["browser_download_url"] for a in assets if a["name"] == name)

        # 2. Linux arm64 static Go binary (works on Android arm64)
        for name in names:
            lower = name.lower()
            if "linux" in lower and "arm64" in lower and lower.endswith((".zip", ".gz", ".tar.gz", "")):
                if lower.endswith(".zip"):
                    # handled below if zip
                    continue
                return next(a["browser_download_url"] for a in assets if a["name"] == name)
    except Exception as exc:
        print(f"[fetch] GitHub API check failed: {exc}")

    return TUN2SOCKS_FALLBACK


def fetch_tun2socks() -> Path:
    dest_bin = LIB_DIR / "libtun2socks.so"
    url = _find_tun2socks_asset()

    # If API returned a zip archive, extract binary from it
    if url.lower().endswith(".zip"):
        zip_path = LIB_DIR / "tun2socks.zip"
        download(url, zip_path)
        with zipfile.ZipFile(zip_path) as zf:
            candidates = [
                n for n in zf.namelist()
                if "arm64" in n.lower() or n.endswith("/tun2socks") or n == "tun2socks"
            ]
            if not candidates:
                candidates = [n for n in zf.namelist() if not n.endswith("/")]
            if not candidates:
                raise RuntimeError("No binary found inside tun2socks zip")
            with zf.open(candidates[0]) as src, open(dest_bin, "wb") as dst:
                shutil.copyfileobj(src, dst)
        zip_path.unlink(missing_ok=True)
    else:
        download(url, dest_bin)

    dest_bin.chmod(0o755)
    print(f"[fetch] tun2socks ready: {dest_bin} ({dest_bin.stat().st_size} bytes)")
    return dest_bin


def main() -> None:
    fetch_xray()
    fetch_tun2socks()
    print(f"[fetch] All Android ARM64 libs ready in {LIB_DIR}")


if __name__ == "__main__":
    main()