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
    QPlainTextEdit,
    QMessageBox,
    QFormLayout,
    QGroupBox,
    QCheckBox,
    QComboBox,
    QStackedWidget,
    QSizePolicy,
)
from PyQt5.QtCore import Qt, pyqtSignal, QObject, QTimer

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
        self.setWindowTitle("VLESS Reality VPN")
        self.resize(820, 560)
        self.setMinimumSize(740, 500)

        self.log_bridge = LogBridge()
        self.log_bridge.log_signal.connect(self.append_log)

        self.backend = XrayDesktopBackend(
            log_callback=self.log_bridge.log_signal.emit,
            xray_path=default_xray_path(),
        )
        self.settings = AppSettings()

        self._build_ui()
        self.load_settings()

        if self.auto_connect_cb.isChecked():
            QTimer.singleShot(600, self.connect)

    # ------------------------------------------------------------------
    # UI
    # ------------------------------------------------------------------
    def _build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # --- Sidebar ---
        sidebar = QWidget()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(190)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(12, 12, 12, 12)
        side_layout.setSpacing(6)

        title = QLabel("VLESS VPN")
        title.setObjectName("AppTitle")
        side_layout.addWidget(title)

        self.nav_home_btn = QPushButton("  Подключение")
        self.nav_settings_btn = QPushButton("  Настройки")
        self.nav_logs_btn = QPushButton("  Логи")

        for btn in (self.nav_home_btn, self.nav_settings_btn, self.nav_logs_btn):
            btn.setProperty("class", "NavBtn")
            btn.setCursor(Qt.PointingHandCursor)
            side_layout.addWidget(btn)

        side_layout.addStretch()

        self.nav_home_btn.clicked.connect(lambda: self.switch_page(0))
        self.nav_settings_btn.clicked.connect(lambda: self.switch_page(1))
        self.nav_logs_btn.clicked.connect(lambda: self.switch_page(2))

        root_layout.addWidget(sidebar)

        # --- Main Stack ---
        self.stack = QStackedWidget()
        root_layout.addWidget(self.stack, 1)

        self.stack.addWidget(self._build_home_page())
        self.stack.addWidget(self._build_settings_page())
        self.stack.addWidget(self._build_logs_page())

        self.switch_page(0)

    def _build_home_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        # Header / Status
        header_card = QGroupBox("Состояние подключения")
        h_layout = QVBoxLayout(header_card)
        h_layout.setSpacing(10)

        self.status_badge = QLabel("Отключено")
        self.status_badge.setObjectName("StatusBadge")
        self.status_badge.setAlignment(Qt.AlignCenter)
        self.status_badge.setFixedWidth(160)
        h_layout.addWidget(self.status_badge, alignment=Qt.AlignLeft)

        self.server_summary = QLabel("Сервер не выбран")
        self.server_summary.setStyleSheet("color: #a6adc8; font-size: 14px;")
        h_layout.addWidget(self.server_summary)

        self.connect_btn = QPushButton("Подключиться")
        self.connect_btn.setObjectName("BigConnectBtn")
        self.connect_btn.setCursor(Qt.PointingHandCursor)
        self.connect_btn.setMinimumHeight(58)
        self.connect_btn.clicked.connect(self.toggle_connection)
        h_layout.addWidget(self.connect_btn)

        layout.addWidget(header_card)

        # Mode & Quick toggles
        mode_card = QGroupBox("Режим и параметры")
        mode_layout = QFormLayout(mode_card)
        mode_layout.setSpacing(10)

        self.mode_combo = QComboBox()
        self.mode_combo.addItem("TUN — весь трафик компьютера через VPN", ConnectionMode.TUN.value)
        self.mode_combo.addItem("Прокси (SOCKS5 / HTTP)", ConnectionMode.PROXY.value)
        mode_layout.addRow("Режим работы:", self.mode_combo)

        opts_row = QHBoxLayout()
        self.auto_connect_cb = QCheckBox("Автоподключение при запуске")
        self.block_quic_cb = QCheckBox("Блокировать QUIC (UDP/443)")
        opts_row.addWidget(self.auto_connect_cb)
        opts_row.addWidget(self.block_quic_cb)
        opts_row.addStretch()
        mode_layout.addRow(opts_row)

        layout.addWidget(mode_card)

        # Quick VLESS link import
        link_card = QGroupBox("Быстрый импорт VLESS-ссылки")
        link_layout = QHBoxLayout(link_card)
        self.link_input = QLineEdit()
        self.link_input.setPlaceholderText("Вставьте vless://uuid@ip:443?security=reality&pbk=...&sid=...&sni=...")
        self.parse_btn = QPushButton("Импортировать")
        self.parse_btn.clicked.connect(self.parse_link)
        link_layout.addWidget(self.link_input, 1)
        link_layout.addWidget(self.parse_btn)

        layout.addWidget(link_card)
        layout.addStretch()
        return page

    def _build_settings_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        form_group = QGroupBox("Параметры VLESS + Reality")
        form = QFormLayout(form_group)
        form.setSpacing(10)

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

        layout.addWidget(form_group)

        btn_row = QHBoxLayout()
        self.save_btn = QPushButton("Сохранить настройки")
        self.save_btn.clicked.connect(self.save_settings_clicked)
        btn_row.addStretch()
        btn_row.addWidget(self.save_btn)
        layout.addLayout(btn_row)
        layout.addStretch()
        return page

    def _build_logs_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)

        top_row = QHBoxLayout()
        top_row.addWidget(QLabel("Лог Xray-core:"))
        top_row.addStretch()
        clear_btn = QPushButton("Очистить")
        clear_btn.clicked.connect(lambda: self.log_output.clear())
        top_row.addWidget(clear_btn)
        layout.addLayout(top_row)

        self.log_output = QPlainTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setMaximumBlockCount(2000)
        layout.addWidget(self.log_output, 1)
        return page

    def switch_page(self, index: int):
        self.stack.setCurrentIndex(index)
        self._set_nav_active(self.nav_home_btn, index == 0)
        self._set_nav_active(self.nav_settings_btn, index == 1)
        self._set_nav_active(self.nav_logs_btn, index == 2)

    @staticmethod
    def _set_nav_active(btn: QPushButton, active: bool):
        btn.setProperty("active", "true" if active else "false")
        btn.style().unpolish(btn)
        btn.style().polish(btn)

    def _set_status_ui(self, text: str, connected: bool = False, error: bool = False):
        self.status_badge.setText(text)
        self.status_badge.setProperty("connected", "true" if connected else "false")
        self.status_badge.setProperty("error", "true" if error else "false")
        self.status_badge.style().unpolish(self.status_badge)
        self.status_badge.style().polish(self.status_badge)

        self.connect_btn.setText("Отключиться" if connected else "Подключиться")
        self.connect_btn.setProperty("connected", "true" if connected else "false")
        self.connect_btn.style().unpolish(self.connect_btn)
        self.connect_btn.style().polish(self.connect_btn)

        self.mode_combo.setEnabled(not connected)

    def _update_server_summary(self):
        ip = self.ip_input.text().strip()
        port = self.port_input.text().strip() or "443"
        sni = self.sni_input.text().strip()
        mode = self.mode_combo.currentText()
        if ip:
            self.server_summary.setText(f"Сервер: {ip}:{port}  •  SNI: {sni}  •  {mode}")
        else:
            self.server_summary.setText("Сервер не выбран")

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------
    def load_settings(self):
        path = settings_file()
        self.settings = AppSettings.load(path)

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
        self._update_server_summary()
        self.append_log("[OK] Настройки загружены.")

    def collect_settings(self) -> tuple[AppSettings, list[str]]:
        port_raw = self.port_input.text().strip()
        try:
            port = int(port_raw or "443")
        except ValueError:
            port = 443

        profile = VlessConfig(
            server_ip=self.ip_input.text(),
            port=port,
            uuid=self.uuid_input.text(),
            public_key=self.pbk_input.text(),
            short_id=self.sid_input.text(),
            sni=self.sni_input.text(),
            flow=self.flow_input.text(),
            fingerprint=self.fp_input.text(),
        ).clean()

        errors = profile.validate()

        settings = AppSettings(
            profile=profile,
            mode=ConnectionMode(self.mode_combo.currentData()),
            auto_connect=self.auto_connect_cb.isChecked(),
            block_quic=self.block_quic_cb.isChecked(),
        ).clean()

        return settings, errors

    def save_settings(self):
        try:
            self.settings, _ = self.collect_settings()
            self.settings.save(settings_file())
            self._update_server_summary()
        except Exception as e:
            self.append_log(f"[Предупреждение] Не удалось сохранить настройки: {e}")

    def save_settings_clicked(self):
        settings, errors = self.collect_settings()
        if errors:
            QMessageBox.warning(self, "Ошибка конфигурации", "\n".join(errors))
            return
        self.settings = settings
        self.save_settings()
        QMessageBox.information(self, "Сохранено", "Настройки успешно сохранены.")
        self.switch_page(0)

    # ------------------------------------------------------------------
    # Link import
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
            self.switch_page(0)
        except (VlessLinkError, ValueError) as e:
            QMessageBox.critical(self, "Ошибка разбора", str(e))

    # ------------------------------------------------------------------
    # Connect / Disconnect
    # ------------------------------------------------------------------
    def toggle_connection(self):
        if self.backend.is_running():
            self.disconnect()
        else:
            self.connect()

    def connect(self):
        settings, errors = self.collect_settings()
        if errors:
            QMessageBox.warning(self, "Ошибка конфигурации", "\n".join(errors))
            self.switch_page(1)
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
            self._set_status_ui("Подключено", connected=True)
            if mode == ConnectionMode.TUN.value:
                self.status_badge.setToolTip("TUN — весь трафик идёт через VPN")
            else:
                self.status_badge.setToolTip(
                    f"Прокси: SOCKS5 127.0.0.1:{settings.socks_port}, HTTP 127.0.0.1:{settings.http_port}"
                )
        else:
            self._set_status_ui("Ошибка запуска", error=True)
            QMessageBox.critical(
                self, "Ошибка", "Не удалось запустить Xray-core. Смотрите вкладку «Логи»."
            )

    def disconnect(self):
        self.backend.stop()
        self._set_status_ui("Отключено")
        self.append_log("[*] Xray-core остановлен.")

    def append_log(self, message: str):
        self.log_output.appendPlainText(message)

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
    app.setStyle("Fusion")
    qss = load_stylesheet()
    if qss:
        app.setStyleSheet(qss)

    window = MainWindow()
    window.show()
    sys.exit(app.exec_())