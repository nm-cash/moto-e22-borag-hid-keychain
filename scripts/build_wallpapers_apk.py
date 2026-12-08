#!/usr/bin/env python3
"""
Builds BoragWallpapers.apk (com.borag.wallpapers) — a lightweight, zero-INTERNET,
Material Dark Android 12 native wallpaper gallery bundling all artworks from a folder
(e.g. '/home/student/Downloads/GW 12 Art').

Integrates directly into Android's native Wallpaper Picker (android.intent.action.SET_WALLPAPER)
with a smooth 3-column thumbnail grid, full-screen preview, and Home / Lock / Both dialog.
"""

import argparse
import os
import shutil
import subprocess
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
    android:versionCode="1"
    android:versionName="1.0">

    <uses-permission android:name="android.permission.SET_WALLPAPER" />

    <application
        android:label="GW 12 Art Wallpapers"
        android:theme="@android:style/Theme.DeviceDefault.Settings"
        android:allowBackup="false">

        <activity
            android:name=".WallpaperGalleryActivity"
            android:label="GW 12 Art"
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
                <action android:name="com.borag.wallpapers.ACTION_ROTATE" />
            </intent-filter>
        </receiver>

    </application>
</manifest>
"""

JAVA_SOURCE = r"""package com.borag.wallpapers;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.WallpaperManager;
import android.content.DialogInterface;
import android.content.SharedPreferences;
import android.content.res.AssetManager;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.DisplayMetrics;
import android.util.LruCache;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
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

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        requestWindowFeature(Window.FEATURE_NO_TITLE);
        getWindow().setStatusBarColor(0xFF121212);
        getWindow().setNavigationBarColor(0xFF121212);

        DisplayMetrics dm = getResources().getDisplayMetrics();
        int tileW = (dm.widthPixels - dp(24)) / 3;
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
        mRoot.setBackgroundColor(0xFF121212);

        LinearLayout mainCol = new LinearLayout(this);
        mainCol.setOrientation(LinearLayout.VERTICAL);

        // Header with title + boot-rotation toggle
        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setPadding(dp(16), dp(14), dp(14), dp(10));

        TextView title = new TextView(this);
        title.setText("GW 12 Art (" + mFiles.size() + ")");
        title.setTextColor(0xFFE6E1E5);
        title.setTextSize(19f);
        header.addView(title, new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        final SharedPreferences prefs = getSharedPreferences("borag_wp", MODE_PRIVATE);
        final Button rotBtn = new Button(this);
        rotBtn.setAllCaps(false);
        rotBtn.setTextSize(12f);
        rotBtn.setPadding(dp(12), dp(6), dp(12), dp(6));
        final Runnable refreshRotBtn = new Runnable() {
            @Override
            public void run() {
                boolean on = prefs.getBoolean("rotate_on_boot", true);
                rotBtn.setText(on ? "Rotar: ON" : "Rotar: OFF");
                rotBtn.setTextColor(on ? 0xFFFFFFFF : 0xFFB0B0B0);
                GradientDrawable bg = new GradientDrawable();
                bg.setColor(on ? 0xFF2E7D32 : 0xFF2B2B2B);
                bg.setCornerRadius(dp(16));
                rotBtn.setBackground(bg);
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
                        next ? "Rotación aleatoria al reiniciar: ON" : "Rotación aleatoria al reiniciar: OFF",
                        Toast.LENGTH_SHORT).show();
            }
        });
        header.addView(rotBtn, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, dp(34)));

        mainCol.addView(header, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        // 3-column grid
        GridView grid = new GridView(this);
        grid.setNumColumns(3);
        grid.setHorizontalSpacing(dp(6));
        grid.setVerticalSpacing(dp(6));
        grid.setPadding(dp(6), dp(4), dp(6), dp(16));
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
    }

    private void loadAssetList() {
        try {
            String[] list = getAssets().list("wallpapers");
            if (list != null) {
                List<String> sorted = new ArrayList<>(Arrays.asList(list));
                Collections.sort(sorted);
                // Put AOSP12-WP first if present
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
                iv.setBackgroundColor(0xFF1F1F1F);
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

        // Load crisp full-resolution wallpaper asynchronously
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

        // Bottom action bar
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER);
        bar.setPadding(dp(16), dp(14), dp(16), dp(24));
        bar.setBackgroundColor(0xAA121212);

        Button cancelBtn = makePillButton("Cancelar", 0xFF2B2B2B, 0xFFE6E1E5);
        cancelBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { closePreview(); }
        });

        Button applyBtn = makePillButton("Aplicar fondo", 0xFF2E7D32, 0xFFFFFFFF);
        applyBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { showTargetDialog(fname); }
        });

        LinearLayout.LayoutParams lp1 = new LinearLayout.LayoutParams(0, dp(46), 1f);
        lp1.rightMargin = dp(10);
        LinearLayout.LayoutParams lp2 = new LinearLayout.LayoutParams(0, dp(46), 1f);
        bar.addView(cancelBtn, lp1);
        bar.addView(applyBtn, lp2);

        FrameLayout.LayoutParams barLp = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        barLp.gravity = Gravity.BOTTOM;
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
        b.setTextSize(15f);
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(bgColor);
        bg.setCornerRadius(dp(23));
        b.setBackground(bg);
        return b;
    }

    private void showTargetDialog(final String fname) {
        String[] choices = new String[] {
                "Pantalla de inicio",
                "Pantalla de bloqueo",
                "Inicio y bloqueo"
        };
        new AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_Dialog_Alert)
                .setTitle("Establecer fondo de pantalla")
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
        Toast.makeText(this, "Aplicando fondo...", Toast.LENGTH_SHORT).show();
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
                                success ? "Fondo aplicado" : "Error al aplicar fondo",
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
import android.util.Log;

