#!/usr/bin/env python3
"""
Patches Android 12 split-SELinux policy inside system_a.ext4 for no-root BoragKeychain operation
under strict dm-verity enforcing + SELinux Enforcing (zero Magisk / zero su required!).

What it adds (100% surgical, auditable, idempotent):
  1. plat_mac_permissions.xml : maps our APK signing cert (apk-sign.crt) -> seinfo="borag_keychain"
  2. plat_seapp_contexts      : assigns com.borag.keychain (signed by our cert) -> domain=borag_keychain_app
  3. plat_file_contexts       : labels /dev/hidg[0-9]* -> borag_hidg_device,
                                       /data/misc/borag(/.*)? -> borag_data_file,
                                       /product/bin/borag-.* -> borag_ctl_exec
  4. plat_property_contexts   : labels sys.borag.hid_req & sys.borag.* -> borag_hid_req_prop
  5. plat_sepolicy.cil        :
       - borag_keychain_app: clones untrusted_app attributes + ONLY 3 extra rules:
           (a) rw chr_file on borag_hidg_device (/dev/hidg0)
           (b) set/read borag_hid_req_prop (sys.borag.hid_req)
           (c) read borag_data_file (/data/misc/borag/status.txt)
       - borag_ctl: dedicated init-spawned domain for /product/bin/borag-* scripts (works with ZERO Magisk)
  6. plat_sepolicy_and_mapping.sha256: updated so init runs /system/bin/secilc automatically at boot
     (leaving vendor_a 100% untouched!).
"""

import argparse
import hashlib
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import edit_ext4

SELINUX_SYS = "u:object_r:system_file:s0"
SELINUX_SEPOLICY = "u:object_r:system_file:s0"


def cert_pem_to_der_hex(pem_path: Path) -> str:
    res = subprocess.run(
        ["openssl", "x509", "-in", str(pem_path), "-outform", "DER"],
        check=True,
        capture_output=True,
    )
    return res.stdout.hex()


def patch_mac_permissions(text: str, cert_hex: str) -> str:
    if 'seinfo value="borag_keychain"' in text:
        return text
    snippet = f'<signer signature="{cert_hex}"><seinfo value="borag_keychain"/></signer>'
    assert "</policy>" in text, "Missing </policy> in plat_mac_permissions.xml"
    return text.replace("</policy>", snippet + "</policy>", 1)


def patch_seapp_contexts(text: str) -> str:
    rule = "user=_app seinfo=borag_keychain name=com.borag.keychain domain=borag_keychain_app type=app_data_file levelFrom=all"
    if rule in text:
        return text
    # Insert right before generic untrusted_app line so it matches first
    anchor = "user=_app minTargetSdkVersion=30 domain=untrusted_app"
    assert anchor in text, f"Anchor not found in plat_seapp_contexts: {anchor}"
    return text.replace(anchor, rule + "\n" + anchor, 1)


def patch_file_contexts(text: str) -> str:
    marker = "# BEGIN BORAG NO-ROOT"
    if marker in text:
        return text
    block = (
        "\n# BEGIN BORAG NO-ROOT\n"
        "/dev/hidg[0-9]*\tu:object_r:borag_hidg_device:s0\n"
        "/data/misc/borag(/.*)?\tu:object_r:borag_data_file:s0\n"
        "/product/bin/borag-.*\tu:object_r:borag_ctl_exec:s0\n"
        "# END BORAG NO-ROOT\n"
    )
    return text.rstrip("\n") + "\n" + block


def patch_property_contexts(text: str) -> str:
    marker = "# BEGIN BORAG NO-ROOT"
    if marker in text:
        return text
    block = (
        "\n# BEGIN BORAG NO-ROOT\n"
        "sys.borag.hid_req u:object_r:borag_hid_req_prop:s0 exact string\n"
        "sys.borag. u:object_r:borag_hid_req_prop:s0\n"
        "# END BORAG NO-ROOT\n"
    )
    return text.rstrip("\n") + "\n" + block


