from pathlib import Path
import re

SERVICE_XML = """
        <service
            android:name="org.example.vpn.VlessVpnService"
            android:permission="android.permission.BIND_VPN_SERVICE"
            android:exported="false"
            android:foregroundServiceType="specialUse">
            <intent-filter>
                <action android:name="android.net.VpnService" />
            </intent-filter>
            <property
                android:name="android.app.PROPERTY_SPECIAL_USE_FGS_SUBTYPE"
                android:value="vpn" />
        </service>
"""

def after_apk_build(toolchain):
    # hook вызывается после сборки APK; при необходимости можно патчить манифест до сборки
    pass

def _patch_manifest(manifest_path: Path):
    text = manifest_path.read_text(encoding="utf-8")
    if "org.example.vpn.VlessVpnService" in text:
        return
    # Вставляем перед </application>
    text = re.sub(r"</application>", SERVICE_XML + "\n    </application>", text, count=1)
    manifest_path.write_text(text, encoding="utf-8")

# p4a вызывает хуки по имени события
def before_apk_build(toolchain):
    # ищем AndroidManifest.xml в build-каталоге p4a
    candidates = list(Path.cwd().rglob("AndroidManifest.xml"))
    for c in candidates:
        if "build" in str(c):
            _patch_manifest(c)