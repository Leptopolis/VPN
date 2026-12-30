import os
import sys
from pathlib import Path

from PyQt5.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTextEdit,
    QMessageBox,
    QFormLayout,
    QGroupBox,
    QCheckBox,
    QComboBox,
)
from PyQt5.QtCore import Qt, pyqtSignal, QObject, QTimer

# Добавляем корень проекта в путь импорта
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.models import AppSettings, VlessConfig, ConnectionMode
from core.paths import settings_file, default_xray_path
from core.link_parser import (
    extract_vless_link,
    parse_vless_link,
    VlessLinkError,
)
from core.config_generator import ConfigGenerator
from core.backends.xray_desktop import XrayDesktopBackend


class LogBridge(QObject):
    log_signal = pyqtSignal(str)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("VLESS Reality VPN (Desktop)")
        self.setMinimumWidth(680)

        self.log_bridge = LogBridge()
        self.log_bridge.log_signal.connect(self.append_log)

        self.backend = XrayDesktopBackend(
            log_callback=self.log_bridge.log_signal.emit,
            xray_path=default_xray_path(),
        )
        self.settings = AppSettings()

        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)

        # --- Блок импорта VLESS-ссылки ---
        link_group = QGroupBox("Быстрый импорт VLESS-ссылки")
        link_layout = QHBoxLayout(link_group)
        self.link_input = QLineEdit()
        self.link_input.setPlaceholderText(
            "vless://uuid@ip:443?security=reality&pbk=...&sid=...&sni=..."
        )
        self.parse_btn = QPushButton("Разобрать ссылку")
        self.parse_btn.clicked.connect(self.parse_link)
        link_layout.addWidget(self.link_input)
        link_layout.addWidget(self.parse_btn)
        main_layout.addWidget(link_group)

        # --- Параметры подключения ---
        form_group = QGroupBox("Параметры подключения")
        form = QFormLayout(form_group)

        self.ip_input = QLineEdit()
        self.port_input = QLineEdit("443")
        self.uuid_input = QLineEdit()
        self.pbk_input = QLineEdit()
        self.sid_input = QLineEdit()
        self.sni_input = QLineEdit("www.sony.com")
        self.flow_input = QLineEdit("xtls-rprx-vision")
        self.fp_input = QLineEdit("chrome")

        form.addRow("IP / домен сервера:", self.ip_input)
        form.addRow("Порт:", self.port_input)
        form.addRow("UUID:", self.uuid_input)
        form.addRow("Public Key (pbk):", self.pbk_input)
        form.addRow("Short ID (sid):", self.sid_input)
        form.addRow("SNI (маскировка):", self.sni_input)
        form.addRow("Flow:", self.flow_input)
        form.addRow("Fingerprint (fp):", self.fp_input)
        main_layout.addWidget(form_group)

        # --- Режим работы ---
        mode_group = QGroupBox("Режим работы")
        mode_layout = QHBoxLayout(mode_group)
        self.mode_combo = QComboBox()
        self.mode_combo.addItem(
            "Прокси (SOCKS5/HTTP)", ConnectionMode.PROXY.value
        )
        self.mode_combo.addItem(
            "TUN — весь трафик компьютера через VPN", ConnectionMode.TUN.value
        )
        mode_layout.addWidget(QLabel("Режим:"))
        mode_layout.addWidget(self.mode_combo)
        main_layout.addWidget(mode_group)

        # --- Дополнительные опции ---
        opts_layout = QHBoxLayout()
        self.auto_connect_cb = QCheckBox("Автоподключение при запуске")
        self.block_quic_cb = QCheckBox("Блокировать QUIC (UDP/443)")
        self.block_quic_cb.setChecked(True)
        opts_layout.addWidget(self.auto_connect_cb)
        opts_layout.addWidget(self.block_quic_cb)
        main_layout.addLayout(opts_layout)

        # --- Кнопки управления ---
        btn_layout = QHBoxLayout()
        self.connect_btn = QPushButton("Подключиться")
        self.disconnect_btn = QPushButton("Отключиться")
        self.disconnect_btn.setEnabled(False)
        self.connect_btn.clicked.connect(self.connect)
        self.disconnect_btn.clicked.connect(self.disconnect)
        btn_layout.addWidget(self.connect_btn)
        btn_layout.addWidget(self.disconnect_btn)
        main_layout.addLayout(btn_layout)

        # --- Статус ---
        self.status_label = QLabel("Статус: Отключено")
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setStyleSheet("font-weight: bold; padding: 6px;")
        main_layout.addWidget(self.status_label)

        # --- Лог ---
        main_layout.addWidget(QLabel("Лог Xray-core:"))
        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        main_layout.addWidget(self.log_output)

        # Загружаем настройки и при необходимости автоподключаемся
        self.load_settings()

        if self.auto_connect_cb.isChecked():
            QTimer.singleShot(600, self.connect)

    # ------------------------------------------------------------------
    # Настройки
    # ------------------------------------------------------------------
    def load_settings(self):
        path = settings_file()
        self.settings = AppSettings.load(path)

        # Миграция со старого плоского settings.json (если есть)
        if not self.settings.profile.server_ip and path.exists():
            try:
                import json
                with open(path, "r", encoding="utf-8") as f:
                    old = json.load(f)
                if old.get("ip"):
                    self.settings.profile = VlessConfig(
                        server_ip=old.get("ip", ""),
                        port=int(old.get("port", 443) or 443),
                        uuid=old.get("uuid", ""),
                        public_key=old.get("pbk", ""),
                        short_id=old.get("sid", ""),
                        sni=old.get("sni", "www.sony.com"),
                        flow=old.get("flow", "xtls-rprx-vision"),
                    ).clean()
                    self.settings.mode = ConnectionMode(
                        old.get("mode", ConnectionMode.PROXY.value)
                    )
                    self.settings.auto_connect = bool(old.get("auto_connect", False))
            except Exception as e:
                self.append_log(f"[Предупреждение] Не удалось мигрировать старые настройки: {e}")

        p = self.settings.profile
        self.ip_input.setText(p.server_ip)
        self.port_input.setText(str(p.port))
        self.uuid_input.setText(p.uuid)
        self.pbk_input.setText(p.public_key)
        self.sid_input.setText(p.short_id)
        self.sni_input.setText(p.sni)
        self.flow_input.setText(p.flow)
        self.fp_input.setText(p.fingerprint)

        idx = self.mode_combo.findData(self.settings.mode.value)
        if idx >= 0:
            self.mode_combo.setCurrentIndex(idx)

        self.auto_connect_cb.setChecked(self.settings.auto_connect)
        self.block_quic_cb.setChecked(self.settings.block_quic)
        self.append_log("[OK] Настройки загружены.")

    def collect_settings(self) -> tuple[AppSettings, list[str]]:
        profile = VlessConfig(
            server_ip=self.ip_input.text(),
            port=int(self.port_input.text().strip() or "443")
            if self.port_input.text().strip().isdigit()
            else 443,
            uuid=self.uuid_input.text(),
            public_key=self.pbk_input.text(),
            short_id=self.sid_input.text(),
            sni=self.sni_input.text(),
            flow=self.flow_input.text(),
            fingerprint=self.fp_input.text(),
        ).clean()

        errors = profile.validate()

        mode_val = self.mode_combo.currentData()
        settings = AppSettings(
            profile=profile,
            mode=ConnectionMode(mode_val),
            auto_connect=self.auto_connect_cb.isChecked(),
            block_quic=self.block_quic_cb.isChecked(),
        ).clean()

        return settings, errors

    def save_settings(self):
        try:
            self.settings, _ = self.collect_settings()
            self.settings.save(settings_file())
        except Exception as e:
            self.append_log(f"[Предупреждение] Не удалось сохранить настройки: {e}")

    # ------------------------------------------------------------------
    # Импорт ссылки
    # ------------------------------------------------------------------
    def parse_link(self):
        raw = self.link_input.text().strip()
        if not raw:
            QMessageBox.warning(self, "Ошибка", "Вставьте VLESS-ссылку.")
            return
        try:
            link = extract_vless_link(raw)
            parsed = parse_vless_link(link, validate=True)

            self.ip_input.setText(parsed.server_ip)
            self.port_input.setText(str(parsed.port))
            self.uuid_input.setText(parsed.uuid)
            self.pbk_input.setText(parsed.public_key)
            self.sid_input.setText(parsed.short_id)
            self.sni_input.setText(parsed.sni)
            self.flow_input.setText(parsed.flow)
            self.fp_input.setText(parsed.fingerprint)

            self.save_settings()
            self.append_log("[OK] Параметры из ссылки заполнены и сохранены.")
        except (VlessLinkError, ValueError) as e:
            QMessageBox.critical(self, "Ошибка разбора", str(e))

    # ------------------------------------------------------------------
    # Подключение / отключение
    # ------------------------------------------------------------------
    def connect(self):
        settings, errors = self.collect_settings()
        if errors:
            QMessageBox.warning(
                self, "Ошибка конфигурации", "\n".join(errors)
            )
            return

        self.settings = settings
        self.save_settings()

        generator = ConfigGenerator(settings.profile, settings)
        config = generator.generate_client_config()

        mode = settings.mode.value
        self.append_log(
            f"[*] Запуск Xray ({mode}) для {settings.profile.server_ip}:"
            f"{settings.profile.port} (SNI: {settings.profile.sni})..."
        )

        success = self.backend.start(config, mode=mode)
        if success:
            self.connect_btn.setEnabled(False)
            self.disconnect_btn.setEnabled(True)
            self.mode_combo.setEnabled(False)
            if mode == ConnectionMode.TUN.value:
                self.status_label.setText(
                    "Статус: Подключено (TUN — весь трафик через VPN)"
                )
            else:
                self.status_label.setText(
                    f"Статус: Подключено (SOCKS5 127.0.0.1:{settings.socks_port}, "
                    f"HTTP 127.0.0.1:{settings.http_port})"
                )
        else:
            self.status_label.setText("Статус: Ошибка запуска")
            QMessageBox.critical(
                self, "Ошибка", "Не удалось запустить Xray-core. Смотрите лог."
            )

    def disconnect(self):
        self.backend.stop()
        self.connect_btn.setEnabled(True)
        self.disconnect_btn.setEnabled(False)
        self.mode_combo.setEnabled(True)
        self.status_label.setText("Статус: Отключено")
        self.append_log("[*] Xray-core остановлен.")

    def append_log(self, message: str):
        self.log_output.append(message)

    def closeEvent(self, event):
        self.save_settings()
        self.backend.stop()
        event.accept()


def load_stylesheet() -> str:
    qss_path = Path(__file__).resolve().parent / "style.qss"
    if qss_path.exists():
        return qss_path.read_text(encoding="utf-8")
    return ""


if __name__ == "__main__":
    app = QApplication(sys.argv)
    qss = load_stylesheet()
    if qss:
        app.setStyleSheet(qss)

    window = MainWindow()
    window.show()
    sys.exit(app.exec_())