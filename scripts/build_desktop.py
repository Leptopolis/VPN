#!/usr/bin/env python3
"""
Cross-platform build script for VLESS Reality VPN desktop client
(Linux / Windows) using PyInstaller.
"""

from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

# Force UTF-8 output on Windows CI (cp1252 fix)
for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

ROOT = Path(__file__).resolve().parent.parent
ENTRY = ROOT / "desktop" / "main.py"
STYLE_QSS = ROOT / "desktop" / "style.qss"
XRAY_DIR = ROOT / "desktop" / "xray"
DIST_DIR = ROOT / "dist"
BUILD_DIR = ROOT / "build"

APP_NAME = "VLESS-VPN" if platform.system().lower() == "windows" else "vless-vpn"

XRAY_RELEASE_URL = "https://github.com/XTLS/Xray-core/releases/latest/download"
WINTUN_URL = "https://www.wintun.net/builds/wintun-0.14.1.zip"


def log(msg: str) -> None:
    print(f"[build] {msg}", flush=True)


def run(cmd: list[str], cwd: Path | None = None) -> None:
    log(" ".join(str(c) for c in cmd))
    subprocess.check_call(cmd, cwd=str(cwd) if cwd else None)


def ensure_pyinstaller() -> None:
    try:
        import PyInstaller  # noqa: F401
        log(f"PyInstaller found: {PyInstaller.__version__}")
    except ImportError:
        log("PyInstaller not installed, installing...")
        run([sys.executable, "-m", "pip", "install", "--upgrade", "pyinstaller"])


def download_file(url: str, dest: Path) -> None:
    log(f"Downloading {url} -> {dest.name}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    urllib.request.urlretrieve(url, tmp)
    tmp.replace(dest)


def ensure_xray() -> tuple[Path, Path | None]:
    is_windows = platform.system().lower() == "windows"
    xray_name = "xray.exe" if is_windows else "xray"
    xray_path = XRAY_DIR / xray_name

    if not xray_path.exists():
        XRAY_DIR.mkdir(parents=True, exist_ok=True)
        asset = "Xray-windows-64.zip" if is_windows else "Xray-linux-64.zip"
        zip_path = XRAY_DIR / asset
        download_file(f"{XRAY_RELEASE_URL}/{asset}", zip_path)
        with zipfile.ZipFile(zip_path) as zf:
            zf.extract(xray_name, XRAY_DIR)
        zip_path.unlink(missing_ok=True)
        if not is_windows:
            xray_path.chmod(0o755)

    if not xray_path.exists():
        raise RuntimeError(f"Failed to fetch Xray binary: {xray_path}")

    log(f"Xray ready: {xray_path}")

    wintun_path: Path | None = None
    if is_windows:
        wintun_path = XRAY_DIR / "wintun.dll"
        if not wintun_path.exists():
            wintun_zip = XRAY_DIR / "wintun.zip"
            download_file(WINTUN_URL, wintun_zip)
            with zipfile.ZipFile(wintun_zip) as zf:
                candidates = [
                    n for n in zf.namelist()
                    if n.lower().endswith("wintun.dll") and "amd64" in n.lower()
                ]
                if not candidates:
                    raise RuntimeError("wintun.dll for amd64 not found in archive.")
                with zf.open(candidates[0]) as src, open(wintun_path, "wb") as dst:
                    shutil.copyfileobj(src, dst)
            wintun_zip.unlink(missing_ok=True)
        log(f"wintun.dll ready: {wintun_path}")

    return xray_path, wintun_path


def build(onefile: bool = False, skip_fetch: bool = False) -> Path:
    ensure_pyinstaller()

    if skip_fetch:
        xray_name = "xray.exe" if platform.system().lower() == "windows" else "xray"
        xray_path = XRAY_DIR / xray_name
        wintun_path = (XRAY_DIR / "wintun.dll") if platform.system().lower() == "windows" else None
        if not xray_path.exists():
            raise RuntimeError(f"xray not found: {xray_path}")
    else:
        xray_path, wintun_path = ensure_xray()

    sep = ";" if platform.system().lower() == "windows" else ":"

    cmd: list[str] = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--name",
        APP_NAME,
    ]

    cmd.append("--onefile" if onefile else "--onedir")

    if STYLE_QSS.exists():
        cmd += ["--add-data", f"{STYLE_QSS}{sep}."]

    icon_png = ROOT / "desktop" / "assets" / "icon.png"
    icon_ico = ROOT / "desktop" / "assets" / "icon.ico"
    if platform.system().lower() == "windows" and icon_ico.exists():
        cmd += ["--icon", str(icon_ico)]
    elif icon_png.exists():
        cmd += ["--icon", str(icon_png)]

    if platform.system().lower() == "windows":
        cmd.append("--uac-admin")

    for mod in ("PyQt5.sip", "PyQt5.QtCore", "PyQt5.QtGui", "PyQt5.QtWidgets"):
        cmd += ["--hidden-import", mod]

    cmd.append(str(ENTRY))

    DIST_DIR.mkdir(exist_ok=True)
    BUILD_DIR.mkdir(exist_ok=True)

    run(cmd, cwd=ROOT)

    if onefile:
        app_dir = DIST_DIR
    else:
        app_dir = DIST_DIR / APP_NAME

    target_xray_dir = app_dir / "xray"
    target_xray_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(xray_path, target_xray_dir / xray_path.name)
    if platform.system().lower() != "windows":
        (target_xray_dir / xray_path.name).chmod(0o755)
    if wintun_path and wintun_path.exists():
        shutil.copy2(wintun_path, target_xray_dir / "wintun.dll")

    if STYLE_QSS.exists():
        shutil.copy2(STYLE_QSS, app_dir / "style.qss")

    log(f"Build complete: {app_dir}")

    if platform.system().lower() == "linux":
        xray_built = target_xray_dir / "xray"
        log("On Linux give capabilities to built xray for TUN:")
        log(f"  sudo /sbin/setcap cap_net_admin,cap_net_raw+ep {xray_built}")
    else:
        log("On Windows the app will request Administrator rights (UAC) for TUN.")

    return app_dir


def main() -> None:
    parser = argparse.ArgumentParser(description="Build VLESS Reality VPN (desktop)")
    parser.add_argument("--onefile", action="store_true")
    parser.add_argument("--skip-fetch", action="store_true")
    args = parser.parse_args()
    build(onefile=args.onefile, skip_fetch=args.skip_fetch)


if __name__ == "__main__":
    main()