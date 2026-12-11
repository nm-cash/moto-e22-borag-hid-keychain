#!/usr/bin/env python3
"""
100% Rootless Factory-Reset Image Builder for Motorola Moto E22 (borag / XT2239-9, Android 12).

Builds:
  - out/super.img           (repacked LP super with debloated product_a + system_a + stock vendor_a)
  - out/vbmeta_system_a.img (RSA-4096 signed AVB hashtree descriptors for product + system)
  - out/vbmeta_a.img        (RSA-4096 signed root vbmeta chaining custom vbmeta_system + stock vbmeta_vendor/boot/dtbo)
  - out/SHA256SUMS.txt

Leaves boot_a, vendor_boot_a, dtbo_a, vendor_a, and vbmeta_vendor_a 100% stock untouched,
keeping dm-verity ENFORCING and SELinux ENFORCING with zero root required.
"""

import argparse
import hashlib
import os
import shutil
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

import edit_ext4  # noqa: E402
import lp_tools   # noqa: E402

SELINUX_SYS = "u:object_r:system_file:s0"
SELINUX_OVERLAY = "u:object_r:vendor_overlay_file:s0"

FINGERPRINT = "motorola/borag_retail/borag:12/SOVS32.121-56-47/67eca:user/release-keys"
OS_VERSION = "12"
SECURITY_PATCH = "2024-11-05"

# Exact physical deletions verified against borag SOVS32.121-56-47
PRODUCT_RM = [
    # Google consumer apps + Gboard + telephony/contacts/messages
    "/app/CalendarGoogle",
    "/app/Chrome",
    "/app/com.google.mainline.telemetry",
    "/app/Drive",
    "/app/Duo",
    "/app/Gmail2",
    "/app/GoogleContacts",
    "/app/GoogleContactsSyncAdapter",
    "/app/GoogleLocationHistory",
    "/app/LatinImeGoogle",
    "/app/Maps",
    "/app/Photos",
    "/app/SpeechServicesByGoogle",
    "/app/talkback",
    "/app/Videos",
    "/app/YouTube",
    "/app/YTMusic",
    # Google GMS / Play Store / Dialer / Messages / Carriers / Assistant / FilesGoogle
    "/priv-app/AndroidAutoStub",
    "/priv-app/AssistantShell",
    "/priv-app/CarrierServices",
    "/priv-app/CarrierSettings",
    "/priv-app/CarrierWifi",
    "/priv-app/ConfigUpdater",
    "/priv-app/FilesGoogle",
    "/priv-app/GmsCore",
    "/priv-app/GoogleDialer",
    "/priv-app/GoogleOneTimeInitializer",
    "/priv-app/GooglePartnerSetup",
    "/priv-app/GoogleRestore",
    "/priv-app/ImsServiceEntitlement",
    "/priv-app/Messages",
    "/priv-app/Phonesky",
    "/priv-app/Turbo",
    "/priv-app/Velvet",
    "/priv-app/Wellbeing",
    # Moto/Carrier adware & preloads (instagram, DigitalTurbineIgnite, SysDLL, MotoTimeZoneDataStub, homelayout)
    "/preloadApp/instagram",
    "/motoApp/priv-app/DigitalTurbineIgnite",
    "/motoApp/priv-app/MotoTimeZoneDataStub",
    "/motoApp/priv-app/SysDLL",
    "/motoApp/app/homelayout",
    # Replace GoogleDocumentsUIOverlay (which hides Files on API 31) with BoragDocumentsUIOverlay
    "/overlay/GoogleDocumentsUIOverlay.apk",
    # Remove Motorola "Hello Moto" audio files
    "/media/audio/notifications/Hello.ogg",
    "/media/audio/notifications/Moto.ogg",
    "/media/audio/ringtones/Hello.ogg",
    "/media/audio/ringtones/Moto.ogg",
]

