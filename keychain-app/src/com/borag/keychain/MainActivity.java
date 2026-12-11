package com.borag.keychain;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.res.ColorStateList;
import android.content.res.Configuration;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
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
import android.view.WindowInsetsController;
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
 * Borag Keychain v2.0 — Material You (Android 12 Dynamic Color) USB HID Injector + Control Panel.
 * Zero INTERNET permission, FLAG_SECURE, bilingual EN/ES following system locale.
 */
public class MainActivity extends Activity {

    private int cSurface;
    private int cSurfaceContainer;
    private int cSurfaceHigh;
    private int cSurfaceInput;
    private int cOutline;
    private int cPrimary;
    private int cOnPrimary;
    private int cPrimaryContainer;
    private int cOnPrimaryContainer;
    private int cSecondaryContainer;
    private int cOnSecondaryContainer;
    private int cTertiaryContainer;
    private int cOnTertiaryContainer;
    private int cOnSurface;
    private int cOnSurfaceVariant;
    private int cErrorContainer;
    private int cOnErrorContainer;
    private int cRipple;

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
    private volatile boolean mCtrlBusy = false;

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
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        requestWindowFeature(Window.FEATURE_NO_TITLE);

        loadMaterialYouTokens();
        getWindow().setStatusBarColor(cSurface);
        getWindow().setNavigationBarColor(cSurface);

        mPrefs = getSharedPreferences("borag_keychain", MODE_PRIVATE);
        mLayout = mPrefs.getInt("layout", HidKeyboard.LAYOUT_LATAM);
        mDelayMs = mPrefs.getInt("delay_ms", 18);
        mAutoSend = mPrefs.getBoolean("auto_send", true);
        mAppendEnter = mPrefs.getBoolean("append_enter", false);

        setContentView(buildUi());

        boolean isNight = (getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK)
                == Configuration.UI_MODE_NIGHT_YES;
        WindowInsetsController ctrl = getWindow().getDecorView().getWindowInsetsController();
        if (ctrl != null) {
            int lightFlags = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS
                    | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
            ctrl.setSystemBarsAppearance(isNight ? 0 : lightFlags, lightFlags);
        }

