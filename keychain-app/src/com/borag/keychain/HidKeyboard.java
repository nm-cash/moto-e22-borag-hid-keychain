package com.borag.keychain;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.util.Arrays;

/**
 * Pure Java USB HID 1.11 Boot Keyboard scancode injector over /dev/hidg*.
 * Supports ES-LATAM, ES-ES, and US layouts with real modifier sequencing and dead-key handling.
 */
public final class HidKeyboard {

    public static final int LAYOUT_LATAM = 0;
    public static final int LAYOUT_ES    = 1;
    public static final int LAYOUT_US    = 2;

    public static final byte MOD_NONE   = 0x00;
    public static final byte MOD_LCTRL  = 0x01;
    public static final byte MOD_LSHIFT = 0x02;
    public static final byte MOD_LALT   = 0x04;
    public static final byte MOD_RALT   = 0x40; // AltGr

    public static final byte KEY_ENTER     = 0x28;
    public static final byte KEY_ESC       = 0x29;
    public static final byte KEY_BACKSPACE = 0x2A;
    public static final byte KEY_TAB       = 0x2B;
    public static final byte KEY_SPACE     = 0x2C;

    private static final class KeyStroke {
        byte deadMod;
        byte deadCode;
        byte mod;
        byte code;
        boolean flushDeadWithSpace;
    }

    public static File findHidDevice() {
        // Direct stat only (never list /dev directory, which triggers SELinux avc denied on untrusted_app)
        File f0 = new File("/dev/hidg0");
        if (f0.exists()) return f0;
        File f1 = new File("/dev/hidg1");
        if (f1.exists()) return f1;
        return null;
    }

    public static boolean isHidReady() {
        return findHidDevice() != null;
    }

    /**
     * Opens a root-privileged stdin pipe to /dev/hidg* (executes in u:r:magisk:s0 under SELinux Enforcing).
     * Keystrokes stream as raw 8-byte binary frames over stdin — never exposed in argv, ps, or Magisk logs.
     */
    public static final class NoDeviceException extends IOException {
        public NoDeviceException() { super("/dev/hidg* not found"); }
    }

    public static final class WriteFailedException extends IOException {
        public final int exitCode;
        public WriteFailedException(int exitCode) {
            super("HID write failed (exit " + exitCode + ")");
            this.exitCode = exitCode;
        }
    }

    private static final class HidSink implements AutoCloseable {
        final OutputStream os;
        final Process proc; // null when using direct no-root FileOutputStream

        HidSink(OutputStream os, Process proc) {
            this.os = os;
            this.proc = proc;
        }

        @Override
        public void close() throws IOException {
            try {
                if (os != null) {
                    os.flush();
                    os.close();
                }
            } finally {
                if (proc != null) {
                    try {
                        int rc = proc.waitFor();
                        if (rc != 0) {
                            throw new WriteFailedException(rc);
                        }
                    } catch (InterruptedException e) {
                        Thread.currentThread().interrupt();
                        proc.destroy();
                    }
                }
            }
        }

        void abort() {
            try { if (os != null) os.close(); } catch (Exception ignored) {}
            if (proc != null) proc.destroy();
        }
    }

    /**
     * Opens /dev/hidg* directly via FileOutputStream when permitted by SELinux (no-root Air-Gap build),
     * or falls back to a root stdin pipe (su -c "cat > /dev/hidg*") on rooted builds.
     */
    private static HidSink openHidSink() throws IOException {
        File dev = findHidDevice();
        if (dev == null) {
            throw new NoDeviceException();
        }
        try {
            return new HidSink(new FileOutputStream(dev), null);
        } catch (IOException | SecurityException directErr) {
            if (!RootShell.hasSu()) {
                throw directErr;
            }
            ProcessBuilder pb = new ProcessBuilder(RootShell.findSu(), "-c", "cat > " + dev.getAbsolutePath());
            pb.redirectErrorStream(true);
            Process p = pb.start();
            return new HidSink(p.getOutputStream(), p);
        }
    }

    private static void sleepMs(long ms) {
        try {
            Thread.sleep(ms);
        } catch (InterruptedException ignored) {
            Thread.currentThread().interrupt();
        }
    }

