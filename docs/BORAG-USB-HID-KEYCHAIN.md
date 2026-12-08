# `borag` USB HID Keychain (`offgrid-keychain` Branch)

- **Architecture (Model 1 — Pure HID Injector + KeePassDX/Magikeyboard):**
  - **KeePassDX 4.6.0 Libre** (`/product/app/KeePassDX/`) manages `.kdbx` v4 vaults with FPC fingerprint unlock and injects credentials via **Magikeyboard** (`InputConnection`, zero Android clipboard exposure).
  - **`BoragKeychain.apk`** (`/product/app/BoragKeychain/`, `com.borag.keychain`, **49.6 KB**, **zero `INTERNET` permission**, `FLAG_SECURE`) receives text from **Magikeyboard** or **Binary Eye** (`ACTION_SEND`), types it over `/dev/hidg0` with **ES-LATAM / ES-ES / US** layouts and configurable speed (`5–120 ms`), and **immediately wipes the input buffer from memory**.
  - Includes a built-in **USB & Off-Grid** tab wrapping `/product/bin/borag-hid` and `/product/bin/borag-radios`.

---

## 1. Surgical 4-Byte Kernel Fix for MediaTek `f_hid` (`boot_a.img`)

During live hardware validation on `borag` (`SOVS32.121-56-47`, kernel `4.19.191`), `lsusb -v` revealed that MediaTek's stock `drivers/usb/gadget/function/f_hid.c:hidg_alloc()` had a missing `else` branch after `kmemdup(opts->report_desc)`: even when userspace wrote a 63-byte Boot Keyboard descriptor to ConfigFS, execution fell straight through into MediaTek's hardcoded KPOC charger-mode fallback (`0x195ace0`: `sub=0, proto=0, len=4, desc=05 01 09 00 a1 01 c0`), leaking the `kmemdup` buffer and breaking HID keyboard enumeration.

- **Fix ([`scripts/patch_boot_hid.py`](../scripts/patch_boot_hid.py)):** 1 ARM64 instruction (4 bytes) at kernel Image offset `0xa68a90`:
  - Original: `40 05 00 b4` (`cbz x0, 0xa68b38`)
  - Patched : `20 02 00 b5` (`cbnz x0, 0xa68ad4` → jumps directly to `mutex_unlock(&opts->lock)` when `report_desc` is configured; preserves KPOC fallback when `report_desc == NULL`).
- **Result:** 100% stock `vendor_a` `.ko` ABI compatibility, `dm-verity` `enforcing`, `SELinux` `Enforcing`, RSA-4096 AVB-signed `boot_a.img`, and true **USB HID 1.11 Boot Keyboard** enumeration (`bInterfaceClass=3`, `bInterfaceSubClass=1`, `bInterfaceProtocol=1`, `wDescriptorLength=63`, `wMaxPacketSize=8`, Linux `/dev/input/by-id/*-event-kbd`).

---

## 2. USB HID Controller (`/product/bin/borag-hid`)

| Command | Behavior |
|---|---|
| `borag-hid adb+hid` | Composite ADB + HID Boot Keyboard (`0x0e8d:0x201c`, `f1 -> ffs.adb`, `f2 -> hid.gs0`, `/dev/hidg0`) |
| `borag-hid hid-only` | Pure USB Keyboard (`0x1d6b:0x0104`, `100 mA`, `Generic / USB Keyboard`, stops `adbd`, `os_desc/use=0`) |
| `borag-hid reset` | Restores stock Motorola ADB profile (`0x0e8d:0x201c`, starts `adbd`) |
| `borag-hid ufp` | Requests USB-C `port0` Peripheral (`device`/`sink`) role for C-to-C cables |
| `borag-hid status` | Prints active UDC, VID:PID, linked functions, `hid.gs0` attrs, `/dev/hidg*`, and `typec/port0` |
| `borag-hid test` | Sends `"ok\n"` over `/dev/hidg*` after 2 seconds |

> **Default on boot:** `borag` boots in normal ADB mode; activate `HID Solo` or `ADB + HID` with 1 tap inside **Borag Keychain → USB & Off-Grid**.
