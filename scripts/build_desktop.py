#!/usr/bin/env python3
"""
Кроссплатформенный скрипт сборки десктопного клиента VLESS Reality VPN
(Linux / Windows) через PyInstaller.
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
    print(f"[build] {msg}")


def run(cmd: list[str], cwd: Path | None = None) -> None:
    log(" ".join(str(c) for c in cmd))
    subprocess.check_call(cmd, cwd=str(cwd) if cwd else None)


def ensure_pyinstaller() -> None:
    try:
        import PyInstaller  # noqa: F401
        log(f"PyInstaller найден: {PyInstaller.__version__}")
    except ImportError:
        log("PyInstaller не установлен — устанавливаю...")
        run([sys.executable, "-m", "pip", "install", "--upgrade", "pyinstaller"])


def download_file(url: str, dest: Path) -> None:
    log(f"Скачивание {url} -> {dest.name}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    urllib.request.urlretrieve(url, tmp)
    tmp.replace(dest)


def ensure_xray() -> tuple[Path, Path | None]:
    """
    Проверяет наличие xray (и wintun.dll на Windows).
    При отсутствии скачивает с GitHub / wintun.net.
    Возвращает (путь_к_xray, путь_к_wintun_или_None).
    """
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
        raise RuntimeError(f"Не удалось получить бинарник Xray: {xray_path}")

    log(f"Xray готов: {xray_path}")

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
                    raise RuntimeError("В архиве wintun не найден wintun.dll для amd64.")
                with zf.open(candidates[0]) as src, open(wintun_path, "wb") as dst:
                    shutil.copyfileobj(src, dst)
            wintun_zip.unlink(missing_ok=True)
        log(f"wintun.dll готов: {wintun_path}")

    return xray_path, wintun_path


def build(onefile: bool = False, skip_fetch: bool = False) -> Path:
    ensure_pyinstaller()

    if skip_fetch:
        xray_name = "xray.exe" if platform.system().lower() == "windows" else "xray"
        xray_path = XRAY_DIR / xray_name
        wintun_path = (XRAY_DIR / "wintun.dll") if platform.system().lower() == "windows" else None
        if not xray_path.exists():
            raise RuntimeError(f"xray не найден: {xray_path}")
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

    # Рекомендуется --onedir для VPN-приложений с sidecar-бинарником xray
    cmd.append("--onefile" if onefile else "--onedir")

    # Стили QSS, если есть
    if STYLE_QSS.exists():
        cmd += ["--add-data", f"{STYLE_QSS}{sep}."]

    # Иконки, если есть
    icon_png = ROOT / "desktop" / "assets" / "icon.png"
    icon_ico = ROOT / "desktop" / "assets" / "icon.ico"
    if platform.system().lower() == "windows" and icon_ico.exists():
        cmd += ["--icon", str(icon_ico)]
    elif icon_png.exists():
        cmd += ["--icon", str(icon_png)]

    # На Windows требуем права администратора (нужно для TUN-режима)
    if platform.system().lower() == "windows":
        cmd.append("--uac-admin")

    # Скрытые импорты PyQt5 (на всякий случай)
    for mod in ("PyQt5.sip", "PyQt5.QtCore", "PyQt5.QtGui", "PyQt5.QtWidgets"):
        cmd += ["--hidden-import", mod]

    cmd.append(str(ENTRY))

    DIST_DIR.mkdir(exist_ok=True)
    BUILD_DIR.mkdir(exist_ok=True)

    run(cmd, cwd=ROOT)

    # Куда сложился результат
    if onefile:
        out_dir = DIST_DIR
        app_dir = DIST_DIR
    else:
        app_dir = DIST_DIR / APP_NAME
        out_dir = app_dir

    # Копируем xray (и wintun.dll) в dist/<APP_NAME>/xray/
    target_xray_dir = app_dir / "xray"
    target_xray_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(xray_path, target_xray_dir / xray_path.name)
    if platform.system().lower() != "windows":
        (target_xray_dir / xray_path.name).chmod(0o755)
    if wintun_path and wintun_path.exists():
        shutil.copy2(wintun_path, target_xray_dir / "wintun.dll")

    # Дублируем style.qss рядом с бинарником
    if STYLE_QSS.exists():
        shutil.copy2(STYLE_QSS, app_dir / "style.qss")

    log(f"Сборка готова: {out_dir}")

    if platform.system().lower() == "linux":
        xray_built = target_xray_dir / "xray"
        log("Для TUN-режима на Linux выдайте capabilities на собранный xray:")
        log(f"  sudo /sbin/setcap cap_net_admin,cap_net_raw+ep {xray_built}")
    else:
        log("На Windows запуск будет запрашивать права администратора (UAC) — это нужно для TUN-режима.")

    return out_dir


def main() -> None:
    parser = argparse.ArgumentParser(description="Сборка VLESS Reality VPN (desktop)")
    parser.add_argument(
        "--onefile",
        action="store_true",
        help="Собрать в один файл (не рекомендуется для Linux TUN и sidecar xray)",
    )
    parser.add_argument(
        "--skip-fetch",
        action="store_true",
        help="Не скачивать xray/wintun, использовать уже лежащие в desktop/xray/",
    )
    args = parser.parse_args()

    build(onefile=args.onefile, skip_fetch=args.skip_fetch)


if __name__ == "__main__":
    main()