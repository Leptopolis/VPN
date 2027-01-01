from pathlib import Path
import re
import traceback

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


def _patch_manifest(manifest_path: Path) -> None:
    try:
        text = manifest_path.read_text(encoding="utf-8")
    except Exception as exc:
        print(f"[p4a_hook] Cannot read {manifest_path}: {exc}")
        return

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
        try:
            manifest_path.write_text(text, encoding="utf-8")
            print(f"[p4a_hook] Patched manifest: {manifest_path}")
        except Exception as exc:
            print(f"[p4a_hook] Cannot write {manifest_path}: {exc}")


def _collect_manifest_candidates(toolchain) -> list[Path]:
    candidates: list[Path] = []
    ctx = getattr(toolchain, "ctx", None)
    if ctx is None:
        return candidates

    for attr in ("dist_dir", "build_dir"):
        base = getattr(ctx, attr, None)
        if not base:
            continue
        base_path = Path(str(base))
        if not base_path.exists():
            continue

        for rel in (
            "src/main/AndroidManifest.xml",
            "AndroidManifest.xml",
            "templates/AndroidManifest.tmpl.xml",
        ):
            p = base_path / rel
            if p.exists():
                candidates.append(p)

        try:
            for p in base_path.rglob("AndroidManifest*.xml"):
                if p not in candidates and p.is_file():
                    candidates.append(p)
        except Exception:
            pass

    return candidates


def _patch_all(toolchain) -> None:
    try:
        candidates = _collect_manifest_candidates(toolchain)
        if not candidates:
            print("[p4a_hook] No AndroidManifest.xml candidates found yet.")
            return
        for p in candidates:
            _patch_manifest(p)
    except Exception:
        print("[p4a_hook] Unexpected error:")
        traceback.print_exc()


# p4a lifecycle hooks
def before_apk_build(toolchain) -> None:
    _patch_all(toolchain)


def before_apk_assemble(toolchain) -> None:
    _patch_all(toolchain)


def after_apk_build(toolchain) -> None:
    pass