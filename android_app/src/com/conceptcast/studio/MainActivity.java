package com.conceptcast.studio;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.text.InputType;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.webkit.JavascriptInterface;
import android.webkit.JsResult;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;

/**
 * Always-available native Android shell for Cutaway Lab Shorts Studio (v2.0.0).
 * Bundles the entire web app inside assets/www/ so the app opens immediately even with
 * no internet or when the PC is powered off, caches Shorts locally, queues new topics
 * and approvals offline, and auto-syncs whenever the configured studio server is reachable.
 */
public class MainActivity extends Activity {

    private static final String PREFS_NAME = "conceptcast_prefs";
    private static final String KEY_SERVER_URL = "server_url";
    private static final String KEY_LAST_VERSION = "app_version_code";
    private static final int APP_VERSION_CODE = 6;
    private static final String APP_VERSION_NAME = "2.1.0";
    private static final String BUNDLED_URL = "file:///android_asset/www/index.html";
    private static final String DEFAULT_SERVER_URL = "http://10.27.255.103:8000";
    private static final int FILE_CHOOSER_CODE = 1001;

    private static final int COLOR_BG = Color.parseColor("#11161D");
    private static final int COLOR_BAR = Color.parseColor("#0D1218");
    private static final int COLOR_SURFACE = Color.parseColor("#18202A");
    private static final int COLOR_BORDER = Color.parseColor("#2B3746");
    private static final int COLOR_INK = Color.parseColor("#F2F5F8");
    private static final int COLOR_MUTED = Color.parseColor("#A4B2C2");

    private SharedPreferences prefs;
    private FrameLayout rootContainer;
    private LinearLayout mainColumn;
    private WebView webView;
    private TextView serverBarText;
    private ProgressBar loadingBar;

    private View customVideoView;
    private WebChromeClient.CustomViewCallback customViewCallback;
    private ValueCallback<Uri[]> filePathCallback;

    private String currentServerUrl;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        prefs = getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
        currentServerUrl = normalizeUrl(prefs.getString(KEY_SERVER_URL, DEFAULT_SERVER_URL));

        buildUi();
        setupWebView();

