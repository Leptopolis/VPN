import os, sys, json, time, shutil, ctypes, tempfile, subprocess, threading
from pathlib import Path
from .base import TunnelBackend
from core.paths import default_xray_path

class XrayDesktopBackend(TunnelBackend):
    def __init__(self, log_callback=None, xray_path: Path | None = None):
        self.xray_path = str(xray_path or default_xray_path())
        self.log_callback = log_callback
        self.process = None
        self._config_file = None

    def _emit(self, msg: str):
        if self.log_callback:
            self.log_callback(msg)

    def _is_admin(self) -> bool:
        if sys.platform != "win32":
            return os.geteuid() == 0 if hasattr(os, "geteuid") else True
        try:
            return ctypes.windll.shell32.IsUserAnAdmin() != 0
        except Exception:
            return False

    def _has_net_admin_linux(self) -> bool:
        getcap = shutil.which("getcap") or "/sbin/getcap"
        if not os.path.exists(getcap):
            return False
        try:
            out = subprocess.check_output([getcap, self.xray_path], text=True, stderr=subprocess.DEVNULL)
            return "cap_net_admin" in out
        except Exception:
            return False

    def start(self, config: dict, mode: str = "proxy") -> bool:
        self.stop()
        if not os.path.exists(self.xray_path):
            self._emit(f"[Ошибка] Xray не найден: {self.xray_path}")
            return False

        if mode == "tun":
            if sys.platform == "win32":
                if not self._is_admin():
                    self._emit("[Ошибка] Запустите приложение от имени администратора (UAC).")
                    return False
            else:
                if not self._has_net_admin_linux():
                    self._emit("[Ошибка] Выдайте права: sudo /sbin/setcap cap_net_admin,cap_net_raw+ep " + self.xray_path)
                    return False

        fd, self._config_file = tempfile.mkstemp(suffix=".json", prefix="xray_")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=2)

        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
        self.process = subprocess.Popen(
            [self.xray_path, "run", "-c", self._config_file],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, bufsize=1, creationflags=flags,
        )
        threading.Thread(target=self._read_logs, daemon=True).start()

        time.sleep(0.5)
        if self.process.poll() is not None:
            self._emit(f"[Ошибка] Xray упал с кодом {self.process.returncode}")
            self.stop()
            return False
        return True

    def _read_logs(self):
        if not self.process or not self.process.stdout:
            return
        for line in self.process.stdout:
            if line.strip():
                self._emit(line.strip())

    def stop(self):
        if self.process:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
            self.process = None
        if self._config_file and os.path.exists(self._config_file):
            try:
                os.remove(self._config_file)
            except OSError:
                pass
            self._config_file = None

    def is_running(self) -> bool:
        return self.process is not None and self.process.poll() is None