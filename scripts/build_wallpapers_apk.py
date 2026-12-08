#!/usr/bin/env python3
"""
Builds BoragWallpapers.apk (com.borag.wallpapers) — a lightweight, zero-INTERNET,
Android 12 Material You (Dynamic Color, Day/Night) native wallpaper gallery bundling
all artworks from a folder (e.g. '/home/student/Downloads/GW 12 Art').

Integrates directly into Android's native Wallpaper Picker (android.intent.action.SET_WALLPAPER)
with a 3-column thumbnail grid, full-screen preview, Home / Lock / Both dialog,
boot-time random rotation toggle, proper adaptive icon, and bilingual EN/ES strings.
"""

import argparse
import os
import shutil
import subprocess
import zipfile
from pathlib import Path
from PIL import Image, ImageOps

JDK_BIN = Path("/home/student/Downloads/borag-aosp-latinime/tools/jdk-17/bin")
SDK_ROOT = Path("/home/student/Downloads/borag-aosp-latinime/android-sdk")
ANDROID_JAR = SDK_ROOT / "platforms/android-32/android.jar"
BUILD_TOOLS = SDK_ROOT / "build-tools/34.0.0"
APKTOOLS = Path("/home/student/Downloads/moto-e20-hid-kernel/super-work/apktools")


MANIFEST_XML = """<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="com.borag.wallpapers"
    android:versionCode="3"
    android:versionName="2.1">

    <uses-permission android:name="android.permission.SET_WALLPAPER" />

    <application
        android:label="@string/app_name"
        android:icon="@mipmap/ic_launcher"
        android:roundIcon="@mipmap/ic_launcher_round"
        android:theme="@android:style/Theme.DeviceDefault.DayNight"
        android:allowBackup="false">

        <activity
            android:name=".WallpaperGalleryActivity"
            android:label="@string/gallery_label"
            android:exported="true"
            android:screenOrientation="portrait">
            <intent-filter>
                <action android:name="android.intent.action.SET_WALLPAPER" />
                <category android:name="android.intent.category.DEFAULT" />
            </intent-filter>
        </activity>

        <receiver
            android:name=".RandomWallpaperReceiver"
            android:exported="true">
            <intent-filter>
                <action android:name="android.intent.action.ACTION_SHUTDOWN" />
                <action android:name="android.intent.action.QUICKBOOT_POWEROFF" />
                <action android:name="com.borag.wallpapers.ACTION_ROTATE" />
                <action android:name="com.borag.wallpapers.ACTION_WAKE" />
            </intent-filter>
        </receiver>

    </application>
</manifest>
"""

ADAPTIVE_ICON_XML = """<?xml version="1.0" encoding="utf-8"?>
<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@drawable/ic_launcher_bg" />
    <foreground android:drawable="@drawable/ic_launcher_fg" />
</adaptive-icon>
"""

IC_LAUNCHER_BG_XML = """<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="108dp"
    android:height="108dp"
    android:viewportWidth="108"
    android:viewportHeight="108">
    <path
        android:fillColor="@android:color/system_neutral1_900"
        android:pathData="M0,0h108v108h-108z" />
</vector>
"""

IC_LAUNCHER_FG_XML = """<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="108dp"
    android:height="108dp"
    android:viewportWidth="108"
    android:viewportHeight="108">
    <path
        android:fillColor="@android:color/system_accent1_800"
        android:pathData="M54,26a28,28 0 1,0 0,56a28,28 0 1,0 0,-56z" />
    <path
        android:fillColor="@android:color/system_accent1_100"
        android:pathData="M37,65 L49,49 L57,59 L63,52 L71,65 Z" />
    <path
        android:fillColor="@android:color/system_accent1_100"
        android:pathData="M62,40a4,4 0 1,0 0,8a4,4 0 1,0 0,-8z" />
</vector>
"""

