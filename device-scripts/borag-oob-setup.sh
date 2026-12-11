#!/system/bin/sh
# borag-oob-setup.sh — Fail-closed Off-Grid boot setup & one-time OOB defaults
# Runs on EVERY sys.boot_completed=1 in u:r:magisk:s0 domain and survives Factory Reset.

LOG_TAG="borag-oob"
MARKER_DIR="/data/misc/borag"
PREFS_MARKER="${MARKER_DIR}/.oob_prefs_seeded"

log_msg() {
    log -t "$LOG_TAG" "$1" 2>/dev/null || true
}

# Fast path: triggered by init on property:sys.shutdown.requested=* (Power Menu Restart/Power Off or svc power reboot)
if [ "${1:-}" = "--shutdown" ]; then
    REQ="$(getprop sys.shutdown.requested 2>/dev/null)"
    [ -n "$REQ" ] || exit 0
    log_msg "Shutdown requested ($REQ) — pre-rotating wallpaper for next boot"
    if /system/bin/pm path com.borag.wallpapers >/dev/null 2>&1; then
        /system/bin/am broadcast -a com.borag.wallpapers.ACTION_ROTATE \
            -n com.borag.wallpapers/.RandomWallpaperReceiver \
            --include-stopped-packages --user 0 >/dev/null 2>&1 || true
    fi
    exit 0
fi

get_pkg_uid() {
    dumpsys package "$1" 2>/dev/null | grep -m1 "userId=" | sed 's/.*userId=\([0-9]*\).*/\1/'
}

log_msg "Starting fail-closed Off-Grid boot setup"

# Wait for Settings/Package managers to settle (up to 30s)
i=0
while [ "$i" -lt 30 ]; do
    if settings get global airplane_mode_on >/dev/null 2>&1; then
        break
    fi
    sleep 1
    i=$((i + 1))
done

# 1. Always enforce fail-closed Off-Grid mode on every boot (location OFF + airplane ON + 0/6 Connsys .ko)
settings put secure location_mode 0 2>/dev/null || true
/product/bin/borag-radios off >> /dev/kmsg 2>&1 || /product/bin/borag-radios off >/dev/null 2>&1 || true
log_msg "Off-Grid mode enforced (sys.borag.radios=$(getprop sys.borag.radios))"

# 1b. Enforce permanent outbound kernel firewall (default block-all IPv4/IPv6; user exceptions in /data/misc/borag/firewall.allow)
if [ -x /product/bin/borag-firewall ]; then
    /product/bin/borag-firewall apply >/dev/null 2>&1 || true
    log_msg "Kernel firewall enforced (sys.borag.firewall=$(getprop sys.borag.firewall))"
fi

# 1b2. Apply persistent native kernel battery health guard settings (BQ25601 hardware bypass)
if [ -x /product/bin/borag-charge ]; then
    /product/bin/borag-charge apply >/dev/null 2>&1 || true
    log_msg "Battery guard applied ($(getprop sys.borag.charge))"
fi

# 1c. Ensure native AOSP Files (DocumentsUIGoogle) launcher icon is exposed in App Drawer
pm enable com.google.android.documentsui/com.android.documentsui.LauncherActivity >/dev/null 2>&1 || true

# 2. One-time seed of Magisk Manager into /data/app after a clean Factory Reset
MAGISK_APK="/product/share/borag-oob/Magisk.apk"
if [ -f "$MAGISK_APK" ]; then
    if ! pm path com.topjohnwu.magisk >/dev/null 2>&1; then
        log_msg "Seeding Magisk Manager into /data/app..."
        pm install -r "$MAGISK_APK" >/dev/null 2>&1 && log_msg "Magisk Manager installed" || log_msg "Magisk Manager install failed"
    fi
fi

