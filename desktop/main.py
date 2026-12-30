import sys
import os
import json
from pathlib import Path

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QTextEdit, QMessageBox,
    QFormLayout, QGroupBox, QCheckBox, QComboBox
)
from PyQt5.QtCore import Qt, pyqtSignal, QObject, QTimer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from core.config_generator import ConfigGenerator
from core.xray_manager import XrayManager

SETTINGS_PATH = Path.home() / ".config" / "vless-reality-vpn" / "settings.json"


class LogBridge(QObject):
    log_signal = pyqtSignal(str)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("VLESS Reality VPN (Desktop)")
        self.setMinimumWidth(640)

        self.log_bridge = LogBridge()
        self.log_bridge.log_signal.connect(self.append_log)

        self.xray_manager = XrayManager(log_callback=self.log_bridge.log_signal.emit)

        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)

        # Импорт VLESS-ссылки
        link_group = QGroupBox("Быстрый импорт VLESS-ссылки")
        link_layout = QHBoxLayout(link_group)
        self.link_input = QLineEdit()
        self.link_input.setPlaceholderText("vless://uuid@ip:443?security=reality&pbk=...&sid=...&sni=...")
        self.parse_btn = QPushButton("Разобрать ссылку")
        self.parse_btn.clicked.connect(self.parse_link)
        link_layout.addWidget(self.link_input)
        link_layout.addWidget(self.parse_btn)
        main_layout.addWidget(link_group)

        # Форма параметров
        form_group = QGroupBox("Параметры подключения")
        form = QFormLayout(form_group)
        self.ip_input = QLineEdit()
        self.port_input = QLineEdit("443")
        self.uuid_input = QLineEdit()
        self.pbk_input = QLineEdit()
        self.sid_input = QLineEdit()
        self.sni_input = QLineEdit("www.sony.com")
        self.flow_input = QLineEdit("xtls-rprx-vision")

        form.addRow("IP сервера:", self.ip_input)
        form.addRow("Порт:", self.port_input)
        form.addRow("UUID:", self.uuid_input)
        form.addRow("Public Key (pbk):", self.pbk_input)
        form.addRow("Short ID (sid):", self.sid_input)
        form.addRow("SNI (маскировка):", self.sni_input)
        form.addRow("Flow:", self.flow_input)
        main_layout.addWidget(form_group)

        # Режим работы
        mode_group = QGroupBox("Режим работы")
        mode_layout = QHBoxLayout(mode_group)
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("Прокси (SOCKS5/HTTP — только приложения с настройкой прокси)", "proxy")
        self.mode_combo.addItem("TUN — весь трафик компьютера через VPN", "tun")
        mode_layout.addWidget(QLabel("Режим:"))
        mode_layout.addWidget(self.mode_combo)
        main_layout.addWidget(mode_group)

        # Автоподключение
        self.auto_connect_cb = QCheckBox("Автоматически подключаться при запуске")
        main_layout.addWidget(self.auto_connect_cb)

        # Кнопки
        btn_layout = QHBoxLayout()
        self.connect_btn = QPushButton("Подключиться")
        self.disconnect_btn = QPushButton("Отключиться")
        self.disconnect_btn.setEnabled(False)
        self.connect_btn.clicked.connect(self.connect)
        self.disconnect_btn.clicked.connect(self.disconnect)
        btn_layout.addWidget(self.connect_btn)
        btn_layout.addWidget(self.disconnect_btn)
        main_layout.addLayout(btn_layout)

        # Статус
        self.status_label = QLabel("Статус: Отключено")
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setStyleSheet("font-weight: bold; padding: 6px;")
        main_layout.addWidget(self.status_label)

        # Лог
        main_layout.addWidget(QLabel("Лог Xray-core:"))
        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        main_layout.addWidget(self.log_output)

        self.load_settings()

        if self.auto_connect_cb.isChecked():
            QTimer.singleShot(500, self.connect)

    def load_settings(self):
        if not SETTINGS_PATH.exists():
            return
        try:
            with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.link_input.setText(data.get("link", ""))
            self.ip_input.setText(data.get("ip", ""))
            self.port_input.setText(str(data.get("port", "443")))
            self.uuid_input.setText(data.get("uuid", ""))
            self.pbk_input.setText(data.get("pbk", ""))
            self.sid_input.setText(data.get("sid", ""))
            self.sni_input.setText(data.get("sni", "www.sony.com"))
            self.flow_input.setText(data.get("flow", "xtls-rprx-vision"))
            mode = data.get("mode", "proxy")
            idx = self.mode_combo.findData(mode)
            if idx >= 0:
                self.mode_combo.setCurrentIndex(idx)
            self.auto_connect_cb.setChecked(bool(data.get("auto_connect", False)))
            self.append_log("[OK] Настройки загружены из сохранённого профиля.")
        except Exception as e:
            self.append_log(f"[Предупреждение] Не удалось загрузить настройки: {e}")

    def save_settings(self):
        try:
            SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
            data = {
                "link": self.link_input.text().strip(),
                "ip": self.ip_input.text().strip(),
                "port": self.port_input.text().strip() or "443",
                "uuid": self.uuid_input.text().strip(),
                "pbk": self.pbk_input.text().strip(),
                "sid": self.sid_input.text().strip(),
                "sni": self.sni_input.text().strip(),
                "flow": self.flow_input.text().strip() or "xtls-rprx-vision",
                "mode": self.mode_combo.currentData(),
                "auto_connect": self.auto_connect_cb.isChecked(),
            }
            with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            try:
                os.chmod(SETTINGS_PATH, 0o600)
            except OSError:
                pass
        except Exception as e:
            self.append_log(f"[Предупреждение] Не удалось сохранить настройки: {e}")

    def append_log(self, message: str):
        self.log_output.append(message)

    def parse_link(self):
        link = self.link_input.text().strip()
        if not link:
            QMessageBox.warning(self, "Ошибка", "Вставьте VLESS-ссылку.")
            return
        try:
            data = ConfigGenerator.parse_vless_link(link)
            self.ip_input.setText(str(data["server_ip"]))
            self.port_input.setText(str(data["port"]))
            self.uuid_input.setText(data["uuid"])
            self.pbk_input.setText(data["public_key"])
            self.sid_input.setText(data["short_id"])
            self.sni_input.setText(data["sni"])
            self.flow_input.setText(data["flow"])
            self.save_settings()
            self.append_log("[OK] Параметры из ссылки успешно заполнены и сохранены.")
        except Exception as e:
            QMessageBox.critical(self, "Ошибка разбора", str(e))

    def connect(self):
        ip = self.ip_input.text().strip()
        uuid = self.uuid_input.text().strip()
        pbk = self.pbk_input.text().strip()
        sid = self.sid_input.text().strip()
        sni = self.sni_input.text().strip()
        flow = self.flow_input.text().strip() or "xtls-rprx-vision"
        port_str = self.port_input.text().strip() or "443"
        mode = self.mode_combo.currentData()

        if not all([ip, uuid, pbk, sni]):
            QMessageBox.warning(self, "Ошибка", "Заполните IP, UUID, Public Key и SNI.")
            return

        try:
            port = int(port_str)
        except ValueError:
            QMessageBox.warning(self, "Ошибка", "Порт должен быть числом.")
            return

        self.save_settings()

        generator = ConfigGenerator(ip, port, uuid, pbk, sid, sni, flow)
        config = generator.generate_client_config(mode=mode)

        self.append_log(f"[*] Запуск Xray ({mode}) для {ip}:{port} (SNI: {sni})...")
        success = self.xray_manager.start(config, mode=mode)

        if success:
            self.connect_btn.setEnabled(False)
            self.disconnect_btn.setEnabled(True)
            self.mode_combo.setEnabled(False)
            if mode == "tun":
                self.status_label.setText("Статус: Подключено (TUN — весь трафик через VPN)")
                self.append_log("[OK] TUN-интерфейс поднят. Весь трафик направлен через VPN.")
            else:
                self.status_label.setText("Статус: Подключено (SOCKS5 127.0.0.1:10808, HTTP 127.0.0.1:10809)")
                self.append_log("[OK] Локальный прокси запущен.")
        else:
            self.status_label.setText("Статус: Ошибка запуска")
            QMessageBox.critical(self, "Ошибка", "Не удалось запустить Xray-core. Смотрите лог.")

    def disconnect(self):
        self.xray_manager.stop()
        self.connect_btn.setEnabled(True)
        self.disconnect_btn.setEnabled(False)
        self.mode_combo.setEnabled(True)
        self.status_label.setText("Статус: Отключено")
        self.append_log("[*] Xray-core остановлен.")

    def closeEvent(self, event):
        self.save_settings()
        self.xray_manager.stop()
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())