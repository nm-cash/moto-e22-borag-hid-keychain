#!/usr/bin/env bash
# Fast in-place product_a + vbmeta_system_a updater for rooted borag (NO mtkclient needed!).
#
# Usage:
#   ./scripts/flash-product-adb.sh [--wipe] --yes
#
# Requirements:
#   - borag booted with ADB authorized and Magisk Shell (UID 2000) granted root.
#   - vbmeta_a on device already chains vbmeta_system:2 to keys/borag-avb.avbpubkey
#     (true on borag-minimal v1.1+).

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT_DIR="${REPO_ROOT}/out/borag-minimal"
BUILD_DIR="${REPO_ROOT}/work/build"
AVBTOOL="/home/student/Downloads/moto-e20-hid-kernel/toolchain/avbtool.py"

WIPE=0
YES=0
for arg in "$@"; do
  case "$arg" in
    --wipe) WIPE=1 ;;
    --yes) YES=1 ;;
    -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
    *) echo "Unknown arg: $arg" >&2; exit 1 ;;
  esac
done

FASTBOOT="$(command -v fastboot || true)"
if [[ -z "$FASTBOOT" && -x /home/student/Downloads/borag-aosp-latinime/android-sdk/platform-tools/fastboot ]]; then
  FASTBOOT="/home/student/Downloads/borag-aosp-latinime/android-sdk/platform-tools/fastboot"
fi
[[ -n "$FASTBOOT" ]] || { echo "ERROR: fastboot not found." >&2; exit 1; }

VBMETA_SYS="${OUT_DIR}/vbmeta_system_a.img"
PROD_AVB="${BUILD_DIR}/product_a.avb.img"
[[ -f "$VBMETA_SYS" && -f "$PROD_AVB" ]] || { echo "ERROR: Missing built artifacts in out/ or work/build/." >&2; exit 1; }

echo "[*] Verifying full AVB chain offline..."
python3 "$AVBTOOL" verify_image \
  --image "${BUILD_DIR}/avb_verify/vbmeta.img" \
  --expected_chain_partition "vbmeta_system:2:${REPO_ROOT}/keys/borag-avb.avbpubkey" \
  --expected_chain_partition "vbmeta_vendor:4:${BUILD_DIR}/stock_vbmeta_vendor.avbpubkey" \
  --expected_chain_partition "boot:3:${REPO_ROOT}/keys/borag-avb.avbpubkey" \
  --follow_chain_partitions >/dev/null
echo "[+] Offline AVB chain verified OK."

echo ""
echo "=== FAST ADB+FASTBOOTD FLASH PLAN (ZERO mtkclient) ==="
echo "  vbmeta_system_a : ${VBMETA_SYS} (via su + dd)"
echo "  product_a       : ${PROD_AVB} (via fastbootd)"
echo "  Wipe userdata   : $([[ "$WIPE" -eq 1 ]] && echo 'YES (metadata + userdata)' || echo 'NO')"
echo ""

if [[ "$YES" -ne 1 ]]; then
  echo "Dry-run only. Re-run with --yes to execute."
  exit 0
fi

echo "[*] Checking ADB + root shell..."
adb get-state >/dev/null
adb shell '/debug_ramdisk/su -c "id"' | grep -q "uid=0"

echo "[*] Flashing vbmeta_system_a (4 KB) via /debug_ramdisk/su + dd..."
EXPECTED_SHA="$(sha256sum "$VBMETA_SYS" | awk '{print $1}')"
adb push "$VBMETA_SYS" /data/local/tmp/vbmeta_system_a.img
adb shell '/debug_ramdisk/su -c "dd if=/data/local/tmp/vbmeta_system_a.img of=/dev/block/by-name/vbmeta_system_a bs=4096 conv=fsync && sync && rm -f /data/local/tmp/vbmeta_system_a.img"'
ACTUAL_SHA="$(adb shell '/debug_ramdisk/su -c "head -c 4096 /dev/block/by-name/vbmeta_system_a | sha256sum"' | awk '{print $1}')"
if [[ "$EXPECTED_SHA" != "$ACTUAL_SHA" ]]; then
  echo "ERROR: vbmeta_system_a readback mismatch! expected=$EXPECTED_SHA actual=$ACTUAL_SHA" >&2
  exit 1
fi
echo "[+] vbmeta_system_a readback SHA-256 verified: ${ACTUAL_SHA}"

echo "[*] Rebooting into userspace fastbootd..."
adb reboot fastboot
"$FASTBOOT" flash product_a "$PROD_AVB"

if [[ "$WIPE" -eq 1 ]]; then
  echo "[*] Performing clean Factory Reset (erase metadata + userdata)..."
  "$FASTBOOT" erase metadata
  "$FASTBOOT" erase userdata
fi

echo "[*] Rebooting into Android..."
"$FASTBOOT" reboot
echo "[+] Done! Wait ~30s for boot_completed."
