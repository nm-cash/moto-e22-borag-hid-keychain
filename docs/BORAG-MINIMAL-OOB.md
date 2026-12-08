# `borag-minimal` — Factory-Reset-Persistent Minimal Android 12 Image

- **Device:** Motorola Moto E22 (`borag` / `borag_retail`, SKU `XT2239-9`, MediaTek `MT6765H`)
- **Base firmware:** Android 12 `SOVS32.121-56-47` (security patch `2024-11-05`)
- **Security posture:** **`dm-verity` `enforcing`** (`vbmeta` `Flags: 0`), **`SELinux` `Enforcing`**, `vendor_a`, `dtbo_a`, and `vbmeta_vendor_a` **100% stock untouched**. `v1.1` includes **Magisk v31.1** (`KEEPVERITY=true`, `KEEPFORCEENCRYPT=true`) in `boot_a` re-signed with our RSA-4096 AVB key (`keys/borag-avb.pem`) for root firewalling (`AFWall+`), in-place `vbmeta` updates via `/debug_ramdisk/su`, and live USB HID gadget prototyping (reversible to stock `boot_a` at any time).
- **Bootloader state required:** Unlocked (`ro.boot.flash.locked=0`, `Orange` state). Because `borag` uses pure AVB 1.2 without a vendor wrapper trailer, unlocked `lk_a` accepts a self-signed RSA-4096 `vbmeta_a.img` directly without touching `boot_a`.

---

## 1. Footprint Reduction (`super.img`)

All modifications are made inside `product_a` and `system_a` in `super.img`. Stale Virtual A/B `*-cow` partitions left over from prior OTAs are emptied cleanly.

| Partition | Stock (`SOVS32.121-56-47`) | `borag-minimal` | Delta |
|---|---:|---:|---:|
| `product_a` (ext4 + AVB hashtree) | ~2,490 MiB | **1,309.12 MiB** (`1,372,717,056 B`) | **-1,181 MiB** |
| `system_a` (ext4 + AVB hashtree) | ~2,208 MiB | **2,091.56 MiB** (`2,193,162,240 B`) | **-116 MiB** |
| `vendor_a` (untouched stock) | 469.67 MiB (`492,482,560 B`) | **469.67 MiB** (byte-identical) | 0 |
| `*-cow` (stale Virtual A/B COWs) | occupied | **empty** | reclaimed |
| **Total `super.img` output** | **5,632 MiB** (`5,905,580,032 B`) | **3,871.36 MiB** (`4,059,410,432 B`) | **-1,761 MiB (-1.72 GiB)** |

---

## 2. Physically Removed Components (Survive Factory Reset)

- **Hidden Factory-Reset Preloads (never re-install on wipe):**
  - `/system/preloadapp/facebook-stub`, `/system/preloadApp`
  - `/product/preloadApp/instagram`, `/product/motoApp/priv-app/DigitalTurbineIgnite`, `/product/priv-app/SysDLL`, `/product/priv-app/homelayout`
- **Google stack & telemetry:**
  - `GmsCore` (`PrebuiltGmsCore`), `GoogleServicesFramework`, `Phonesky` (Play Store), `SetupWizard`, `GoogleRestore`, `AndroidAutoStub`, `Velvet` (Google App), `LatinIMEGooglePrebuilt` (Gboard), `Chrome`, `Gmail2`, `Maps`, `YouTube`, `YouTubeMusic`, `Photos`, `Drive`, `Meet`, `Videos`, `PlayGames`, `Keep`, `CalendarGoogle`, `Wellbeing`, `SpeechServices`, `AndroidMigratePrebuilt`, `Turbo`, `PartnerSetup`, `GoogleFeedback`, `GoogleOneTimeInitializer`, `GoogleLocationHistory`, `ConfigUpdater`, `DevicePersonalizationPrebuiltPixel2020`, `GoogleDocumentsUIOverlay.apk`, `GmsConfigOverlay*` where applicable.
- **Motorola / Lenovo / Ontim bloat & telemetry:**
  - `OntimCamera2` (replaced by Binary Eye), `MotoActions`, `MotoApp`, `MotoCare`, `MotoHelp`, `MotoNotifications`, `MotoSignatureApp`, `MotorolaSettingsProvider` bloat, `DemoMode`, `Dolby` promo/bloat where unused, `Feedback`, `Bug2Go`, `LiveLockScreen`, `Weather`, `TimeWeather`.