COLORS_LIGHT_XML = """<?xml version="1.0" encoding="utf-8"?>
<resources>
    <color name="md_background">@android:color/system_neutral1_10</color>
    <color name="md_surface_container">@android:color/system_neutral1_50</color>
    <color name="md_surface_container_high">@android:color/system_neutral1_100</color>
    <color name="md_on_surface">@android:color/system_neutral1_900</color>
    <color name="md_on_surface_variant">@android:color/system_neutral2_700</color>
    <color name="md_primary">@android:color/system_accent1_600</color>
    <color name="md_on_primary">@android:color/system_neutral1_0</color>
    <color name="md_primary_container">@android:color/system_accent1_100</color>
    <color name="md_on_primary_container">@android:color/system_accent1_900</color>
    <color name="md_secondary_container">@android:color/system_accent2_100</color>
    <color name="md_on_secondary_container">@android:color/system_accent2_900</color>
    <color name="md_ripple">#22000000</color>
</resources>
"""

COLORS_DARK_XML = """<?xml version="1.0" encoding="utf-8"?>
<resources>
    <color name="md_background">@android:color/system_neutral1_900</color>
    <color name="md_surface_container">@android:color/system_neutral1_800</color>
    <color name="md_surface_container_high">@android:color/system_neutral2_800</color>
    <color name="md_on_surface">@android:color/system_neutral1_50</color>
    <color name="md_on_surface_variant">@android:color/system_neutral2_200</color>
    <color name="md_primary">@android:color/system_accent1_200</color>
    <color name="md_on_primary">@android:color/system_accent1_900</color>
    <color name="md_primary_container">@android:color/system_accent1_700</color>
    <color name="md_on_primary_container">@android:color/system_accent1_100</color>
    <color name="md_secondary_container">@android:color/system_accent2_700</color>
    <color name="md_on_secondary_container">@android:color/system_accent2_100</color>
    <color name="md_ripple">#33FFFFFF</color>
</resources>
"""

STRINGS_EN_XML = """<?xml version="1.0" encoding="utf-8"?>
<resources>
    <string name="app_name">Art by Google Pixel</string>
    <string name="gallery_label">Art by Google Pixel</string>
    <string name="header_title">Art by Google Pixel (%1$d)</string>
    <string name="rotate_on">Rotate: ON</string>
    <string name="rotate_off">Rotate: OFF</string>
    <string name="toast_rotate_on">Wallpaper rotation on reboot/shutdown: ON</string>
    <string name="toast_rotate_off">Wallpaper rotation on reboot/shutdown: OFF</string>
    <string name="btn_cancel">Cancel</string>
    <string name="btn_apply">Set wallpaper</string>
    <string name="dialog_title">Set wallpaper</string>
    <string name="choice_home">Home screen</string>
    <string name="choice_lock">Lock screen</string>
    <string name="choice_both">Home and lock screens</string>
    <string name="toast_applying">Applying wallpaper…</string>
    <string name="toast_applied">Wallpaper applied</string>
    <string name="toast_failed">Failed to apply wallpaper</string>
</resources>
"""

STRINGS_ES_XML = """<?xml version="1.0" encoding="utf-8"?>
<resources>
    <string name="app_name">Arte de Google Pixel</string>
    <string name="gallery_label">Arte de Google Pixel</string>
    <string name="header_title">Arte de Google Pixel (%1$d)</string>
    <string name="rotate_on">Rotar: ON</string>
    <string name="rotate_off">Rotar: OFF</string>
    <string name="toast_rotate_on">Rotación al reiniciar/apagar: ON</string>
    <string name="toast_rotate_off">Rotación al reiniciar/apagar: OFF</string>
    <string name="btn_cancel">Cancelar</string>
    <string name="btn_apply">Aplicar fondo</string>
    <string name="dialog_title">Establecer fondo de pantalla</string>
    <string name="choice_home">Pantalla de inicio</string>
    <string name="choice_lock">Pantalla de bloqueo</string>
    <string name="choice_both">Inicio y bloqueo</string>
    <string name="toast_applying">Aplicando fondo…</string>
    <string name="toast_applied">Fondo aplicado</string>
    <string name="toast_failed">Error al aplicar fondo</string>
</resources>
"""

