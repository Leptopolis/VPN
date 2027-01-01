[app]

# (str) Title of your application
title = VLESS Reality VPN

# (str) Package name
package.name = vlessvpn

# (str) Package domain (needed for android/ios packaging)
package.domain = org.example

# (str) Source code where the main.py live
source.dir = .

# (list) Source files to include
source.include_exts = py,png,jpg,kv,atlas,json,ttf

# (list) Source files to exclude
source.exclude_dirs = tests,bin,.buildozer,.git,.venv,venv,__pycache__,dist,build

# (list) List of exclusions using pattern matching
source.exclude_patterns = settings.json,xray_config.json,*.pyc,*.pyo,*.log

# (str) Application version
version = 0.1.0

# (list) Application requirements
requirements = python3,kivy,pyjnius==1.6.1

# (str) Supported orientation
orientation = portrait

# (bool) Indicate if the application should be fullscreen or not
fullscreen = 0


#
# Android specific
#

# (bool) Automatically accept SDK license
android.accept_sdk_license = True

# (str) Android API level
android.api = 34

# (int) Minimum API level
android.minapi = 26

# (str) Android NDK version
android.ndk = 28c

# (int) Android NDK API level
android.ndk_api = 26

# (str) Android build-tools version (pinned to stable to avoid pre-release bugs)
android.build_tools_version = 37.0.0

# (list) Android architectures
android.archs = arm64-v8a

# (bool) Disable backup
android.allow_backup = False

# (list) Permissions
android.permissions = INTERNET,FOREGROUND_SERVICE,POST_NOTIFICATIONS,FOREGROUND_SERVICE_SPECIAL_USE

# (str) Java source directory (contains org/example/vpn/VlessVpnService.java)
android.add_src = src

# (list) Native libraries for arm64-v8a (libxray.so, libtun2socks.so)
android.add_libs_arm64_v8a = libs/arm64-v8a/*.so

# (str) Presplash background color
android.presplash_color = #1e1e2e

# (str) p4a branch
p4a.branch = master

# (str) p4a hook to patch AndroidManifest.xml
p4a.hook = p4a_hook.py


#
# Buildozer specific
#

[buildozer]

# (int) Log level (0 = error only, 1 = info, 2 = debug)
log_level = 2

# (int) Display warning if buildozer is run as root
warn_on_root = 1