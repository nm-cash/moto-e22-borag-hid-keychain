#!/usr/bin/env bash
# sync-borag-clock.sh — Syncs air-gapped Motorola Moto E22 (borag) wall clock + hardware RTC from host via ADB.
# Critical for accurate TOTP 2FA codes (KeePassDX) on a device with zero network / NTP / NITZ.
#
# Usage:
#   ./scripts/sync-borag-clock.sh [IANA_TIMEZONE]
# Example:
#   ./scripts/sync-borag-clock.sh America/Argentina/Buenos_Aires

set -euo pipefail

TZ_NAME="${1:-America/Argentina/Buenos_Aires}"

if ! adb get-state >/dev/null 2>&1; then
    echo "[!] No ADB device detected. Connect borag in Normal USB (ADB) mode first." >&2
    exit 1
fi

EPOCH_MS="$(date +%s000)"
UTC_FMT="$(date -u +%m%d%H%M%Y.%S)"

echo "[*] Host UTC   : $(date -u '+%Y-%m-%d %H:%M:%S UTC')"
echo "[*] Target TZ  : ${TZ_NAME}"

adb shell "su -c '
  settings put global auto_time 0
  settings put global auto_time_zone 0
  setprop persist.sys.timezone \"${TZ_NAME}\"
  cmd alarm set-timezone \"${TZ_NAME}\" 2>/dev/null || true
  cmd alarm set-time ${EPOCH_MS} 2>/dev/null || date -u \"${UTC_FMT}\"
  hwclock -w 2>/dev/null || true
  echo \"[+] Device date : \$(date)\"
  echo \"[+] Device UTC  : \$(date -u)\"
  echo \"[+] Device TZ   : \$(getprop persist.sys.timezone)\"
  echo \"[+] Hardware RTC: \$(hwclock -r 2>/dev/null || echo unavailable)\"
'"
