#!/usr/bin/env bash
# Safe flashing & rollback helper for borag-minimal (Motorola Moto E22, XT2239-9).
#
# Usage:
#   ./scripts/flash-borag-minimal.sh --fastboot [--wipe] --yes
#   ./scripts/flash-borag-minimal.sh --mtk [--wipe] --yes
#   ./scripts/flash-borag-minimal.sh --restore-stock --fastboot --yes
#   ./scripts/flash-borag-minimal.sh --restore-stock --mtk --yes
#
# NOTE:
#   - Flashing a repacked super.img where Virtual A/B *-cow partitions were
#     emptied REQUIRES wiping userdata + metadata (--wipe) on first install so
#     /metadata/ota has no stale snapshot references and OOB defaults apply.
#   - Never flashes boot_a, dtbo_a, vendor_a, or vbmeta_vendor_a (all stock).

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT_DIR="${REPO_ROOT}/out/borag-minimal"
STOCK_DIR="${REPO_ROOT}/dumps/stock-20261204-151931"
STOCK_SUPER="${REPO_ROOT}/dumps/super/super.img"

MODE=""
WIPE=0
RESTORE=0
YES=0

for arg in "$@"; do
  case "$arg" in
    --fastboot) MODE="fastboot" ;;
    --mtk) MODE="mtk" ;;
    --wipe) WIPE=1 ;;
    --restore-stock) RESTORE=1 ;;
    --yes) YES=1 ;;
    -h|--help)
      sed -n '2,15p' "$0"
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      exit 1
      ;;
  esac
done

if [[ -z "$MODE" ]]; then
  echo "ERROR: Specify --fastboot or --mtk (see --help)." >&2
  exit 1
fi

if [[ "$RESTORE" -eq 0 ]]; then
  VBMETA="${OUT_DIR}/vbmeta_a.img"
  VBMETA_SYS="${OUT_DIR}/vbmeta_system_a.img"
  SUPER="${OUT_DIR}/super.img"
  LABEL="borag-minimal"
  echo "[*] Verifying SHA-256 checksums in ${OUT_DIR}/SHA256SUMS.txt ..."
  (cd "${OUT_DIR}" && sha256sum -c SHA256SUMS.txt)
else
  VBMETA="${STOCK_DIR}/vbmeta_a.bin"
  VBMETA_SYS="${STOCK_DIR}/vbmeta_system_a.bin"
  SUPER="${STOCK_SUPER}"
  LABEL="STOCK SOVS32.121-56-47"
  for f in "$VBMETA" "$VBMETA_SYS" "$SUPER"; do
    [[ -f "$f" ]] || { echo "ERROR: Missing stock backup: $f" >&2; exit 1; }
  done
fi

echo ""
echo "=== FLASH PLAN (${LABEL}) ==="
echo "  Transport     : ${MODE}"
echo "  vbmeta_a      : ${VBMETA}"
echo "  vbmeta_system : ${VBMETA_SYS}"
echo "  super         : ${SUPER}"
echo "  Wipe userdata : $([[ "$WIPE" -eq 1 ]] && echo 'YES (userdata + metadata)' || echo 'NO')"
echo "  Untouched     : boot_a, dtbo_a, vendor_a, vbmeta_vendor_a, proinfo, nvram"
echo ""

if [[ "$YES" -ne 1 ]]; then
  echo "Dry-run only. Re-run with --yes to execute."
  exit 0
fi

if [[ "$MODE" == "fastboot" ]]; then
  FASTBOOT="$(command -v fastboot || true)"
  if [[ -z "$FASTBOOT" && -x /home/student/Downloads/borag-aosp-latinime/android-sdk/platform-tools/fastboot ]]; then
    FASTBOOT="/home/student/Downloads/borag-aosp-latinime/android-sdk/platform-tools/fastboot"
  fi
  [[ -n "$FASTBOOT" ]] || { echo "ERROR: fastboot not found in PATH." >&2; exit 1; }
  echo "[*] Using fastboot: ${FASTBOOT}"
  echo "[*] Checking fastboot device..."
  "$FASTBOOT" devices
  echo "[*] Checking unlocked state..."
  "$FASTBOOT" getvar unlocked 2>&1 || true
  "$FASTBOOT" getvar current-slot 2>&1 || true

  echo "[*] Flashing vbmeta_a..."
  "$FASTBOOT" flash vbmeta_a "$VBMETA"
  echo "[*] Flashing vbmeta_system_a..."
  "$FASTBOOT" flash vbmeta_system_a "$VBMETA_SYS"
  echo "[*] Flashing super (this takes a few minutes)..."
  "$FASTBOOT" flash super "$SUPER"

  if [[ "$WIPE" -eq 1 ]]; then
    echo "[*] Performing clean Factory Reset (erase userdata + metadata)..."
    "$FASTBOOT" erase metadata
    "$FASTBOOT" erase userdata
  fi

  echo "[*] Done. Rebooting device..."
  "$FASTBOOT" reboot
elif [[ "$MODE" == "mtk" ]]; then
  command -v mtk >/dev/null || { echo "ERROR: mtk (mtkclient) not found in PATH." >&2; exit 1; }
  echo "[*] Connect powered-off borag (hold Vol+ / Vol- if needed) for mtkclient..."
  mtk w vbmeta_a,vbmeta_system_a,super "${VBMETA},${VBMETA_SYS},${SUPER}"
  if [[ "$WIPE" -eq 1 ]]; then
    echo "[*] Wiping metadata + userdata via mtkclient..."
    mtk e metadata,userdata
  fi
  echo "[*] Done. Run 'mtk reset' or hold Power to boot."
fi
