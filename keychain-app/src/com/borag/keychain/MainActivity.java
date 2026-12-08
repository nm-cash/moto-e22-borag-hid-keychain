package com.borag.keychain;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.Editable;
import android.text.InputType;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowManager;
import android.view.inputmethod.EditorInfo;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.SeekBar;
import android.widget.TextView;
import android.widget.Toast;

import java.io.File;
import java.util.Arrays;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Borag Keychain — Pure USB HID Keyboard Injector + USB/Off-Grid Control Panel.
 * Zero INTERNET permission, FLAG_SECURE, no password vault on disk.
 * Optimized for KeePassDX Magikeyboard (InputConnection) and Binary Eye (ACTION_SEND).
 */
public class MainActivity extends Activity {

    private static final int BG_DARK    = 0xFF121212;
    private static final int CARD_DARK  = 0xFF1C1F1D;
    private static final int BTN_DARK   = 0xFF282C29;
    private static final int GREEN_PRI  = 0xFF2E7D32;
    private static final int GREEN_DIM  = 0xFF1B5E20;
    private static final int AMBER_WARN = 0xFFB26A00;
    private static final int RED_DANGER = 0xFF9A2A2A;
    private static final int TXT_MAIN   = 0xFFE6E1E5;
    private static final int TXT_SUB    = 0xFF9EA6A0;

    private final ExecutorService mExec = Executors.newSingleThreadExecutor();
    private final Handler mMain = new Handler(Looper.getMainLooper());

    private SharedPreferences mPrefs;
    private int mLayout = HidKeyboard.LAYOUT_LATAM;
    private int mDelayMs = 18;
    private boolean mAutoSend = true;
    private boolean mAppendEnter = false;
    private boolean mShowSecret = false;
    private boolean mSuppressWatcher = false;
    private boolean mSending = false;

    private TextView mHidBadge;
    private Button mTabHidBtn;
    private Button mTabCtrlBtn;
    private LinearLayout mTabHidView;
    private LinearLayout mTabCtrlView;

    private EditText mInput;
    private Button mEyeBtn;
    private Button mAutoSendBtn;
    private Button mEnterToggleBtn;
    private Button mLatamBtn;
    private Button mEsBtn;
    private Button mUsBtn;
    private TextView mDelayLabel;
    private TextView mHidStatusLine;
    private TextView mConsoleText;