JAVA_SOURCE = r"""package com.borag.wallpapers;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.WallpaperManager;
import android.content.DialogInterface;
import android.content.SharedPreferences;
import android.content.res.ColorStateList;
import android.content.res.Configuration;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Outline;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.DisplayMetrics;
import android.util.LruCache;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.ViewOutlineProvider;
import android.view.Window;
import android.view.WindowInsetsController;
import android.widget.AdapterView;
import android.widget.BaseAdapter;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.GridView;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import java.io.InputStream;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public class WallpaperGalleryActivity extends Activity {

    private final List<String> mFiles = new ArrayList<>();
    private final ExecutorService mExec = Executors.newFixedThreadPool(4);
    private final Handler mMain = new Handler(Looper.getMainLooper());
    private LruCache<String, Bitmap> mThumbCache;
    private FrameLayout mRoot;
    private FrameLayout mPreviewOverlay;
    private int mTileHeightPx;

    private int cBg, cSurface, cSurfaceHigh, cOnSurface, cOnSurfaceVariant;
    private int cPrimary, cOnPrimary, cPrimaryContainer, cOnPrimaryContainer;
    private int cSecondaryContainer, cOnSecondaryContainer, cRipple;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        requestWindowFeature(Window.FEATURE_NO_TITLE);

        cBg = getColor(R.color.md_background);
        cSurface = getColor(R.color.md_surface_container);
        cSurfaceHigh = getColor(R.color.md_surface_container_high);
        cOnSurface = getColor(R.color.md_on_surface);
        cOnSurfaceVariant = getColor(R.color.md_on_surface_variant);
        cPrimary = getColor(R.color.md_primary);
        cOnPrimary = getColor(R.color.md_on_primary);
        cPrimaryContainer = getColor(R.color.md_primary_container);
        cOnPrimaryContainer = getColor(R.color.md_on_primary_container);
        cSecondaryContainer = getColor(R.color.md_secondary_container);
        cOnSecondaryContainer = getColor(R.color.md_on_secondary_container);
        cRipple = getColor(R.color.md_ripple);

        getWindow().setStatusBarColor(cBg);
        getWindow().setNavigationBarColor(cBg);

        DisplayMetrics dm = getResources().getDisplayMetrics();
        int tileW = (dm.widthPixels - dp(32)) / 3;
        mTileHeightPx = (int) (tileW * 1.65f);

        int maxKb = (int) (Runtime.getRuntime().maxMemory() / 1024L);
        mThumbCache = new LruCache<String, Bitmap>(Math.max(4096, maxKb / 6)) {
            @Override
            protected int sizeOf(String key, Bitmap bmp) {
                return bmp.getByteCount() / 1024;
            }
        };

        loadAssetList();

        mRoot = new FrameLayout(this);
        mRoot.setBackgroundColor(cBg);

        LinearLayout mainCol = new LinearLayout(this);
        mainCol.setOrientation(LinearLayout.VERTICAL);

        // Material You Header with title + reboot/shutdown rotation tonal pill toggle
        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setPadding(dp(18), dp(16), dp(16), dp(12));

        TextView title = new TextView(this);
        title.setText(getString(R.string.header_title, mFiles.size()));
        title.setTextColor(cOnSurface);
        title.setTextSize(17.5f);
        title.setSingleLine(true);
        title.setEllipsize(android.text.TextUtils.TruncateAt.END);
        title.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        LinearLayout.LayoutParams tLp = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        tLp.rightMargin = dp(8);
        header.addView(title, tLp);

        final SharedPreferences prefs = getSharedPreferences("borag_wp", MODE_PRIVATE);
        final Button rotBtn = new Button(this);
        rotBtn.setAllCaps(false);
        rotBtn.setStateListAnimator(null);
        rotBtn.setTextSize(12.5f);
        rotBtn.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        rotBtn.setPadding(dp(14), dp(6), dp(14), dp(6));
        final Runnable refreshRotBtn = new Runnable() {
            @Override
            public void run() {
                boolean on = prefs.getBoolean("rotate_on_boot", true);
                rotBtn.setText(on ? R.string.rotate_on : R.string.rotate_off);
                rotBtn.setTextColor(on ? cOnPrimaryContainer : cOnSurfaceVariant);
                rotBtn.setBackground(pillBg(on ? cPrimaryContainer : cSurfaceHigh, dp(18)));
            }
        };
        refreshRotBtn.run();
        rotBtn.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                boolean next = !prefs.getBoolean("rotate_on_boot", true);
                prefs.edit().putBoolean("rotate_on_boot", next).apply();
                refreshRotBtn.run();
                Toast.makeText(WallpaperGalleryActivity.this,
                        next ? R.string.toast_rotate_on : R.string.toast_rotate_off,
                        Toast.LENGTH_SHORT).show();
            }
        });
        header.addView(rotBtn, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, dp(36)));

        mainCol.addView(header, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        // 3-column grid with rounded Material You thumbnails
        GridView grid = new GridView(this);
        grid.setNumColumns(3);
        grid.setHorizontalSpacing(dp(8));
        grid.setVerticalSpacing(dp(8));
        grid.setPadding(dp(12), dp(4), dp(12), dp(20));
        grid.setClipToPadding(false);
        grid.setStretchMode(GridView.STRETCH_COLUMN_WIDTH);
        grid.setAdapter(new ThumbAdapter());
        grid.setOnItemClickListener(new AdapterView.OnItemClickListener() {
            @Override
            public void onItemClick(AdapterView<?> parent, View view, int pos, long id) {
                openPreview(mFiles.get(pos));
            }
        });
        mainCol.addView(grid, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        mRoot.addView(mainCol, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        setContentView(mRoot);

        boolean isNight = (getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK)
                == Configuration.UI_MODE_NIGHT_YES;
        WindowInsetsController wic = getWindow().getDecorView().getWindowInsetsController();
        if (wic != null) {
            int lightFlags = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS
                    | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
            wic.setSystemBarsAppearance(isNight ? 0 : lightFlags, lightFlags);
        }
    }

    private void loadAssetList() {
        try {
            String[] list = getAssets().list("wallpapers");
            if (list != null) {
                List<String> sorted = new ArrayList<>(Arrays.asList(list));
                Collections.sort(sorted);
                for (int i = 0; i < sorted.size(); i++) {
                    if (sorted.get(i).startsWith("000_aosp12")) {
                        String first = sorted.remove(i);
                        sorted.add(0, first);
                        break;
                    }
                }
                mFiles.addAll(sorted);
            }
        } catch (Exception ignored) {
        }
    }

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    private RippleDrawable pillBg(int color, int radiusPx) {
        GradientDrawable content = new GradientDrawable();
        content.setColor(color);
        content.setCornerRadius(radiusPx);
        GradientDrawable mask = new GradientDrawable();
        mask.setColor(0xFFFFFFFF);
        mask.setCornerRadius(radiusPx);
        return new RippleDrawable(ColorStateList.valueOf(cRipple), content, mask);
    }

    private class ThumbAdapter extends BaseAdapter {
        @Override public int getCount() { return mFiles.size(); }
        @Override public Object getItem(int pos) { return mFiles.get(pos); }
        @Override public long getItemId(int pos) { return pos; }

        @Override
        public View getView(int pos, View convertView, ViewGroup parent) {
            ImageView iv;
            if (convertView instanceof ImageView) {
                iv = (ImageView) convertView;
            } else {
                iv = new ImageView(WallpaperGalleryActivity.this);
                iv.setScaleType(ImageView.ScaleType.CENTER_CROP);
                iv.setLayoutParams(new GridView.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT, mTileHeightPx));
                iv.setBackgroundColor(cSurface);
                final int r = dp(16);
                iv.setOutlineProvider(new ViewOutlineProvider() {
                    @Override
                    public void getOutline(View view, Outline outline) {
                        outline.setRoundRect(0, 0, view.getWidth(), view.getHeight(), r);
                    }
                });
                iv.setClipToOutline(true);
            }
            final String fname = mFiles.get(pos);
            iv.setTag(fname);
            Bitmap cached = mThumbCache.get(fname);
            if (cached != null) {
                iv.setImageBitmap(cached);
            } else {
                iv.setImageBitmap(null);
                mExec.execute(new Runnable() {
                    @Override
                    public void run() {
                        Bitmap bmp = decodeAsset("thumbs/" + fname);
                        if (bmp != null) {
                            mThumbCache.put(fname, bmp);
                            mMain.post(new Runnable() {
                                @Override
                                public void run() {
                                    if (fname.equals(iv.getTag())) {
                                        iv.setImageBitmap(bmp);
                                    }
                                }
                            });
                        }
                    }
                });
            }
            return iv;
        }
    }

    private Bitmap decodeAsset(String path) {
        try (InputStream is = getAssets().open(path)) {
            return BitmapFactory.decodeStream(is);
        } catch (Exception e) {
            return null;
        }
    }

    private void openPreview(final String fname) {
        closePreview();

        final FrameLayout overlay = new FrameLayout(this);
        overlay.setBackgroundColor(0xFF000000);
        overlay.setClickable(true);

        final ImageView fullIv = new ImageView(this);
        fullIv.setScaleType(ImageView.ScaleType.CENTER_CROP);
        Bitmap thumb = mThumbCache.get(fname);
        if (thumb != null) fullIv.setImageBitmap(thumb);
        overlay.addView(fullIv, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        mExec.execute(new Runnable() {
            @Override
            public void run() {
                final Bitmap full = decodeAsset("wallpapers/" + fname);
                if (full != null) {
                    mMain.post(new Runnable() {
                        @Override
                        public void run() {
                            if (mPreviewOverlay == overlay) {
                                fullIv.setImageBitmap(full);
                            }
                        }
                    });
                }
            }
        });

        // Floating Material You bottom pill bar
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER);
        bar.setPadding(dp(14), dp(12), dp(14), dp(12));
        GradientDrawable barBg = new GradientDrawable();
        barBg.setColor((cSurface & 0x00FFFFFF) | 0xDD000000);
        barBg.setCornerRadius(dp(28));
        bar.setBackground(barBg);

        Button cancelBtn = makePillButton(getString(R.string.btn_cancel), cSecondaryContainer, cOnSecondaryContainer);
        cancelBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { closePreview(); }
        });

        Button applyBtn = makePillButton(getString(R.string.btn_apply), cPrimary, cOnPrimary);
        applyBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { showTargetDialog(fname); }
        });

        LinearLayout.LayoutParams lp1 = new LinearLayout.LayoutParams(0, dp(48), 1f);
        lp1.rightMargin = dp(10);
        LinearLayout.LayoutParams lp2 = new LinearLayout.LayoutParams(0, dp(48), 1f);
        bar.addView(cancelBtn, lp1);
        bar.addView(applyBtn, lp2);

        FrameLayout.LayoutParams barLp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        barLp.gravity = Gravity.BOTTOM;
        barLp.setMargins(dp(16), 0, dp(16), dp(24));
        overlay.addView(bar, barLp);

        mPreviewOverlay = overlay;
        mRoot.addView(overlay, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    }

    private Button makePillButton(String text, int bgColor, int fgColor) {
        Button b = new Button(this);
        b.setText(text);
        b.setTextColor(fgColor);
        b.setAllCaps(false);
        b.setStateListAnimator(null);
        b.setTextSize(14.5f);
        b.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        b.setBackground(pillBg(bgColor, dp(24)));
        return b;
    }

    private void showTargetDialog(final String fname) {
        String[] choices = new String[] {
                getString(R.string.choice_home),
                getString(R.string.choice_lock),
                getString(R.string.choice_both)
        };
        new AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_Dialog_Alert)
                .setTitle(R.string.dialog_title)
                .setItems(choices, new DialogInterface.OnClickListener() {
                    @Override
                    public void onClick(DialogInterface dialog, int which) {
                        int flags = WallpaperManager.FLAG_SYSTEM | WallpaperManager.FLAG_LOCK;
                        if (which == 0) flags = WallpaperManager.FLAG_SYSTEM;
                        else if (which == 1) flags = WallpaperManager.FLAG_LOCK;
                        applyWallpaper(fname, flags);
                    }
                })
                .show();
    }

    private void applyWallpaper(final String fname, final int flags) {
        Toast.makeText(this, R.string.toast_applying, Toast.LENGTH_SHORT).show();
        mExec.execute(new Runnable() {
            @Override
            public void run() {
                boolean ok = false;
                try (InputStream is = getAssets().open("wallpapers/" + fname)) {
                    WallpaperManager wm = WallpaperManager.getInstance(WallpaperGalleryActivity.this);
                    wm.setStream(is, null, true, flags);
                    getSharedPreferences("borag_wp", MODE_PRIVATE).edit().putString("last_wp", fname).apply();
                    ok = true;
                } catch (Exception ignored) {
                }
                final boolean success = ok;
                mMain.post(new Runnable() {
                    @Override
                    public void run() {
                        Toast.makeText(WallpaperGalleryActivity.this,
                                success ? R.string.toast_applied : R.string.toast_failed,
                                Toast.LENGTH_SHORT).show();
                        if (success) {
                            closePreview();
                            finish();
                        }
                    }
                });
            }
        });
    }

    private void closePreview() {
        if (mPreviewOverlay != null) {
            mRoot.removeView(mPreviewOverlay);
            mPreviewOverlay = null;
        }
    }

    @Override
    public void onBackPressed() {
        if (mPreviewOverlay != null) {
            closePreview();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        mExec.shutdownNow();
    }
}
"""

