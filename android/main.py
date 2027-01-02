import os
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.clock import Clock
from kivy.properties import BooleanProperty
from kivy.core.window import Window
from kivy.core.clipboard import Clipboard
from kivy.metrics import dp, sp
from kivy.graphics import Color, RoundedRectangle

from core.models import AppSettings, VlessConfig, ConnectionMode
from core.link_parser import extract_vless_link, parse_vless_link, VlessLinkError
from core.config_generator import ConfigGenerator

try:
    from jnius import autoclass

    PythonActivity = autoclass("org.kivy.android.PythonActivity")
    VpnService = autoclass("android.net.VpnService")
    VlessVpnService = autoclass("org.example.vpn.VlessVpnService")
    ANDROID_JNI_OK = True
except Exception as _jni_exc:
    PythonActivity = None
    VpnService = None
    VlessVpnService = None
    ANDROID_JNI_OK = False
    _JNI_ERROR = str(_jni_exc)

BG = (0.067, 0.067, 0.11, 1)
INPUT = (0.192, 0.196, 0.275, 1)
TEXT = (0.804, 0.839, 0.957, 1)
MUTED = (0.651, 0.678, 0.784, 1)
ACCENT = (0.537, 0.706, 0.98, 1)
DANGER = (0.953, 0.545, 0.659, 1)
SUCCESS = (0.651, 0.89, 0.631, 1)


class StyledInput(TextInput):
    def __init__(self, hint_text="", multiline=False, **kwargs):
        super().__init__(**kwargs)
        self.background_normal = ""
        self.background_color = INPUT
        self.foreground_color = TEXT
        self.hint_text_color = MUTED
        self.cursor_color = ACCENT
        self.multiline = multiline
        self.size_hint_y = None
        self.height = dp(96) if multiline else dp(50)
        self.font_size = sp(15)
        self.padding = [dp(12), dp(10), dp(12), dp(10)]
        self.hint_text = hint_text
        self.write_tab = False


class Field(BoxLayout):
    def __init__(self, label_text, hint_text="", text="", multiline=False, **kwargs):
        super().__init__(**kwargs)
        self.orientation = "vertical"
        self.size_hint_y = None
        self.height = dp(126) if multiline else dp(80)
        self.spacing = dp(4)

        lbl = Label(
            text=label_text,
            color=MUTED,
            font_size=sp(12),
            size_hint_y=None,
            height=dp(20),
            halign="left",
            valign="middle",
        )
        lbl.bind(size=lambda *_: setattr(lbl, "text_size", lbl.size))
        self.add_widget(lbl)

        self.input = StyledInput(hint_text=hint_text, text=text, multiline=multiline)
        self.add_widget(self.input)

    @property
    def text(self):
        return self.input.text

    @text.setter
    def text(self, val):
        self.input.text = val


