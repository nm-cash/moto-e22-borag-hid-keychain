package com.borag.keychain;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.InputStreamReader;
import java.lang.reflect.Method;
import java.util.concurrent.TimeUnit;

/**
 * Dual-mode control helper:
 *  - No-root mode: triggers init via sys.borag.hid_req (SELinux borag_hid_req_prop) and reads /data/misc/borag/status.txt.
 *  - Rooted mode : falls back to Magisk su (/debug_ramdisk/su) when available.
 */
public final class RootShell {

    private static final String PROP_REQ = "sys.borag.hid_req";
    private static final String STATUS_PATH = "/data/misc/borag/status.txt";

    public static boolean hasSu() {
        String[] candidates = new String[] {
                "/debug_ramdisk/su",
                "/sbin/su",
                "/system/bin/su"
        };
        for (String c : candidates) {
            if (new File(c).canExecute()) return true;
        }
        return false;
    }

    public static String findSu() {
        String[] candidates = new String[] {
                "/debug_ramdisk/su",
                "/sbin/su",
                "/system/bin/su",
                "su"
        };
        for (String c : candidates) {
            if ("su".equals(c) || new File(c).canExecute()) return c;
        }
        return "su";
    }

    public static final class Result {
        public final int code;
        public final String output;
        public Result(int code, String output) {
            this.code = code;
            this.output = output;
        }
    }

    public static String getProp(String key) {
        try {
            Class<?> sp = Class.forName("android.os.SystemProperties");
            Method m = sp.getMethod("get", String.class, String.class);
            return (String) m.invoke(null, key, "");
        } catch (Exception e) {
            return "";
        }
    }

    public static boolean setProp(String key, String val) {
        try {
            Class<?> sp = Class.forName("android.os.SystemProperties");
            Method m = sp.getMethod("set", String.class, String.class);
            m.invoke(null, key, val);
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    /**
     * Triggers an init-backed borag_ctl action via sys.borag.hid_req without root/su.
     */
    public static Result runCtlAction(String action) {
        if (!setProp(PROP_REQ, action)) {
            return new Result(-1, "SELinux denied setting " + PROP_REQ + "=" + action);
        }
        for (int i = 0; i < 60; i++) {
            try { Thread.sleep(100); } catch (InterruptedException e) { Thread.currentThread().interrupt(); break; }
            String st = getProp(PROP_REQ);
            if ("done".equals(st)) {
                return new Result(0, readFile(STATUS_PATH));
            }
        }
        String partial = readFile(STATUS_PATH);
        return new Result(0, partial.isEmpty() ? ("Action triggered (" + action + "); tap Refresh.") : partial);
    }

    private static String readFile(String path) {
        StringBuilder sb = new StringBuilder();
        try (BufferedReader br = new BufferedReader(new InputStreamReader(new FileInputStream(path)))) {
            String line;
            while ((line = br.readLine()) != null) {
                if (sb.length() > 0) sb.append('\n');
                sb.append(line);
            }
        } catch (Exception e) {
            return "";
        }
        return sb.toString();
    }

    public static Result run(String cmd) {
        return run(cmd, 8);
    }

    public static Result run(String cmd, int timeoutSeconds) {
        final StringBuilder sb = new StringBuilder();
        Process p = null;
        try {
            ProcessBuilder pb = new ProcessBuilder(findSu(), "-c", cmd);
            pb.redirectErrorStream(true);
            p = pb.start();
            final Process proc = p;
            Thread reader = new Thread(new Runnable() {
                @Override public void run() {
                    try (BufferedReader br = new BufferedReader(new InputStreamReader(proc.getInputStream()))) {
                        String line;
                        while ((line = br.readLine()) != null) {
                            synchronized (sb) {
                                if (sb.length() > 0) sb.append('\n');
                                sb.append(line);
                            }
                        }
                    } catch (Exception ignored) {}
                }
            });
            reader.start();
            boolean finished = p.waitFor(timeoutSeconds, TimeUnit.SECONDS);
            if (!finished) {
                p.destroyForcibly();
                reader.join(500);
                synchronized (sb) {
                    if (sb.length() > 0) sb.append('\n');
                    sb.append("[timeout after ").append(timeoutSeconds).append("s: ").append(cmd).append("]");
                }
                return new Result(-2, sb.toString());
            }
            reader.join(500);
            synchronized (sb) {
                return new Result(p.exitValue(), sb.toString());
            }
        } catch (Exception e) {
            if (p != null) p.destroyForcibly();
            return new Result(-1, "su error: " + e.getMessage());
        }
    }
}