RECEIVER_SOURCE = r"""package com.borag.wallpapers;

import android.app.WallpaperManager;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.SystemClock;
import android.util.Log;

import java.io.InputStream;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

public class RandomWallpaperReceiver extends BroadcastReceiver {
    private static final String TAG = "BoragWallpapers";
    private static final String ACTION_WAKE = "com.borag.wallpapers.ACTION_WAKE";
    private static long sLastRotateElapsedMs = 0L;

    @Override
    public void onReceive(final Context context, final Intent intent) {
        final String action = intent != null ? intent.getAction() : null;
        if (ACTION_WAKE.equals(action)) {
            Log.i(TAG, "Initialized wallpaper rotation receiver (un-stopped)");
            return;
        }

        final SharedPreferences prefs = context.getSharedPreferences("borag_wp", Context.MODE_PRIVATE);
        boolean force = intent != null && intent.getBooleanExtra("force", false);
        if (!force && !prefs.getBoolean("rotate_on_boot", true)) {
            Log.i(TAG, "Shutdown/reboot wallpaper rotation disabled by user");
            return;
        }

        final long now = SystemClock.elapsedRealtime();
        if (!force && sLastRotateElapsedMs > 0L && (now - sLastRotateElapsedMs) < 15000L) {
            Log.i(TAG, "Skipping duplicate shutdown rotation within 15s (" + action + ")");
            return;
        }
        sLastRotateElapsedMs = now;

        final boolean isShutdown = Intent.ACTION_SHUTDOWN.equals(action)
                || "android.intent.action.QUICKBOOT_POWEROFF".equals(action);

        final PendingResult pr = goAsync();
        new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    String[] list = context.getAssets().list("wallpapers");
                    if (list == null || list.length == 0) return;
                    String last = prefs.getString("last_wp", "000_aosp12_wp.jpg");
                    List<String> pool = new ArrayList<>();
                    for (String name : list) {
                        if (!name.equals(last) || list.length == 1) {
                            pool.add(name);
                        }
                    }
                    if (pool.isEmpty()) pool.addAll(Arrays.asList(list));

                    String chosen = pool.get(new SecureRandom().nextInt(pool.size()));
                    try (InputStream is = context.getAssets().open("wallpapers/" + chosen)) {
                        WallpaperManager wm = WallpaperManager.getInstance(context);
                        // allowBackup=false avoids unnecessary BackupManager IPC during shutdown
                        wm.setStream(is, null, false,
                                WallpaperManager.FLAG_SYSTEM | WallpaperManager.FLAG_LOCK);
                        prefs.edit().putString("last_wp", chosen).commit();
                        Log.i(TAG, "Pre-rotated wallpaper on " + action + " to: " + chosen);
                        if (isShutdown) {
                            // Brief grace window so ThemeOverlayController persists Monet palette before unmount
                            try { Thread.sleep(350L); } catch (InterruptedException ignored) {}
                        }
                    }
                } catch (Exception e) {
                    Log.e(TAG, "Failed to rotate wallpaper on " + action, e);
                } finally {
                    pr.finish();
                }
            }
        }).start();
    }
}
"""


