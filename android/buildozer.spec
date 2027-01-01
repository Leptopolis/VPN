[app]
title = VLESS Reality VPN
package.name = vlessvpn
package.domain = org.example
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json,ttf
version = 0.1.0

requirements = python3,kivy,pyjnius

android.permissions = INTERNET,FOREGROUND_SERVICE,POST_NOTIFICATIONS,FOREGROUND_SERVICE_SPECIAL_USE
android.api = 34
android.minapi = 26
android.ndk = 25b
android.archs = arm64-v8a
android.allow_backup = False

# Фиксируем стабильную версию build-tools, чтобы Buildozer не выбирал pre-release
android.build_tools_version = 37.0.0

# Java VpnService
android.add_src = src

# Нативные бинарники (libxray.so, libtun2socks.so) в lib/arm64-v8a/
android.add_libs_arm64_v8a = libs/arm64-v8a/*.so

# Hook для AndroidManifest.xml
p4a.hook = p4a_hook.py

[buildozer]
log_level = 2
warn_on_root = 1