SYSTEM_RM = [
    # Bloatware / Facebook / Moto / Ontim / Printing / SIM / CaptivePortal
    "/system/app/BasicDreams",
    "/system/app/CaptivePortalLoginGoogle",
    "/system/app/EasterEgg",
    "/system/app/facebook-appmanager",
    "/system/app/GooglePrintRecommendationService",
    "/system/app/main",
    "/system/app/OntimFMRadio",
    "/system/app/PAIStub",
    "/system/app/PrintSpooler",
    "/system/app/SimAppDialog",
    "/system/app/TimeWeather",
    "/system/preloadapp/facebook-stub",
    "/system/priv-app/3c_ota",
    "/system/priv-app/AuraOOBE",
    "/system/priv-app/BRAppsBox",
    "/system/priv-app/BuiltInPrintService",
    "/system/priv-app/ChromeHomePage",
    "/system/priv-app/devicemanagement",
    "/system/priv-app/facebook-installer",
    "/system/priv-app/facebook-services",
    "/system/priv-app/FaceUnlockService",
    "/system/priv-app/LenovoID",
    "/system/priv-app/MotoFeedback",
    "/system/priv-app/MotoHelp",
    "/system/priv-app/Notifications",
    "/system/priv-app/Stk1",
    # system_ext bloat / OntimCamera2 (replaced by BinaryEye) / GSF / SetupWizard / MotoCare
    "/system/system_ext/app/GmsSampleIntegration",
    "/system/system_ext/app/OntimCamera2",
    "/system/system_ext/app/PowerTouch",
    "/system/system_ext/priv-app/DemoMode",
    "/system/system_ext/priv-app/GoogleFeedback",
    "/system/system_ext/priv-app/GoogleServicesFramework",
    "/system/system_ext/priv-app/ModemStatsService",
    "/system/system_ext/priv-app/MotoCare",
    "/system/system_ext/priv-app/MotoLiveWallpaper3",
    "/system/system_ext/priv-app/MotoPAKS",
    "/system/system_ext/priv-app/Omacp",
    "/system/system_ext/priv-app/SetupWizard",
    "/system/system_ext/priv-app/Wallpaper",
]


def run(cmd, check=True):
    print("  $", " ".join(str(c) for c in cmd))
    res = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"Failed ({res.returncode}): {' '.join(map(str, cmd))}\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}")
    return res


def ensure_avb_key(key_dir: Path, avbtool: str) -> tuple[Path, Path]:
    key_dir.mkdir(parents=True, exist_ok=True)
    pem = key_dir / "borag-avb.pem"
    pub = key_dir / "borag-avb.avbpubkey"
    if not pem.exists():
        print("[*] Generating private RSA-4096 AVB key...")
        run(["openssl", "genrsa", "-out", pem, "4096"])
        os.chmod(pem, 0o600)
    if not pub.exists():
        run(["python3", avbtool, "extract_public_key", "--key", pem, "--output", pub])
    return pem, pub