def run(cmd, env=None):
    res = subprocess.run([str(c) for c in cmd], env=env, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Failed: {' '.join(str(c) for c in cmd)}\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}")
    return res.stdout


def prepare_assets(src_dir: Path, assets_dir: Path):
    wp_dir = assets_dir / "wallpapers"
    th_dir = assets_dir / "thumbs"
    wp_dir.mkdir(parents=True, exist_ok=True)
    th_dir.mkdir(parents=True, exist_ok=True)

    imgs = sorted(
        [p for p in src_dir.iterdir() if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")]
    )
    assert imgs, f"No images found in {src_dir}"

    total_full = 0
    total_thumb = 0
    for idx, src in enumerate(imgs, start=1):
        if src.stem.lower() == "aosp12-wp":
            out_name = "000_aosp12_wp.jpg"
        else:
            clean = "".join(c if c.isalnum() else "_" for c in src.stem.lower()).strip("_")
            out_name = f"{idx:03d}_{clean}.jpg"

        with Image.open(src) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            full = im.copy()
            full.thumbnail((1080, 1920), Image.Resampling.LANCZOS)
            full_path = wp_dir / out_name
            full.save(full_path, "JPEG", quality=90, optimize=True)
            total_full += full_path.stat().st_size

            thumb = ImageOps.fit(im, (240, 396), method=Image.Resampling.LANCZOS)
            thumb_path = th_dir / out_name
            thumb.save(thumb_path, "JPEG", quality=80, optimize=True)
            total_thumb += thumb_path.stat().st_size

    print(
        f"[+] Prepared {len(imgs)} wallpapers: full={total_full/(1024*1024):.2f} MiB, "
        f"thumbs={total_thumb/1024:.0f} KiB"
    )
    return len(imgs)


def write_resources(res_dir: Path):
    files = {
        "mipmap-anydpi-v26/ic_launcher.xml": ADAPTIVE_ICON_XML,
        "mipmap-anydpi-v26/ic_launcher_round.xml": ADAPTIVE_ICON_XML,
        "drawable/ic_launcher_bg.xml": IC_LAUNCHER_BG_XML,
        "drawable/ic_launcher_fg.xml": IC_LAUNCHER_FG_XML,
        "values/colors.xml": COLORS_LIGHT_XML,
        "values-night/colors.xml": COLORS_DARK_XML,
        "values/strings.xml": STRINGS_EN_XML,
        "values-es/strings.xml": STRINGS_ES_XML,
    }
    for rel, content in files.items():
        p = res_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src-dir", default="/home/student/Downloads/GW 12 Art")
    ap.add_argument("--work-dir", default="/home/student/Downloads/motorola-borag-unlocking/work/wallpapers-build")
    ap.add_argument("--out-apk", default="/home/student/Downloads/motorola-borag-unlocking/work/BoragWallpapers.apk")
    args = ap.parse_args()

    work = Path(args.work_dir)
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)

    src_java = work / "src/com/borag/wallpapers/WallpaperGalleryActivity.java"
    src_java.parent.mkdir(parents=True)
    src_java.write_text(JAVA_SOURCE, encoding="utf-8")

    rcv_java = work / "src/com/borag/wallpapers/RandomWallpaperReceiver.java"
    rcv_java.write_text(RECEIVER_SOURCE, encoding="utf-8")

    manifest = work / "AndroidManifest.xml"
    manifest.write_text(MANIFEST_XML, encoding="utf-8")

    res_dir = work / "res"
    write_resources(res_dir)

    assets_dir = work / "assets"
    prepare_assets(Path(args.src_dir), assets_dir)

    # 1. Compile resources & link manifest + assets + generate R.java via aapt2
    res_zip = work / "res.zip"
    run([BUILD_TOOLS / "aapt2", "compile", "--dir", res_dir, "-o", res_zip])

    gen_dir = work / "gen"
    gen_dir.mkdir()
    base_apk = work / "base.apk"
    run([
        BUILD_TOOLS / "aapt2", "link",
        "-o", base_apk,
        "-I", ANDROID_JAR,
        "--manifest", manifest,
        "-A", assets_dir,
        "--java", gen_dir,
        "--min-sdk-version", "31",
        "--target-sdk-version", "31",
        res_zip,
    ])

    # 2. Compile Java + R.java -> .class
    classes_dir = work / "classes"
    classes_dir.mkdir()
    java_files = [src_java, rcv_java] + sorted(gen_dir.rglob("*.java"))
    run([
        JDK_BIN / "javac",
        "-source", "11", "-target", "11",
        "-classpath", ANDROID_JAR,
        "-d", classes_dir,
        *java_files,
    ])

    # 3. Dex .class -> classes.dex via d8
    dex_dir = work / "dex"
    dex_dir.mkdir()
    class_files = sorted(classes_dir.rglob("*.class"))
    env = os.environ.copy()
    env["JAVA_HOME"] = str(JDK_BIN.parent)
    env["PATH"] = f"{JDK_BIN}:{env['PATH']}"
    run([
        BUILD_TOOLS / "d8",
        "--min-api", "31",
        "--lib", ANDROID_JAR,
        "--output", dex_dir,
        *class_files,
    ], env=env)

    # 4. Inject classes.dex + zipalign + apksigner
    merged_apk = work / "merged.apk"
    shutil.copy2(base_apk, merged_apk)
    with zipfile.ZipFile(merged_apk, "a", compression=zipfile.ZIP_STORED) as zf:
        zf.write(dex_dir / "classes.dex", "classes.dex")

    aligned_apk = work / "aligned.apk"
    run([BUILD_TOOLS / "zipalign", "-f", "-p", "4", merged_apk, aligned_apk])

    out_apk = Path(args.out_apk)
    out_apk.parent.mkdir(parents=True, exist_ok=True)
    run([
        JDK_BIN / "java", "-jar", APKTOOLS / "usr/share/java/apksigner-35.0.2.jar",
        "sign",
        "--key", APKTOOLS / "apk-sign.pk8",
        "--cert", APKTOOLS / "apk-sign.crt",
        "--out", out_apk,
        aligned_apk,
    ])
    run([JDK_BIN / "java", "-jar", APKTOOLS / "usr/share/java/apksigner-35.0.2.jar", "verify", out_apk])

    perms = run([BUILD_TOOLS / "aapt2", "dump", "permissions", out_apk])
    assert "INTERNET" not in perms, f"Unexpected INTERNET permission in BoragWallpapers.apk!\n{perms}"
    print(f"[+] Built & verified {out_apk} ({out_apk.stat().st_size/(1024*1024):.2f} MiB) — ZERO INTERNET confirmed.")


if __name__ == "__main__":
    main()
