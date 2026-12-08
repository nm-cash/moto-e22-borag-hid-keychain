# `borag` Branch `offgrid-keychain` — Fail-Closed Off-Grid & Keychain Foundation

- **Base preserved on `main`:** tag `v1.1-borag-minimal-base` (`1d14c71`) — generic de-Googled minimal Android 12 prototype.
- **Branch purpose:** air-gapped, fail-closed Off-Grid Android 12 base on Motorola Moto E22 (`borag`, `XT2239-9`, `MT6765H`, kernel `4.19.191`) ready for USB-C hub Ethernet/peripherals and the upcoming USB HID Keychain (`CONFIG_USB_CONFIGFS_F_HID=y`).
- **Security posture:** `dm-verity` **`enforcing`**, `SELinux` **`Enforcing`**, `boot_a` signed with RSA-4096 (`keys/borag-avb.pem`, Magisk v31.1 `KEEPVERITY=true KEEPFORCEENCRYPT=true`), `vendor_a`, `dtbo_a`, and `vbmeta_vendor_a` 100% stock untouched.

---

## 1. Fail-Closed Off-Grid Architecture (Survives Factory Reset)

Installed directly inside `product_a` (`u:object_r:system_file:s0`):

| File on Device | Mode | Purpose |
|---|---:|---|
| `/product/etc/init/borag-offgrid.rc` | `0644` | Triggers `/product/bin/borag-oob-setup.sh` on every `sys.boot_completed=1` in `u:r:magisk:s0` |
| `/product/bin/borag-oob-setup.sh` | `0755` | Enforces fail-closed `borag-radios off` on every boot; seeds `Magisk.apk` into `/data/app/` once after a Factory Reset |
| `/product/bin/borag-radios` | `0755` | CLI toggle (`off` / `on [--wifi]` / `status`) for MediaTek Connsys `.ko` modules & daemons |
| `/product/share/borag-oob/Magisk.apk` | `0644` | Read-only Magisk v31.1 APK seeded automatically into `/data/app/` after clean wipes |

### MediaTek Connsys `.ko` Unload Behavior (Empirically Verified on `borag`)
- **6 radio/RF modules cleanly unloaded (`0/6` loaded in Off-Grid):**
  `wlan_drv_gen4m` → `wmt_chrdev_wifi` → `bt_drv_connac1x` → `gps_drv` → `fmradio_drv_mt6631` → `connfem`.
- **10 Connsys/diagnostic daemons cleanly stopped:**
  `wificond`, `vendor.wifi_hal_legacy`, `wlan_assistant`, `bluetooth-1-1`, `mnld`, `agpsd`, `connsyslogger`, `wmt_launcher`, `emdlogger1`, `mobile_log_d`.
- **Critical empirical findings avoided in `borag-radios`:**
  1. **Do NOT `rmmod wmt_drv`:** MediaTek's `wmt_drv` deadlocks in `mtk_wcn_common_drv_exit -> wmt_lib_deinit -> osal_thread_destroy -> kthread_stop` (uninterruptible `D` state). Leaving `wmt_drv` idle with refcount `0` (all 5 radio leaf modules unloaded + `wmt_launcher` stopped) powers Connsys off cleanly and allows instant `borag-radios on` / `off` round-trips.
  2. **Do NOT stop `vendor.ril-daemon-mtk`:** Stopping RIL triggers a 300 ms retry loop in `com.android.phone` + `hwservicemanager` (~6% CPU + audit spam). Setting `airplane_mode_on = 1` puts the baseband cleanly into RF-off (`AT+CFUN=0`) with **0.0% CPU**, zero wakelocks, and preserves `/dev/ccci_aud` for Audio HAL (`Auxio`).
- **Wired USB-C Hub & HID Preserved:**
  - Built-in USB Ethernet drivers remain active: `CONFIG_USB_RTL8152=y`, `CONFIG_USB_NET_AX8817X=y`, `CONFIG_USB_NET_AX88179_178A=y`.
  - Built-in USB HID gadget remains active: `CONFIG_USB_CONFIGFS_F_HID=y`.
  - Stock `vendor_a` modules remain untouched: `fpsgo`, `trace_mmstat`, `mt6357_accdet`.