    private static void sendReport(OutputStream os, byte[] report) throws IOException {
        os.write(report);
        os.flush();
    }

    private static void sendKey(OutputStream os, byte mod, byte code, long delayMs) throws IOException {
        if (delayMs < 5) delayMs = 5;
        if (delayMs > 200) delayMs = 200;
        long modD = Math.max(5L, delayMs / 2L);

        byte[] modOnly = new byte[] { mod, 0, 0, 0, 0, 0, 0, 0 };
        byte[] down    = new byte[] { mod, 0, code, 0, 0, 0, 0, 0 };
        byte[] up      = new byte[] { 0, 0, 0, 0, 0, 0, 0, 0 };

        if (mod != 0) {
            sendReport(os, modOnly);
            sleepMs(modD);
            sendReport(os, down);
            sleepMs(delayMs);
            sendReport(os, modOnly);
            sleepMs(modD);
            sendReport(os, up);
            sleepMs(delayMs);
        } else {
            long hold = (code == KEY_ENTER && delayMs < 60) ? 60 : delayMs;
            sendReport(os, down);
            sleepMs(hold);
            sendReport(os, up);
            sleepMs(delayMs);
        }
    }

    public static void sendSpecialKey(byte mod, byte code, long delayMs) throws IOException {
        HidSink sink = openHidSink();
        try {
            sendKey(sink.os, mod, code, delayMs);
            sink.close();
            sink = null;
        } finally {
            if (sink != null) sink.abort();
        }
    }

    /**
     * Types a char[] buffer over USB HID and wipes the buffer immediately in finally{}.
     * Returns number of characters typed.
     */
    public static int typeCharsAndWipe(char[] buf, int layout, long delayMs, boolean appendEnter) throws IOException {
        int typed = 0;
        HidSink sink = null;
        try {
            sink = openHidSink();
            KeyStroke ks = new KeyStroke();
            for (int i = 0; i < buf.length; i++) {
                int cp = buf[i];
                if (lookupKey(layout, cp, ks)) {
                    if (cp == '\n' && i > 0) sleepMs(200);
                    if (ks.deadCode != 0) {
                        sendKey(sink.os, ks.deadMod, ks.deadCode, delayMs);
                    }
                    sendKey(sink.os, ks.mod, ks.code, delayMs);
                    if (ks.flushDeadWithSpace) {
                        sendKey(sink.os, MOD_NONE, KEY_SPACE, delayMs);
                    }
                    typed++;
                }
            }
            if (appendEnter) {
                if (typed > 0) sleepMs(150);
                sendKey(sink.os, MOD_NONE, KEY_ENTER, delayMs);
            }
            sink.close();
            sink = null;
            return typed;
        } finally {
            Arrays.fill(buf, '\0');
            if (sink != null) sink.abort();
        }
    }

