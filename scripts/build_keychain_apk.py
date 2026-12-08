#!/usr/bin/env python3
"""
Builds BoragKeychain.apk (com.borag.keychain) from keychain-app/ using JDK 17 + Android SDK 32 + Build-Tools 34.
Verifies APK signature and confirms ZERO android.permission.INTERNET declaration.
"""

import argparse
import os
import shutil
import subprocess
import zipfile
from pathlib import Path

JDK_BIN = Path("/home/student/Downloads/borag-aosp-latinime/tools/jdk-17/bin")
SDK_ROOT = Path("/home/student/Downloads/borag-aosp-latinime/android-sdk")
ANDROID_JAR = SDK_ROOT / "platforms/android-32/android.jar"
BUILD_TOOLS = SDK_ROOT / "build-tools/34.0.0"
APKTOOLS = Path("/home/student/Downloads/moto-e20-hid-kernel/super-work/apktools")


def run(cmd, env=None):
    res = subprocess.run([str(c) for c in cmd], env=env, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Failed: {' '.join(str(c) for c in cmd)}\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}")
    return res.stdout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src-dir", default="/home/student/Downloads/motorola-borag-unlocking/keychain-app")
    ap.add_argument("--work-dir", default="/home/student/Downloads/motorola-borag-unlocking/work/keychain-build")
    ap.add_argument("--out-apk", default="/home/student/Downloads/motorola-borag-unlocking/work/BoragKeychain.apk")
    args = ap.parse_args()

    src_dir = Path(args.src_dir)
    work = Path(args.work_dir)
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)

    # 1. Compile resources + generate R.java via aapt2
    res_zip = work / "res.zip"
    run([BUILD_TOOLS / "aapt2", "compile", "--dir", src_dir / "res", "-o", res_zip])

    gen_dir = work / "gen"
    gen_dir.mkdir()
    base_apk = work / "base.apk"
    run([
        BUILD_TOOLS / "aapt2", "link",
        "-o", base_apk,
        "-I", ANDROID_JAR,
        "--manifest", src_dir / "AndroidManifest.xml",
        "--java", gen_dir,
        "--min-sdk-version", "31",
        "--target-sdk-version", "31",
        res_zip,
    ])

    # 2. Compile Java sources + generated R.java
    classes_dir = work / "classes"
    classes_dir.mkdir()
    java_files = sorted((src_dir / "src").rglob("*.java")) + sorted(gen_dir.rglob("*.java"))
    run([
        JDK_BIN / "javac",
        "-source", "11", "-target", "11",
        "-classpath", ANDROID_JAR,
        "-d", classes_dir,
        *java_files,
    ])

    # 3. Dex via d8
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

    # 4. Merge classes.dex + zipalign + sign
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

    # 5. Security assertion: ZERO INTERNET permission
    perms = run([BUILD_TOOLS / "aapt2", "dump", "permissions", out_apk])
    assert "INTERNET" not in perms, f"Unexpected INTERNET permission in BoragKeychain.apk!\n{perms}"
    print(f"[+] Built & verified {out_apk} ({out_apk.stat().st_size:,} bytes) — ZERO INTERNET permission confirmed.")


if __name__ == "__main__":
    main()
