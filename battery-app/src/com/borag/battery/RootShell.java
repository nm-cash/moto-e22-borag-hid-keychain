package com.borag.battery;

import java.io.BufferedReader;
import java.io.File;
import java.io.InputStreamReader;
import java.util.concurrent.TimeUnit;

public final class RootShell {

    public static final class Result {
        public final int code;
        public final String output;
        public Result(int code, String output) {
            this.code = code;
            this.output = output;
        }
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

    public static Result run(String cmd) {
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
            boolean finished = p.waitFor(6, TimeUnit.SECONDS);
            if (!finished) {
                p.destroyForcibly();
                reader.join(500);
                return new Result(-2, "timeout");
            }
            reader.join(500);
            synchronized (sb) {
                return new Result(p.exitValue(), sb.toString());
            }
        } catch (Exception e) {
            if (p != null) p.destroyForcibly();
            return new Result(-1, e.getMessage() != null ? e.getMessage() : "su error");
        }
    }
}