### CLI Usage (from Termux or ADB with `su`)
```bash
/debug_ramdisk/su -c "/product/bin/borag-radios status"
/debug_ramdisk/su -c "/product/bin/borag-radios on --wifi"   # temporary until next reboot
/debug_ramdisk/su -c "/product/bin/borag-radios off"         # return to Off-Grid immediately
```

---

## 2. Applications & Visual Defaults on `offgrid-keychain`

- **Preinstalled FOSS & Custom apps (`/product/app/`):**
  - `LatinIMEBorag` (AOSP Keyboard, `Show app icon = ON`, OOB seeded to **`Follow System`** language + **Material Dark**)
  - `BinaryEye` (`1.76.1`)
  - `Termux` (`v0.118.3`, `arm64-v8a`)
  - `Auxio` (`v4.1.5`)
  - `AFWall+` (`v5.0.0` Free)
  - `FossifyNotes` (`1.7.0`, OOB seeded to black launcher icon `SplashActivity.Grey_black` without modifying official APK signature)
  - **`BoragWallpapers`** (`com.borag.wallpapers`, zero-`INTERNET` Material Dark 3-column gallery with all **71** optimized `GW 12 Art` wallpapers, integrated directly into Android's `ACTION_SET_WALLPAPER` picker; includes `RandomWallpaperReceiver` for automatic random wallpaper rotation on every reboot after the initial Factory-Reset `AOSP12-WP.png` boot, with an in-app **`Rotar: ON / OFF`** toggle)
- **OOB seeded user app (`/data/app/` on Factory Reset):** `Magisk` (`v31.1`)
- **Overlays (`Borag*Overlay.apk`):**
  - `BoragSettingsProviderOverlay.apk`: `def_airplane_mode_on = true`, `def_location_mode = 0`, `def_bluetooth_on = false`, `def_wifi_wakeup_enabled = false`, `def_screen_brightness_automatic_mode = false`, `def_screen_brightness = 179`.
  - `BoragFrameworkOverlay.apk`: `config_defaultNightMode = 2` (Dark Mode ON), `config_screenBrightnessSettingDefault = 179`, `config_screenBrightnessSettingDefaultFloat = 0.7`, and **`drawable/default_wallpaper` overridden with `AOSP12-WP.png`** (replacing Motorola's stock wallpaper and driving Material You adaptive colors).
  - `BoragDocumentsUIOverlay.apk`: exposes native Files (`DocumentsUIGoogle`) in the App Drawer.
  - `BoragLauncherOverlay.apk`: disables Discovery/minus-one Google feed/Checkin/suggestions in `MotoLauncher`.
- **Bootanimation:** `bootanimation-a12-green-spin-fluid.zip` (`7.5 MiB`, `ZIP_STORED`, `720x1600 @ 30fps`).

---

## 3. Fast Iteration Flashing (Zero `mtkclient`)

Because `vbmeta_a` on the device already chains `vbmeta_system:2` to `keys/borag-avb.avbpubkey` and Magisk provides `/debug_ramdisk/su`:

```bash
./scripts/flash-product-adb.sh --wipe --yes
```

1. Verifies the full 8-partition AVB chain offline.
2. Writes `out/borag-minimal/vbmeta_system_a.img` (4 KB) to `/dev/block/by-name/vbmeta_system_a` (`mmcblk0p29`) with SHA-256 readback verification.
3. Reboots directly into `fastbootd`, flashes `product_a`, optionally wipes `metadata` + `userdata`, and reboots into Android.

---

## 4. Future Milestone — Option 2 (Hard Kernel Air-Gap)

- Upstream kernel source request for `SOVS32.121-56-47`: [`MotorolaMobilityLLC/kernel-mtk#321`](https://github.com/MotorolaMobilityLLC/kernel-mtk/issues/321) (`OPEN`, filed `2026-12-01`, awaiting Motorola release).
- Once published, Option 2 can compile an irreversible air-gapped `4.19.191` kernel (`# CONFIG_WLAN is not set`, `# CONFIG_BT is not set`, `# CONFIG_CFG80211 is not set`) cryptographically enforced by AVB.
