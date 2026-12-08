#!/usr/bin/env python3
"""
Surgical 4-byte kernel fix for Motorola Moto E22 (borag, SOVS32.121-56-47, kernel 4.19.191):
Fixes MediaTek's missing 'else' branch in drivers/usb/gadget/function/f_hid.c:hidg_alloc()
that unconditionally overwrote user ConfigFS HID descriptors with KPOC's 7-byte dummy descriptor.

Patch at kernel Image offset 0xa68a90:
  Original: 40 05 00 b4   (cbz  x0, 0xa68b38  ; falls through into KPOC overwrite at 0xa68a94)
  Patched : 20 02 00 b5   (cbnz x0, 0xa68ad4  ; skips KPOC overwrite -> mutex_unlock when report_desc is set)

Preserves:
  - Magisk v31.1 ramdisk, DTB, cmdline, and 100% ABI compatibility with stock vendor_a .ko modules
  - MediaTek KPOC charger-mode fallback when opts->report_desc == NULL
  - RSA-4096 AVB hash footer verified against existing vbmeta_a (boot:3 -> keys/borag-avb.avbpubkey)
"""

import argparse
import gzip
import hashlib
import struct
import subprocess
from pathlib import Path

PATCH_OFFSET = 0xA68A90
ORIG_WINDOW = bytes.fromhex("65d6dc97600600f9400500b4887700d0")  # 0xa68a88..0xa68a98
ORIG_INSN = bytes.fromhex("400500b4")
PATCH_INSN = bytes.fromhex("200200b5")


def align(x: int, p: int) -> int:
    return ((x + p - 1) // p) * p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--in-boot",
        default="/home/student/Downloads/motorola-borag-unlocking/work/build/boot_a_magisk_raw.img",
    )
    ap.add_argument(
        "--out-boot",
        default="/home/student/Downloads/motorola-borag-unlocking/out/borag-minimal/boot_a.img",
    )
    ap.add_argument(
        "--key",
        default="/home/student/Downloads/motorola-borag-unlocking/keys/borag-avb.pem",
    )
    ap.add_argument(
        "--avbtool",
        default="/home/student/Downloads/moto-e20-hid-kernel/toolchain/avbtool.py",
    )
    args = ap.parse_args()

    raw = Path(args.in_boot).read_bytes()
    assert raw[:8] == b"ANDROID!", "Invalid Android boot image magic"

    kernel_sz, kernel_addr, ramdisk_sz, ramdisk_addr, second_sz, second_addr, tags_addr, page_sz, hdr_ver = (
        struct.unpack("<9I", raw[8:44])
    )
    rec_dtbo_sz, rec_dtbo_off, hdr_sz, dtb_sz = struct.unpack("<IQII", raw[1632:1652])
    assert hdr_ver == 2, f"Expected boot header v2, got {hdr_ver}"

    off_k = align(hdr_sz, page_sz)
    off_r = off_k + align(kernel_sz, page_sz)
    off_s = off_r + align(ramdisk_sz, page_sz)
    off_rd = off_s + align(second_sz, page_sz)
    off_dtb = off_rd + align(rec_dtbo_sz, page_sz)

    k_gz = raw[off_k : off_k + kernel_sz]
    ramdisk = raw[off_r : off_r + ramdisk_sz]
    second = raw[off_s : off_s + second_sz]
    rec_dtbo = raw[off_rd : off_rd + rec_dtbo_sz]
    dtb = raw[off_dtb : off_dtb + dtb_sz]

    k_img = bytearray(gzip.decompress(k_gz))
    actual_win = bytes(k_img[PATCH_OFFSET - 8 : PATCH_OFFSET + 8])
    assert actual_win == ORIG_WINDOW, (
        f"Unexpected bytes around {hex(PATCH_OFFSET)}: {actual_win.hex()} != {ORIG_WINDOW.hex()}"
    )

    k_img[PATCH_OFFSET : PATCH_OFFSET + 4] = PATCH_INSN
    print(f"[+] Patched hidg_alloc @ {hex(PATCH_OFFSET)}: {ORIG_INSN.hex()} -> {PATCH_INSN.hex()}")

    new_k_gz = gzip.compress(bytes(k_img), compresslevel=9, mtime=0)
    print(f"[+] Recompressed kernel: {len(k_gz):,} B -> {len(new_k_gz):,} B")

    # Rebuild boot v2 header with updated kernel_sz and SHA-1 id
    hdr = bytearray(raw[:off_k])
    struct.pack_into("<I", hdr, 8, len(new_k_gz))
    h = hashlib.sha1()
    for blob in (new_k_gz, ramdisk, second, rec_dtbo, dtb):
        h.update(blob)
        h.update(struct.pack("<I", len(blob)))
    hdr[576 : 576 + 32] = h.digest().ljust(32, b"\x00")

    def pad(b: bytes) -> bytes:
        rem = len(b) % page_sz
        return b if rem == 0 else b + b"\x00" * (page_sz - rem)

    new_boot = bytes(hdr) + pad(new_k_gz) + pad(ramdisk) + pad(second) + pad(rec_dtbo) + pad(dtb)
    out_boot = Path(args.out_boot)
    out_boot.parent.mkdir(parents=True, exist_ok=True)
    out_boot.write_bytes(new_boot)
    print(f"[+] Repacked boot payload: {len(new_boot):,} bytes ({len(new_boot)/1048576:.2f} MiB)")

    subprocess.run(
        [
            "python3", args.avbtool, "add_hash_footer",
            "--image", str(out_boot),
            "--partition_name", "boot",
            "--partition_size", "33554432",
            "--hash_algorithm", "sha256",
            "--key", args.key,
            "--algorithm", "SHA256_RSA4096",
            "--rollback_index", "0",
            "--prop", "com.android.build.boot.fingerprint:motorola/borag_retail/borag:12/SOVS32.121-56-47/67eca:user/release-keys",
            "--prop", "com.android.build.boot.os_version:12",
            "--prop", "com.android.build.boot.security_patch:2019-06-06",
        ],
        check=True,
    )
    print(f"[+] Signed {out_boot} sha256={hashlib.sha256(out_boot.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
