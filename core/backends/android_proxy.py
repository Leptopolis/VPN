from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Optional

from core.backends.base import TunnelBackend


class AndroidVpnBackend(TunnelBackend):
    """
    Бэкенд для Android:
      - копирует xray и tun2socks из APK assets в filesDir/bin;
      - запрашивает разрешение android.net.VpnService;
      - запускает/останавливает org.example.vpn.VlessVpnService;
      - умеет работать как локальный прокси (если VpnService не используется).
    """

    def __init__(self, log_callback=None):
        self.log_callback = log_callback
        self._running = False
        self._mode = None
        self._prepare_env()

    # ------------------------------------------------------------------
    # Утилиты
    # ------------------------------------------------------------------
    def _emit(self, msg: str) -> None:
        if self.log_callback:
            self.log_callback(msg)

    def _prepare_env(self) -> None:
        self._jnius_ok = False
        self._activity = None
        self._context = None
        self._vpn_service_cls = None

        if os.environ.get("ANDROID_ARGUMENT") is None:
            # Не Android (десктоп/CI) — JNI не трогаем
            return

        try:
            from jnius import autoclass

            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            Context = autoclass("android.content.Context")
            VpnService = autoclass("android.net.VpnService")
            VlessVpnService = autoclass("org.example.vpn.VlessVpnService")

            self._activity = PythonActivity.mActivity
            self._context = self._activity.getApplicationContext()
            self._VpnService = VpnService
            self._vpn_service_cls = VlessVpnService
            self._jnius_ok = True
        except Exception as exc:
            self._emit(f"[Android] JNI недоступен: {exc}")

    def files_dir(self) -> Path:
        if self._activity is not None:
            return Path(self._activity.getFilesDir().getAbsolutePath())
        return Path.cwd()

    def prepare_binaries(self, asset_prefix: str = "bin") -> bool:
        """
        Копирует assets/bin/xray и assets/bin/tun2socks в filesDir/bin
        и выставляет chmod 700.
        """
        if not self._jnius_ok:
            self._emit("[Android] prepare_binaries: не Android-окружение.")
            return False

        try:
            assets = self._activity.getAssets()
            bin_dir = self.files_dir() / "bin"
            bin_dir.mkdir(parents=True, exist_ok=True)

            for name in ("xray", "tun2socks"):
                dest = bin_dir / name
                if not dest.exists():
                    with assets.open(f"{asset_prefix}/{name}") as src, open(dest, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                os.chmod(dest, 0o700)
            return True
        except Exception as exc:
            self._emit(f"[Android] Ошибка подготовки бинарников: {exc}")
            return False

    def has_vpn_permission(self) -> bool:
        if not self._jnius_ok:
            return False
        try:
            intent = self._VpnService.prepare(self._activity)
            return intent is None
        except Exception as exc:
            self._emit(f"[Android] VpnService.prepare error: {exc}")
            return False

    def request_vpn_permission(self) -> bool:
        """
        Запускает системный диалог разрешения VPN.
        Возвращает True, если разрешение уже было выдано.
        """
        if not self._jnius_ok:
            return False
        try:
            intent = self._VpnService.prepare(self._activity)
            if intent is None:
                return True
            self._activity.startActivityForResult(intent, 0)
            return False
        except Exception as exc:
            self._emit(f"[Android] Ошибка запроса VPN-разрешения: {exc}")
            return False

    # ------------------------------------------------------------------
    # TunnelBackend API
    # ------------------------------------------------------------------
    def start(self, config: dict, mode: str = "tun") -> bool:
        if not self._jnius_ok or self._vpn_service_cls is None:
            self._emit("[Android] start: JNI/сервис недоступны.")
            return False

        if mode == "tun" and not self.has_vpn_permission():
            self.request_vpn_permission()
            self._emit("[Android] Подтвердите разрешение VPN и нажмите «Подключиться» ещё раз.")
            return False

        if not self.prepare_binaries():
            return False

        config_path = self.files_dir() / "xray_config.json"
        config_path.write_text(json.dumps(config, indent=2), encoding="utf-8")

        bin_dir = self.files_dir() / "bin"
        xray_path = str(bin_dir / "xray")
        tun2socks_path = str(bin_dir / "tun2socks")

        socks_port = 10808
        try:
            for inbound in config.get("inbounds", []):
                if inbound.get("protocol") == "socks":
                    socks_port = int(inbound.get("port", socks_port))
                    break
        except Exception:
            pass

        try:
            self._vpn_service_cls.start(
                self._activity,
                str(config_path),
                xray_path,
                tun2socks_path,
                socks_port,
            )
            self._running = True
            self._mode = mode
            self._emit(f"[Android] VpnService запущен (режим: {mode}).")
            return True
        except Exception as exc:
            self._emit(f"[Android] Ошибка запуска VpnService: {exc}")
            return False

    def stop(self) -> None:
        if self._jnius_ok and self._vpn_service_cls is not None:
            try:
                self._vpn_service_cls.stop(self._activity)
                self._emit("[Android] VpnService остановлен.")
            except Exception as exc:
                self._emit(f"[Android] Ошибка остановки VpnService: {exc}")
        self._running = False
        self._mode = None

    def is_running(self) -> bool:
        return bool(self._running)