def extract_stock_chain_keys(stock_vbmeta_a: Path, out_dir: Path, avbtool_path: str) -> dict[str, Path]:
    """Extracts exact AvbChainPartitionDescriptor public keys using avbtool's own parser."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("avbtool_mod", avbtool_path)
    avb_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(avb_mod)

    data = stock_vbmeta_a.read_bytes()
    h = avb_mod.AvbVBMetaHeader(data[:avb_mod.AvbVBMetaHeader.SIZE])
    aux_start = avb_mod.AvbVBMetaHeader.SIZE + h.authentication_data_block_size
    aux_data = data[aux_start : aux_start + h.auxiliary_data_block_size]
    desc_data = aux_data[h.descriptors_offset : h.descriptors_offset + h.descriptors_size]
    descriptors = avb_mod.parse_descriptors(desc_data)

    keys = {}
    for d in descriptors:
        if isinstance(d, avb_mod.AvbChainPartitionDescriptor):
            kpath = out_dir / f"stock_{d.partition_name}.avbpubkey"
            kpath.write_bytes(d.public_key)
            sha1 = hashlib.sha1(d.public_key).hexdigest()
            print(f"[+] Extracted stock chain pubkey for '{d.partition_name}' (loc={d.rollback_index_location}, sha1={sha1})")
            keys[d.partition_name] = kpath
    return keys


def strip_avb_to_raw_ext4(src_img: Path, dst_ext4: Path):
    """Reads ext4 superblock block_count * block_size and copies exact raw ext4 image."""
    with src_img.open("rb") as f:
        f.seek(0x400)
        sb = f.read(256)
        magic = struct.unpack_from("<H", sb, 0x38)[0]
        assert magic == 0xEF53, f"{src_img} is not ext4 (magic={magic:#x})"
        blocks = struct.unpack_from("<I", sb, 0x04)[0]
        log_bsize = struct.unpack_from("<I", sb, 0x18)[0]
        bsize = 1024 << log_bsize
        ext4_bytes = blocks * bsize

    print(f"[*] Copying raw ext4 ({ext4_bytes / (1024*1024):.2f} MiB) from {src_img.name} -> {dst_ext4.name}")
    with src_img.open("rb") as fin, dst_ext4.open("wb") as fout:
        rem = ext4_bytes
        while rem > 0:
            chunk = fin.read(min(rem, 8 * 1024 * 1024))
            if not chunk:
                raise EOFError("Unexpected EOF stripping ext4")
            fout.write(chunk)
            rem -= len(chunk)


def remove_paths(img_path: Path, targets: list[str], label: str):
    print(f"\n=== [DEBLOAT] {label} ===")
    all_cmds = []
    removed = 0
    for t in targets:
        if edit_ext4.path_exists(str(img_path), t):
            cmds = edit_ext4.collect_rm_cmds(str(img_path), t)
            all_cmds.extend(cmds)
            removed += 1
        else:
            print(f"  [skip] not found: {t}")
    if all_cmds:
        edit_ext4.run_debugfs_file(str(img_path), all_cmds)
    print(f"[+] Physically removed {removed} targets ({len(all_cmds)} debugfs ops) from {label}.")


def preinstall_product(
    img_path: Path,
    work_dir: Path,
    apks: list[tuple[str, Path]],
    overlays: list[Path],
    bootanim_zip: Path,
):
    print("\n=== [PREINSTALL] product_a.ext4 ===")
    mkdirs = []
    files = []
    libs_tmp = work_dir / "extracted_libs"
    if libs_tmp.exists():
        shutil.rmtree(libs_tmp)
    libs_tmp.mkdir(parents=True)

    for app_name, apk_path in apks:
        app_dir = f"/app/{app_name}"
        mkdirs.append((app_dir, 0o755, SELINUX_SYS))
        files.append((str(apk_path), f"{app_dir}/{app_name}.apk", 0o644, SELINUX_SYS))

        with zipfile.ZipFile(apk_path, "r") as zf:
            so_entries = [n for n in zf.namelist() if n.startswith("lib/arm64-v8a/") and n.endswith(".so")]
            if so_entries:
                mkdirs.append((f"{app_dir}/lib", 0o755, SELINUX_SYS))
                mkdirs.append((f"{app_dir}/lib/arm64", 0o755, SELINUX_SYS))
                for entry in so_entries:
                    so_name = os.path.basename(entry)
                    local_so = libs_tmp / f"{app_name}_{so_name}"
                    local_so.write_bytes(zf.read(entry))
                    files.append((str(local_so), f"{app_dir}/lib/arm64/{so_name}", 0o644, SELINUX_SYS))
        print(f"  + {app_dir}/{app_name}.apk ({apk_path.stat().st_size / (1024*1024):.1f} MiB, {len(so_entries)} arm64 .so)")

    for ov_apk in overlays:
        dest = f"/overlay/{ov_apk.name}"
        files.append((str(ov_apk), dest, 0o644, SELINUX_OVERLAY))
        print(f"  + {dest} ({ov_apk.stat().st_size:,} bytes, {SELINUX_OVERLAY})")

    if bootanim_zip and bootanim_zip.is_file():
        files.append((str(bootanim_zip), "/media/bootanimation.zip", 0o644, SELINUX_SYS))
        print(f"  + /media/bootanimation.zip ({bootanim_zip.stat().st_size / (1024*1024):.2f} MiB)")

    # Fail-closed Off-Grid + USB HID scripts + init .rc + Magisk OOB seed + 63-byte HID descriptor
    dev_scripts = REPO_ROOT / "device-scripts"
    if (dev_scripts / "borag-radios").is_file():
        mkdirs.append(("/bin", 0o755, SELINUX_SYS))
        files.append((str(dev_scripts / "borag-radios"), "/bin/borag-radios", 0o755, SELINUX_SYS))
        files.append((str(dev_scripts / "borag-oob-setup.sh"), "/bin/borag-oob-setup.sh", 0o755, SELINUX_SYS))
        files.append((str(dev_scripts / "borag-offgrid.rc"), "/etc/init/borag-offgrid.rc", 0o644, SELINUX_SYS))
        if (dev_scripts / "borag-hid").is_file():
            files.append((str(dev_scripts / "borag-hid"), "/bin/borag-hid", 0o755, SELINUX_SYS))
        if (dev_scripts / "borag-firewall").is_file():
            files.append((str(dev_scripts / "borag-firewall"), "/bin/borag-firewall", 0o755, SELINUX_SYS))
        if (dev_scripts / "borag-charge").is_file():
            files.append((str(dev_scripts / "borag-charge"), "/bin/borag-charge", 0o755, SELINUX_SYS))
        mkdirs.append(("/share", 0o755, SELINUX_SYS))
        mkdirs.append(("/share/borag-oob", 0o755, SELINUX_SYS))
        magisk_apk = REPO_ROOT / "apks/Magisk-v31.1.apk"
        if magisk_apk.is_file():
            files.append((str(magisk_apk), "/share/borag-oob/Magisk.apk", 0o644, SELINUX_SYS))
        kbd_desc = REPO_ROOT / "assets/kbd63.desc"
        if kbd_desc.is_file():
            files.append((str(kbd_desc), "/share/borag-oob/kbd63.desc", 0o644, SELINUX_SYS))
        print("  + /bin/borag-{radios,hid,oob-setup.sh}, /etc/init/borag-offgrid.rc, /share/borag-oob/{Magisk.apk,kbd63.desc}")

    edit_ext4.apply_additions(str(img_path), mkdirs, files)
    print(f"[+] Installed {len(apks)} apps, {len(overlays)} RRO overlays, Off-Grid scripts, and custom bootanimation.")


def patch_system_audio_props(img_path: Path, work_dir: Path):
    print("\n=== [PATCH AUDIO PROPS] system_a.ext4 (/system/build.prop) ===")
    local_prop = work_dir / "system_build.prop"
    if local_prop.exists():
        local_prop.unlink()
    edit_ext4.run_debugfs_cmd(str(img_path), f'dump /system/build.prop "{local_prop}"', write=False)
    lines = local_prop.read_text(encoding="utf-8").splitlines()
    replacements = {
        "ro.config.notification_sound=": "ro.config.notification_sound=Clear.ogg,Clear.ogg,Clear.ogg",
        "ro.config.ringtone=": "ro.config.ringtone=Simple.ogg,Simple.ogg,Simple.ogg",
        "ro.config.alarm_alert=": "ro.config.alarm_alert=Helium.ogg,Helium.ogg,Helium.ogg",
    }
    new_lines = []
    changed = 0
    for ln in lines:
        hit = False
        for prefix, new_val in replacements.items():
            if ln.startswith(prefix):
                new_lines.append(new_val)
                changed += 1
                hit = True
                break
        if not hit:
            new_lines.append(ln)
    assert changed == 3, f"Expected 3 audio prop replacements, got {changed}"
    local_prop.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    # Preserve exact 0600 mode and system_file SELinux label
    edit_ext4.apply_additions(str(img_path), [], [(str(local_prop), "/system/build.prop", 0o600, SELINUX_SYS)])
    print("[+] Updated /system/build.prop: notification=Clear.ogg, ringtone=Simple.ogg, alarm=Helium.ogg")


def compact_ext4(img_path: Path):
    res = subprocess.run(["/usr/sbin/e2fsck", "-fy", str(img_path)], capture_output=True, text=True)
    if res.returncode not in (0, 1):
        raise RuntimeError(f"e2fsck pre-shrink failed ({res.returncode}): {res.stderr}")
    run(["/usr/sbin/resize2fs", "-M", img_path])
    res2 = subprocess.run(["/usr/sbin/e2fsck", "-fn", str(img_path)], capture_output=True, text=True)
    if res2.returncode != 0:
        raise RuntimeError(f"e2fsck post-shrink failed: {res2.stderr}")
    print(f"[+] Compacted {img_path.name}: {img_path.stat().st_size / (1024*1024):.2f} MiB")


def add_hashtree(ext4_path: Path, out_img: Path, part_name: str, avbtool: str):
    if out_img.exists():
        out_img.unlink()
    shutil.copyfile(ext4_path, out_img)
    ext4_sz = out_img.stat().st_size
    # Room for sha256 hashtree (~0.8%) + footer + 64 KiB alignment
    raw_target = int(ext4_sz * 1.02) + 2 * 1024 * 1024
    part_sz = ((raw_target + 65535) // 65536) * 65536
    run([
        "python3", avbtool, "add_hashtree_footer",
        "--image", out_img,
        "--partition_name", part_name,
        "--partition_size", str(part_sz),
        "--hash_algorithm", "sha256",
        "--do_not_generate_fec",
        "--prop", f"com.android.build.{part_name}.fingerprint:{FINGERPRINT}",
        "--prop", f"com.android.build.{part_name}.os_version:{OS_VERSION}",
        "--prop", f"com.android.build.{part_name}.security_patch:{SECURITY_PATCH}",
    ])
    print(f"[+] Added AVB sha256 hashtree footer to {out_img.name} ({out_img.stat().st_size / (1024*1024):.2f} MiB)")


def build_vbmetas(
    product_avb: Path,
    system_avb: Path,
    stock_vbmeta_a: Path,
    stock_dtbo_a: Path,
    key_pem: Path,
    key_pub: Path,
    out_dir: Path,
    work_dir: Path,
    avbtool: str,
):
    print("\n=== [AVB SIGNING] vbmeta_system_a.img & vbmeta_a.img ===")
    vb_sys = out_dir / "vbmeta_system_a.img"
    run([
        "python3", avbtool, "make_vbmeta_image",
        "--output", vb_sys,
        "--include_descriptors_from_image", product_avb,
        "--include_descriptors_from_image", system_avb,
        "--key", key_pem,
        "--algorithm", "SHA256_RSA4096",
        "--rollback_index", "0",
        "--padding_size", "4096",
    ])

    stock_keys = extract_stock_chain_keys(stock_vbmeta_a, work_dir, avbtool)

    # Create a tiny temp copy of stock dtbo (exact 46592 bytes) with hash footer so avbtool
    # includes the exact dtbo HashDescriptor into vbmeta_a.img
    dtbo_tmp = work_dir / "dtbo_for_vbmeta.img"
    dtbo_tmp.write_bytes(stock_dtbo_a.read_bytes()[:46592])
    run([
        "python3", avbtool, "add_hash_footer",
        "--image", dtbo_tmp,
        "--partition_name", "dtbo",
        "--partition_size", str(8 * 1024 * 1024),
        "--hash_algorithm", "sha256",
        "--salt", "75954278adc53ef51fe2d1c822050b791edad0c433019174dd366e1e4735f5c7",
        "--prop", f"com.android.build.dtbo.fingerprint:{FINGERPRINT}",
    ])

    vb_root = out_dir / "vbmeta_a.img"
    run([
        "python3", avbtool, "make_vbmeta_image",
        "--output", vb_root,
        "--chain_partition", f"vbmeta_system:2:{key_pub}",
        "--chain_partition", f"vbmeta_vendor:4:{stock_keys['vbmeta_vendor']}",
        "--chain_partition", f"boot:3:{stock_keys['boot']}",
        "--include_descriptors_from_image", dtbo_tmp,
        "--key", key_pem,
        "--algorithm", "SHA256_RSA4096",
        "--rollback_index", "0",
        "--padding_size", "4096",
    ])
    return vb_root, vb_sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stock-super", default=str(REPO_ROOT / "dumps/super/super.img"))
    ap.add_argument("--stock-dump-dir", default=str(REPO_ROOT / "dumps/stock-20261204-151931"))
    ap.add_argument("--work-dir", default=str(REPO_ROOT / "work"))
    ap.add_argument("--out-dir", default=str(REPO_ROOT / "out/borag-minimal"))
    ap.add_argument("--key-dir", default=str(REPO_ROOT / "keys"))
    ap.add_argument("--avbtool", default="/home/student/Downloads/moto-e20-hid-kernel/toolchain/avbtool.py")
    ap.add_argument("--repack-only", action="store_true", help="Reuse existing work/build/{product,system}_a.avb.img")
    args = ap.parse_args()

    work_dir = Path(args.work_dir)
    unpacked = work_dir / "unpacked"
    build_dir = work_dir / "build"
    out_dir = Path(args.out_dir)
    stock_dir = Path(args.stock_dump_dir)

    if not args.repack_only:
        if build_dir.exists():
            shutil.rmtree(build_dir)
        build_dir.mkdir(parents=True)
    else:
        build_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Ensure unpacked stock partitions exist
    for name in ("product_a.img", "system_a.img", "vendor_a.img"):
        if not (unpacked / name).is_file():
            lp_tools.cmd_unpack(args.stock_super, str(unpacked))
            break

    # 2. Ensure private RSA-4096 AVB key
    key_pem, key_pub = ensure_avb_key(Path(args.key_dir), args.avbtool)

    prod_avb = build_dir / "product_a.avb.img"
    sys_avb = build_dir / "system_a.avb.img"

    if not args.repack_only:
        # 3. Strip AVB footers -> clean editable raw ext4 copies
        prod_ext4 = build_dir / "product_a.ext4"
        sys_ext4 = build_dir / "system_a.ext4"
        strip_avb_to_raw_ext4(unpacked / "product_a.img", prod_ext4)
        strip_avb_to_raw_ext4(unpacked / "system_a.img", sys_ext4)

        # 4. Physical debloat
        remove_paths(prod_ext4, PRODUCT_RM, "product_a.ext4")
        remove_paths(sys_ext4, SYSTEM_RM, "system_a.ext4")

        # 5. Preinstall FOSS apps + LatinIME-borag + 4 static RRO overlays + Android 12 Easter Egg bootanimation
        apks_dir = REPO_ROOT / "apks"
        preinstall_apks = [
            ("LatinIMEBorag", apks_dir / "LatinIME-borag.apk"),
            ("BinaryEye", apks_dir / "BinaryEye-1.76.1.apk"),
            ("Termux", apks_dir / "termux-v0.118.3-arm64-v8a.apk"),
            ("Auxio", apks_dir / "Auxio-v4.1.5.apk"),
            ("FossifyNotes", apks_dir / "FossifyNotes-1.7.0.apk"),
            ("KeePassDX", apks_dir / "KeePassDX-4.6.0-libre.apk"),
        ]
        if (work_dir / "BoragWallpapers.apk").is_file():
            preinstall_apks.append(("BoragWallpapers", work_dir / "BoragWallpapers.apk"))
        if (work_dir / "BoragKeychain.apk").is_file():
            preinstall_apks.append(("BoragKeychain", work_dir / "BoragKeychain.apk"))
        if (work_dir / "BoragBattery.apk").is_file():
            preinstall_apks.append(("BoragBattery", work_dir / "BoragBattery.apk"))
        overlays = sorted((work_dir / "overlays").glob("Borag*.apk"))
        assert len(overlays) == 4, f"Expected 4 Borag*.apk overlays, found {overlays}"
        bootanim = work_dir / "bootanimation.zip"
        assert bootanim.is_file(), f"Missing {bootanim}"

        preinstall_product(prod_ext4, build_dir, preinstall_apks, overlays, bootanim)

        # 6. Patch /system/build.prop for clean non-Motorola default audio
        patch_system_audio_props(sys_ext4, build_dir)

        # 7. Shrink & verify ext4 filesystems
        compact_ext4(prod_ext4)
        compact_ext4(sys_ext4)

        # 8. Add AVB sha256 hashtree footers
        add_hashtree(prod_ext4, prod_avb, "product", args.avbtool)
        add_hashtree(sys_ext4, sys_avb, "system", args.avbtool)

    vb_root, vb_sys = build_vbmetas(
        prod_avb,
        sys_avb,
        stock_dir / "vbmeta_a.bin",
        stock_dir / "dtbo_a.bin",
        key_pem,
        key_pub,
        out_dir,
        build_dir,
        args.avbtool,
    )

    # 9. Repack super.img (product_a + system_a + stock untouched vendor_a; stale *-cow emptied)
    print("\n=== [REPACK LP SUPER] out/borag-minimal/super.img ===")
    out_super = out_dir / "super.img"
    lp_tools.cmd_repack(
        args.stock_super,
        str(out_super),
        {
            "product_a": str(prod_avb),
            "system_a": str(sys_avb),
            "vendor_a": str(unpacked / "vendor_a.img"),
        },
    )

    # 10. Full offline cryptographic AVB verification
    print("\n=== [VERIFY AVB CHAIN] ===")
    verify_dir = build_dir / "avb_verify"
    verify_dir.mkdir(exist_ok=True)
    # Symlink expected partition names for avbtool verify_image --follow_chain_partitions
    links = {
        "vbmeta.img": vb_root,
        "vbmeta_system.img": vb_sys,
        "vbmeta_vendor.img": stock_dir / "vbmeta_vendor_a.bin",
        "boot.img": stock_dir / "boot_a.bin",
        "dtbo.img": stock_dir / "dtbo_a.bin",
        "product.img": prod_avb,
        "system.img": sys_avb,
        "vendor.img": unpacked / "vendor_a.img",
    }
    for lname, target in links.items():
        dst = verify_dir / lname
        if dst.is_symlink() or dst.exists():
            dst.unlink()
        dst.symlink_to(target.resolve())

    ver = run([
        "python3", args.avbtool, "verify_image",
        "--image", verify_dir / "vbmeta.img",
        "--expected_chain_partition", f"vbmeta_system:2:{key_pub}",
        "--expected_chain_partition", f"vbmeta_vendor:4:{build_dir / 'stock_vbmeta_vendor.avbpubkey'}",
        "--expected_chain_partition", f"boot:3:{build_dir / 'stock_boot.avbpubkey'}",
        "--follow_chain_partitions",
    ])
    print(ver.stdout)

    # 11. SHA-256 sums
    sums_lines = []
    for f in (out_super, vb_root, vb_sys):
        h = hashlib.sha256()
        with f.open("rb") as fp:
            for chunk in iter(lambda: fp.read(8 * 1024 * 1024), b""):
                h.update(chunk)
        sums_lines.append(f"{h.hexdigest()}  {f.name}")
    (out_dir / "SHA256SUMS.txt").write_text("\n".join(sums_lines) + "\n", encoding="utf-8")
    print("\n=== OUTPUT READY ===")
    print("\n".join(sums_lines))


if __name__ == "__main__":
    main()
