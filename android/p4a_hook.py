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


def _patch_target_manifest(toolchain) -> None:
    dist_dir = getattr(toolchain._dist, "dist_dir", None)
    if not dist_dir:
        print("[p4a_hook] dist_dir not found, skipping")
        return

    manifest_path = Path(dist_dir) / "src" / "main" / "AndroidManifest.xml"
    if not manifest_path.exists():
        print(f"[p4a_hook] manifest not found: {manifest_path}")
        return

    text = manifest_path.read_text(encoding="utf-8")
    modified = False

    # 1. Добавляем <service> внутрь <application>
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

    # 2. Добавляем android:extractNativeLibs="true" в <application>
    if "android:extractNativeLibs" not in text:
        new_text = re.sub(
            r"<application\b",
            '<application android:extractNativeLibs="true"',
            text,
            count=1,
        )
        if new_text != text:
            text = new_text
            modified = True

    if modified:
        manifest_path.write_text(text, encoding="utf-8")
        print(f"[p4a_hook] Patched target manifest: {manifest_path}")
    else:
        print("[p4a_hook] Target manifest already patched or nothing to do")


# p4a lifecycle hooks
def before_apk_build(toolchain) -> None:
    _patch_target_manifest(toolchain)


def before_apk_assemble(toolchain) -> None:
    _patch_target_manifest(toolchain)


def after_apk_build(toolchain) -> None:
    pass