# Moto E22 (`borag`) — Off-Grid USB HID Keychain

A factory-reset-persistent, de-Googled, fail-closed off-grid Android 12 build and native USB HID Boot Keyboard injector for the **Motorola Moto E22** (`borag` / `XT2239-9`, MediaTek `MT6765H`, firmware `SOVS32.121-56-47`, kernel `4.19.191`).

Designed to turn an out-of-support smartphone into a dedicated **air-gapped USB HID password/credential input device** paired with **KeePassDX + Magikeyboard** (no Android clipboard exposure) and **Binary Eye** (`ACTION_SEND`), while preserving **`dm-verity` `enforcing`**, **`SELinux` `Enforcing`**, and 100% stock `vendor_a` kernel modules.

---

## Why Magisk Root Is Present Today — and Next Objective (Rootless Build)

> **Important architectural note:** The current `offgrid-keychain` prototype intentionally includes **Magisk v31.1** (inside our RSA-4096 AVB-signed `boot_a.img`) **strictly for practical development velocity**: it allows rapid iteration of test images, versioned builds, live USB ConfigFS / `iptables` (`AFWall+`) prototyping, and in-place `vbmeta_system_a` updates without requiring a full BROM/DA reflash on every change.
>
> **Next objective:** Once the UX, HID layouts, and custom network/air-gap policies stabilize, the target production milestone is to **reduce this build to a completely rootless image**:
> - Remove `su` / Magisk from `boot_a`.
> - Move `/dev/hidg0` and ConfigFS switching behind a minimal `init`-managed daemon with a tightly scoped SELinux policy granting access solely to `com.borag.keychain`.
> - Apply custom network hardening / per-UID kernel firewall rules at early `init` (plus wired USB-C hub Ethernet support via built-in `RTL8152` / `AX8817x` drivers).
> - Compile a hardened, source-built `4.19.191` kernel (hard air-gap disabling wireless stacks at `defconfig` level + strict single-endpoint `no_out_endpoint` USB Boot Keyboard support for legacy BIOS/UEFI) once Motorola publishes the upstream kernel source for `SOVS32.121-56-47` tracked in **[`MotorolaMobilityLLC/kernel-mtk#321`](https://github.com/MotorolaMobilityLLC/kernel-mtk/issues/321)**.

---

## Key Highlights

### 1. Surgical 4-Byte Kernel Fix for MediaTek `f_hid` ([`scripts/patch_boot_hid.py`](scripts/patch_boot_hid.py))
- Reverse-engineering `hidg_alloc()` (`0xa689fc`) in the stock `4.19.191` kernel uncovered a missing `else` branch in MediaTek's KPOC charger-mode patch to `drivers/usb/gadget/function/f_hid.c`: even when userspace configured a 63-byte Boot Keyboard report descriptor via ConfigFS, execution fell straight through into MediaTek's hardcoded 7-byte KPOC dummy descriptor (`05 01 09 00 a1 01 c0`, `wMaxPacketSize=4`).
- Patching **1 ARM64 instruction (4 bytes)** at offset `0xa68a90` (`cbz x0, 0xa68b38` → `cbnz x0, 0xa68ad4`) restores standard Linux ConfigFS HID Boot Keyboard behavior (`bInterfaceClass=3`, `bInterfaceSubClass=1`, `bInterfaceProtocol=1`, `wDescriptorLength=63`, `wMaxPacketSize=8`) while keeping 100% stock `vendor_a` `.ko` ABI compatibility and preserving KPOC fallback when `report_desc == NULL`.

### 2. Native Zero-`INTERNET` HID Injector ([`keychain-app/`](keychain-app/))
- **`BoragKeychain.apk`** (`com.borag.keychain`, ~54 KB, pure Java compiled with JDK 17 + Android SDK 32 + Build-Tools 34, **zero permissions / zero `INTERNET`**, `FLAG_SECURE`):
  - **Tab 1 — Teclado HID:** protected input field optimized for **KeePassDX Magikeyboard** (`InputConnection`, no clipboard) and **Binary Eye** (`ACTION_SEND`), **`Auto-enviar`** with immediate memory wipe, **`+ Enter`** toggle, quick keys (`Tab`, `Enter`, `Esc`, `⌫`, `Limpiar`), **ES-LATAM / ES-ES / US** scan-code layouts (including Spanish accented vowels & diaeresis `áéíóúÁÉÍÓÚüÜ` and `ñÑ`), and `5–120 ms` keystroke delay slider.
  - **Tab 2 — USB & Off-Grid:** 1-tap control for `/product/bin/borag-hid` (`HID Solo`, `ADB + HID`, `USB Normal`, `USB-C UFP`, `Probar`) and `/product/bin/borag-radios` (`Off-Grid`, `Radios ON`, `Wi-Fi ON`) with live status console.
  - Streams raw 8-byte HID frames over a root stdin pipe to `/dev/hidg0` (`0600 root:root`), keeping SELinux `Enforcing` intact and never exposing secrets in `argv`, `ps`, or logs.

### 3. Fail-Closed Off-Grid from Millisecond 0 ([`device-scripts/`](device-scripts/))
- Static `SettingsProvider` RRO overlay sets `def_airplane_mode_on = true`, `def_location_mode = 0`, `def_bluetooth_on = false`, and `def_wifi_wakeup_enabled = false` from initial database creation.
- `/product/etc/init/borag-offgrid.rc` stops Connsys/GPS/logger daemons on `on boot` and unloads all 6 safe MediaTek Connsys `.ko` modules (`wlan_drv_gen4m`, `wmt_chrdev_wifi`, `bt_drv_connac1x`, `gps_drv`, `fmradio_drv_mt6631`, `connfem`) immediately on `vendor.connsys.driver.ready=yes` — leaving `wmt_drv` idle (refcount `0`), **0% CPU retry loops**, zero wakelocks, and wired USB-C hub Ethernet intact.

### 4. Factory-Reset-Persistent Minimal Android 12 Base ([`docs/`](docs/))
- Physically de-Googled & de-Moto'd `product_a` + `system_a` (`super.img` reduced by ~1.7 GiB), signed with private RSA-4096 AVB keys (`dm-verity` `enforcing`).
- Preinstalled FOSS apps (see [`apks/SHA256SUMS.txt`](apks/SHA256SUMS.txt)): **KeePassDX Libre** (zero `INTERNET`), **BoragKeychain** (zero `INTERNET`), **AOSP LatinIME** (`Follow System` + Material Dark + visible app icon), **Binary Eye**, **Termux**, **Auxio**, **Fossify Notes** (OOB black launcher icon), **AFWall+**, and **BoragWallpapers** (offline Material Dark gallery with boot-time random wallpaper rotation).

---

## Documentation
- [`docs/BORAG-USB-HID-KEYCHAIN.md`](docs/BORAG-USB-HID-KEYCHAIN.md) — 4-byte `f_hid` kernel fix, `borag-hid` controller, and `BoragKeychain` architecture.
- [`docs/BORAG-OFFGRID-KEYCHAIN.md`](docs/BORAG-OFFGRID-KEYCHAIN.md) — fail-closed Off-Grid Connsys unload, OOB setup, and fast ADB/`fastbootd` flashing workflow.
- [`docs/BORAG-MINIMAL-OOB.md`](docs/BORAG-MINIMAL-OOB.md) — debloat inventory, static RRO overlays, AVB verification, and stock recovery.

## Upstream Kernel Source Tracking
- Motorola Moto E22 (`XT2239-9`, `SOVS32.121-56-47`) kernel source request: **[`MotorolaMobilityLLC/kernel-mtk#321`](https://github.com/MotorolaMobilityLLC/kernel-mtk/issues/321)**
