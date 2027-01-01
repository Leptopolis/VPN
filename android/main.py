import os
import json
from pathlib import Path

from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.uix.label import Label
from kivy.clock import Clock
from kivy.properties import StringProperty, BooleanProperty

from jnius import autoclass

from core.models import AppSettings, VlessConfig, ConnectionMode
from core.link_parser import extract_vless_link, parse_vless_link, VlessLinkError
from core.config_generator import ConfigGenerator

PythonActivity = autoclass("org.kivy.android.PythonActivity")
VpnService = autoclass("android.net.VpnService")
VlessVpnService = autoclass("org.example.vpn.VlessVpnService")


class MainScreen(BoxLayout):
    status = StringProperty("Отключено")
    connected = BooleanProperty(False)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.orientation = "vertical"
        self.padding = 16
        self.spacing = 8

        self.link_input = TextInput(hint_text="vless://...", multiline=False)
        self.parse_btn = Button(text="Разобрать ссылку", size_hint=(1, None), height=44)
        self.parse_btn.bind(on_press=self.parse_link)

        self.ip_input = TextInput(hint_text="IP сервера", multiline=False)
        self.port_input = TextInput(text="443", multiline=False)
        self.uuid_input = TextInput(hint_text="UUID", multiline=False)
        self.pbk_input = TextInput(hint_text="Public Key (pbk)", multiline=False)
        self.sid_input = TextInput(hint_text="Short ID (sid)", multiline=False)
        self.sni_input = TextInput(text="www.sony.com", multiline=False)
        self.flow_input = TextInput(text="xtls-rprx-vision", multiline=False)

        for w in [
            self.link_input, self.parse_btn,
            self.ip_input, self.port_input, self.uuid_input,
            self.pbk_input, self.sid_input, self.sni_input, self.flow_input,
        ]:
            self.add_widget(w)

        self.connect_btn = Button(text="Подключиться", size_hint=(1, None), height=54)
        self.connect_btn.bind(on_press=self.toggle_vpn)
        self.add_widget(self.connect_btn)

        self.status_label = Label(text="Статус: Отключено")
        self.add_widget(self.status_label)

        self.log_output = TextInput(readonly=True, size_hint=(1, 1))
        self.add_widget(self.log_output)

        self.load_settings()

    def log(self, msg: str):
        def _append(*_):
            self.log_output.text += msg + "\n"
        Clock.schedule_once(_append)

    def files_dir(self) -> Path:
        activity = PythonActivity.mActivity
        return Path(activity.getFilesDir().getAbsolutePath())

    def native_lib_dir(self) -> Path:
        activity = PythonActivity.mActivity
        app_info = activity.getApplicationInfo()
        return Path(app_info.nativeLibraryDir)

    def load_settings(self):
        path = self.files_dir() / "settings.json"
        s = AppSettings.load(path)
        p = s.profile
        self.ip_input.text = p.server_ip
        self.port_input.text = str(p.port)
        self.uuid_input.text = p.uuid
        self.pbk_input.text = p.public_key
        self.sid_input.text = p.short_id
        self.sni_input.text = p.sni
        self.flow_input.text = p.flow
        self.log("[OK] Настройки загружены.")

    def save_settings(self):
        try:
            port = int(self.port_input.text.strip() or "443")
        except ValueError:
            port = 443

        p = VlessConfig(
            server_ip=self.ip_input.text,
            port=port,
            uuid=self.uuid_input.text,
            public_key=self.pbk_input.text,
            short_id=self.sid_input.text,
            sni=self.sni_input.text,
            flow=self.flow_input.text,
        ).clean()

        errors = p.validate()
        s = AppSettings(profile=p, mode=ConnectionMode.PROXY).clean()
        s.save(self.files_dir() / "settings.json")
        return s, errors

    def parse_link(self, *_):
        try:
            link = extract_vless_link(self.link_input.text)
            parsed = parse_vless_link(link, validate=True)
            self.ip_input.text = parsed.server_ip
            self.port_input.text = str(parsed.port)
            self.uuid_input.text = parsed.uuid
            self.pbk_input.text = parsed.public_key
            self.sid_input.text = parsed.short_id
            self.sni_input.text = parsed.sni
            self.flow_input.text = parsed.flow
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

        lib_dir = self.native_lib_dir()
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
        self.connect_btn.text = "Отключиться"
        self.log("[OK] VpnService запущен.")

    def stop_vpn(self):
        activity = PythonActivity.mActivity
        VlessVpnService.stop(activity)
        self.connected = False
        self.status_label.text = "Статус: Отключено"
        self.connect_btn.text = "Подключиться"
        self.log("[*] VpnService остановлен.")


class VpnApp(App):
    def build(self):
        return MainScreen()


if __name__ == "__main__":
    VpnApp().run()