# 3. One-time OOB user-preference defaults (only on fresh Factory Reset; never overwrites later changes)
if [ ! -f "$PREFS_MARKER" ]; then
    mkdir -p "$MARKER_DIR"

    # 3a. LatinIMEBorag: Follow System language (no pinned subtype) + Material Dark theme (id=4)
    settings put secure enabled_input_methods 'com.android.inputmethod.latin/.LatinIME' 2>/dev/null || true
    settings put secure default_input_method 'com.android.inputmethod.latin/.LatinIME' 2>/dev/null || true
    settings put secure selected_input_method_subtype '-1' 2>/dev/null || true

    IME_UID="$(get_pkg_uid com.android.inputmethod.latin)"
    if [ -n "$IME_UID" ]; then
        IME_DIR="/data/user_de/0/com.android.inputmethod.latin/shared_prefs"
        IME_XML="${IME_DIR}/com.android.inputmethod.latin_preferences.xml"
        mkdir -p "$IME_DIR"
        cat > "$IME_XML" <<'EOF'
<?xml version='1.0' encoding='utf-8' standalone='yes' ?>
<map>
    <boolean name="pref_show_setup_wizard_icon" value="true" />
    <string name="pref_keyboard_theme_20140509">4</string>
</map>
EOF
        chown -R "${IME_UID}:${IME_UID}" "/data/user_de/0/com.android.inputmethod.latin" 2>/dev/null || true
        chmod 771 "$IME_DIR" 2>/dev/null || true
        chmod 660 "$IME_XML" 2>/dev/null || true
        restorecon -RF "/data/user_de/0/com.android.inputmethod.latin" 2>/dev/null || true
        log_msg "Seeded LatinIMEBorag: es_419 + Material Dark (uid=${IME_UID})"
    fi

    # 3b. Fossify Notes: default black launcher icon (Grey_black alias + Prefs.xml)
    if pm path org.fossify.notes >/dev/null 2>&1; then
        pm disable org.fossify.notes/.activities.SplashActivity.Green >/dev/null 2>&1 || true
        pm enable org.fossify.notes/.activities.SplashActivity.Grey_black >/dev/null 2>&1 || true
        NOTES_UID="$(get_pkg_uid org.fossify.notes)"
        if [ -n "$NOTES_UID" ]; then
            NOTES_DIR="/data/data/org.fossify.notes/shared_prefs"
            NOTES_XML="${NOTES_DIR}/Prefs.xml"
            mkdir -p "$NOTES_DIR"
            cat > "$NOTES_XML" <<'EOF'
<?xml version='1.0' encoding='utf-8' standalone='yes' ?>
<map>
    <boolean name="is_global_theme_enabled" value="false" />
    <int name="app_icon_color" value="-16777216" />
    <int name="last_icon_color" value="-16777216" />
    <int name="last_handled_shortcut_color" value="-16777216" />
    <boolean name="is_using_modified_app_icon" value="true" />
    <boolean name="was_app_icon_customization_warning_shown" value="true" />
    <boolean name="was_orange_icon_checked" value="true" />
    <boolean name="is_using_system_theme" value="true" />
</map>
EOF
            chown -R "${NOTES_UID}:${NOTES_UID}" "/data/data/org.fossify.notes" 2>/dev/null || true
            chmod 771 "$NOTES_DIR" 2>/dev/null || true
            chmod 660 "$NOTES_XML" 2>/dev/null || true
            restorecon -RF "/data/data/org.fossify.notes" 2>/dev/null || true
            log_msg "Seeded Fossify Notes: Grey_black icon (uid=${NOTES_UID})"
        fi
    fi

    # 3c. Un-stop BoragWallpapers once after Factory Reset so ACTION_SHUTDOWN is delivered cleanly
    #     (zero wallpaper work at boot; rotation happens on clean shutdown/reboot instead).
    if pm path com.borag.wallpapers >/dev/null 2>&1; then
        am broadcast -a com.borag.wallpapers.ACTION_WAKE \
            -n com.borag.wallpapers/.RandomWallpaperReceiver \
            --include-stopped-packages --user 0 >/dev/null 2>&1 || true
        log_msg "Initialized BoragWallpapers ACTION_SHUTDOWN receiver"
    fi

    touch "$PREFS_MARKER"
fi
