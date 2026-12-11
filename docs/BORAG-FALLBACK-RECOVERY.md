# Guía de Recuperación / Fallback — `borag` Rooted + Radios Operativas (`v2.0`)

Este documento describe cómo restaurar en cualquier momento el snapshot estable **Rooted (Magisk v31.1) + Radios recuperables (`borag-radios`) + USB HID Keychain (`v2.1`)** desde el directorio congelado `out/borag-fallback-rooted-radios/` (tag git `v2.0-offgrid-keychain-rooted-fallback`).

Es útil si en el futuro necesitás:
- Volver a usar las radios inalámbricas de `borag` (Wi-Fi/BT/GPS/FM con `borag-radios on [--wifi]`).
- Desarrollar o probar **ACC** (*Advanced Charging Controller*) sobre Magisk.
- Recuperar rápidamente el equipo desde una prueba del kernel Air-Gap o de la variante `no-root`.

---

## 1. Contenido del bundle de fallback (`out/borag-fallback-rooted-radios/`)

| Archivo | Partición | Descripción |
|---|---|---|
| `boot_a.img` | `boot_a` | Kernel stock `4.19.191` + Magisk v31.1 + parche 4 bytes `f_hid` + firma AVB RSA-4096 |
| `vbmeta_a.img` | `vbmeta_a` | Root AVB RSA-4096 (`dm-verity enforcing`, encadena `vbmeta_system:2` y `boot:3` a `keys/borag-avb.avbpubkey`) |
| `vbmeta_system_a.img` | `vbmeta_system_a` | Descriptores AVB de `product_a` + `system_a` de este snapshot |
| `product_a.avb.img` | `product_a` | `BoragKeychain v2.1`, `BoragWallpapers v2.1`, `KeePassDX`, `borag-radios` (fix LBAT), `borag-hid` (fix `set -e`), `borag-oob-setup.sh` (Files + rotación en apagado) |
| `system_a.avb.img` | `system_a` | `system_a` debloated con audio AOSP limpio |
| `SHA256SUMS.txt` | — | Sumas SHA-256 verificables de todos los archivos |

> **Verificación previa obligatoria:**
> ```bash
> cd /home/student/Downloads/motorola-borag-unlocking/out/borag-fallback-rooted-radios
> sha256sum -c SHA256SUMS.txt
> ```

---

## 2. Restauración Rápida vía Fastboot + Fastbootd (SIN `mtkclient`, SIN borrar datos)

Funciona incluso si estás en la variante `no-root` o si un kernel experimental no arrancó:

1. Entrá al **Bootloader (`fastboot`)** manteniendo **Vol- + Power** (o `adb reboot bootloader`).
2. Flasheá `vbmeta_a`, `vbmeta_system_a` y `boot_a` en modo bootloader:
   ```bash
   FB="/home/student/Downloads/borag-aosp-latinime/android-sdk/platform-tools/fastboot"
   DIR="/home/student/Downloads/motorola-borag-unlocking/out/borag-fallback-rooted-radios"

   "$FB" flash vbmeta_a "$DIR/vbmeta_a.img"
   "$FB" flash vbmeta_system_a "$DIR/vbmeta_system_a.img"
   "$FB" flash boot_a "$DIR/boot_a.img"
   ```
3. Pasá a **`fastbootd`** (userspace) para flashear las particiones lógicas dentro de `super`:
   ```bash
   "$FB" reboot fastboot
   "$FB" flash product_a "$DIR/product_a.avb.img"
   # Solo necesario si también modificaste system_a (ej. sepolicy no-root):
   "$FB" flash system_a "$DIR/system_a.avb.img"
   "$FB" reboot
   ```

> **Si además querés Factory Reset limpio** (opcional):
> ```bash
> "$FB" erase metadata
> "$FB" erase userdata
> "$FB" reboot
> ```

---

## 3. Restauración de Rescate Total vía `mtkclient` (Preloader `0e8d:2000`)

Solo si el teléfono no respondiera a `fastboot` (directo en el host Linux, sin VM):

```bash
cd /home/student/Downloads/motorola-borag-unlocking/tools/mtkclient
DIR="/home/student/Downloads/motorola-borag-unlocking/out/borag-fallback-rooted-radios"
DA="/home/student/Downloads/motorola-borag-unlocking/da_files/Moto-E22.bin"

# Conectar apagado SIN botones (ventana Preloader ~188 ms):
uv run --no-sync python mtk.py w boot_a,vbmeta_a,vbmeta_system_a \
  "$DIR/boot_a.img,$DIR/vbmeta_a.img,$DIR/vbmeta_system_a.img" --loader "$DA"
```
Luego encendé con **Vol- + Power** para entrar a `fastboot` → `fastboot reboot fastboot` y flasheá `product_a` / `system_a` como en la sección 2.

---

## 4. Cómo reactivar radios en el fallback

El fallback arranca siempre **fail-closed Off-Grid** (`airplane_mode_on=1`, `0/4` módulos descargables). Para encender Wi-Fi/BT temporalmente hasta el próximo reinicio:
- Desde **Borag Keychain → pestaña USB y Off-Grid → `Radios ON` / `Wi-Fi ON`**, o por ADB/Termux:
  ```bash
  su -c "/product/bin/borag-radios on --wifi"
  ```
- Al reiniciar vuelve automáticamente a Off-Grid.
