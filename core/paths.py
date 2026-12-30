import os
import sys
from pathlib import Path

APP_NAME = "vless-reality-vpn"

def config_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.getenv("APPDATA", Path.home() / "AppData/Roaming"))
        return base / APP_NAME
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support" / APP_NAME
    # Linux и Android
    return Path(os.getenv("XDG_CONFIG_HOME", Path.home() / ".config")) / APP_NAME

def settings_file() -> Path:
    return config_dir() / "settings.json"

def default_xray_path() -> Path:
    # относительно папки проекта или собранного exe
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).parent
    else:
        base = Path(__file__).resolve().parent.parent
    if sys.platform == "win32":
        return base / "desktop" / "xray" / "xray.exe"
    if sys.platform == "linux":
        return base / "desktop" / "xray" / "xray"
    return base / "xray" / "xray"