- **Telephony / Messaging / Contacts / Carrier / Print:**
  - `GoogleDialer`, `PrebuiltBugle` (Messages), `GoogleContacts`, `SimAppDialog`, `CarrierServices`, `CarrierDefaultApp`, `CellBroadcast*`, `BuiltInPrintService`, `CaptivePortalLogin`.

---

## 3. Retained & Preinstalled Applications (`/product/app/`)

### Preinstalled FOSS Applications (official releases, `arm64-v8a` `.so` extracted to `lib/arm64/`)

| App | Package | Version | Purpose |
|---|---|---|---|
| **Android Keyboard (AOSP)** | `com.android.inputmethod.latin` | Custom `borag` build | Sole IME, ES/EN dictionaries, patched so **`Show app icon = ON` by default** even as a system app |
| **Binary Eye** | `de.markusfisch.android.binaryeye` | `1.76.1` | Fast FOSS QR/barcode scanner (replaces `OntimCamera2`) |
| **Termux** | `com.termux` | `v0.118.3` (`arm64-v8a`) | Full Linux terminal & tooling |
| **Auxio** | `org.oxycblt.auxio` | `v4.1.5` | Lightweight offline FOSS music player |
| **AFWall+** | `dev.ukanth.ufirewall` | `v5.0.0` (Free) | Kernel `iptables`/`netfilter` per-UID firewall (requires Magisk `su`) |

### Retained Stock Applications
- **Clock** (`DeskClockGoogle`) & **Calculator** (`CalculatorGoogle`)
- **Files** (`com.google.android.documentsui`) — exposed in App Drawer via static RRO
- **MotoLauncher** (`com.motorola.launcher3`) — kept for intact Android 12 Quickstep/Recents, with Discovery/Google feed/Checkin disabled via static RRO
- **WebView** (`WebViewGoogle` + `TrichromeLibrary`) — kept for offline/local WebView consumers (e.g., Markor Markdown preview)

---

## 4. Factory-Reset-Persistent Defaults (Static RRO Overlays + Media)

Built by [`scripts/build_overlays.py`](../scripts/build_overlays.py) and installed in `/product/overlay/` with SELinux context `u:object_r:vendor_overlay_file:s0`:

| Overlay APK | Target Package | Effect on Clean Boot / Factory Reset |
|---|---|---|
| `BoragDocumentsUIOverlay.apk` | `com.google.android.documentsui` (`DocumentsUICustomization`) | `bool/is_launcher_enabled = true` (`values` + `values-v31`) → **Files visible in App Drawer** (`STATE_ENABLED`) |
| `BoragSettingsProviderOverlay.apk` | `com.android.providers.settings` | `def_device_provisioned = true`, `def_user_setup_complete = true`, `def_bluetooth_on = false`, `def_wifi_wakeup_enabled = false`, `def_screen_brightness_automatic_mode = false`, `def_screen_brightness = 179` (`STATE_ENABLED`) |
| `BoragFrameworkOverlay.apk` | `android` | `config_defaultNightMode = 2` (**Dark Mode ON**), `config_screenBrightnessSettingDefault = 179`, Material You wallpaper-adaptive palette (`STATE_ENABLED`) |
| `BoragLauncherOverlay.apk` | `com.motorola.launcher3` | Disables Discovery (`config_enable_minus_one_panel=false`, `config_use_google_now_panel_in_left_screen=false`), `enable_checkin=false`, `all_apps_google_folder_enable=false`, suggestions & search market |