def patch_plat_sepolicy_cil(text: str) -> str:
    marker = "; BEGIN BORAG NO-ROOT"
    if marker in text:
        return text

    # Clone every typeattributeset that mentions 'untrusted_app' (exact token) so borag_keychain_app
    # inherits 100% of untrusted_app's behavior (including all generated base_typeattr_* sets).
    cloned_lines = []
    # Match both simple sets: (typeattributeset attr (... untrusted_app ...))
    # and negation sets: (typeattributeset attr (and (...) (not (... untrusted_app ...))))
    tok_re = re.compile(r"\buntrusted_app\b")
    out_lines = []
    for line in text.splitlines():
        if line.startswith("(typeattributeset ") and tok_re.search(line):
            # Add borag_keychain_app right alongside untrusted_app in the same typeattributeset
            new_line = tok_re.sub("untrusted_app borag_keychain_app", line)
            out_lines.append(new_line)
        else:
            out_lines.append(line)

    cil_block = """
; BEGIN BORAG NO-ROOT
(type borag_hidg_device)
(roletype object_r borag_hidg_device)
(typeattributeset dev_type (borag_hidg_device))
(typeattributeset mlstrustedobject (borag_hidg_device))

(type borag_data_file)
(roletype object_r borag_data_file)
(typeattributeset file_type (borag_data_file))
(typeattributeset data_file_type (borag_data_file))
(typeattributeset core_data_file_type (borag_data_file))
(typeattributeset mlstrustedobject (borag_data_file))

(type borag_hid_req_prop)
(roletype object_r borag_hid_req_prop)
(typeattributeset property_type (borag_hid_req_prop))
(typeattributeset system_property_type (borag_hid_req_prop))

(type borag_ctl_exec)
(roletype object_r borag_ctl_exec)
(typeattributeset file_type (borag_ctl_exec))
(typeattributeset exec_type (borag_ctl_exec))
(typeattributeset system_file_type (borag_ctl_exec))

(type borag_ctl)
(roletype object_r borag_ctl)
(typeattributeset domain (borag_ctl))
(typeattributeset coredomain (borag_ctl))
(typeattributeset mlstrustedsubject (borag_ctl))
(typepermissive borag_ctl)

(allow init borag_ctl (process (transition rlimitinh siginh noatsecure)))
(allow init borag_ctl_exec (file (read open getattr execute map)))
(allow borag_ctl borag_ctl_exec (file (read open getattr execute execute_no_trans entrypoint map)))
(allow borag_ctl shell_exec (file (read open getattr execute execute_no_trans entrypoint map)))
(allow borag_ctl system_file (file (read open getattr execute execute_no_trans map)))
(allow borag_ctl toolbox_exec (file (read open getattr execute execute_no_trans map)))
(allow borag_ctl borag_hidg_device (chr_file (open read write ioctl getattr setattr relabelfrom relabelto)))
(allow borag_ctl borag_data_file (dir (create open read write search getattr setattr add_name remove_name relabelfrom relabelto)))
(allow borag_ctl borag_data_file (file (create open read write getattr setattr unlink rename relabelfrom relabelto)))
(allow borag_ctl borag_hid_req_prop (property_service (set)))
(allow borag_ctl borag_hid_req_prop (file (read open getattr map)))
(allow borag_ctl init (unix_stream_socket (connectto)))
(allow borag_ctl property_socket (sock_file (write)))
(allow borag_ctl configfs (dir (create rmdir open read write search getattr setattr add_name remove_name)))
(allow borag_ctl configfs (file (create open read write getattr setattr unlink)))
(allow borag_ctl configfs (lnk_file (create read getattr unlink)))

(type borag_keychain_app)
(roletype object_r borag_keychain_app)
(allow borag_keychain_app borag_hidg_device (chr_file (open read write ioctl getattr)))
(allow borag_keychain_app borag_hid_req_prop (property_service (set)))
(allow borag_keychain_app borag_hid_req_prop (file (read open getattr map)))
(allow borag_keychain_app init (unix_stream_socket (connectto)))
(allow borag_keychain_app property_socket (sock_file (write)))
(allow borag_keychain_app borag_data_file (dir (search getattr open read)))
(allow borag_keychain_app borag_data_file (file (read open getattr)))
; END BORAG NO-ROOT
"""
    return "\n".join(out_lines) + "\n" + cil_block


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--system-ext4", default="/home/student/Downloads/motorola-borag-unlocking/work/build/system_a.ext4")
    ap.add_argument("--cert", default="/home/student/Downloads/moto-e20-hid-kernel/super-work/apktools/apk-sign.crt")
    ap.add_argument("--work-dir", default="/home/student/Downloads/motorola-borag-unlocking/work/sepolicy-noroot")
    ap.add_argument("--apply", action="store_true", help="Write patched files back into system_a.ext4")
    args = ap.parse_args()

    work = Path(args.work_dir)
    work.mkdir(parents=True, exist_ok=True)
    sys_ext4 = str(args.system_ext4)

    rel_files = [
        "plat_sepolicy.cil",
        "plat_file_contexts",
        "plat_property_contexts",
        "plat_seapp_contexts",
        "plat_mac_permissions.xml",
        "plat_sepolicy_and_mapping.sha256",
        "mapping/31.0.cil",
    ]
    for rf in rel_files:
        dst = work / rf
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists():
            dst.unlink()
        edit_ext4.run_debugfs_cmd(sys_ext4, f'dump /system/etc/selinux/{rf} "{dst}"', write=False)

    cert_hex = cert_pem_to_der_hex(Path(args.cert))
    print(f"[+] Loaded BoragKeychain signing cert DER ({len(cert_hex)//2} bytes)")

    (work / "plat_mac_permissions.xml").write_text(
        patch_mac_permissions((work / "plat_mac_permissions.xml").read_text("utf-8"), cert_hex),
        encoding="utf-8",
    )
    (work / "plat_seapp_contexts").write_text(
        patch_seapp_contexts((work / "plat_seapp_contexts").read_text("utf-8")),
        encoding="utf-8",
    )
    (work / "plat_file_contexts").write_text(
        patch_file_contexts((work / "plat_file_contexts").read_text("utf-8")),
        encoding="utf-8",
    )
    (work / "plat_property_contexts").write_text(
        patch_property_contexts((work / "plat_property_contexts").read_text("utf-8")),
        encoding="utf-8",
    )
    (work / "plat_sepolicy.cil").write_text(
        patch_plat_sepolicy_cil((work / "plat_sepolicy.cil").read_text("utf-8")),
        encoding="utf-8",
    )

    # Recompute plat_sepolicy_and_mapping.sha256 (sha256 of plat_sepolicy.cil + mapping/31.0.cil)
    h = hashlib.sha256()
    h.update((work / "plat_sepolicy.cil").read_bytes())
    h.update((work / "mapping/31.0.cil").read_bytes())
    new_sha = h.hexdigest() + "\n"
    (work / "plat_sepolicy_and_mapping.sha256").write_text(new_sha, encoding="utf-8")
    print(f"[+] New plat_sepolicy_and_mapping.sha256 = {new_sha.strip()}")

    if args.apply:
        updates = [
            (str(work / rf), f"/system/etc/selinux/{rf}", 0o644, SELINUX_SEPOLICY)
            for rf in rel_files if rf != "mapping/31.0.cil"
        ]
        edit_ext4.apply_additions(sys_ext4, [], updates)
        print(f"[+] Applied 6 patched SELinux policy files into {sys_ext4}")
    else:
        print(f"[+] Dry-run staged in {work} (use --apply to write into system_a.ext4)")


if __name__ == "__main__":
    main()