import java.io.InputStream;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

public class RandomWallpaperReceiver extends BroadcastReceiver {
    private static final String TAG = "BoragWallpapers";

    @Override
    public void onReceive(final Context context, final Intent intent) {
        final SharedPreferences prefs = context.getSharedPreferences("borag_wp", Context.MODE_PRIVATE);
        boolean force = intent != null && intent.getBooleanExtra("force", false);
        if (!force && !prefs.getBoolean("rotate_on_boot", true)) {
            Log.i(TAG, "Boot wallpaper rotation disabled by user");
            return;
        }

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
                        wm.setStream(is, null, true,
                                WallpaperManager.FLAG_SYSTEM | WallpaperManager.FLAG_LOCK);
                        prefs.edit().putString("last_wp", chosen).apply();
                        Log.i(TAG, "Rotated boot wallpaper to: " + chosen);
                    }
                } catch (Exception e) {
                    Log.e(TAG, "Failed to rotate wallpaper", e);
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
            # Full wallpaper: fit within 1080x1920 preserving aspect ratio (crisp on 720x1600 + parallax)
            full = im.copy()
            full.thumbnail((1080, 1920), Image.Resampling.LANCZOS)
            full_path = wp_dir / out_name
            full.save(full_path, "JPEG", quality=90, optimize=True)
            total_full += full_path.stat().st_size

            # Grid thumbnail: 240x396 center crop
            thumb = ImageOps.fit(im, (240, 396), method=Image.Resampling.LANCZOS)
            thumb_path = th_dir / out_name
            thumb.save(thumb_path, "JPEG", quality=80, optimize=True)
            total_thumb += thumb_path.stat().st_size

    print(
        f"[+] Prepared {len(imgs)} wallpapers: full={total_full/(1024*1024):.2f} MiB, "
        f"thumbs={total_thumb/1024:.0f} KiB"
    )
    return len(imgs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src-dir", default="/home/student/Downloads/GW 12 Art")
    ap.add_argument("--work-dir", required=True)
    ap.add_argument("--out-apk", required=True)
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

    assets_dir = work / "assets"
    prepare_assets(Path(args.src_dir), assets_dir)

    # 1. Compile Java -> .class
    classes_dir = work / "classes"
    classes_dir.mkdir()
    run([
        JDK_BIN / "javac",
        "-source", "11", "-target", "11",
        "-classpath", ANDROID_JAR,
        "-d", classes_dir,
        src_java, rcv_java,
    ])

    # 2. Dex .class -> classes.dex via d8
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

    # 3. Package manifest + assets via aapt2
    base_apk = work / "base.apk"
    run([
        BUILD_TOOLS / "aapt2", "link",
        "-o", base_apk,
        "-I", ANDROID_JAR,
        "--manifest", manifest,
        "-A", assets_dir,
        "--min-sdk-version", "31",
        "--target-sdk-version", "31",
    ])

    # 4. Inject classes.dex into APK (uncompressed or deflated; zipalign after)
    import zipfile
    merged_apk = work / "merged.apk"
    shutil.copy2(base_apk, merged_apk)
    with zipfile.ZipFile(merged_apk, "a", compression=zipfile.ZIP_STORED) as zf:
        zf.write(dex_dir / "classes.dex", "classes.dex")

    # 5. zipalign + apksigner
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
    print(f"[+] Built & verified {out_apk} ({out_apk.stat().st_size/(1024*1024):.2f} MiB)")


if __name__ == "__main__":
    main()
