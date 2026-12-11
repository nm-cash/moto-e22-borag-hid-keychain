#!/usr/bin/env python3
"""
Repacks a newly compiled arm64 Image.gz into a signed Android Boot Image v2 for Motorola Moto E22 (borag).

Supports both:
  - --base-boot dumps/stock-20261204-151931/boot_a.bin  -> pure stock ramdisk (NO-ROOT, zero Magisk)
  - --base-boot work/build/boot_a_magisk_raw.img        -> Magisk v31.1 ramdisk (ROOTED)

Preserves exact header v2 fields, DTB, cmdline, and signs with RSA-4096 AVB hash footer
matching vbmeta_a (boot:3 -> keys/borag-avb.avbpubkey).
"""

import argparse
import hashlib
import struct
import subprocess
from pathlib import Path


def align(x: int, p: int) -> int:
    return ((x + p - 1) // p) * p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kernel", required=True, help="Path to compiled arch/arm64/boot/Image.gz")
    ap.add_argument("--base-boot", required=True, help="Reference boot_a image providing ramdisk, DTB & header")
    ap.add_argument("--out-boot", required=True, help="Output AVB-signed 32 MiB boot_a image")
    ap.add_argument("--key", default="/home/student/Downloads/motorola-borag-unlocking/keys/borag-avb.pem")
    ap.add_argument("--avbtool", default="/home/student/Downloads/moto-e20-hid-kernel/toolchain/avbtool.py")
    args = ap.parse_args()

    raw = Path(args.base_boot).read_bytes()
    assert raw[:8] == b"ANDROID!", f"Invalid Android boot image magic in {args.base_boot}"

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

    ramdisk = raw[off_r : off_r + ramdisk_sz]
    second = raw[off_s : off_s + second_sz]
    rec_dtbo = raw[off_rd : off_rd + rec_dtbo_sz]
    dtb = raw[off_dtb : off_dtb + dtb_sz]

    new_k_gz = Path(args.kernel).read_bytes()
    assert new_k_gz[:2] == b"\x1f\x8b", f"Expected gzip-compressed Image.gz, got magic {new_k_gz[:4].hex()}"
    print(f"[+] Kernel Image.gz : {len(new_k_gz):,} B (was {kernel_sz:,} B)")
    print(f"[+] Preserved ramdisk={len(ramdisk):,} B, dtb={len(dtb):,} B")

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
    assert len(new_boot) <= 33554432 - 65536, f"Boot payload too large for 32 MiB partition: {len(new_boot):,}"

    out_boot = Path(args.out_boot)
    out_boot.parent.mkdir(parents=True, exist_ok=True)
    out_boot.write_bytes(new_boot)
    print(f"[+] Repacked raw boot: {len(new_boot):,} B ({len(new_boot)/1048576:.2f} MiB)")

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
    sha = hashlib.sha256(out_boot.read_bytes()).hexdigest()
    print(f"[+] Signed {out_boot} (32 MiB) sha256={sha}")


if __name__ == "__main__":
    main()
