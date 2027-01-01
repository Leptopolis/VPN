[app]

# (str) Title of your application
title = VLESS Reality VPN

# (str) Package name
package.name = vlessvpn

# (str) Package domain (needed for android/ios packaging)
package.domain = org.example

# (str) Source code where the main.py live
source.dir = .

# (list) Source files to include (let empty to include all the files)
source.include_exts = py,png,jpg,kv,atlas,json,ttf,so,java

# (list) List of inclusions using pattern matching
# source.include_patterns = assets/*,images/*.png

# (list) Source files to exclude (let empty to not exclude anything)
source.exclude_dirs = tests,bin,.buildozer,.git,.venv,venv,__pycache__,dist,build,desktop,scripts,docs

# (list) List of exclusions using pattern matching
source.exclude_patterns = settings.json,xray_config.json,*.pyc,*.pyo,*.log

# (str) Application versioning (method 1)
version = 0.1.0

# (str) Application versioning (method 2)
# version.regex = __version__ = ['"](.*)['"]
# version.filename = %(source.dir)s/main.py

# (list) Application requirements
# pyjnius needed for VpnService JNI bridge
requirements = python3,kivy,pyjnius

# (str) Presplash of the Application
# presplash.filename = %(source.dir)s/assets/presplash.png

# (str) Icon of the Application
# icon.filename = %(source.dir)s/assets/icon.png

# (str) Supported orientation (one of landscape, sensorLandscape, portrait or all)
orientation = portrait

# (bool) Indicate if the application should be fullscreen or not
fullscreen = 0


#
# Android specific
#

# (bool) If True, then automatically accept SDK license
# agreements. This is intended for automation only. If set to False,
# the user will be shown the license when first running buildozer.
android.accept_sdk_license = True

# (str) The Android API version to use for building the application
android.api = 34

# (int) The minimum API level allowed for running the application
android.minapi = 26

# (str) Android NDK version to use
# 28c recommended by p4a (required for NDK APIs / modern Clang on Ubuntu 26.04 runners)
android.ndk = 28c

# (int) Android NDK API to use. This is the minimum API your app will support
android.ndk_api = 26

# (str) Android build-tools version
# Pinned to stable 37.0.0 to avoid Buildozer picking pre-release 38.0.0rc2
android.build_tools_version = 37.0.0

# (list) The Android archs to build for, choices: armeabi-v7a, arm64-v8a, x86, x86_64
android.archs = arm64-v8a

# (bool) enables Android auto backup feature (Android API >=23)
android.allow_backup = False

# (list) Permissions
android.permissions = INTERNET,FOREGROUND_SERVICE,POST_NOTIFICATIONS,FOREGROUND_SERVICE_SPECIAL_USE,BIND_VPN_SERVICE

# (str) The Android manifest application extra arguments
# extractNativeLibs=true is set via p4a_hook.py as well, but keeps compatibility

# (str) Java source directory to include in the build
# Contains src/org/example/vpn/VlessVpnService.java
android.add_src = src

# (list) Native libraries for arm64-v8a
# Contains libxray.so and libtun2socks.so fetched by scripts/fetch_android_bins.py
android.add_libs_arm64_v8a = libs/arm64-v8a/*.so

# (str) Presplash background color
android.presplash_color = #1e1e2e

# (str) p4a branch (develop is required for modern SDK/NDK & Python 3.11)
p4a.branch = develop

# (str) p4a hook to patch AndroidManifest.xml (register VlessVpnService + extractNativeLibs)
p4a.hook = p4a_hook.py


#
# iOS specific
#
# (str) Name of the certificate to use for signing the debug version
# ios.codesign.debug = "iPhone Developer: <lastname> <firstname> (<hexstring>)"


#
# Buildozer specific
#

[buildozer]

# (int) Log level (0 = error only, 1 = info, 2 = debug (with command output))
log_level = 2

# (int) Display warning if buildozer is run as root (0 = False, 1 = True)
warn_on_root = 1