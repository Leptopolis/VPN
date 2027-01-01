from __future__ import annotations

import json
import os
from pathlib import Path

from core.backends.base import TunnelBackend


class AndroidVpnBackend(TunnelBackend):
    def __init__(self, log_callback=None):
        self.log_callback = log_callback
        self._running = False
        self._mode = None
        self._jnius_ok = False
        self._activity = None
        self._context = None
        self._VpnService = None
        self._vpn_service_cls = None
        self._prepare_env()

    def _emit(self, msg: str) -> None:
        if self.log_callback:
            self.log_callback(msg)

    def _prepare_env(self) -> None:
        if os.environ.get("ANDROID_ARGUMENT") is None:
            return
        try:
            from jnius import autoclass

            PythonActivity = autoclass("org.kivy.android.PythonActivity")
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

    def native_lib_dir(self) -> Path:
        if self._activity is not None:
            info = self._activity.getApplicationInfo()
            return Path(info.nativeLibraryDir)
        return Path.cwd()

    def has_vpn_permission(self) -> bool:
        if not self._jnius_ok:
            return False
        try:
            return self._VpnService.prepare(self._activity) is None
        except Exception as exc:
            self._emit(f"[Android] VpnService.prepare error: {exc}")
            return False

    def request_vpn_permission(self) -> bool:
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

    def start(self, config: dict, mode: str = "tun") -> bool:
        if not self._jnius_ok or self._vpn_service_cls is None:
            self._emit("[Android] start: JNI/сервис недоступны.")
            return False

        if mode == "tun" and not self.has_vpn_permission():
            self.request_vpn_permission()
            self._emit("[Android] Подтвердите разрешение VPN и нажмите «Подключиться» ещё раз.")
            return False

        lib_dir = self.native_lib_dir()
        xray_path = lib_dir / "libxray.so"
        tun2socks_path = lib_dir / "libtun2socks.so"

        if not xray_path.exists() or not tun2socks_path.exists():
            self._emit(
                f"[Android] Нет бинарников в {lib_dir}: "
                f"xray={xray_path.exists()}, tun2socks={tun2socks_path.exists()}"
            )
            return False

        config_path = self.files_dir() / "xray_config.json"
        config_path.write_text(json.dumps(config, indent=2), encoding="utf-8")

        socks_port = 10808
        for inbound in config.get("inbounds", []):
            if inbound.get("protocol") == "socks":
                socks_port = int(inbound.get("port", socks_port))
                break

        try:
            self._vpn_service_cls.start(
                self._activity,
                str(config_path),
                str(xray_path),
                str(tun2socks_path),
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