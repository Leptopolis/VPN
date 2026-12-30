import subprocess
import os
import sys
import tempfile
import json
import threading
import time
import shutil
from pathlib import Path


def _find_bin(name: str) -> str | None:
    for candidate in (
        f"/sbin/{name}",
        f"/usr/sbin/{name}",
        f"/bin/{name}",
        f"/usr/bin/{name}",
    ):
        if os.path.exists(candidate):
            return candidate
    return shutil.which(name)


class XrayManager:
    def __init__(self, xray_path: str = None, log_callback=None):
        if xray_path is None:
            base_dir = Path(__file__).resolve().parent.parent
            if sys.platform == "win32":
                xray_path = base_dir / "desktop" / "xray" / "xray.exe"
            else:
                xray_path = base_dir / "desktop" / "xray" / "xray"
        self.xray_path = str(xray_path)
        self.log_callback = log_callback
        self.process = None
        self._config_file = None
        self._log_thread = None
        self.mode = None

    def _emit(self, text: str):
        if self.log_callback:
            self.log_callback(text)

    def _has_net_admin(self) -> bool:
        if sys.platform != "linux":
            return True
        if os.geteuid() == 0:
            return True
        getcap = _find_bin("getcap")
        if not getcap:
            return False
        try:
            out = subprocess.check_output(
                [getcap, self.xray_path],
                stderr=subprocess.DEVNULL,
                text=True,
            )
            return "cap_net_admin" in out
        except Exception:
            return False

    def ensure_tun_caps(self) -> bool:
        if self._has_net_admin():
            return True

        if sys.platform != "linux":
            self._emit("[Ошибка] TUN-режим в этом примере реализован для Linux.")
            return False

        pkexec = _find_bin("pkexec")
        setcap = _find_bin("setcap")

        if not pkexec or not setcap:
            self._emit("[Ошибка] Не найдены pkexec или setcap. Установите: sudo apt install pkexec libcap2-bin")
            return False

        self._emit("[*] Запрос прав CAP_NET_ADMIN для Xray (введите пароль администратора)...")
        try:
            r = subprocess.run(
                [pkexec, setcap, "cap_net_admin,cap_net_raw+ep", self.xray_path],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
            if r.returncode != 0:
                self._emit(f"[Ошибка] setcap: {r.stdout.strip()}")
                return False
            return self._has_net_admin()
        except Exception as e:
            self._emit(f"[Ошибка] setcap: {e}")
            return False

    def start(self, config_dict: dict, mode: str = "proxy") -> bool:
        if self.process is not None:
            self.stop()

        if not os.path.exists(self.xray_path):
            self._emit(f"[Ошибка] Бинарник Xray не найден: {self.xray_path}")
            return False

        if not os.access(self.xray_path, os.X_OK):
            self._emit(f"[Ошибка] Нет прав на выполнение: {self.xray_path}")
            return False

        if mode == "tun":
            if not os.path.exists("/dev/net/tun"):
                self._emit("[Ошибка] Нет /dev/net/tun. Выполните: sudo modprobe tun")
                return False
            if not self._has_net_admin():
                if not self.ensure_tun_caps():
                    return False

        fd, self._config_file = tempfile.mkstemp(suffix=".json", prefix="xray_")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(config_dict, f, indent=2)

        cmd = [self.xray_path, "run", "-c", self._config_file]
        creationflags = 0
        if sys.platform == "win32":
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

        try:
            self.process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                creationflags=creationflags,
            )
        except Exception as e:
            self._emit(f"[Ошибка] Не удалось запустить Xray: {e}")
            self.stop()
            return False

        self.mode = mode
        self._log_thread = threading.Thread(target=self._read_logs, daemon=True)
        self._log_thread.start()

        time.sleep(0.5)
        if self.process.poll() is not None:
            self._emit(f"[Ошибка] Xray завершился сразу после старта (код {self.process.returncode}).")
            self.stop()
            return False

        return True

    def _read_logs(self):
        if not self.process or not self.process.stdout:
            return
        try:
            for line in self.process.stdout:
                line = line.strip()
                if line:
                    self._emit(line)
        except Exception:
            pass

    def stop(self):
        if self.process is not None:
            try:
                self.process.terminate()
                try:
                    self.process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.process.kill()
            except Exception:
                pass
            self.process = None

        if self._config_file and os.path.exists(self._config_file):
            try:
                os.remove(self._config_file)
            except OSError:
                pass
            self._config_file = None

        self.mode = None

    def is_running(self) -> bool:
        return self.process is not None and self.process.poll() == 0 if False else (self.process is not None and self.process.poll() is None)