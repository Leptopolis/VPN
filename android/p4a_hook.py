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


def _patch_manifest(toolchain) -> None:
    dist_dir = getattr(toolchain._dist, "dist_dir", None)
    if not dist_dir:
        return

    manifest_path = Path(dist_dir) / "src" / "main" / "AndroidManifest.xml"
    if not manifest_path.exists():
        print(f"[p4a_hook] manifest not found: {manifest_path}")
        return

    text = manifest_path.read_text(encoding="utf-8")
    modified = False

    if "org.example.vpn.VlessVpnService" not in text:
        if "</application>" in text:
            text = text.replace(
                "</application>",
                SERVICE_XML + "\n    </application>",
                1,
            )
            modified = True
        else:
            print(f"[p4a_hook] </application> not found in {manifest_path}")

    # Убираем extractNativeLibs из манифеста, если он там остался от прошлых патчей
    if 'android:extractNativeLibs="true"' in text:
        text = text.replace('android:extractNativeLibs="true"', "")
        modified = True

    if modified:
        manifest_path.write_text(text, encoding="utf-8")
        print(f"[p4a_hook] Patched manifest: {manifest_path}")


def _patch_gradle(toolchain) -> None:
    dist_dir = getattr(toolchain._dist, "dist_dir", None)
    if not dist_dir:
        return

    gradle_path = Path(dist_dir) / "build.gradle"
    if not gradle_path.exists():
        print(f"[p4a_hook] build.gradle not found: {gradle_path}")
        return

    text = gradle_path.read_text(encoding="utf-8")
    if "useLegacyPackaging" in text:
        return

    # Вставляем packagingOptions внутрь блока android { ... }
    needle = re.search(r"android\s*\{", text)
    if not needle:
        print("[p4a_hook] android { block not found in build.gradle")
        return

    injection = """
    packagingOptions {
        jniLibs {
            useLegacyPackaging = true
        }
    }
"""
    pos = needle.end()
    text = text[:pos] + injection + text[pos:]
    gradle_path.write_text(text, encoding="utf-8")
    print(f"[p4a_hook] Patched build.gradle: {gradle_path}")


def before_apk_build(toolchain) -> None:
    _patch_manifest(toolchain)


def before_apk_assemble(toolchain) -> None:
    _patch_manifest(toolchain)
    _patch_gradle(toolchain)


def after_apk_build(toolchain) -> None:
    pass