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
    return Path(os.getenv("XDG_CONFIG_HOME", Path.home() / ".config")) / APP_NAME


def settings_file() -> Path:
    return config_dir() / "settings.json"


def default_xray_path() -> Path:
    exe_name = "xray.exe" if sys.platform == "win32" else "xray"

    # Собранное приложение PyInstaller (Windows/Linux)
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent
        candidates = [
            base / "xray" / exe_name,              # рядом с VLESS-VPN.exe (как в сборке)
            base / "desktop" / "xray" / exe_name,  # запасной вариант
            base / "_internal" / "xray" / exe_name,
            base / "_MEIPASS" / "xray" / exe_name,
        ]
        for candidate in candidates:
            if candidate.exists():
                return candidate
        # если ещё не существует — вернём основной ожидаемый путь
        return base / "xray" / exe_name

    # Запуск из исходников (python desktop/main.py)
    project_root = Path(__file__).resolve().parent.parent
    return project_root / "desktop" / "xray" / exe_name