package com.borag.keychain;

import java.io.BufferedReader;
import java.io.File;
import java.io.InputStreamReader;

/**
 * Lightweight root shell helper using Magisk (/debug_ramdisk/su or su).
 */
public final class RootShell {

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

    public static Result run(String cmd) {
        StringBuilder sb = new StringBuilder();
        try {
            ProcessBuilder pb = new ProcessBuilder(findSu(), "-c", cmd);
            pb.redirectErrorStream(true);
            Process p = pb.start();
            try (BufferedReader br = new BufferedReader(new InputStreamReader(p.getInputStream()))) {
                String line;
                while ((line = br.readLine()) != null) {
                    if (sb.length() > 0) sb.append('\n');
                    sb.append(line);
                }
            }
            int rc = p.waitFor();
            return new Result(rc, sb.toString());
        } catch (Exception e) {
            return new Result(-1, "Error ejecutando su: " + e.getMessage());
        }
    }
}