    private final Runnable mAutoSendRunnable = new Runnable() {
        @Override
        public void run() {
            if (mAutoSend && !mSending && mInput != null && mInput.length() > 0) {
                sendCurrentInput();
            }
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        // Prevent screenshots and hide secrets in Recents
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        requestWindowFeature(Window.FEATURE_NO_TITLE);
        getWindow().setStatusBarColor(BG_DARK);
        getWindow().setNavigationBarColor(BG_DARK);

        mPrefs = getSharedPreferences("borag_keychain", MODE_PRIVATE);
        mLayout = mPrefs.getInt("layout", HidKeyboard.LAYOUT_LATAM);
        mDelayMs = mPrefs.getInt("delay_ms", 18);
        mAutoSend = mPrefs.getBoolean("auto_send", true);
        mAppendEnter = mPrefs.getBoolean("append_enter", false);

        setContentView(buildUi());
        refreshHidBadge();
        handleIncomingIntent(getIntent());
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        handleIncomingIntent(intent);
    }

    private void handleIncomingIntent(Intent intent) {
        if (intent == null) return;
        if (Intent.ACTION_SEND.equals(intent.getAction()) && "text/plain".equals(intent.getType())) {
            String shared = intent.getStringExtra(Intent.EXTRA_TEXT);
            if (shared != null && !shared.isEmpty()) {
                selectTab(0);
                setInputTextSafely(shared);
                if (mAutoSend && HidKeyboard.isHidReady()) {
                    mHidStatusLine.setText("Recibido desde app externa -> enviando por USB HID...");
                    mMain.removeCallbacks(mAutoSendRunnable);
                    mMain.postDelayed(mAutoSendRunnable, 250);
                } else {
                    mHidStatusLine.setText("Texto recibido (" + shared.length() + " chars). Tocá 'Enviar por USB HID'.");
                }
            }
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        refreshHidBadge();
    }

    @Override
    protected void onPause() {
        super.onPause();
        // Wipe any un-sent secret from UI memory when leaving the app
        mMain.removeCallbacks(mAutoSendRunnable);
        wipeInputBuffer();
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        mMain.removeCallbacksAndMessages(null);
        wipeInputBuffer();
        mExec.shutdownNow();
    }

    private View buildUi() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(BG_DARK);

        // Header bar
        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setPadding(dp(16), dp(14), dp(14), dp(10));

        TextView title = new TextView(this);
        title.setText("Borag Keychain");
        title.setTextColor(TXT_MAIN);
        title.setTextSize(20f);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        header.addView(title, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        mHidBadge = new TextView(this);
        mHidBadge.setTextSize(12f);
        mHidBadge.setPadding(dp(10), dp(5), dp(10), dp(5));
        mHidBadge.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { selectTab(1); refreshSystemStatus(); }
        });
        header.addView(mHidBadge);
        root.addView(header);

        // 2-Tab Selector
        LinearLayout tabs = new LinearLayout(this);
        tabs.setOrientation(LinearLayout.HORIZONTAL);
        tabs.setPadding(dp(14), dp(0), dp(14), dp(10));

        mTabHidBtn = makeButton("Teclado HID", GREEN_PRI, 0xFFFFFFFF, 14f);
        mTabCtrlBtn = makeButton("USB & Off-Grid", BTN_DARK, TXT_SUB, 14f);
        mTabHidBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { selectTab(0); }
        });
        mTabCtrlBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { selectTab(1); refreshSystemStatus(); }
        });
        LinearLayout.LayoutParams tlp1 = new LinearLayout.LayoutParams(0, dp(40), 1f);
        tlp1.rightMargin = dp(8);
        tabs.addView(mTabHidBtn, tlp1);
        tabs.addView(mTabCtrlBtn, new LinearLayout.LayoutParams(0, dp(40), 1f));
        root.addView(tabs);

        // Scrollable content container
        ScrollView scroll = new ScrollView(this);
        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(14), dp(4), dp(14), dp(24));

        mTabHidView = buildHidTab();
        mTabCtrlView = buildControlTab();
        mTabCtrlView.setVisibility(View.GONE);

        content.addView(mTabHidView);
        content.addView(mTabCtrlView);
        scroll.addView(content);
        root.addView(scroll, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        return root;
    }

    private LinearLayout buildHidTab() {
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);

        // Input card
        LinearLayout card = makeCard();

        TextView hint = new TextView(this);
        hint.setText("Entrada protegida (Magikeyboard / Binary Eye / Manual)");
        hint.setTextColor(TXT_SUB);
        hint.setTextSize(12f);
        card.addView(hint);

        LinearLayout inputRow = new LinearLayout(this);
        inputRow.setOrientation(LinearLayout.HORIZONTAL);
        inputRow.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout.LayoutParams irLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        irLp.topMargin = dp(8);

        mInput = new EditText(this);
        mInput.setHint("Tocá aquí e inyectá con Magikeyboard...");
        mInput.setHintTextColor(0xFF6B736E);
        mInput.setTextColor(TXT_MAIN);
        mInput.setTextSize(16f);
        mInput.setSingleLine(true);
        mInput.setBackground(roundRect(0xFF101311, dp(10)));
        mInput.setPadding(dp(12), dp(12), dp(12), dp(12));
        mInput.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        mInput.setImeOptions(EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING | EditorInfo.IME_ACTION_SEND);
        applyInputMask();

        mInput.addTextChangedListener(new TextWatcher() {
            private int prevLen = 0;
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {
                prevLen = s != null ? s.length() : 0;
            }
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {}
            @Override public void afterTextChanged(Editable s) {
                if (mSuppressWatcher || s == null) return;
                int curLen = s.length();
                if (mAutoSend && curLen > prevLen && (curLen - prevLen) >= 2) {
                    // Multi-char burst commit (Magikeyboard / paste / share): debounce 350ms then auto-type & wipe
                    mMain.removeCallbacks(mAutoSendRunnable);
                    mMain.postDelayed(mAutoSendRunnable, 350);
                }
            }
        });
        mInput.setOnEditorActionListener(new TextView.OnEditorActionListener() {
            @Override
            public boolean onEditorAction(TextView v, int actionId, android.view.KeyEvent event) {
                if (actionId == EditorInfo.IME_ACTION_SEND) {
                    sendCurrentInput();
                    return true;
                }
                return false;
            }
        });

        LinearLayout.LayoutParams inLp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        inLp.rightMargin = dp(8);
        inputRow.addView(mInput, inLp);

        mEyeBtn = makeButton("Ver", BTN_DARK, TXT_MAIN, 12f);
        mEyeBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                mShowSecret = !mShowSecret;
                applyInputMask();
                mEyeBtn.setText(mShowSecret ? "Ocultar" : "Ver");
            }
        });
        inputRow.addView(mEyeBtn, new LinearLayout.LayoutParams(dp(72), dp(44)));
        card.addView(inputRow, irLp);

        // Toggle row: Auto-enviar & +Enter
        LinearLayout togRow = new LinearLayout(this);
        togRow.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams trLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        trLp.topMargin = dp(10);

        mAutoSendBtn = makeButton("", BTN_DARK, TXT_MAIN, 12f);
        mEnterToggleBtn = makeButton("", BTN_DARK, TXT_MAIN, 12f);
        mAutoSendBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                mAutoSend = !mAutoSend;
                mPrefs.edit().putBoolean("auto_send", mAutoSend).apply();
                refreshToggles();
            }
        });
        mEnterToggleBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                mAppendEnter = !mAppendEnter;
                mPrefs.edit().putBoolean("append_enter", mAppendEnter).apply();
                refreshToggles();
            }
        });
        LinearLayout.LayoutParams t1 = new LinearLayout.LayoutParams(0, dp(38), 1f);
        t1.rightMargin = dp(8);
        togRow.addView(mAutoSendBtn, t1);
        togRow.addView(mEnterToggleBtn, new LinearLayout.LayoutParams(0, dp(38), 1f));
        card.addView(togRow, trLp);
        refreshToggles();

        // Main Send button
        Button sendBtn = makeButton("Enviar por USB HID y borrar", GREEN_PRI, 0xFFFFFFFF, 15f);
        sendBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { sendCurrentInput(); }
        });
        LinearLayout.LayoutParams sLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(48));
        sLp.topMargin = dp(10);
        card.addView(sendBtn, sLp);

        mHidStatusLine = new TextView(this);
        mHidStatusLine.setText("Listo. Auto-enviar detecta inyecciones de Magikeyboard y borra memoria al terminar.");
        mHidStatusLine.setTextColor(TXT_SUB);
        mHidStatusLine.setTextSize(12f);
        LinearLayout.LayoutParams stLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        stLp.topMargin = dp(8);
        card.addView(mHidStatusLine, stLp);

        col.addView(card);

        // Quick Special Keys Card
        LinearLayout keysCard = makeCard();
        TextView kTitle = new TextView(this);
        kTitle.setText("Teclas rápidas USB HID");
        kTitle.setTextColor(TXT_SUB);
        kTitle.setTextSize(12f);
        keysCard.addView(kTitle);

        LinearLayout kRow = new LinearLayout(this);
        kRow.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams krLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        krLp.topMargin = dp(8);

        addQuickKey(kRow, "Tab ⇥", HidKeyboard.MOD_NONE, HidKeyboard.KEY_TAB, true);
        addQuickKey(kRow, "Enter ↵", HidKeyboard.MOD_NONE, HidKeyboard.KEY_ENTER, true);
        addQuickKey(kRow, "Esc", HidKeyboard.MOD_NONE, HidKeyboard.KEY_ESC, true);
        addQuickKey(kRow, "⌫", HidKeyboard.MOD_NONE, HidKeyboard.KEY_BACKSPACE, true);

        Button clrBtn = makeButton("Limpiar", RED_DANGER, 0xFFFFFFFF, 12f);
        clrBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                mMain.removeCallbacks(mAutoSendRunnable);
                wipeInputBuffer();
                mHidStatusLine.setText("Campo borrado de memoria.");
            }
        });
        kRow.addView(clrBtn, new LinearLayout.LayoutParams(0, dp(42), 1f));
        keysCard.addView(kRow, krLp);
        col.addView(keysCard);

        // Layout & Speed Card
        LinearLayout cfgCard = makeCard();
        TextView lTitle = new TextView(this);
        lTitle.setText("Distribución del teclado destino (PC)");
        lTitle.setTextColor(TXT_SUB);
        lTitle.setTextSize(12f);
        cfgCard.addView(lTitle);

        LinearLayout lRow = new LinearLayout(this);
        lRow.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams lrLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lrLp.topMargin = dp(8);

        mLatamBtn = makeButton("ES-LATAM", BTN_DARK, TXT_MAIN, 13f);
        mEsBtn    = makeButton("ES-ES", BTN_DARK, TXT_MAIN, 13f);
        mUsBtn    = makeButton("US", BTN_DARK, TXT_MAIN, 13f);
        mLatamBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { setLayout(HidKeyboard.LAYOUT_LATAM); }
        });
        mEsBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { setLayout(HidKeyboard.LAYOUT_ES); }
        });
        mUsBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { setLayout(HidKeyboard.LAYOUT_US); }
        });
        LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(0, dp(40), 1f);
        blp.rightMargin = dp(6);
        lRow.addView(mLatamBtn, blp);
        LinearLayout.LayoutParams blp2 = new LinearLayout.LayoutParams(0, dp(40), 1f);
        blp2.rightMargin = dp(6);
        lRow.addView(mEsBtn, blp2);
        lRow.addView(mUsBtn, new LinearLayout.LayoutParams(0, dp(40), 1f));
        cfgCard.addView(lRow, lrLp);
        refreshLayoutButtons();

        mDelayLabel = new TextView(this);
        mDelayLabel.setText("Velocidad de escritura: " + mDelayMs + " ms / tecla");
        mDelayLabel.setTextColor(TXT_SUB);
        mDelayLabel.setTextSize(12f);
        LinearLayout.LayoutParams dlLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        dlLp.topMargin = dp(14);
        cfgCard.addView(mDelayLabel, dlLp);

        SeekBar sb = new SeekBar(this);
        sb.setMax(115); // 5..120 ms
        sb.setProgress(Math.max(0, Math.min(115, mDelayMs - 5)));
        sb.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override public void onProgressChanged(SeekBar seekBar, int progress, boolean fromUser) {
                mDelayMs = progress + 5;
                mDelayLabel.setText("Velocidad de escritura: " + mDelayMs + " ms / tecla");
            }
            @Override public void onStartTrackingTouch(SeekBar seekBar) {}
            @Override public void onStopTrackingTouch(SeekBar seekBar) {
                mPrefs.edit().putInt("delay_ms", mDelayMs).apply();
            }
        });
        cfgCard.addView(sb);
        col.addView(cfgCard);

        return col;
    }

    private LinearLayout buildControlTab() {
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);

        // USB HID Control Card
        LinearLayout usbCard = makeCard();
        TextView uTitle = new TextView(this);
        uTitle.setText("Gadget USB HID (/product/bin/borag-hid)");
        uTitle.setTextColor(TXT_MAIN);
        uTitle.setTextSize(14f);
        uTitle.setTypeface(Typeface.DEFAULT_BOLD);
        usbCard.addView(uTitle);

        LinearLayout uRow1 = new LinearLayout(this);
        uRow1.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams r1Lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        r1Lp.topMargin = dp(10);

        Button hidOnlyBtn = makeButton("HID Solo (Teclado)", GREEN_PRI, 0xFFFFFFFF, 13f);
        hidOnlyBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { runControlCmd("/product/bin/borag-hid hid-only"); }
        });
        Button adbHidBtn = makeButton("ADB + HID", GREEN_DIM, 0xFFFFFFFF, 13f);
        adbHidBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { runControlCmd("/product/bin/borag-hid adb+hid"); }
        });
        LinearLayout.LayoutParams half = new LinearLayout.LayoutParams(0, dp(44), 1f);
        half.rightMargin = dp(8);
        uRow1.addView(hidOnlyBtn, half);
        uRow1.addView(adbHidBtn, new LinearLayout.LayoutParams(0, dp(44), 1f));
        usbCard.addView(uRow1, r1Lp);

        LinearLayout uRow2 = new LinearLayout(this);
        uRow2.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams r2Lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        r2Lp.topMargin = dp(8);

        Button resetBtn = makeButton("USB Normal (ADB)", BTN_DARK, TXT_MAIN, 12f);
        resetBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { runControlCmd("/product/bin/borag-hid reset"); }
        });
        Button ufpBtn = makeButton("USB-C UFP", BTN_DARK, TXT_MAIN, 12f);
        ufpBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { runControlCmd("/product/bin/borag-hid ufp"); }
        });
        Button testBtn = makeButton("Probar ('ok')", BTN_DARK, TXT_MAIN, 12f);
        testBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { runControlCmd("/product/bin/borag-hid test"); }
        });
        LinearLayout.LayoutParams t1 = new LinearLayout.LayoutParams(0, dp(40), 1f);
        t1.rightMargin = dp(6);
        LinearLayout.LayoutParams t2 = new LinearLayout.LayoutParams(0, dp(40), 1f);
        t2.rightMargin = dp(6);
        uRow2.addView(resetBtn, t1);
        uRow2.addView(ufpBtn, t2);
        uRow2.addView(testBtn, new LinearLayout.LayoutParams(0, dp(40), 1f));
        usbCard.addView(uRow2, r2Lp);
        col.addView(usbCard);

        // Off-Grid Radios Control Card
        LinearLayout radCard = makeCard();
        TextView rTitle = new TextView(this);
        rTitle.setText("Radios Off-Grid (/product/bin/borag-radios)");
        rTitle.setTextColor(TXT_MAIN);
        rTitle.setTextSize(14f);
        rTitle.setTypeface(Typeface.DEFAULT_BOLD);
        radCard.addView(rTitle);

        LinearLayout rRow = new LinearLayout(this);
        rRow.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams rrLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        rrLp.topMargin = dp(10);

        Button offBtn = makeButton("Off-Grid", GREEN_PRI, 0xFFFFFFFF, 12f);
        offBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { runControlCmd("/product/bin/borag-radios off"); }
        });
        Button onBtn = makeButton("Radios ON", AMBER_WARN, 0xFFFFFFFF, 12f);
        onBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { runControlCmd("/product/bin/borag-radios on"); }
        });
        Button wifiBtn = makeButton("Wi-Fi ON", AMBER_WARN, 0xFFFFFFFF, 12f);
        wifiBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { runControlCmd("/product/bin/borag-radios on --wifi"); }
        });
        LinearLayout.LayoutParams w1 = new LinearLayout.LayoutParams(0, dp(42), 1f);
        w1.rightMargin = dp(6);
        LinearLayout.LayoutParams w2 = new LinearLayout.LayoutParams(0, dp(42), 1f);
        w2.rightMargin = dp(6);
        rRow.addView(offBtn, w1);
        rRow.addView(onBtn, w2);
        rRow.addView(wifiBtn, new LinearLayout.LayoutParams(0, dp(42), 1f));
        radCard.addView(rRow, rrLp);
        col.addView(radCard);

        // Live Status Console Card
        LinearLayout conCard = makeCard();
        LinearLayout cHead = new LinearLayout(this);
        cHead.setOrientation(LinearLayout.HORIZONTAL);
        cHead.setGravity(Gravity.CENTER_VERTICAL);
        TextView cTitle = new TextView(this);
        cTitle.setText("Estado en vivo");
        cTitle.setTextColor(TXT_SUB);
        cTitle.setTextSize(12f);
        cHead.addView(cTitle, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        Button refBtn = makeButton("Actualizar", BTN_DARK, TXT_MAIN, 12f);
        refBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { refreshSystemStatus(); }
        });
        cHead.addView(refBtn, new LinearLayout.LayoutParams(dp(96), dp(34)));
        conCard.addView(cHead);

        mConsoleText = new TextView(this);
        mConsoleText.setTypeface(Typeface.MONOSPACE);
        mConsoleText.setTextColor(0xFFC8E6C9);
        mConsoleText.setTextSize(11f);
        mConsoleText.setText("(tocá Actualizar)");
        LinearLayout.LayoutParams ctLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        ctLp.topMargin = dp(8);
        conCard.addView(mConsoleText, ctLp);
        col.addView(conCard);

        return col;
    }

    private void addQuickKey(LinearLayout row, final String label, final byte mod, final byte code, boolean rightGap) {
        Button b = makeButton(label, BTN_DARK, TXT_MAIN, 12f);
        b.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                mExec.execute(new Runnable() {
                    @Override public void run() {
                        try {
                            HidKeyboard.sendSpecialKey(mod, code, mDelayMs);
                            mMain.post(new Runnable() {
                                @Override public void run() {
                                    mHidStatusLine.setText("Tecla enviada: " + label);
                                    refreshHidBadge();
                                }
                            });
                        } catch (final Exception e) {
                            mMain.post(new Runnable() {
                                @Override public void run() {
                                    mHidStatusLine.setText("Error: " + e.getMessage());
                                    refreshHidBadge();
                                }
                            });
                        }
                    }
                });
            }
        });
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, dp(42), 1f);
        if (rightGap) lp.rightMargin = dp(6);
        row.addView(b, lp);
    }

    private void sendCurrentInput() {
        if (mSending) return;
        Editable ed = mInput.getText();
        if (ed == null || ed.length() == 0) {
            Toast.makeText(this, "Nada para enviar", Toast.LENGTH_SHORT).show();
            return;
        }
        final int len = ed.length();
        final char[] chars = new char[len];
        ed.getChars(0, len, chars, 0);

        // Immediately clear EditText buffer in UI memory before background typing
        wipeInputBuffer();

        mSending = true;
        final int layout = mLayout;
        final int delay = mDelayMs;
        final boolean enter = mAppendEnter;
        mHidStatusLine.setText("Enviando " + len + " caracteres por USB HID...");

        mExec.execute(new Runnable() {
            @Override
            public void run() {
                try {
                    final int sent = HidKeyboard.typeCharsAndWipe(chars, layout, delay, enter);
                    mMain.post(new Runnable() {
                        @Override public void run() {
                            mSending = false;
                            mHidStatusLine.setText("OK: " + sent + " caracteres enviados y borrados de memoria.");
                            refreshHidBadge();
                        }
                    });
                } catch (final Exception e) {
                    Arrays.fill(chars, '\0');
                    mMain.post(new Runnable() {
                        @Override public void run() {
                            mSending = false;
                            mHidStatusLine.setText("Error HID: " + e.getMessage());
                            refreshHidBadge();
                        }
                    });
                }
            }
        });
    }

    private void setInputTextSafely(String s) {
        mSuppressWatcher = true;
        mInput.setText(s);
        mInput.setSelection(mInput.length());
        mSuppressWatcher = false;
    }

    private void wipeInputBuffer() {
        if (mInput == null) return;
        mSuppressWatcher = true;
        Editable ed = mInput.getText();
        if (ed != null && ed.length() > 0) {
            ed.clear();
        }
        mInput.setText("");
        mSuppressWatcher = false;
    }

    private void applyInputMask() {
        int base = InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS;
        if (mShowSecret) {
            mInput.setInputType(base | InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD);
        } else {
            mInput.setInputType(base | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        }
        mInput.setSelection(mInput.length());
    }

    private void setLayout(int layout) {
        mLayout = layout;
        mPrefs.edit().putInt("layout", layout).apply();
        refreshLayoutButtons();
    }

    private void refreshLayoutButtons() {
        styleToggle(mLatamBtn, mLayout == HidKeyboard.LAYOUT_LATAM, GREEN_PRI);
        styleToggle(mEsBtn, mLayout == HidKeyboard.LAYOUT_ES, GREEN_PRI);
        styleToggle(mUsBtn, mLayout == HidKeyboard.LAYOUT_US, GREEN_PRI);
    }

    private void refreshToggles() {
        mAutoSendBtn.setText(mAutoSend ? "Auto-enviar: ON" : "Auto-enviar: OFF");
        styleToggle(mAutoSendBtn, mAutoSend, GREEN_DIM);
        mEnterToggleBtn.setText(mAppendEnter ? "+ Enter: ON" : "+ Enter: OFF");
        styleToggle(mEnterToggleBtn, mAppendEnter, GREEN_DIM);
    }

    private void styleToggle(Button b, boolean active, int activeColor) {
        b.setBackground(roundRect(active ? activeColor : BTN_DARK, dp(10)));
        b.setTextColor(active ? 0xFFFFFFFF : TXT_SUB);
    }

    private void selectTab(int idx) {
        mTabHidView.setVisibility(idx == 0 ? View.VISIBLE : View.GONE);
        mTabCtrlView.setVisibility(idx == 1 ? View.VISIBLE : View.GONE);
        styleToggle(mTabHidBtn, idx == 0, GREEN_PRI);
        styleToggle(mTabCtrlBtn, idx == 1, GREEN_PRI);
    }

    private void refreshHidBadge() {
        File dev = HidKeyboard.findHidDevice();
        if (dev != null) {
            mHidBadge.setText("HID LISTO (" + dev.getName() + ")");
            mHidBadge.setTextColor(0xFFFFFFFF);
            mHidBadge.setBackground(roundRect(GREEN_PRI, dp(14)));
        } else {
            mHidBadge.setText("HID INACTIVO");
            mHidBadge.setTextColor(TXT_SUB);
            mHidBadge.setBackground(roundRect(BTN_DARK, dp(14)));
        }
    }

    private void runControlCmd(final String cmd) {
        mConsoleText.setText("Ejecutando: " + cmd + " ...");
        mExec.execute(new Runnable() {
            @Override public void run() {
                final RootShell.Result r = RootShell.run(cmd);
                final RootShell.Result st = RootShell.run("/product/bin/borag-hid status; echo ''; /product/bin/borag-radios status");
                mMain.post(new Runnable() {
                    @Override public void run() {
                        refreshHidBadge();
                        mConsoleText.setText(r.output + "\n\n" + st.output);
                    }
                });
            }
        });
    }

    private void refreshSystemStatus() {
        mConsoleText.setText("Consultando estado...");
        mExec.execute(new Runnable() {
            @Override public void run() {
                final RootShell.Result st = RootShell.run("/product/bin/borag-hid status; echo ''; /product/bin/borag-radios status");
                mMain.post(new Runnable() {
                    @Override public void run() {
                        refreshHidBadge();
                        mConsoleText.setText(st.output);
                    }
                });
            }
        });
    }

    private LinearLayout makeCard() {
        LinearLayout c = new LinearLayout(this);
        c.setOrientation(LinearLayout.VERTICAL);
        c.setBackground(roundRect(CARD_DARK, dp(14)));
        c.setPadding(dp(14), dp(14), dp(14), dp(14));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = dp(12);
        c.setLayoutParams(lp);
        return c;
    }

    private Button makeButton(String text, int bg, int fg, float sp) {
        Button b = new Button(this);
        b.setText(text);
        b.setTextColor(fg);
        b.setTextSize(sp);
        b.setAllCaps(false);
        b.setBackground(roundRect(bg, dp(10)));
        b.setPadding(dp(8), dp(4), dp(8), dp(4));
        return b;
    }

    private GradientDrawable roundRect(int color, int radiusPx) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(color);
        d.setCornerRadius(radiusPx);
        return d;
    }

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }
}