        refreshHidBadge();
        handleIncomingIntent(getIntent());
    }

    private void loadMaterialYouTokens() {
        cSurface              = getColor(R.color.md_surface);
        cSurfaceContainer     = getColor(R.color.md_surface_container);
        cSurfaceHigh          = getColor(R.color.md_surface_container_high);
        cSurfaceInput         = getColor(R.color.md_surface_input);
        cOutline              = getColor(R.color.md_outline);
        cPrimary              = getColor(R.color.md_primary);
        cOnPrimary            = getColor(R.color.md_on_primary);
        cPrimaryContainer     = getColor(R.color.md_primary_container);
        cOnPrimaryContainer   = getColor(R.color.md_on_primary_container);
        cSecondaryContainer   = getColor(R.color.md_secondary_container);
        cOnSecondaryContainer = getColor(R.color.md_on_secondary_container);
        cTertiaryContainer    = getColor(R.color.md_tertiary_container);
        cOnTertiaryContainer  = getColor(R.color.md_on_tertiary_container);
        cOnSurface            = getColor(R.color.md_on_surface);
        cOnSurfaceVariant     = getColor(R.color.md_on_surface_variant);
        cErrorContainer       = getColor(R.color.md_error_container);
        cOnErrorContainer     = getColor(R.color.md_on_error_container);
        cRipple               = getColor(R.color.md_ripple);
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
                    mHidStatusLine.setText(getString(R.string.status_shared_sending));
                    mMain.removeCallbacks(mAutoSendRunnable);
                    mMain.postDelayed(mAutoSendRunnable, 250);
                } else {
                    mHidStatusLine.setText(getString(R.string.status_shared_waiting, shared.length()));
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
        root.setBackgroundColor(cSurface);

        // Top App Bar (Material You large-title feel)
        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setPadding(dp(20), dp(18), dp(18), dp(12));

        TextView title = new TextView(this);
        title.setText(R.string.app_name);
        title.setTextColor(cOnSurface);
        title.setTextSize(23f);
        title.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        header.addView(title, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        mHidBadge = new TextView(this);
        mHidBadge.setTextSize(12f);
        mHidBadge.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        mHidBadge.setPadding(dp(12), dp(6), dp(12), dp(6));
        mHidBadge.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { selectTab(1); refreshSystemStatus(); }
        });
        header.addView(mHidBadge);
        root.addView(header);

        // Material 3 Segmented Capsule Tab Track
        LinearLayout tabTrack = new LinearLayout(this);
        tabTrack.setOrientation(LinearLayout.HORIZONTAL);
        tabTrack.setBackground(roundRect(cSurfaceContainer, dp(24), 0, 0));
        tabTrack.setPadding(dp(4), dp(4), dp(4), dp(4));
        LinearLayout.LayoutParams trackLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(48));
        trackLp.leftMargin = dp(16);
        trackLp.rightMargin = dp(16);
        trackLp.bottomMargin = dp(12);

        mTabHidBtn = makePillButton(getString(R.string.tab_hid), cPrimaryContainer, cOnPrimaryContainer, 14f, 20);
        mTabCtrlBtn = makePillButton(getString(R.string.tab_control), 0x00000000, cOnSurfaceVariant, 14f, 20);
        mTabHidBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { selectTab(0); }
        });
        mTabCtrlBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { selectTab(1); refreshSystemStatus(); }
        });
        LinearLayout.LayoutParams tlp1 = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1f);
        tlp1.rightMargin = dp(4);
        tabTrack.addView(mTabHidBtn, tlp1);
        tabTrack.addView(mTabCtrlBtn, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1f));
        root.addView(tabTrack, trackLp);

        // Scrollable body
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(16), dp(2), dp(16), dp(28));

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

        // 1. Protected Input Card
        LinearLayout card = makeCard();
        card.addView(makeSectionLabel(getString(R.string.section_input)));

        LinearLayout inputRow = new LinearLayout(this);
        inputRow.setOrientation(LinearLayout.HORIZONTAL);
        inputRow.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout.LayoutParams irLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        irLp.topMargin = dp(10);

        mInput = new EditText(this);
        mInput.setHint(R.string.input_hint);
        mInput.setHintTextColor(cOnSurfaceVariant);
        mInput.setTextColor(cOnSurface);
        mInput.setTextSize(16f);
        mInput.setSingleLine(true);
        mInput.setBackground(roundRect(cSurfaceInput, dp(16), dp(1), cOutline));
        mInput.setPadding(dp(14), dp(13), dp(14), dp(13));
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

        mEyeBtn = makePillButton(getString(R.string.btn_show), cSurfaceHigh, cOnSurface, 12f, 16);
        mEyeBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                mShowSecret = !mShowSecret;
                applyInputMask();
                mEyeBtn.setText(mShowSecret ? R.string.btn_hide : R.string.btn_show);
            }
        });
        inputRow.addView(mEyeBtn, new LinearLayout.LayoutParams(dp(76), dp(48)));
        card.addView(inputRow, irLp);

        // Toggle Chips: Auto-send & +Enter
        LinearLayout togRow = new LinearLayout(this);
        togRow.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams trLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        trLp.topMargin = dp(12);

        mAutoSendBtn = makePillButton("", cSurfaceHigh, cOnSurface, 13f, 20);
        mEnterToggleBtn = makePillButton("", cSurfaceHigh, cOnSurface, 13f, 20);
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
        LinearLayout.LayoutParams t1 = new LinearLayout.LayoutParams(0, dp(40), 1f);
        t1.rightMargin = dp(8);
        togRow.addView(mAutoSendBtn, t1);
        togRow.addView(mEnterToggleBtn, new LinearLayout.LayoutParams(0, dp(40), 1f));
        card.addView(togRow, trLp);
        refreshToggles();

        // Filled Material 3 Primary CTA
        Button sendBtn = makePillButton(getString(R.string.btn_send_hid), cPrimary, cOnPrimary, 15f, 26);
        sendBtn.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        sendBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { sendCurrentInput(); }
        });
        LinearLayout.LayoutParams sLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(52));
        sLp.topMargin = dp(12);
        card.addView(sendBtn, sLp);

        mHidStatusLine = new TextView(this);
        mHidStatusLine.setText(R.string.status_ready);
        mHidStatusLine.setTextColor(cOnSurfaceVariant);
        mHidStatusLine.setTextSize(12.5f);
        LinearLayout.LayoutParams stLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        stLp.topMargin = dp(10);
        card.addView(mHidStatusLine, stLp);

        col.addView(card);

        // 2. Quick Special Keys Card
        LinearLayout keysCard = makeCard();
        keysCard.addView(makeSectionLabel(getString(R.string.section_quick_keys)));

        LinearLayout kRow = new LinearLayout(this);
        kRow.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams krLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        krLp.topMargin = dp(10);

        addQuickKey(kRow, getString(R.string.key_tab), HidKeyboard.MOD_NONE, HidKeyboard.KEY_TAB, true);
        addQuickKey(kRow, getString(R.string.key_enter), HidKeyboard.MOD_NONE, HidKeyboard.KEY_ENTER, true);
        addQuickKey(kRow, getString(R.string.key_esc), HidKeyboard.MOD_NONE, HidKeyboard.KEY_ESC, true);
        addQuickKey(kRow, getString(R.string.key_backspace), HidKeyboard.MOD_NONE, HidKeyboard.KEY_BACKSPACE, true);

        Button clrBtn = makePillButton(getString(R.string.key_clear), cErrorContainer, cOnErrorContainer, 12.5f, 18);
        clrBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                mMain.removeCallbacks(mAutoSendRunnable);
                wipeInputBuffer();
                mHidStatusLine.setText(R.string.status_cleared);
            }
        });
        kRow.addView(clrBtn, new LinearLayout.LayoutParams(0, dp(42), 1f));
        keysCard.addView(kRow, krLp);
        col.addView(keysCard);

        // 3. Layout & Typing Speed Card
        LinearLayout cfgCard = makeCard();
        cfgCard.addView(makeSectionLabel(getString(R.string.section_layout)));

        LinearLayout lRow = new LinearLayout(this);
        lRow.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams lrLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lrLp.topMargin = dp(10);

        mLatamBtn = makePillButton("ES-LATAM", cSurfaceHigh, cOnSurface, 13f, 20);
        mEsBtn    = makePillButton("ES-ES", cSurfaceHigh, cOnSurface, 13f, 20);
        mUsBtn    = makePillButton("US", cSurfaceHigh, cOnSurface, 13f, 20);
        mLatamBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { setLayout(HidKeyboard.LAYOUT_LATAM); }
        });
        mEsBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { setLayout(HidKeyboard.LAYOUT_ES); }
        });
        mUsBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { setLayout(HidKeyboard.LAYOUT_US); }
        });
        LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(0, dp(42), 1f);
        blp.rightMargin = dp(6);
        lRow.addView(mLatamBtn, blp);
        LinearLayout.LayoutParams blp2 = new LinearLayout.LayoutParams(0, dp(42), 1f);
        blp2.rightMargin = dp(6);
        lRow.addView(mEsBtn, blp2);
        lRow.addView(mUsBtn, new LinearLayout.LayoutParams(0, dp(42), 1f));
        cfgCard.addView(lRow, lrLp);
        refreshLayoutButtons();

        mDelayLabel = new TextView(this);
        mDelayLabel.setText(getString(R.string.delay_label, mDelayMs));
        mDelayLabel.setTextColor(cOnSurfaceVariant);
        mDelayLabel.setTextSize(12.5f);
        LinearLayout.LayoutParams dlLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        dlLp.topMargin = dp(16);
        cfgCard.addView(mDelayLabel, dlLp);

        SeekBar sb = new SeekBar(this);
        sb.setMax(115); // 5..120 ms
        sb.setProgress(Math.max(0, Math.min(115, mDelayMs - 5)));
        sb.setThumbTintList(ColorStateList.valueOf(cPrimary));
        sb.setProgressTintList(ColorStateList.valueOf(cPrimary));
        sb.setProgressBackgroundTintList(ColorStateList.valueOf(cOutline));
        sb.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override public void onProgressChanged(SeekBar seekBar, int progress, boolean fromUser) {
                mDelayMs = progress + 5;
                mDelayLabel.setText(getString(R.string.delay_label, mDelayMs));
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

        // 1. USB HID Gadget Card
        LinearLayout usbCard = makeCard();
        usbCard.addView(makeSectionLabel(getString(R.string.section_usb_gadget)));

        LinearLayout uRow1 = new LinearLayout(this);
        uRow1.setOrientation(LinearLayout.HORIZONTAL);
        uRow1.setBaselineAligned(false);
        LinearLayout.LayoutParams r1Lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        r1Lp.topMargin = dp(10);

        Button hidOnlyBtn = makePillButton(getString(R.string.btn_hid_only), cPrimary, cOnPrimary, 13.5f, 22);
        hidOnlyBtn.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        hidOnlyBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { runControlAction("hid-only", "/product/bin/borag-hid hid-only"); }
        });
        Button adbHidBtn = makePillButton(getString(R.string.btn_adb_hid), cPrimaryContainer, cOnPrimaryContainer, 13.5f, 22);
        adbHidBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { runControlAction("adb+hid", "/product/bin/borag-hid adb+hid"); }
        });
        LinearLayout.LayoutParams half = new LinearLayout.LayoutParams(0, dp(46), 1f);
        half.rightMargin = dp(8);
        uRow1.addView(hidOnlyBtn, half);
        uRow1.addView(adbHidBtn, new LinearLayout.LayoutParams(0, dp(46), 1f));
        usbCard.addView(uRow1, r1Lp);

        LinearLayout uRow2 = new LinearLayout(this);
        uRow2.setOrientation(LinearLayout.HORIZONTAL);
        uRow2.setBaselineAligned(false);
        LinearLayout.LayoutParams r2Lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        r2Lp.topMargin = dp(8);

        Button resetBtn = makePillButton(getString(R.string.btn_usb_reset), cSurfaceHigh, cOnSurface, 12.5f, 22);
        resetBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { runControlAction("reset", "/product/bin/borag-hid reset"); }
        });
        Button ufpBtn = makePillButton(getString(R.string.btn_usb_ufp), cSurfaceHigh, cOnSurface, 12.5f, 22);
        ufpBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { runControlAction("ufp", "/product/bin/borag-hid ufp"); }
        });
        LinearLayout.LayoutParams half2 = new LinearLayout.LayoutParams(0, dp(44), 1f);
        half2.rightMargin = dp(8);
        uRow2.addView(resetBtn, half2);
        uRow2.addView(ufpBtn, new LinearLayout.LayoutParams(0, dp(44), 1f));
        usbCard.addView(uRow2, r2Lp);
        col.addView(usbCard);

        // 2. Kernel Netfilter Firewall Card
        LinearLayout radCard = makeCard();
        radCard.addView(makeSectionLabel(getString(R.string.section_firewall)));

        LinearLayout rRow = new LinearLayout(this);
        rRow.setOrientation(LinearLayout.HORIZONTAL);
        rRow.setBaselineAligned(false);
        LinearLayout.LayoutParams rrLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        rrLp.topMargin = dp(10);

        Button blockAllBtn = makePillButton(getString(R.string.btn_fw_reset), cPrimaryContainer, cOnPrimaryContainer, 12.5f, 22);
        blockAllBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { runControlAction("fw-reset", "/product/bin/borag-firewall reset"); }
        });
        Button fwListBtn = makePillButton(getString(R.string.btn_fw_list), cTertiaryContainer, cOnTertiaryContainer, 12.5f, 22);
        fwListBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { runControlAction("fw-list", "/product/bin/borag-firewall list"); }
        });
        LinearLayout.LayoutParams fwHalf = new LinearLayout.LayoutParams(0, dp(44), 1f);
        fwHalf.rightMargin = dp(8);
        rRow.addView(blockAllBtn, fwHalf);
        rRow.addView(fwListBtn, new LinearLayout.LayoutParams(0, dp(44), 1f));
        radCard.addView(rRow, rrLp);
        col.addView(radCard);

        // 3. Live Status Console Card
        LinearLayout conCard = makeCard();
        LinearLayout cHead = new LinearLayout(this);
        cHead.setOrientation(LinearLayout.HORIZONTAL);
        cHead.setGravity(Gravity.CENTER_VERTICAL);
        cHead.addView(makeSectionLabel(getString(R.string.section_console)),
                new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        Button refBtn = makePillButton(getString(R.string.btn_refresh), cSecondaryContainer, cOnSecondaryContainer, 12f, 18);
        refBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) { refreshSystemStatus(); }
        });
        cHead.addView(refBtn, new LinearLayout.LayoutParams(dp(96), dp(36)));
        conCard.addView(cHead);

        mConsoleText = new TextView(this);
        mConsoleText.setTypeface(Typeface.MONOSPACE);
        mConsoleText.setTextColor(cOnSurface);
        mConsoleText.setTextSize(11f);
        mConsoleText.setText(R.string.console_idle);
        mConsoleText.setBackground(roundRect(cSurfaceInput, dp(14), 0, 0));
        mConsoleText.setPadding(dp(12), dp(10), dp(12), dp(10));
        LinearLayout.LayoutParams ctLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        ctLp.topMargin = dp(10);
        conCard.addView(mConsoleText, ctLp);
        col.addView(conCard);

        return col;
    }

    private void addQuickKey(LinearLayout row, final String label, final byte mod, final byte code, boolean rightGap) {
        Button b = makePillButton(label, cSurfaceHigh, cOnSurface, 12.5f, 18);
        b.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                mExec.execute(new Runnable() {
                    @Override public void run() {
                        try {
                            HidKeyboard.sendSpecialKey(mod, code, mDelayMs);
                            mMain.post(new Runnable() {
                                @Override public void run() {
                                    mHidStatusLine.setText(getString(R.string.status_key_sent, label));
                                    refreshHidBadge();
                                }
                            });
                        } catch (final Exception e) {
                            mMain.post(new Runnable() {
                                @Override public void run() {
                                    mHidStatusLine.setText(getString(R.string.status_error, formatHidError(e)));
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
            Toast.makeText(this, R.string.status_nothing_to_send, Toast.LENGTH_SHORT).show();
            return;
        }
        final int len = ed.length();
        final char[] chars = new char[len];
        ed.getChars(0, len, chars, 0);

        wipeInputBuffer();

        mSending = true;
        final int layout = mLayout;
        final int delay = mDelayMs;
        final boolean enter = mAppendEnter;
        mHidStatusLine.setText(getString(R.string.status_sending, len));

        mExec.execute(new Runnable() {
            @Override
            public void run() {
                try {
                    final int sent = HidKeyboard.typeCharsAndWipe(chars, layout, delay, enter);
                    mMain.post(new Runnable() {
                        @Override public void run() {
                            mSending = false;
                            mHidStatusLine.setText(getString(R.string.status_sent_wiped, sent));
                            refreshHidBadge();
                        }
                    });
                } catch (final Exception e) {
                    Arrays.fill(chars, '\0');
                    mMain.post(new Runnable() {
                        @Override public void run() {
                            mSending = false;
                            mHidStatusLine.setText(getString(R.string.status_error, formatHidError(e)));
                            refreshHidBadge();
                        }
                    });
                }
            }
        });
    }

    private String formatHidError(Throwable e) {
        if (e instanceof HidKeyboard.NoDeviceException) {
            return getString(R.string.err_no_hid_device);
        }
        if (e instanceof HidKeyboard.WriteFailedException) {
            return getString(R.string.err_hid_write_failed, ((HidKeyboard.WriteFailedException) e).exitCode);
        }
        return e.getMessage() != null ? e.getMessage() : e.getClass().getSimpleName();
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
        if (ed != null && ed.length() > 0) ed.clear();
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
        styleTonalToggle(mLatamBtn, mLayout == HidKeyboard.LAYOUT_LATAM, 20);
        styleTonalToggle(mEsBtn, mLayout == HidKeyboard.LAYOUT_ES, 20);
        styleTonalToggle(mUsBtn, mLayout == HidKeyboard.LAYOUT_US, 20);
    }

    private void refreshToggles() {
        mAutoSendBtn.setText(mAutoSend ? R.string.toggle_autosend_on : R.string.toggle_autosend_off);
        styleTonalToggle(mAutoSendBtn, mAutoSend, 20);
        mEnterToggleBtn.setText(mAppendEnter ? R.string.toggle_enter_on : R.string.toggle_enter_off);
        styleTonalToggle(mEnterToggleBtn, mAppendEnter, 20);
    }

    private void styleTonalToggle(Button b, boolean active, int radiusDp) {
        int bg = active ? cPrimaryContainer : cSurfaceHigh;
        int fg = active ? cOnPrimaryContainer : cOnSurfaceVariant;
        b.setBackground(ripplePill(bg, dp(radiusDp)));
        b.setTextColor(fg);
    }

    private void selectTab(int idx) {
        mTabHidView.setVisibility(idx == 0 ? View.VISIBLE : View.GONE);
        mTabCtrlView.setVisibility(idx == 1 ? View.VISIBLE : View.GONE);
        mTabHidBtn.setBackground(ripplePill(idx == 0 ? cPrimaryContainer : 0x00000000, dp(20)));
        mTabHidBtn.setTextColor(idx == 0 ? cOnPrimaryContainer : cOnSurfaceVariant);
        mTabCtrlBtn.setBackground(ripplePill(idx == 1 ? cPrimaryContainer : 0x00000000, dp(20)));
        mTabCtrlBtn.setTextColor(idx == 1 ? cOnPrimaryContainer : cOnSurfaceVariant);
    }

    private void refreshHidBadge() {
        File dev = HidKeyboard.findHidDevice();
        if (dev != null) {
            mHidBadge.setText("● " + getString(R.string.badge_hid_ready, dev.getName()));
            mHidBadge.setTextColor(cOnPrimaryContainer);
            mHidBadge.setBackground(roundRect(cPrimaryContainer, dp(16), 0, 0));
        } else {
            mHidBadge.setText("○ " + getString(R.string.badge_hid_off));
            mHidBadge.setTextColor(cOnSurfaceVariant);
            mHidBadge.setBackground(roundRect(cSurfaceContainer, dp(16), dp(1), cOutline));
        }
    }

    private void runControlAction(final String ctlAction, final String rootCmd) {
        if (mCtrlBusy) return;
        mCtrlBusy = true;
        mConsoleText.setText(getString(R.string.console_running, ctlAction));
        mExec.execute(new Runnable() {
            @Override public void run() {
                String out;
                try {
                    if (RootShell.hasSu()) {
                        RootShell.Result r = RootShell.run(rootCmd);
                        RootShell.Result st = RootShell.run("/product/bin/borag-hid status; echo ''; /product/bin/borag-firewall status");
                        out = r.output + "\n\n" + st.output;
                    } else {
                        RootShell.Result r = RootShell.runCtlAction(ctlAction);
                        out = r.output;
                    }
                } finally {
                    mCtrlBusy = false;
                }
                final String finalOut = out;
                mMain.post(new Runnable() {
                    @Override public void run() {
                        refreshHidBadge();
                        mConsoleText.setText(finalOut);
                    }
                });
            }
        });
    }

    private void refreshSystemStatus() {
        if (mCtrlBusy) return;
        mCtrlBusy = true;
        mConsoleText.setText(R.string.console_loading);
        mExec.execute(new Runnable() {
            @Override public void run() {
                String out;
                try {
                    if (RootShell.hasSu()) {
                        RootShell.Result st = RootShell.run("/product/bin/borag-hid status; echo ''; /product/bin/borag-firewall status");
                        out = st.output;
                    } else {
                        RootShell.Result st = RootShell.runCtlAction("status");
                        out = st.output;
                    }
                } finally {
                    mCtrlBusy = false;
                }
                final String finalOut = out;
                mMain.post(new Runnable() {
                    @Override public void run() {
                        refreshHidBadge();
                        mConsoleText.setText(finalOut);
                    }
                });
            }
        });
    }

    private TextView makeSectionLabel(String text) {
        TextView tv = new TextView(this);
        tv.setText(text);
        tv.setTextColor(cPrimary);
        tv.setTextSize(11.5f);
        tv.setLetterSpacing(0.08f);
        tv.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        return tv;
    }

    private LinearLayout makeCard() {
        LinearLayout c = new LinearLayout(this);
        c.setOrientation(LinearLayout.VERTICAL);
        c.setBackground(roundRect(cSurfaceContainer, dp(24), 0, 0));
        c.setPadding(dp(18), dp(16), dp(18), dp(18));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = dp(12);
        c.setLayoutParams(lp);
        return c;
    }

    private Button makePillButton(String text, int bg, int fg, float sp, int radiusDp) {
        Button b = new Button(this);
        b.setText(text);
        b.setTextColor(fg);
        b.setTextSize(sp);
        b.setAllCaps(false);
        b.setGravity(Gravity.CENTER);
        b.setSingleLine(true);
        b.setEllipsize(android.text.TextUtils.TruncateAt.END);
        b.setStateListAnimator(null);
        b.setBackground(ripplePill(bg, dp(radiusDp)));
        b.setPadding(dp(10), dp(4), dp(10), dp(4));
        return b;
    }

    private RippleDrawable ripplePill(int bgColor, int radiusPx) {
        GradientDrawable content = roundRect(bgColor, radiusPx, 0, 0);
        GradientDrawable mask = roundRect(0xFFFFFFFF, radiusPx, 0, 0);
        return new RippleDrawable(ColorStateList.valueOf(cRipple), content, mask);
    }

    private GradientDrawable roundRect(int color, int radiusPx, int strokePx, int strokeColor) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(color);
        d.setCornerRadius(radiusPx);
        if (strokePx > 0) d.setStroke(strokePx, strokeColor);
        return d;
    }

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }
}
