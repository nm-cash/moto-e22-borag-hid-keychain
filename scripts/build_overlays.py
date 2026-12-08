#!/usr/bin/env python3
"""
Builds the 4 Android 12 static RRO overlay APKs for Motorola Moto E22 (borag-minimal):
  1. BoragDocumentsUIOverlay.apk      -> exposes native Files (DocumentsUI) in App Drawer
  2. BoragSettingsProviderOverlay.apk -> brightness 70% (179/255), adaptive brightness OFF
  3. BoragFrameworkOverlay.apk        -> Dark Mode ON by default (config_defaultNightMode=2)
  4. BoragLauncherOverlay.apk         -> disables MotoLauncher Discovery/Google panel/Checkin/suggestions

All overlays are static (android:isStatic="true", android:priority="99"), placed in
/product/overlay/, and survive any Factory Reset with zero root or runtime scripts.
"""

import argparse
import os
import shutil
import subprocess
from pathlib import Path

APKTOOLS_DEFAULT = "/home/student/Downloads/moto-e20-hid-kernel/super-work/apktools"


def run(cmd, env=None):
    res = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Command failed: {' '.join(cmd)}\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}")
    return res.stdout


def build_rro(
    name: str,
    pkg: str,
    target_pkg: str,
    res_files: dict[str, str],
    out_dir: Path,
    work_dir: Path,
    framework_apk: Path,
    apktools: Path,
    env: dict,
    target_name: str | None = None,
):
    aapt2 = str(apktools / "usr/bin/aapt2")
    zipalign = str(apktools / "usr/bin/zipalign")
    java = str(apktools / "usr/lib/jvm/java-21-openjdk-amd64/bin/java")
    apksigner_jar = str(apktools / "usr/share/java/apksigner-35.0.2.jar")

    ov_dir = work_dir / name
    if ov_dir.exists():
        shutil.rmtree(ov_dir)
    res_dir = ov_dir / "res"
    res_dir.mkdir(parents=True)

    target_name_attr = f'\n        android:targetName="{target_name}"' if target_name else ""
    manifest = ov_dir / "AndroidManifest.xml"
    manifest.write_text(
        f"""<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="{pkg}"
    android:versionCode="1"
    android:versionName="1.0">
    <application android:hasCode="false" />
    <overlay
        android:targetPackage="{target_pkg}"{target_name_attr}
        android:isStatic="true"
        android:priority="99" />
</manifest>
""",
        encoding="utf-8",
    )

    for rel_path, content in res_files.items():
        fp = res_dir / rel_path
        fp.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            fp.write_bytes(content)
        else:
            fp.write_text(content, encoding="utf-8")

    compiled_zip = ov_dir / "res.zip"
    run([aapt2, "compile", "--dir", str(res_dir), "-o", str(compiled_zip)], env=env)

    unsigned_apk = ov_dir / f"{name}-unsigned.apk"
    run(
        [
            aapt2,
            "link",
            "-o",
            str(unsigned_apk),
            "-I",
            str(framework_apk),
            "--manifest",
            str(manifest),
            "--min-sdk-version",
            "31",
            "--target-sdk-version",
            "31",
            str(compiled_zip),
        ],
        env=env,
    )

    aligned_apk = ov_dir / f"{name}-aligned.apk"
    run([zipalign, "-f", "-p", "4", str(unsigned_apk), str(aligned_apk)], env=env)

    final_apk = out_dir / f"{name}.apk"
    run(
        [
            java,
            "-jar",
            apksigner_jar,
            "sign",
            "--key",
            str(apktools / "apk-sign.pk8"),
            "--cert",
            str(apktools / "apk-sign.crt"),
            "--out",
            str(final_apk),
            str(aligned_apk),
        ],
        env=env,
    )
    run([java, "-jar", apksigner_jar, "verify", str(final_apk)], env=env)
    print(f"[+] Built {final_apk.name} ({final_apk.stat().st_size:,} bytes) -> target={target_pkg}")
    return final_apk


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--framework-apk", required=True, help="Extracted borag framework-res.apk")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--work-dir", required=True)
    ap.add_argument("--default-wallpaper", default=None, help="Optional PNG/JPG to override android drawable/default_wallpaper")
    ap.add_argument("--apktools", default=APKTOOLS_DEFAULT)
    args = ap.parse_args()

    apktools = Path(args.apktools)
    out_dir = Path(args.out_dir)
    work_dir = Path(args.work_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)

    ld_dirs = sorted({str(p.parent) for p in (apktools / "usr/lib").rglob("*.so*")})
    env = os.environ.copy()
    env["LD_LIBRARY_PATH"] = ":".join(ld_dirs)

    fw = Path(args.framework_apk)

    # 1. DocumentsUI: expose Files launcher icon on API 31+
    build_rro(
        name="BoragDocumentsUIOverlay",
        pkg="com.borag.overlay.documentsui",
        target_pkg="com.google.android.documentsui",
        target_name="DocumentsUICustomization",
        res_files={
            "values/bools.xml": '<?xml version="1.0" encoding="utf-8"?>\n<resources>\n    <bool name="is_launcher_enabled">true</bool>\n</resources>\n',
            "values-v31/bools.xml": '<?xml version="1.0" encoding="utf-8"?>\n<resources>\n    <bool name="is_launcher_enabled">true</bool>\n</resources>\n',
        },
        out_dir=out_dir,
        work_dir=work_dir,
        framework_apk=fw,
        apktools=apktools,
        env=env,
    )

    # 2. SettingsProvider: provisioned OOB (no SetupWizard), Airplane Mode ON + Location OFF from ms 0,
    #    Bluetooth OFF, Wi-Fi wakeup OFF, 70% brightness (179/255), adaptive brightness OFF
    build_rro(
        name="BoragSettingsProviderOverlay",
        pkg="com.borag.overlay.settingsprovider",
        target_pkg="com.android.providers.settings",
        res_files={
            "values/defaults.xml": (
                '<?xml version="1.0" encoding="utf-8"?>\n'
                "<resources>\n"
                '    <bool name="def_device_provisioned">true</bool>\n'
                '    <bool name="def_user_setup_complete">true</bool>\n'
                '    <bool name="def_airplane_mode_on">true</bool>\n'
                '    <integer name="def_location_mode">0</integer>\n'
                '    <bool name="def_bluetooth_on">false</bool>\n'
                '    <bool name="def_wifi_wakeup_enabled">false</bool>\n'
                '    <bool name="def_screen_brightness_automatic_mode">false</bool>\n'
                '    <integer name="def_screen_brightness">179</integer>\n'
                "</resources>\n"
            ),
        },
        out_dir=out_dir,
        work_dir=work_dir,
        framework_apk=fw,
        apktools=apktools,
        env=env,
    )

    # 3. Android framework: Dark Mode ON by default (MODE_NIGHT_YES = 2) + 70% initial brightness (179/255 & 0.7 float)
    #    + optional custom default_wallpaper (replaces Motorola stock wallpaper)
    fw_res_files = {
        "values/config.xml": (
            '<?xml version="1.0" encoding="utf-8"?>\n'
            "<resources>\n"
            '    <integer name="config_defaultNightMode">2</integer>\n'
            '    <integer name="config_screenBrightnessSettingDefault">179</integer>\n'
            '    <item name="config_screenBrightnessSettingDefaultFloat" format="float" type="dimen">0.7</item>\n'
            "</resources>\n"
        ),
    }
    if args.default_wallpaper:
        wp_src = Path(args.default_wallpaper)
        assert wp_src.is_file(), f"Default wallpaper not found: {wp_src}"
        ext = wp_src.suffix.lower()
        assert ext in (".png", ".jpg", ".jpeg", ".webp"), f"Unsupported wallpaper ext: {ext}"
        wp_bytes = wp_src.read_bytes()
        fw_res_files[f"drawable-nodpi/default_wallpaper{ext}"] = wp_bytes
        fw_res_files[f"drawable-sw600dp-nodpi/default_wallpaper{ext}"] = wp_bytes
        fw_res_files[f"drawable-sw720dp-nodpi/default_wallpaper{ext}"] = wp_bytes
        print(f"[+] Embedding default_wallpaper from {wp_src.name} ({len(wp_bytes):,} bytes)")

    build_rro(
        name="BoragFrameworkOverlay",
        pkg="com.borag.overlay.framework",
        target_pkg="android",
        res_files=fw_res_files,
        out_dir=out_dir,
        work_dir=work_dir,
        framework_apk=fw,
        apktools=apktools,
        env=env,
    )

    # 4. MotoLauncher: disable Discovery / minus-one panel, Google panel, checkin, suggestions, market search
    build_rro(
        name="BoragLauncherOverlay",
        pkg="com.borag.overlay.launcher",
        target_pkg="com.motorola.launcher3",
        res_files={
            "values/bools.xml": (
                '<?xml version="1.0" encoding="utf-8"?>\n'
                "<resources>\n"
                '    <bool name="config_enable_minus_one_panel">false</bool>\n'
                '    <bool name="config_use_google_now_panel_in_left_screen">false</bool>\n'
                '    <bool name="enable_checkin">false</bool>\n'
                '    <bool name="all_apps_google_folder_enable">false</bool>\n'
                '    <bool name="all_apps_suggestions_default">false</bool>\n'
                '    <bool name="all_apps_suggestions_enable">false</bool>\n'
                '    <bool name="hotseat_suggestions_default">false</bool>\n'
                '    <bool name="hotseat_suggestions_enable">false</bool>\n'
                '    <bool name="show_search_market">false</bool>\n'
                "</resources>\n"
            ),
        },
        out_dir=out_dir,
        work_dir=work_dir,
        framework_apk=fw,
        apktools=apktools,
        env=env,
    )


if __name__ == "__main__":
    main()
