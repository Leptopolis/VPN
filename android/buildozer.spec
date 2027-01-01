[app]
title = VLESS Reality VPN
package.name = vlessvpn
package.domain = org.example
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json,ttf
version = 0.1.0

requirements = python3,kivy,pyjnius

android.permissions = INTERNET,FOREGROUND_SERVICE,POST_NOTIFICATIONS
android.api = 34
android.minapi = 26
android.ndk = 25b
android.archs = arm64-v8a
android.allow_backup = False

# Java VpnService
android.add_src = src

# Бинарники xray + tun2socks
android.add_assets = assets/bin/arm64-v8a/xray:bin/xray,assets/bin/arm64-v8a/tun2socks:bin/tun2socks

# Hook для манифеста
p4a.hook = p4a_hook.py

[buildozer]
log_level = 2
warn_on_root = 1