#!/usr/bin/env bash
# Builds Motorola Moto E22 (borag / MT6765H / Linux 4.19.191) kernel from MMI-SOVS32.121-56-47
# using the cached AOSP Clang 11.0.1 (r383902) + LLD + sysroot toolchain.
#
# Usage:
#   ./scripts/build_kernel_borag.sh --mode stock    # 1:1 borag_defconfig baseline
#   ./scripts/build_kernel_borag.sh --mode airgap   # borag_defconfig + kernel/configs/borag_airgap.fragment
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
KERNEL_DIR="${KERNEL_DIR:-/home/student/Downloads/borag-kernel-mtk}"
TOOL_BASE="/home/student/Downloads/moto-e20-hid-kernel"
SYSROOT="${TOOL_BASE}/sysroot"
CLANG_BIN="${TOOL_BASE}/toolchain/clang-r383902/bin"

MODE="stock"
CLEAN=0
JOBS="${JOBS:-$(nproc)}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --mode) MODE="$2"; shift 2 ;;
    --clean) CLEAN=1; shift ;;
    --jobs) JOBS="$2"; shift 2 ;;
    *) echo "Unknown arg: $1" >&2; exit 1 ;;
  esac
done

case "$MODE" in
  stock|airgap) OUT_DIR="${KERNEL_DIR}/out-borag" ;;
  *) echo "Invalid --mode '$MODE' (expected stock or airgap)" >&2; exit 1 ;;
esac

[[ -f "${KERNEL_DIR}/Makefile" ]] || { echo "ERROR: Missing kernel tree at ${KERNEL_DIR}" >&2; exit 1; }
[[ -x "${CLANG_BIN}/clang" ]] || { echo "ERROR: Missing Clang r383902 at ${CLANG_BIN}" >&2; exit 1; }

export PATH="${CLANG_BIN}:${SYSROOT}/usr/bin:${PATH}"
export LD_LIBRARY_PATH="${CLANG_BIN}/../lib64:${SYSROOT}/usr/lib/x86_64-linux-gnu:${SYSROOT}/lib/x86_64-linux-gnu:${LD_LIBRARY_PATH:-}"
export BISON_PKGDATADIR="${SYSROOT}/usr/share/bison"
export M4="${SYSROOT}/usr/bin/m4"
export C_INCLUDE_PATH="${SYSROOT}/usr/include:${SYSROOT}/usr/include/x86_64-linux-gnu"
export LIBRARY_PATH="${SYSROOT}/usr/lib/x86_64-linux-gnu"
export PKG_CONFIG_PATH="${SYSROOT}/usr/lib/x86_64-linux-gnu/pkgconfig"

# Match stock kernel vermagic so stock vendor_a non-wireless modules (mt6357_accdet, fpsgo, trace_mmstat) remain ABI-compatible
# NOTE: Do NOT export LOCALVERSION in env, or Kbuild appends it on top of CONFIG_LOCALVERSION!
unset LOCALVERSION || true
TARGET_LOCALVERSION="-g8fdf588337fb-dirty"

MAKE_ARGS=(
  O="${OUT_DIR}"
  ARCH=arm64
  SUBARCH=arm64
  CC="${CLANG_BIN}/clang"
  LD="${CLANG_BIN}/ld.lld"
  AR="${CLANG_BIN}/llvm-ar"
  NM="${CLANG_BIN}/llvm-nm"
  OBJCOPY="${CLANG_BIN}/llvm-objcopy"
  OBJDUMP="${CLANG_BIN}/llvm-objdump"
  STRIP="${CLANG_BIN}/llvm-strip"
  CLANG_TRIPLE=aarch64-linux-gnu-
  CROSS_COMPILE=aarch64-linux-gnu-
  LLVM=1
  LLVM_IAS=1
  HOSTCFLAGS="-I${SYSROOT}/usr/include -I${SYSROOT}/usr/include/x86_64-linux-gnu"
  HOSTLDFLAGS="-L${SYSROOT}/usr/lib/x86_64-linux-gnu -Wl,-rpath,${SYSROOT}/usr/lib/x86_64-linux-gnu"
)

cd "${KERNEL_DIR}"

if [[ "$CLEAN" -eq 1 ]]; then
  rm -rf "${OUT_DIR}"
fi
mkdir -p "${OUT_DIR}"

echo "=== Building borag kernel (mode=${MODE}, jobs=${JOBS}) ==="
make -j"${JOBS}" "${MAKE_ARGS[@]}" borag_defconfig
# Match stock vermagic exactly (4.19.191-g8fdf588337fb-dirty) without appending our git SHA
./scripts/config --file "${OUT_DIR}/.config" --disable LOCALVERSION_AUTO --set-str LOCALVERSION "${TARGET_LOCALVERSION}"

if [[ "$MODE" == "airgap" ]]; then
  FRAG="${REPO_ROOT}/kernel/configs/borag_airgap.fragment"
  [[ -f "$FRAG" ]] || { echo "ERROR: Missing fragment $FRAG" >&2; exit 1; }
  echo "[*] Applying Air-Gap Kconfig fragment: $FRAG"
  ARCH=arm64 KCONFIG_CONFIG="${OUT_DIR}/.config" \
    ./scripts/kconfig/merge_config.sh -m -O "${OUT_DIR}" "${OUT_DIR}/.config" "${FRAG}"
fi
make -j"${JOBS}" "${MAKE_ARGS[@]}" olddefconfig

make -j"${JOBS}" "${MAKE_ARGS[@]}" Image.gz

IMAGE="${OUT_DIR}/arch/arm64/boot/Image.gz"
[[ -s "$IMAGE" ]] || { echo "ERROR: Build finished but $IMAGE missing!" >&2; exit 1; }
echo "=== Kernel build complete ==="
echo "  release : $(cat "${OUT_DIR}/include/config/kernel.release" 2>/dev/null || echo unknown)"
echo "  Image.gz: ${IMAGE} ($(stat -c%s "$IMAGE") bytes)"