        int lastVer = prefs.getInt(KEY_LAST_VERSION, 0);
        if (lastVer != APP_VERSION_CODE) {
            webView.clearCache(true);
            prefs.edit().putInt(KEY_LAST_VERSION, APP_VERSION_CODE).apply();
        }
        loadBundledStudio();
    }

    private int dp(int value) {
        return Math.round(TypedValue.applyDimension(
                TypedValue.COMPLEX_UNIT_DIP, value, getResources().getDisplayMetrics()));
    }

    private GradientDrawable roundedBg(int fillColor, int strokeColor, int radiusDp, int strokeDp) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(fillColor);
        d.setCornerRadius(dp(radiusDp));
        if (strokeDp > 0) {
            d.setStroke(dp(strokeDp), strokeColor);
        }
        return d;
    }

    private void buildUi() {
        rootContainer = new FrameLayout(this);
        rootContainer.setBackgroundColor(COLOR_BG);

        mainColumn = new LinearLayout(this);
        mainColumn.setOrientation(LinearLayout.VERTICAL);
        mainColumn.setBackgroundColor(COLOR_BG);

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            rootContainer.setOnApplyWindowInsetsListener((v, insets) -> {
                android.graphics.Insets sys = insets.getInsets(
                        WindowInsets.Type.systemBars() | WindowInsets.Type.ime());
                mainColumn.setPadding(sys.left, sys.top, sys.right, sys.bottom);
                return insets;
            });
        } else {
            mainColumn.setFitsSystemWindows(true);
        }

        // Slim native connection bar for switching LAN IP / Tailscale / HTTPS tunnel URL
        LinearLayout topBar = new LinearLayout(this);
        topBar.setOrientation(LinearLayout.HORIZONTAL);
        topBar.setGravity(Gravity.CENTER_VERTICAL);
        topBar.setBackgroundColor(COLOR_BAR);
        topBar.setPadding(dp(12), dp(4), dp(8), dp(4));
        topBar.setMinimumHeight(dp(42));

        serverBarText = new TextView(this);
        serverBarText.setTextColor(COLOR_MUTED);
        serverBarText.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        serverBarText.setSingleLine(true);
        serverBarText.setText(shortHost(currentServerUrl));
        LinearLayout.LayoutParams hostLp = new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        topBar.addView(serverBarText, hostLp);

        Button serverBtn = new Button(this);
        serverBtn.setText("Server");
        serverBtn.setAllCaps(false);
        serverBtn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        serverBtn.setTextColor(COLOR_INK);
        serverBtn.setBackground(roundedBg(COLOR_SURFACE, COLOR_BORDER, 6, 1));
        serverBtn.setPadding(dp(10), 0, dp(10), 0);
        LinearLayout.LayoutParams btnLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, dp(32));
        btnLp.rightMargin = dp(6);
        serverBtn.setOnClickListener(v -> showServerDialog());
        topBar.addView(serverBtn, btnLp);

        Button syncBtn = new Button(this);
        syncBtn.setText("Sync");
        syncBtn.setAllCaps(false);
        syncBtn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        syncBtn.setTextColor(COLOR_INK);
        syncBtn.setBackground(roundedBg(COLOR_SURFACE, COLOR_BORDER, 6, 1));
        syncBtn.setPadding(dp(10), 0, dp(10), 0);
        LinearLayout.LayoutParams rLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, dp(32));
        syncBtn.setOnClickListener(v -> webView.evaluateJavascript(
                "if (window.CutawayApp) { window.CutawayApp.syncNow(); window.CutawayApp.refresh(); }", null));
        topBar.addView(syncBtn, rLp);

        mainColumn.addView(topBar, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        View divider = new View(this);
        divider.setBackgroundColor(COLOR_BORDER);
        mainColumn.addView(divider, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(1)));

        loadingBar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        loadingBar.setMax(100);
        loadingBar.setVisibility(View.GONE);
        mainColumn.addView(loadingBar, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(3)));

        webView = new WebView(this);
        webView.setBackgroundColor(COLOR_BG);
        mainColumn.addView(webView, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        rootContainer.addView(mainColumn, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        setContentView(rootContainer);
    }

    @SuppressLint({"SetJavaScriptEnabled", "AddJavascriptInterface"})
    private void setupWebView() {
        WebSettings ws = webView.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setDatabaseEnabled(true);
        ws.setMediaPlaybackRequiresUserGesture(false);
        ws.setAllowFileAccess(true);
        ws.setAllowContentAccess(true);
        ws.setAllowFileAccessFromFileURLs(true);
        ws.setAllowUniversalAccessFromFileURLs(true);
        ws.setLoadWithOverviewMode(true);
        ws.setUseWideViewPort(true);
        ws.setBuiltInZoomControls(false);
        ws.setMixedContentMode(WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE);
        ws.setCacheMode(WebSettings.LOAD_DEFAULT);

        // Expose native bridge synchronously so app.js knows the server URL on first frame
        webView.addJavascriptInterface(new CutawayNativeBridge(), "CutawayNative");

        webView.setDownloadListener((url, userAgent, contentDisposition, mimetype, contentLength) -> {
            try {
                startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
            } catch (Exception ex) {
                Toast.makeText(MainActivity.this, "No app available to handle download.", Toast.LENGTH_SHORT).show();
            }
        });

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                String scheme = uri.getScheme() != null ? uri.getScheme() : "";
                if ("file".equalsIgnoreCase(scheme)) {
                    return false;
                }
                String targetHost = uri.getHost() != null ? uri.getHost() : "";
                String studioHost = Uri.parse(currentServerUrl).getHost();
                if (studioHost != null && studioHost.equalsIgnoreCase(targetHost)
                        && uri.getPath() != null && uri.getPath().startsWith("/api/apk")) {
                    // Send APK updates to Android browser / installer handler
                    openExternal(uri);
                    return true;
                }
                // Open external links (such as published YouTube videos) in YouTube/browser app
                openExternal(uri);
                return true;
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                loadingBar.setVisibility(View.GONE);
            }
        });

        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onProgressChanged(WebView view, int newProgress) {
                if (newProgress >= 100) {
                    loadingBar.setVisibility(View.GONE);
                } else {
                    loadingBar.setVisibility(View.VISIBLE);
                    loadingBar.setProgress(newProgress);
                }
            }

            @Override
            public boolean onShowFileChooser(WebView webView, ValueCallback<Uri[]> callback,
                                             FileChooserParams params) {
                if (filePathCallback != null) {
                    filePathCallback.onReceiveValue(null);
                }
                filePathCallback = callback;
                try {
                    Intent intent = params.createIntent();
                    startActivityForResult(intent, FILE_CHOOSER_CODE);
                    return true;
                } catch (Exception e) {
                    filePathCallback = null;
                    Toast.makeText(MainActivity.this, "Could not open file picker.", Toast.LENGTH_SHORT).show();
                    return false;
                }
            }

            @Override
            public void onShowCustomView(View view, CustomViewCallback callback) {
                if (customVideoView != null) {
                    callback.onCustomViewHidden();
                    return;
                }
                customVideoView = view;
                customViewCallback = callback;
                mainColumn.setVisibility(View.GONE);
                rootContainer.addView(view, new FrameLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
            }

            @Override
            public void onHideCustomView() {
                if (customVideoView == null) return;
                rootContainer.removeView(customVideoView);
                customVideoView = null;
                mainColumn.setVisibility(View.VISIBLE);
                if (customViewCallback != null) {
                    customViewCallback.onCustomViewHidden();
                    customViewCallback = null;
                }
            }

            @Override
            public boolean onJsAlert(WebView view, String url, String message, JsResult result) {
                new AlertDialog.Builder(MainActivity.this)
                        .setTitle("Cutaway Lab")
                        .setMessage(message)
                        .setPositiveButton("OK", (d, w) -> result.confirm())
                        .setOnCancelListener(d -> result.cancel())
                        .show();
                return true;
            }

            @Override
            public boolean onJsConfirm(WebView view, String url, String message, JsResult result) {
                new AlertDialog.Builder(MainActivity.this)
                        .setTitle("Confirm")
                        .setMessage(message)
                        .setPositiveButton("Yes", (d, w) -> result.confirm())
                        .setNegativeButton("Cancel", (d, w) -> result.cancel())
                        .setOnCancelListener(d -> result.cancel())
                        .show();
                return true;
            }
        });
    }

    private void loadBundledStudio() {
        serverBarText.setText(shortHost(currentServerUrl));
        webView.loadUrl(BUNDLED_URL);
    }

    private void openExternal(Uri uri) {
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, uri));
        } catch (Exception ex) {
            Toast.makeText(MainActivity.this, "No app available to open link.", Toast.LENGTH_SHORT).show();
        }
    }

    private void showServerDialog() {
        LinearLayout wrap = new LinearLayout(this);
        wrap.setOrientation(LinearLayout.VERTICAL);
        wrap.setPadding(dp(20), dp(10), dp(20), dp(4));

        TextView hint = new TextView(this);
        hint.setText("Enter your PC Wi-Fi URL, Tailscale IP, or HTTPS tunnel URL (e.g. https://...trycloudflare.com). The app still works offline when unreachable.");
        hint.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        hint.setTextColor(COLOR_MUTED);
        wrap.addView(hint);

        EditText input = new EditText(this);
        input.setInputType(InputType.TYPE_TEXT_VARIATION_URI);
        input.setSingleLine(true);
        input.setText(currentServerUrl);
        input.setSelection(input.getText().length());
        LinearLayout.LayoutParams ip = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        ip.topMargin = dp(10);
        wrap.addView(input, ip);

        new AlertDialog.Builder(this)
                .setTitle("Studio Server URL")
                .setView(wrap)
                .setPositiveButton("Save & Sync", (d, w) -> {
                    String entered = normalizeUrl(input.getText().toString());
                    currentServerUrl = entered;
                    prefs.edit().putString(KEY_SERVER_URL, entered).apply();
                    serverBarText.setText(shortHost(entered));
                    String escaped = entered.replace("\\", "\\\\").replace("'", "\\'");
                    webView.evaluateJavascript(
                            "if (window.CutawayApp) { window.CutawayApp.setServerUrl('" + escaped + "'); }",
                            null);
                })
                .setNegativeButton("Cancel", null)
                .show();
    }

    private String normalizeUrl(String raw) {
        String s = raw == null ? "" : raw.trim();
        if (s.isEmpty()) return DEFAULT_SERVER_URL;
        if (!s.startsWith("http://") && !s.startsWith("https://")) {
            s = "http://" + s;
        }
        while (s.endsWith("/") && s.length() > 8) {
            s = s.substring(0, s.length() - 1);
        }
        return s;
    }

    private String shortHost(String url) {
        Uri u = Uri.parse(url);
        if (u.getHost() == null) return "Cutaway Lab (offline ready)";
        int port = u.getPort();
        String host = u.getHost();
        if (port > 0 && port != 80 && port != 443) {
            return "Studio: " + host + ":" + port;
        }
        return "Studio: " + host;
    }

    private class CutawayNativeBridge {
        @JavascriptInterface
        public String getServerUrl() {
            return currentServerUrl;
        }

        @JavascriptInterface
        public void setServerUrl(String url) {
            final String clean = normalizeUrl(url);
            currentServerUrl = clean;
            prefs.edit().putString(KEY_SERVER_URL, clean).apply();
            runOnUiThread(() -> serverBarText.setText(shortHost(clean)));
        }

        @JavascriptInterface
        public String getAppVersion() {
            return APP_VERSION_NAME;
        }

        @JavascriptInterface
        public void openExternalUrl(String url) {
            if (url == null || url.trim().isEmpty()) return;
            runOnUiThread(() -> openExternal(Uri.parse(url.trim())));
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        if (requestCode == FILE_CHOOSER_CODE && filePathCallback != null) {
            Uri[] results = null;
            if (resultCode == Activity.RESULT_OK && data != null) {
                if (data.getData() != null) {
                    results = new Uri[]{data.getData()};
                } else if (data.getClipData() != null && data.getClipData().getItemCount() > 0) {
                    int n = data.getClipData().getItemCount();
                    results = new Uri[n];
                    for (int i = 0; i < n; i++) {
                        results[i] = data.getClipData().getItemAt(i).getUri();
                    }
                }
            }
            filePathCallback.onReceiveValue(results);
            filePathCallback = null;
            return;
        }
        super.onActivityResult(requestCode, resultCode, data);
    }

    @Override
    public void onBackPressed() {
        if (customVideoView != null) {
            webView.getWebChromeClient().onHideCustomView();
            return;
        }
        if (webView.canGoBack()) {
            webView.goBack();
            return;
        }
        super.onBackPressed();
    }
}