class MainScreen(BoxLayout):
    connected = BooleanProperty(False)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.orientation = "vertical"
        self.padding = [dp(12), dp(12), dp(12), dp(10)]
        self.spacing = dp(8)

        self._last_service_log = ""

        with self.canvas.before:
            Color(*BG)
            self._bg_rect = RoundedRectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._update_bg, size=self._update_bg)

        self.add_widget(
            Label(
                text="VLESS Reality VPN",
                color=TEXT,
                font_size=sp(20),
                bold=True,
                size_hint_y=None,
                height=dp(36),
            )
        )

        scroll = ScrollView(size_hint=(1, 1), do_scroll_x=False)
        form = BoxLayout(
            orientation="vertical",
            spacing=dp(8),
            size_hint_y=None,
            padding=[dp(4), 0, dp(4), dp(8)],
        )
        form.bind(minimum_height=form.setter("height"))

        # Поле ссылки — многострочное, чтобы помещалась длинная vless://
        self.link_field = Field(
            "VLESS-ссылка",
            "vless://uuid@ip:443?...",
            "",
            multiline=True,
        )
        form.add_widget(self.link_field)

        # Кнопки импорта
        link_btns = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        self.paste_btn = Button(
            text="Вставить из буфера",
            background_normal="",
            background_color=ACCENT,
            color=(0.067, 0.067, 0.11, 1),
            font_size=sp(14),
            bold=True,
        )
        self.paste_btn.bind(on_press=self.paste_from_clipboard)

        self.parse_btn = Button(
            text="Разобрать ссылку",
            background_normal="",
            background_color=ACCENT,
            color=(0.067, 0.067, 0.11, 1),
            font_size=sp(14),
            bold=True,
        )
        self.parse_btn.bind(on_press=self.parse_link)

        link_btns.add_widget(self.paste_btn)
        link_btns.add_widget(self.parse_btn)
        form.add_widget(link_btns)

        self.server_field = Field("IP / домен сервера", "91.x.x.x", "")
        self.port_field = Field("Порт", "443", "443")
        self.uuid_field = Field("UUID", "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx", "")
        self.pbk_field = Field("Public Key (pbk)", "43 символа base64url", "")
        self.sid_field = Field("Short ID (sid)", "например cab8aa42", "")
        self.sni_field = Field("SNI (маскировка)", "www.sony.com", "www.sony.com")
        self.flow_field = Field("Flow", "xtls-rprx-vision", "xtls-rprx-vision")

        for f in (
            self.server_field,
            self.port_field,
            self.uuid_field,
            self.pbk_field,
            self.sid_field,
            self.sni_field,
            self.flow_field,
        ):
            form.add_widget(f)

        scroll.add_widget(form)
        self.add_widget(scroll)

        self.status_label = Label(
            text="Статус: Отключено",
            color=MUTED,
            font_size=sp(15),
            size_hint_y=None,
            height=dp(28),
        )
        self.add_widget(self.status_label)

        self.connect_btn = Button(
            text="Подключиться",
            size_hint_y=None,
            height=dp(58),
            background_normal="",
            background_color=SUCCESS,
            color=(0.067, 0.067, 0.11, 1),
            font_size=sp(17),
            bold=True,
        )
        self.connect_btn.bind(on_press=self.toggle_vpn)
        self.add_widget(self.connect_btn)

        log_header = BoxLayout(size_hint_y=None, height=dp(30), spacing=dp(8))
        lbl = Label(
            text="Логи:",
            color=MUTED,
            font_size=sp(12),
            halign="left",
            valign="middle",
        )
        lbl.bind(size=lambda *_: setattr(lbl, "text_size", lbl.size))
        log_header.add_widget(lbl)

        clear_btn = Button(
            text="Очистить",
            size_hint=(None, 1),
            width=dp(100),
            background_normal="",
            background_color=INPUT,
            color=TEXT,
            font_size=sp(12),
        )
        clear_btn.bind(on_press=lambda *_: self._clear_logs())
        log_header.add_widget(clear_btn)
        self.add_widget(log_header)

        self.log_output = TextInput(
            readonly=True,
            background_normal="",
            background_color=(0.094, 0.094, 0.145, 1),
            foreground_color=MUTED,
            cursor_color=ACCENT,
            size_hint_y=None,
            height=dp(110),
            font_size=sp(11),
            padding=[dp(10), dp(6), dp(10), dp(6)],
        )
        self.add_widget(self.log_output)

        self.load_settings()

        if not ANDROID_JNI_OK:
            self.log(f"[Предупреждение] JNI недоступен: {_JNI_ERROR}")

        Clock.schedule_interval(self._poll_service_log, 1.0)

    def _update_bg(self, *args):
        self._bg_rect.pos = self.pos
        self._bg_rect.size = self.size

    def _clear_logs(self):
        self.log_output.text = ""
        self._last_service_log = ""
        try:
            log_file = self.files_dir() / "vpn_service.log"
            if log_file.exists():
                log_file.write_text("", encoding="utf-8")
        except Exception:
            pass

    def log(self, msg: str):
        def _append(*_):
            self.log_output.text += msg + "\n"
            self.log_output.cursor = (0, len(self.log_output._lines))
        Clock.schedule_once(_append)

    def files_dir(self) -> Path:
        if PythonActivity is not None:
            activity = PythonActivity.mActivity
            return Path(activity.getFilesDir().getAbsolutePath())
        return Path.cwd()

    def _poll_service_log(self, *_):
        try:
            log_file = self.files_dir() / "vpn_service.log"
            if not log_file.exists():
                return
            content = log_file.read_text(encoding="utf-8", errors="replace")
            if len(content) < len(self._last_service_log):
                self._last_service_log = ""
            if len(content) > len(self._last_service_log):
                new_part = content[len(self._last_service_log):]
                self._last_service_log = content
                for line in new_part.splitlines():
                    line = line.strip()
                    if line:
                        self.log("[svc] " + line)
        except Exception:
            pass

    def paste_from_clipboard(self, *_):
        try:
            text = Clipboard.paste() or ""
            if not text.strip():
                self.log("[Предупреждение] Буфер обмена пуст.")
                return
            self.link_field.text = text
            self.log("[OK] Ссылка вставлена из буфера.")
        except Exception as e:
            self.log(f"[Ошибка] Не удалось вставить из буфера: {e}")

    def load_settings(self):
        try:
            path = self.files_dir() / "settings.json"
            s = AppSettings.load(path)
            p = s.profile
            self.server_field.text = p.server_ip
            self.port_field.text = str(p.port)
            self.uuid_field.text = p.uuid
            self.pbk_field.text = p.public_key
            self.sid_field.text = p.short_id
            self.sni_field.text = p.sni
            self.flow_field.text = p.flow
            self.log("[OK] Настройки загружены.")
        except Exception as e:
            self.log(f"[Предупреждение] Настройки не загружены: {e}")

    def save_settings(self):
        try:
            port = int(self.port_field.text.strip() or "443")
        except ValueError:
            port = 443

        p = VlessConfig(
            server_ip=self.server_field.text,
            port=port,
            uuid=self.uuid_field.text,
            public_key=self.pbk_field.text,
            short_id=self.sid_field.text,
            sni=self.sni_field.text,
            flow=self.flow_field.text,
        ).clean()

        errors = p.validate()
        s = AppSettings(profile=p, mode=ConnectionMode.PROXY).clean()
        s.save(self.files_dir() / "settings.json")
        return s, errors

    def parse_link(self, *_):
        try:
            link = extract_vless_link(self.link_field.text)
            parsed = parse_vless_link(link, validate=True)
            self.server_field.text = parsed.server_ip
            self.port_field.text = str(parsed.port)
            self.uuid_field.text = parsed.uuid
            self.pbk_field.text = parsed.public_key
            self.sid_field.text = parsed.short_id
            self.sni_field.text = parsed.sni
            self.flow_field.text = parsed.flow
            self.save_settings()
            self.log("[OK] Ссылка разобрана и сохранена.")
        except (VlessLinkError, ValueError) as e:
            self.log(f"[Ошибка] {e}")

    def toggle_vpn(self, *_):
        if self.connected:
            self.stop_vpn()
        else:
            self.start_vpn()

    def start_vpn(self):
        if not ANDROID_JNI_OK:
            self.log("[Ошибка] JNI/Android API недоступны.")
            return

        activity = PythonActivity.mActivity
        intent = VpnService.prepare(activity)
        if intent is not None:
            activity.startActivityForResult(intent, 0)
            self.log("Подтвердите разрешение VPN и нажмите «Подключиться» ещё раз.")
            return

        settings, errors = self.save_settings()
        if errors:
            self.log("[Ошибка] " + "; ".join(errors))
            return

        info = activity.getApplicationInfo()
        lib_dir = Path(info.nativeLibraryDir)
        xray_path = lib_dir / "libxray.so"
        tun2socks_path = lib_dir / "libtun2socks.so"

        if not xray_path.exists() or not tun2socks_path.exists():
            self.log(
                f"[Ошибка] Нативные бинарники не найдены в {lib_dir}: "
                f"xray={xray_path.exists()}, tun2socks={tun2socks_path.exists()}"
            )
            return

        gen = ConfigGenerator(settings.profile, settings)
        config = gen.generate_client_config(mode="proxy")

        config_path = self.files_dir() / "xray_config.json"
        config_path.write_text(json.dumps(config, indent=2), encoding="utf-8")

        VlessVpnService.start(
            activity,
            str(config_path),
            str(xray_path),
            str(tun2socks_path),
            10808,
        )

        self.connected = True
        self.status_label.text = "Статус: Подключено (VpnService + tun2socks)"
        self.status_label.color = SUCCESS
        self.connect_btn.text = "Отключиться"
        self.connect_btn.background_color = DANGER
        self.log("[OK] VpnService запущен.")

    def stop_vpn(self):
        if ANDROID_JNI_OK:
            try:
                activity = PythonActivity.mActivity
                VlessVpnService.stop(activity)
            except Exception as e:
                self.log(f"[Предупреждение] Ошибка остановки сервиса: {e}")

        self.connected = False
        self.status_label.text = "Статус: Отключено"
        self.status_label.color = MUTED
        self.connect_btn.text = "Подключиться"
        self.connect_btn.background_color = SUCCESS
        self.log("[*] VpnService остановлен.")


class VpnApp(App):
    def build(self):
        Window.clearcolor = BG
        Window.softinput_mode = "below_target"
        return MainScreen()


if __name__ == "__main__":
    VpnApp().run()