### Bootanimation & Audio
- **Bootanimation (`/product/media/bootanimation.zip`):** Procedural Android 12 Easter Egg-inspired `720x1600 @ 30fps` animation generated by [`scripts/make_bootanimation_a12.py`](../scripts/make_bootanimation_a12.py) (**1.20 MiB**, `ZIP_STORED`, down from Motorola's 20 MiB).
- **Audio (`/system/build.prop`, mode `0600`):** Default ringtone `Clear.ogg`, notification `Simple.ogg`, alarm `Helium.ogg`; Motorola branded tones (`Hello.ogg`, `Moto.ogg`) removed.

---

## 5. Offline Cryptographic AVB Verification

Signed with local private RSA-4096 key (`keys/borag-avb.pem`, ignored by git) and verified end-to-end with `avbtool.py verify_image --follow_chain_partitions`:

```text
vbmeta: Successfully verified SHA256_RSA4096 vbmeta struct in vbmeta.img
vbmeta_system: Successfully verified chain partition descriptor matches expected data
vbmeta: Successfully verified SHA256_RSA4096 vbmeta struct in vbmeta_system.img
product: Successfully verified sha256 hashtree of product.img for image of 1343733760 bytes
system: Successfully verified sha256 hashtree of system.img for image of 2148085760 bytes
vbmeta_vendor: Successfully verified chain partition descriptor matches expected data
vbmeta: Successfully verified SHA256_RSA2048 vbmeta struct in vbmeta_vendor.img
vendor: Successfully verified sha256 hashtree of vendor.img for image of 484622336 bytes
boot: Successfully verified chain partition descriptor matches expected data
vbmeta: Successfully verified footer and SHA256_RSA2048 vbmeta struct in boot.img
boot: Successfully verified sha256 hash of boot.img for image of 24401920 bytes
dtbo: Successfully verified sha256 hash of dtbo.img for image of 46592 bytes
```

### Verified `v1.1` Output Artifacts (SHA-256)
```text
c817c257ee6fe1d789ddb95a0684ce37886dc0b60c0540b158cbd9a37c38c045  boot_a.img
d3e3a499c18f9126ae2a2e36a7bcb367d8be23d6fb417975a41abcd7be0cfd26  vbmeta_a.img
3dffd61df4cde58204f0c619c0ff4b2099fa679de7480222c170162ff92789a9  vbmeta_system_a.img
```

### On-Device Validation (`<DEVICE_SERIAL>`, `v1.1`, clean wipe)
- `ro.boot.veritymode` = `enforcing`, `ro.boot.verifiedbootstate` = `orange`, `getenforce` = `Enforcing`
- `bluetooth_on` = `0`, `screen_brightness_mode` = `0`, `cmd uimode night` = `Night mode: yes`
- `/debug_ramdisk/su -v` = `31.1:MAGISKSU`
- All 4 overlays `STATE_ENABLED`: `com.borag.overlay.{settingsprovider,documentsui,launcher,framework}`
- Installed FOSS apps: `dev.ukanth.ufirewall`, `de.markusfisch.android.binaryeye`, `org.oxycblt.auxio`, `com.android.inputmethod.latin`, `com.termux`, plus `com.google.android.documentsui`; `markor` removed.
- `adb logcat -b crash -d` = empty (zero crashes).

---

## 6. Flashing, Factory Reset & Stock Recovery

> **Important (Virtual A/B):** First install **must** wipe `metadata` and `userdata` (`--wipe`) so Android clears any stale `/metadata/ota` Virtual A/B snapshot metadata referencing the old `*-cow` partitions and initializes fresh OOB settings from our overlays.

### Option A — Via `fastboot` (recommended once unlocked)
```bash
adb reboot bootloader
./scripts/flash-borag-minimal.sh --fastboot --wipe --yes
```

### Option B — Via `mtkclient` (on host)
```bash
./scripts/flash-borag-minimal.sh --mtk --wipe --yes
```

### 1-Command Rollback to 100% Stock (`SOVS32.121-56-47`)
```bash
# fastboot:
./scripts/flash-borag-minimal.sh --restore-stock --fastboot --wipe --yes
# or mtkclient:
./scripts/flash-borag-minimal.sh --restore-stock --mtk --wipe --yes
```

---

## 7. Post-Flash Verification Checklist (via ADB)

```bash
# 1. Verified Boot & SELinux
adb shell getprop ro.boot.veritymode          # enforcing
adb shell getprop ro.boot.verifiedbootstate   # orange
adb shell getenforce                          # Enforcing

# 2. Visual & brightness defaults (without touching Settings)
adb shell settings get system screen_brightness                 # 179
adb shell settings get system screen_brightness_mode            # 0
adb shell cmd uimode night                                      # yes

# 3. Overlays active
adb shell cmd overlay list | grep Borag

# 4. Apps & IME
adb shell ime list -a -s                                        # com.android.inputmethod.latin/.LatinIME
adb shell pm list packages | grep -E "binaryeye|termux|auxio|markor|latin|documentsui"

# 5. Zero crash loops
adb logcat -b crash -d
```
