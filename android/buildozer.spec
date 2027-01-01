[app]

title = VLESS Reality VPN
package.name = vlessvpn
package.domain = org.example
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json,ttf
source.exclude_dirs = tests,bin,.buildozer,.git,.venv,venv,__pycache__,dist,build
source.exclude_patterns = settings.json,xray_config.json,*.pyc,*.pyo,*.log

version = 0.1.0

# pyjnius 1.7.0 убирает использование long и совместим с Cython 3.1+
requirements = python3,kivy,pyjnius==1.7.0

orientation = portrait
fullscreen = 0

#
# Android specific
#

android.accept_sdk_license = True
android.api = 34
android.minapi = 26
android.ndk = 28c
android.ndk_api = 26
android.build_tools_version = 37.0.0
android.archs = arm64-v8a
android.allow_backup = False

android.permissions = INTERNET,FOREGROUND_SERVICE,POST_NOTIFICATIONS,FOREGROUND_SERVICE_SPECIAL_USE

# Java VpnService
android.add_src = src

# Нативные библиотеки (libxray.so, libtun2socks.so)
android.add_libs_arm64_v8a = libs/arm64-v8a/*.so

android.presplash_color = #1e1e2e

# Ветка develop содержит рецепт pyjnius 1.7.0 и пин Cython<3.2
p4a.branch = develop

# Хук для патча AndroidManifest.xml
p4a.hook = p4a_hook.py

#
# Buildozer specific
#

[buildozer]
log_level = 2
warn_on_root = 1