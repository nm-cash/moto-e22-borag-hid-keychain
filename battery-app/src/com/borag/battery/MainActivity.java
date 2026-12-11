package com.borag.battery;

import android.app.Activity;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.res.ColorStateList;
import android.content.res.Configuration;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.os.BatteryManager;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowInsetsController;
import android.widget.Button;
import android.widget.CompoundButton;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.SeekBar;
import android.widget.Switch;
import android.widget.TextView;
import android.widget.Toast;

import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public class MainActivity extends Activity {

    private static final String SYS_CTL = "/sys/devices/platform/charger/borag_charge_ctl";
    private static final int[] CV_OPTIONS = new int[] { 0, 4200, 4100, 4000 };

    private final ExecutorService mExec = Executors.newSingleThreadExecutor();
    private final Handler mMain = new Handler(Looper.getMainLooper());

    // Material You palette tokens (matching BoragKeychain)
    private int cSurface, cSurfaceCard, cSurfaceHigh, cSurfaceInput, cOutline;
    private int cPrimary, cOnPrimary, cPrimaryContainer, cOnPrimaryContainer;
    private int cSecondaryContainer, cOnSecondaryContainer;
    private int cTertiaryContainer, cOnTertiaryContainer;
    private int cOnSurface, cOnSurfaceVariant, cErrorContainer, cOnErrorContainer, cRipple;

    // Telemetry views
    private TextView mLevelText, mBadgeText, mGuardSummary;
    private TextView mValVolt, mValCurr, mValTemp, mValPower;

    // Control views
    private Switch mEnableSwitch;
    private TextView mStopLabel, mResumeLabel, mTempLabel;
    private SeekBar mStopSeek, mResumeSeek, mTempSeek;
    private Button[] mCvBtns = new Button[CV_OPTIONS.length];
    private Button mBypassBtn, mOnceBtn;

    // State
    private boolean mGuardAvailable = false;
    private boolean mGuardEnable = true;
    private int mStopPct = 80;
    private int mResumePct = 75;
    private int mMaxTemp = 42;
    private int mCvMv = 0;
    private boolean mBypassOn = false;
    private boolean mOnceOn = false;
    private boolean mPausedSoc = false;
    private boolean mPausedTemp = false;
    private boolean mCanCharging = true;
    private boolean mSuppressUi = false;
    private volatile boolean mBusy = false;

    // Live battery snapshot from native ACTION_BATTERY_CHANGED (0 su calls)
    private int mLastLevel = -1;
    private int mLastStatus = BatteryManager.BATTERY_STATUS_UNKNOWN;
    private int mLastPlugged = 0;
    private int mLastVoltMv = 0;
    private int mLastTempDc = 0;

    private final BroadcastReceiver mBattReceiver = new BroadcastReceiver() {
        @Override
        public void onReceive(Context ctx, Intent intent) {
            if (intent == null) return;
            int level = intent.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
            int scale = intent.getIntExtra(BatteryManager.EXTRA_SCALE, 100);
            if (level >= 0 && scale > 0) mLastLevel = (level * 100) / scale;
            mLastStatus = intent.getIntExtra(BatteryManager.EXTRA_STATUS, BatteryManager.BATTERY_STATUS_UNKNOWN);
            mLastPlugged = intent.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0);
            mLastVoltMv = intent.getIntExtra(BatteryManager.EXTRA_VOLTAGE, 0);
            mLastTempDc = intent.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, 0);
            renderTelemetry();
        }
    };

    private final Runnable mTelemetryTick = new Runnable() {
        @Override
        public void run() {
            renderTelemetry();
            mMain.postDelayed(this, 3000);
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        requestWindowFeature(Window.FEATURE_NO_TITLE);
        loadColors();

        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(cSurface);
        scroll.setFillViewport(true);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(16), dp(14), dp(16), dp(24));
        scroll.addView(root, new ScrollView.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        // Header
        root.addView(buildHeader());

        // Card 1: Telemetry
        root.addView(buildTelemetryCard());

        // Card 2: Protection settings
        root.addView(buildProtectionCard());

        // Card 3: Quick actions
        root.addView(buildActionsCard());

        // Longevity footer tip
        TextView tip = new TextView(this);
        tip.setText(R.string.tip_min_floor);
        tip.setTextColor(cOnSurfaceVariant);
        tip.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f);
        tip.setPadding(dp(6), dp(6), dp(6), dp(4));
        root.addView(tip);

        setContentView(scroll);
        applySystemBars();
    }

    @Override
    protected void onResume() {
        super.onResume();
        Intent sticky = registerReceiver(mBattReceiver, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        if (sticky != null) mBattReceiver.onReceive(this, sticky);
        mMain.removeCallbacks(mTelemetryTick);
        mMain.postDelayed(mTelemetryTick, 3000);
        syncFromKernel();
    }

    @Override
    protected void onPause() {
        super.onPause();
        mMain.removeCallbacks(mTelemetryTick);
        try { unregisterReceiver(mBattReceiver); } catch (Exception ignored) {}
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        mExec.shutdownNow();
    }

    private void loadColors() {
        cSurface = getColor(R.color.md_surface);
        cSurfaceCard = getColor(R.color.md_surface_container);
        cSurfaceHigh = getColor(R.color.md_surface_container_high);
        cSurfaceInput = getColor(R.color.md_surface_input);
        cOutline = getColor(R.color.md_outline);
        cPrimary = getColor(R.color.md_primary);
        cOnPrimary = getColor(R.color.md_on_primary);
        cPrimaryContainer = getColor(R.color.md_primary_container);
        cOnPrimaryContainer = getColor(R.color.md_on_primary_container);
        cSecondaryContainer = getColor(R.color.md_secondary_container);
        cOnSecondaryContainer = getColor(R.color.md_on_secondary_container);
        cTertiaryContainer = getColor(R.color.md_tertiary_container);
        cOnTertiaryContainer = getColor(R.color.md_on_tertiary_container);
        cOnSurface = getColor(R.color.md_on_surface);
        cOnSurfaceVariant = getColor(R.color.md_on_surface_variant);
        cErrorContainer = getColor(R.color.md_error_container);
        cOnErrorContainer = getColor(R.color.md_on_error_container);
        cRipple = getColor(R.color.md_ripple);
    }

    private void applySystemBars() {
        Window w = getWindow();
        w.setStatusBarColor(cSurface);
        w.setNavigationBarColor(cSurface);
        boolean night = (getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK)
                == Configuration.UI_MODE_NIGHT_YES;
        View decor = w.getDecorView();
        if (decor != null) {
            WindowInsetsController ctrl = decor.getWindowInsetsController();
            if (ctrl != null) {
                int mask = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS
                        | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
                ctrl.setSystemBarsAppearance(night ? 0 : mask, mask);
            }
        }
    }

    private View buildHeader() {
        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.VERTICAL);
        header.setPadding(dp(4), dp(2), dp(4), dp(12));

        TextView title = new TextView(this);
        title.setText(R.string.app_name);
        title.setTextColor(cOnSurface);
        title.setTextSize(TypedValue.COMPLEX_UNIT_SP, 22f);
        title.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        header.addView(title);

        TextView sub = new TextView(this);
        sub.setText(R.string.app_subtitle);
        sub.setTextColor(cOnSurfaceVariant);
        sub.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
        header.addView(sub);
        return header;
    }

    private View buildTelemetryCard() {
        LinearLayout card = makeCard();

        // Top row: Big percentage + Status Pill
        LinearLayout top = new LinearLayout(this);
        top.setOrientation(LinearLayout.HORIZONTAL);
        top.setGravity(Gravity.CENTER_VERTICAL);

        mLevelText = new TextView(this);
        mLevelText.setText("--%");
        mLevelText.setTextColor(cOnSurface);
        mLevelText.setTextSize(TypedValue.COMPLEX_UNIT_SP, 38f);
        mLevelText.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        top.addView(mLevelText, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        mBadgeText = new TextView(this);
        mBadgeText.setText(R.string.badge_discharging);
        mBadgeText.setTextColor(cOnPrimaryContainer);
        mBadgeText.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
        mBadgeText.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        mBadgeText.setPadding(dp(12), dp(6), dp(12), dp(6));
        mBadgeText.setBackground(roundRect(cPrimaryContainer, dp(16), 0, 0));
        top.addView(mBadgeText);
        card.addView(top);

        // Guard status line
        mGuardSummary = new TextView(this);
        mGuardSummary.setText(R.string.guard_summary_off);
        mGuardSummary.setTextColor(cOnSurfaceVariant);
        mGuardSummary.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f);
        LinearLayout.LayoutParams gsLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        gsLp.topMargin = dp(4);
        gsLp.bottomMargin = dp(12);
        card.addView(mGuardSummary, gsLp);

        // 2x2 Metric Grid
        LinearLayout r1 = new LinearLayout(this);
        r1.setOrientation(LinearLayout.HORIZONTAL);
        r1.setBaselineAligned(false);
        mValVolt = addMetricTile(r1, getString(R.string.metric_voltage), "-- mV", true);
        mValCurr = addMetricTile(r1, getString(R.string.metric_current), "-- mA", false);
        card.addView(r1);

        LinearLayout r2 = new LinearLayout(this);
        r2.setOrientation(LinearLayout.HORIZONTAL);
        r2.setBaselineAligned(false);
        LinearLayout.LayoutParams r2Lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        r2Lp.topMargin = dp(8);
        mValTemp = addMetricTile(r2, getString(R.string.metric_temp), "-- °C", true);
        mValPower = addMetricTile(r2, getString(R.string.metric_power), "-- W", false);
        card.addView(r2, r2Lp);

        return card;
    }

    private TextView addMetricTile(LinearLayout row, String label, String initial, boolean rightGap) {
        LinearLayout tile = new LinearLayout(this);
        tile.setOrientation(LinearLayout.VERTICAL);
        tile.setBackground(roundRect(cSurfaceHigh, dp(16), 0, 0));
        tile.setPadding(dp(12), dp(10), dp(12), dp(10));

        TextView lbl = new TextView(this);
        lbl.setText(label);
        lbl.setTextColor(cOnSurfaceVariant);
        lbl.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11.5f);
        tile.addView(lbl);

        TextView val = new TextView(this);
        val.setText(initial);
        val.setTextColor(cOnSurface);
        val.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16f);
        val.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        LinearLayout.LayoutParams vLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        vLp.topMargin = dp(2);
        tile.addView(val, vLp);

        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        if (rightGap) lp.rightMargin = dp(8);
        row.addView(tile, lp);
        return val;
    }

    private View buildProtectionCard() {
        LinearLayout card = makeCard();
        card.addView(makeSectionLabel(getString(R.string.section_protection)));

        // Master Switch row
        LinearLayout swRow = new LinearLayout(this);
        swRow.setOrientation(LinearLayout.HORIZONTAL);
        swRow.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout.LayoutParams swLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        swLp.topMargin = dp(8);

        LinearLayout swText = new LinearLayout(this);
        swText.setOrientation(LinearLayout.VERTICAL);
        TextView swTitle = new TextView(this);
        swTitle.setText(R.string.switch_enable_title);
        swTitle.setTextColor(cOnSurface);
        swTitle.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f);
        swTitle.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        swText.addView(swTitle);

        TextView swDesc = new TextView(this);
        swDesc.setText(R.string.switch_enable_desc);
        swDesc.setTextColor(cOnSurfaceVariant);
        swDesc.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f);
        swText.addView(swDesc);

        swRow.addView(swText, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        mEnableSwitch = new Switch(this);
        mEnableSwitch.setChecked(mGuardEnable);
        mEnableSwitch.setOnCheckedChangeListener(new CompoundButton.OnCheckedChangeListener() {
            @Override public void onCheckedChanged(CompoundButton b, boolean checked) {
                if (mSuppressUi) return;
                mGuardEnable = checked;
            }
        });
        swRow.addView(mEnableSwitch);
        card.addView(swRow, swLp);

        // Stop threshold slider (60..95)
        mStopLabel = makeSliderLabel(getString(R.string.label_stop_pct, mStopPct));
        card.addView(mStopLabel);
        mStopSeek = makeSeekBar(35, mStopPct - 60);
        mStopSeek.setOnSeekBarChangeListener(new SimpleSeekListener() {
            @Override public void onProgressChanged(SeekBar sb, int progress, boolean fromUser) {
                if (mSuppressUi) return;
                mStopPct = 60 + progress;
                if (mResumePct > mStopPct - 5) {
                    mResumePct = Math.max(50, mStopPct - 5);
                    mSuppressUi = true;
                    mResumeSeek.setProgress(mResumePct - 50);
                    mSuppressUi = false;
                }
                updateSliderLabels();
            }
        });
        card.addView(mStopSeek);

        // Resume threshold slider (50..90)
        mResumeLabel = makeSliderLabel(getString(R.string.label_resume_pct, mResumePct));
        card.addView(mResumeLabel);
        mResumeSeek = makeSeekBar(40, mResumePct - 50);
        mResumeSeek.setOnSeekBarChangeListener(new SimpleSeekListener() {
            @Override public void onProgressChanged(SeekBar sb, int progress, boolean fromUser) {
                if (mSuppressUi) return;
                int val = 50 + progress;
                if (val > mStopPct - 5) {
                    val = Math.max(50, mStopPct - 5);
                    mSuppressUi = true;
                    sb.setProgress(val - 50);
                    mSuppressUi = false;
                }
                mResumePct = val;
                updateSliderLabels();
            }
        });
        card.addView(mResumeSeek);

        // Thermal cutoff slider (38..45)
        mTempLabel = makeSliderLabel(getString(R.string.label_max_temp, mMaxTemp));
        card.addView(mTempLabel);
        mTempSeek = makeSeekBar(7, mMaxTemp - 38);
        mTempSeek.setOnSeekBarChangeListener(new SimpleSeekListener() {
            @Override public void onProgressChanged(SeekBar sb, int progress, boolean fromUser) {
                if (mSuppressUi) return;
                mMaxTemp = 38 + progress;
                updateSliderLabels();
            }
        });
        card.addView(mTempSeek);

        // Hardware CV voltage cap selector
        TextView cvLabel = makeSliderLabel(getString(R.string.label_cv_cap));
        card.addView(cvLabel);

        LinearLayout cvRow = new LinearLayout(this);
        cvRow.setOrientation(LinearLayout.HORIZONTAL);
        cvRow.setBaselineAligned(false);
        LinearLayout.LayoutParams cvLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        cvLp.topMargin = dp(6);

        for (int i = 0; i < CV_OPTIONS.length; i++) {
            final int mv = CV_OPTIONS[i];
            String text = (mv == 0) ? getString(R.string.cv_stock) : String.format(Locale.US, "%.2fV", mv / 1000f);
            Button btn = makePillButton(text, cSurfaceHigh, cOnSurface, 12f, 18);
            btn.setOnClickListener(new View.OnClickListener() {
                @Override public void onClick(View v) {
                    mCvMv = mv;
                    styleCvButtons();
                }
            });
            LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(0, dp(38), 1f);
            if (i < CV_OPTIONS.length - 1) blp.rightMargin = dp(6);
            cvRow.addView(btn, blp);
            mCvBtns[i] = btn;
        }
        card.addView(cvRow, cvLp);
        styleCvButtons();

        // Apply + Reset buttons (50/50)
        LinearLayout btnRow = new LinearLayout(this);
        btnRow.setOrientation(LinearLayout.HORIZONTAL);
        btnRow.setBaselineAligned(false);
        LinearLayout.LayoutParams brLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        brLp.topMargin = dp(14);

        Button applyBtn = makePillButton(getString(R.string.btn_apply), cPrimary, cOnPrimary, 14f, 22);
        applyBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                String cmd = String.format(Locale.US,
                        "/product/bin/borag-charge set enable=%d stop=%d resume=%d max_temp=%d cv_mv=%d",
                        mGuardEnable ? 1 : 0, mStopPct, mResumePct, mMaxTemp, mCvMv);
                runChargeCmd(cmd, true);
            }
        });

        Button resetBtn = makePillButton(getString(R.string.btn_reset), cSecondaryContainer, cOnSecondaryContainer, 13.5f, 22);
        resetBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                runChargeCmd("/product/bin/borag-charge reset", true);
            }
        });

        LinearLayout.LayoutParams half = new LinearLayout.LayoutParams(0, dp(46), 1f);
        half.rightMargin = dp(8);
        btnRow.addView(applyBtn, half);
        btnRow.addView(resetBtn, new LinearLayout.LayoutParams(0, dp(46), 1f));
        card.addView(btnRow, brLp);

        return card;
    }

    private View buildActionsCard() {
        LinearLayout card = makeCard();
        card.addView(makeSectionLabel(getString(R.string.section_actions)));

        TextView desc = new TextView(this);
        desc.setText(R.string.actions_desc);
        desc.setTextColor(cOnSurfaceVariant);
        desc.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f);
        LinearLayout.LayoutParams dLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        dLp.topMargin = dp(6);
        dLp.bottomMargin = dp(12);
        card.addView(desc, dLp);

        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setBaselineAligned(false);

        mBypassBtn = makePillButton(getString(R.string.btn_bypass_off), cPrimaryContainer, cOnPrimaryContainer, 13f, 22);
        mBypassBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                int next = mBypassOn ? 0 : 1;
                runChargeCmd("/product/bin/borag-charge bypass " + next, false);
            }
        });

        mOnceBtn = makePillButton(getString(R.string.btn_once_off), cTertiaryContainer, cOnTertiaryContainer, 13f, 22);
        mOnceBtn.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                int next = mOnceOn ? 0 : 1;
                runChargeCmd("/product/bin/borag-charge once " + next, false);
            }
        });

        LinearLayout.LayoutParams half = new LinearLayout.LayoutParams(0, dp(46), 1f);
        half.rightMargin = dp(8);
        row.addView(mBypassBtn, half);
        row.addView(mOnceBtn, new LinearLayout.LayoutParams(0, dp(46), 1f));
        card.addView(row);

        return card;
    }

    private void syncFromKernel() {
        if (mBusy) return;
        mBusy = true;
        mExec.execute(new Runnable() {
            @Override public void run() {
                final RootShell.Result r = RootShell.run("cat " + SYS_CTL);
                mMain.post(new Runnable() {
                    @Override public void run() {
                        mBusy = false;
                        if (r.code == 0 && r.output != null && r.output.contains("stop=")) {
                            parseKernelLine(r.output);
                            mGuardAvailable = true;
                        } else {
                            mGuardAvailable = false;
                        }
                        applyStateToControls();
                        renderTelemetry();
                    }
                });
            }
        });
    }

    private void runChargeCmd(final String cmd, final boolean showSavedToast) {
        if (mBusy) return;
        mBusy = true;
        mExec.execute(new Runnable() {
            @Override public void run() {
                final RootShell.Result r = RootShell.run(cmd + " && cat " + SYS_CTL);
                mMain.post(new Runnable() {
                    @Override public void run() {
                        mBusy = false;
                        if (r.code == 0 && r.output != null && r.output.contains("stop=")) {
                            String[] lines = r.output.split("\n");
                            parseKernelLine(lines[lines.length - 1]);
                            mGuardAvailable = true;
                            applyStateToControls();
                            renderTelemetry();
                            if (showSavedToast) {
                                Toast.makeText(MainActivity.this, R.string.status_saved, Toast.LENGTH_SHORT).show();
                            }
                        } else {
                            Toast.makeText(MainActivity.this,
                                    getString(R.string.status_error, r.output != null ? r.output : "failed"),
                                    Toast.LENGTH_SHORT).show();
                        }
                    }
                });
            }
        });
    }

    private void parseKernelLine(String line) {
        String[] parts = line.trim().split("\\s+");
        for (String p : parts) {
            int eq = p.indexOf('=');
            if (eq <= 0) continue;
            String k = p.substring(0, eq);
            String v = p.substring(eq + 1);
            try {
                int iv = Integer.parseInt(v);
                if ("enable".equals(k)) mGuardEnable = (iv != 0);
                else if ("stop".equals(k)) mStopPct = Math.max(60, Math.min(95, iv));
                else if ("resume".equals(k)) mResumePct = Math.max(50, Math.min(90, iv));
                else if ("max_temp".equals(k)) mMaxTemp = Math.max(38, Math.min(45, iv));
                else if ("cv_mv".equals(k)) mCvMv = iv;
                else if ("bypass".equals(k)) mBypassOn = (iv != 0);
                else if ("once".equals(k)) mOnceOn = (iv != 0);
                else if ("paused_soc".equals(k)) mPausedSoc = (iv != 0);
                else if ("paused_temp".equals(k)) mPausedTemp = (iv != 0);
                else if ("can_charging".equals(k)) mCanCharging = (iv != 0);
            } catch (NumberFormatException ignored) {}
        }
    }

    private void applyStateToControls() {
        mSuppressUi = true;
        mEnableSwitch.setChecked(mGuardEnable);
        mStopSeek.setProgress(Math.max(0, Math.min(35, mStopPct - 60)));
        mResumeSeek.setProgress(Math.max(0, Math.min(40, mResumePct - 50)));
        mTempSeek.setProgress(Math.max(0, Math.min(7, mMaxTemp - 38)));
        mSuppressUi = false;
        updateSliderLabels();
        styleCvButtons();
        styleActionButtons();
    }

    private void updateSliderLabels() {
        mStopLabel.setText(getString(R.string.label_stop_pct, mStopPct));
        mResumeLabel.setText(getString(R.string.label_resume_pct, mResumePct));
        mTempLabel.setText(getString(R.string.label_max_temp, mMaxTemp));
    }

    private void styleCvButtons() {
        for (int i = 0; i < CV_OPTIONS.length; i++) {
            boolean sel = (CV_OPTIONS[i] == mCvMv);
            int bg = sel ? cPrimary : cSurfaceHigh;
            int fg = sel ? cOnPrimary : cOnSurface;
            mCvBtns[i].setBackground(pillRipple(bg, dp(18)));
            mCvBtns[i].setTextColor(fg);
        }
    }

    private void styleActionButtons() {
        if (mBypassOn) {
            mBypassBtn.setText(R.string.btn_bypass_on);
            mBypassBtn.setBackground(pillRipple(cPrimary, dp(22)));
            mBypassBtn.setTextColor(cOnPrimary);
        } else {
            mBypassBtn.setText(R.string.btn_bypass_off);
            mBypassBtn.setBackground(pillRipple(cPrimaryContainer, dp(22)));
            mBypassBtn.setTextColor(cOnPrimaryContainer);
        }

        if (mOnceOn) {
            mOnceBtn.setText(R.string.btn_once_on);
            mOnceBtn.setBackground(pillRipple(cPrimary, dp(22)));
            mOnceBtn.setTextColor(cOnPrimary);
        } else {
            mOnceBtn.setText(R.string.btn_once_off);
            mOnceBtn.setBackground(pillRipple(cTertiaryContainer, dp(22)));
            mOnceBtn.setTextColor(cOnTertiaryContainer);
        }
    }

    private void renderTelemetry() {
        if (mLastLevel >= 0) {
            mLevelText.setText(mLastLevel + "%");
        }
        BatteryManager bm = (BatteryManager) getSystemService(BATTERY_SERVICE);
        int currUa = 0;
        if (bm != null) {
            currUa = bm.getIntProperty(BatteryManager.BATTERY_PROPERTY_CURRENT_NOW);
        }
        // On MTK gauge: negative current_now = charging into battery, positive = discharging
        int currMa = currUa / 1000;
        float tempC = mLastTempDc / 10f;
        float powerW = (Math.abs(currMa) * (mLastVoltMv / 1000f)) / 1000f;

        mValVolt.setText(mLastVoltMv > 0 ? (mLastVoltMv + " mV") : "-- mV");
        mValCurr.setText(currMa + " mA");
        mValTemp.setText(String.format(Locale.US, "%.1f °C", tempC));
        mValPower.setText(String.format(Locale.US, "%.2f W", powerW));

        // Status badge logic
        boolean plugged = (mLastPlugged != 0);
        int badgeBg = cPrimaryContainer;
        int badgeFg = cOnPrimaryContainer;
        int badgeStr = R.string.badge_discharging;

        if (plugged && mPausedTemp) {
            badgeStr = R.string.badge_thermal;
            badgeBg = cErrorContainer;
            badgeFg = cOnErrorContainer;
        } else if (plugged && (mBypassOn || mPausedSoc || !mCanCharging)) {
            badgeStr = R.string.badge_bypass;
            badgeBg = cTertiaryContainer;
            badgeFg = cOnTertiaryContainer;
        } else if (mLastStatus == BatteryManager.BATTERY_STATUS_FULL) {
            badgeStr = R.string.badge_full;
            badgeBg = cSecondaryContainer;
            badgeFg = cOnSecondaryContainer;
        } else if (plugged || mLastStatus == BatteryManager.BATTERY_STATUS_CHARGING) {
            badgeStr = R.string.badge_charging;
            badgeBg = cPrimaryContainer;
            badgeFg = cOnPrimaryContainer;
        } else if (mLastLevel >= 0 && mLastLevel <= 20) {
            badgeStr = R.string.badge_low;
            badgeBg = cErrorContainer;
            badgeFg = cOnErrorContainer;
        } else {
            badgeStr = R.string.badge_discharging;
            badgeBg = cSurfaceHigh;
            badgeFg = cOnSurface;
        }
        mBadgeText.setText(badgeStr);
        mBadgeText.setBackground(roundRect(badgeBg, dp(16), 0, 0));
        mBadgeText.setTextColor(badgeFg);

        // Guard summary line
        if (!mGuardAvailable) {
            mGuardSummary.setText(R.string.guard_unavailable);
        } else if (mBypassOn) {
            mGuardSummary.setText(R.string.guard_summary_bypass);
        } else if (mOnceOn) {
            mGuardSummary.setText(R.string.guard_summary_once);
        } else if (mGuardEnable) {
            mGuardSummary.setText(getString(R.string.guard_summary_on, mStopPct, mResumePct, mMaxTemp));
        } else {
            mGuardSummary.setText(R.string.guard_summary_off);
        }
    }

    private LinearLayout makeCard() {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(roundRect(cSurfaceCard, dp(24), 0, 0));
        card.setPadding(dp(16), dp(16), dp(16), dp(16));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = dp(12);
        card.setLayoutParams(lp);
        return card;
    }

    private TextView makeSectionLabel(String text) {
        TextView tv = new TextView(this);
        tv.setText(text);
        tv.setTextColor(cPrimary);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11.5f);
        tv.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        tv.setLetterSpacing(0.08f);
        return tv;
    }

    private TextView makeSliderLabel(String text) {
        TextView tv = new TextView(this);
        tv.setText(text);
        tv.setTextColor(cOnSurface);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.5f);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dp(12);
        tv.setLayoutParams(lp);
        return tv;
    }

    private SeekBar makeSeekBar(int max, int progress) {
        SeekBar sb = new SeekBar(this);
        sb.setMax(max);
        sb.setProgress(Math.max(0, Math.min(max, progress)));
        sb.setProgressTintList(ColorStateList.valueOf(cPrimary));
        sb.setThumbTintList(ColorStateList.valueOf(cPrimary));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dp(2);
        sb.setLayoutParams(lp);
        return sb;
    }

    private Button makePillButton(String text, int bg, int fg, float sp, int radiusDp) {
        Button b = new Button(this);
        b.setText(text);
        b.setAllCaps(false);
        b.setTextColor(fg);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        b.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        b.setGravity(Gravity.CENTER);
        b.setSingleLine(true);
        b.setEllipsize(TextUtils.TruncateAt.END);
        b.setPadding(dp(10), 0, dp(10), 0);
        b.setStateListAnimator(null);
        b.setBackground(pillRipple(bg, dp(radiusDp)));
        return b;
    }

    private GradientDrawable roundRect(int fill, int radiusPx, int strokeWidth, int strokeColor) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(fill);
        d.setCornerRadius(radiusPx);
        if (strokeWidth > 0) d.setStroke(strokeWidth, strokeColor);
        return d;
    }

    private RippleDrawable pillRipple(int fill, int radiusPx) {
        return new RippleDrawable(ColorStateList.valueOf(cRipple), roundRect(fill, radiusPx, 0, 0), null);
    }

    private int dp(int v) {
        return Math.round(TypedValue.applyDimension(
                TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics()));
    }

    private abstract static class SimpleSeekListener implements SeekBar.OnSeekBarChangeListener {
        @Override public void onStartTrackingTouch(SeekBar seekBar) {}
        @Override public void onStopTrackingTouch(SeekBar seekBar) {}
    }
}