    private static boolean lookupKey(int layout, int cp, KeyStroke k) {
        k.deadMod = 0;
        k.deadCode = 0;
        k.mod = 0;
        k.code = 0;
        k.flushDeadWithSpace = false;

        if (cp >= 'a' && cp <= 'z') { k.code = (byte) (0x04 + (cp - 'a')); return true; }
        if (cp >= 'A' && cp <= 'Z') { k.mod = MOD_LSHIFT; k.code = (byte) (0x04 + (cp - 'A')); return true; }
        if (cp >= '1' && cp <= '9') { k.code = (byte) (0x1e + (cp - '1')); return true; }
        if (cp == '0')  { k.code = 0x27; return true; }
        if (cp == ' ')  { k.code = KEY_SPACE; return true; }
        if (cp == '\t') { k.code = KEY_TAB; return true; }
        if (cp == '\n') { k.code = KEY_ENTER; return true; }
        if (cp == '\r') { return false; }

        if (layout == LAYOUT_US) {
            switch (cp) {
                case '!': k.mod = MOD_LSHIFT; k.code = 0x1e; return true;
                case '@': k.mod = MOD_LSHIFT; k.code = 0x1f; return true;
                case '#': k.mod = MOD_LSHIFT; k.code = 0x20; return true;
                case '$': k.mod = MOD_LSHIFT; k.code = 0x21; return true;
                case '%': k.mod = MOD_LSHIFT; k.code = 0x22; return true;
                case '^': k.mod = MOD_LSHIFT; k.code = 0x23; return true;
                case '&': k.mod = MOD_LSHIFT; k.code = 0x24; return true;
                case '*': k.mod = MOD_LSHIFT; k.code = 0x25; return true;
                case '(': k.mod = MOD_LSHIFT; k.code = 0x26; return true;
                case ')': k.mod = MOD_LSHIFT; k.code = 0x27; return true;
                case '-': k.code = 0x2d; return true;
                case '_': k.mod = MOD_LSHIFT; k.code = 0x2d; return true;
                case '=': k.code = 0x2e; return true;
                case '+': k.mod = MOD_LSHIFT; k.code = 0x2e; return true;
                case '[': k.code = 0x2f; return true;
                case '{': k.mod = MOD_LSHIFT; k.code = 0x2f; return true;
                case ']': k.code = 0x30; return true;
                case '}': k.mod = MOD_LSHIFT; k.code = 0x30; return true;
                case '\\': k.code = 0x31; return true;
                case '|': k.mod = MOD_LSHIFT; k.code = 0x31; return true;
                case ';': k.code = 0x33; return true;
                case ':': k.mod = MOD_LSHIFT; k.code = 0x33; return true;
                case '\'': k.code = 0x34; return true;
                case '"': k.mod = MOD_LSHIFT; k.code = 0x34; return true;
                case '`': k.code = 0x35; return true;
                case '~': k.mod = MOD_LSHIFT; k.code = 0x35; return true;
                case ',': k.code = 0x36; return true;
                case '<': k.mod = MOD_LSHIFT; k.code = 0x36; return true;
                case '.': k.code = 0x37; return true;
                case '>': k.mod = MOD_LSHIFT; k.code = 0x37; return true;
                case '/': k.code = 0x38; return true;
                case '?': k.mod = MOD_LSHIFT; k.code = 0x38; return true;
                default: return false;
            }
        }

        // Common symbols for ES-LATAM and ES-ES
        switch (cp) {
            case '!': k.mod = MOD_LSHIFT; k.code = 0x1e; return true;
            case '"': k.mod = MOD_LSHIFT; k.code = 0x1f; return true;
            case '$': k.mod = MOD_LSHIFT; k.code = 0x21; return true;
            case '%': k.mod = MOD_LSHIFT; k.code = 0x22; return true;
            case '&': k.mod = MOD_LSHIFT; k.code = 0x23; return true;
            case '/': k.mod = MOD_LSHIFT; k.code = 0x24; return true;
            case '(': k.mod = MOD_LSHIFT; k.code = 0x25; return true;
            case ')': k.mod = MOD_LSHIFT; k.code = 0x26; return true;
            case '=': k.mod = MOD_LSHIFT; k.code = 0x27; return true;
            case '\'': k.code = 0x2d; return true;
            case '?': k.mod = MOD_LSHIFT; k.code = 0x2d; return true;
            case '+': k.code = 0x30; return true;
            case '*': k.mod = MOD_LSHIFT; k.code = 0x30; return true;
            case ',': k.code = 0x36; return true;
            case ';': k.mod = MOD_LSHIFT; k.code = 0x36; return true;
            case '.': k.code = 0x37; return true;
            case ':': k.mod = MOD_LSHIFT; k.code = 0x37; return true;
            case '-': k.code = 0x38; return true;
            case '_': k.mod = MOD_LSHIFT; k.code = 0x38; return true;
            case '<': k.code = 0x64; return true;
            case '>': k.mod = MOD_LSHIFT; k.code = 0x64; return true;
            case 0x00F1: k.code = 0x33; return true; // ñ
            case 0x00D1: k.mod = MOD_LSHIFT; k.code = 0x33; return true; // Ñ
        }

        // Spanish accented vowels & diaeresis via dead acute/diaeresis key
        // ES-LATAM: dead acute = 0x2f, diaeresis = Shift+0x2f
        // ES-ES   : dead acute = 0x34, diaeresis = Shift+0x34
        byte acuteKey = (layout == LAYOUT_LATAM) ? (byte) 0x2f : (byte) 0x34;
        switch (cp) {
            case 0x00E1: k.deadCode = acuteKey; k.code = 0x04; return true; // á
            case 0x00E9: k.deadCode = acuteKey; k.code = 0x08; return true; // é
            case 0x00ED: k.deadCode = acuteKey; k.code = 0x0c; return true; // í
            case 0x00F3: k.deadCode = acuteKey; k.code = 0x12; return true; // ó
            case 0x00FA: k.deadCode = acuteKey; k.code = 0x18; return true; // ú
            case 0x00C1: k.deadCode = acuteKey; k.mod = MOD_LSHIFT; k.code = 0x04; return true; // Á
            case 0x00C9: k.deadCode = acuteKey; k.mod = MOD_LSHIFT; k.code = 0x08; return true; // É
            case 0x00CD: k.deadCode = acuteKey; k.mod = MOD_LSHIFT; k.code = 0x0c; return true; // Í
            case 0x00D3: k.deadCode = acuteKey; k.mod = MOD_LSHIFT; k.code = 0x12; return true; // Ó
            case 0x00DA: k.deadCode = acuteKey; k.mod = MOD_LSHIFT; k.code = 0x18; return true; // Ú
            case 0x00FC: k.deadMod = MOD_LSHIFT; k.deadCode = acuteKey; k.code = 0x18; return true; // ü
            case 0x00DC: k.deadMod = MOD_LSHIFT; k.deadCode = acuteKey; k.mod = MOD_LSHIFT; k.code = 0x18; return true; // Ü
        }

        if (layout == LAYOUT_LATAM) {
            switch (cp) {
                case '|': k.code = 0x35; return true;
                case '@': k.mod = MOD_RALT; k.code = 0x14; return true;
                case '#': k.mod = MOD_LSHIFT; k.code = 0x20; return true;
                case '~': k.mod = MOD_RALT; k.code = 0x30; return true;
                case '\\': k.mod = MOD_RALT; k.code = 0x2d; return true;
                case 0x00BF: k.code = 0x2e; return true; // ¿
                case 0x00A1: k.mod = MOD_LSHIFT; k.code = 0x2e; return true; // ¡
                case '{': k.code = 0x34; return true;
                case '[': k.mod = MOD_LSHIFT; k.code = 0x34; return true;
                case '^': k.mod = MOD_RALT; k.code = 0x34; k.flushDeadWithSpace = true; return true;
                case '}': k.code = 0x31; return true;
                case ']': k.mod = MOD_LSHIFT; k.code = 0x31; return true;
                case '`': k.mod = MOD_RALT; k.code = 0x31; k.flushDeadWithSpace = true; return true;
                case 0x00B0: k.mod = MOD_LSHIFT; k.code = 0x35; return true; // °
            }
        } else if (layout == LAYOUT_ES) {
            switch (cp) {
                case '|': k.mod = MOD_RALT; k.code = 0x1e; return true;
                case '@': k.mod = MOD_RALT; k.code = 0x1f; return true;
                case '#': k.mod = MOD_RALT; k.code = 0x20; return true;
                case '~': k.mod = MOD_RALT; k.code = 0x21; return true;
                case '\\': k.mod = MOD_RALT; k.code = 0x35; return true;
                case 0x00A1: k.code = 0x2e; return true; // ¡
                case 0x00BF: k.mod = MOD_LSHIFT; k.code = 0x2e; return true; // ¿
                case '`': k.code = 0x2f; k.flushDeadWithSpace = true; return true;
                case '^': k.mod = MOD_LSHIFT; k.code = 0x2f; k.flushDeadWithSpace = true; return true;
                case '[': k.mod = MOD_RALT; k.code = 0x2f; return true;
                case ']': k.mod = MOD_RALT; k.code = 0x30; return true;
                case '{': k.mod = MOD_RALT; k.code = 0x34; return true;
                case '}': k.mod = MOD_RALT; k.code = 0x31; return true;
                case 0x00E7: k.code = 0x31; return true; // ç
                case 0x00C7: k.mod = MOD_LSHIFT; k.code = 0x31; return true; // Ç
            }
        }
        return false;
    }
}
