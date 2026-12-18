package com.memorydepot.converter;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.ContentValues;
import android.content.ComponentName;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.PowerManager;
import android.provider.DocumentsContract;
import android.provider.MediaStore;
import android.provider.OpenableColumns;
import android.provider.Settings;
import android.util.Log;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.webkit.ConsoleMessage;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.TextView;
import android.widget.Toast;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

public class MainActivity extends Activity {
    private static final String TAG = "MemoryDepot";
    // 构建修订标记：仅用于识别衍生构建，不参与任何逻辑。
    private static final String BUILD_REV = "mdx-8f3c1d7a-7f19";
    private static final int REQ_FILE = 1001;
    private static final int REQ_PICK = 1002;
    private static final int REQ_DIR = 1003;
    private static final String PREFS = "memorydepot_prefs";
    private static final String KEY_TREE = "save_tree";
    private static final String KEY_TREE_LABEL = "save_tree_label";

    private static volatile MainActivity currentActivity;
    private static volatile String pendingResultCall;
    private static volatile boolean busy;

    private FrameLayout root;
    private WebView webView;
    private ValueCallback<Uri[]> fileCallback;
    private int port;

    private Uri pickedUri;
    private File pickedCache;
    private String pickedName = "";
    private long pickedSize = -1;
    private Uri saveTreeUri;
    private String saveTreeLabel;
    private Uri lastSavedUri;
    private String lastSavedPath;

    private PowerManager.WakeLock wakeLock;
    private volatile boolean pollProgress;
    private Thread progressPoller;
    private volatile boolean resumed;
    private volatile boolean pageLoaded;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        Log.d(TAG, "build " + BUILD_REV);
        super.onCreate(savedInstanceState);
        currentActivity = this;
        SharedPreferences prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        String storedTree = prefs.getString(KEY_TREE, null);
        if (storedTree != null) {
            saveTreeUri = Uri.parse(storedTree);
            saveTreeLabel = prefs.getString(KEY_TREE_LABEL, t("已选文件夹", "Selected folder"));
        }
        root = new FrameLayout(this);
        TextView loading = new TextView(this);
        loading.setText(t("正在启动转换服务…", "Starting conversion service…"));
        loading.setTextSize(18);
        loading.setGravity(android.view.Gravity.CENTER);
        root.addView(loading, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        setContentView(root);

        new Thread(() -> {
            try {
                if (!Python.isStarted()) {
                    Python.start(new AndroidPlatform(getApplicationContext()));
                }
                PyObject module = Python.getInstance().getModule("android_boot");
                File external = getExternalFilesDir(null);
                String tempDir = external != null ? external.getAbsolutePath() : "";
                port = module.callAttr("start", tempDir).toInt();
                runOnUiThread(this::showWebView);
            } catch (Throwable error) {
                Log.e(TAG, "Python start failed", error);
                runOnUiThread(() -> loading.setText(t("启动失败：", "Start failed: ") + error));
            }
        }, "memorydepot-python").start();

        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(
                    new String[]{Manifest.permission.POST_NOTIFICATIONS}, 1004);
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        resumed = true;
        pushBackgroundStatus();
        if (pendingResultCall != null && pageLoaded && webView != null) {
            js(pendingResultCall);
            pendingResultCall = null;
        }
        resumeWatchingIfBusy();
    }

    /** Activity 重建后仍在转换：重新接上进度，避免页面看起来什么都没发生。 */
    private void resumeWatchingIfBusy() {
        if (!busy || !pageLoaded || webView == null) {
            return;
        }
        js("window.androidOnStatus('" + t("转换正在进行，进度会继续更新…", "Conversion is running; progress keeps updating…") + "')");
        if (progressPoller == null) {
            startProgressPoller();
        }
    }

    @Override
    protected void onPause() {
        resumed = false;
        super.onPause();
    }

    private void showWebView() {
        webView = new WebView(this);
        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(true);
        settings.setAllowContentAccess(true);
        settings.setDatabaseEnabled(true);
        settings.setCacheMode(WebSettings.LOAD_NO_CACHE);

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                if (uri == null || "127.0.0.1".equals(uri.getHost())) {
                    return false;
                }
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, uri));
                } catch (Throwable ignored) {
                }
                return true;
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                pageLoaded = true;
                pushSaveDir();
                pushBackgroundStatus();
                if (pendingResultCall != null) {
                    js(pendingResultCall);
                    pendingResultCall = null;
                }
                resumeWatchingIfBusy();
            }
        });
        webView.addJavascriptInterface(new Bridge(), "AndroidBridge");

        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback,
                                             FileChooserParams params) {
                if (fileCallback != null) {
                    fileCallback.onReceiveValue(null);
                }
                fileCallback = callback;
                startPicker(REQ_FILE);
                return true;
            }

            @Override
            public boolean onConsoleMessage(ConsoleMessage message) {
                Log.d(TAG + "JS", message.message() + " @" + message.lineNumber());
                return true;
            }
        });

        webView.setDownloadListener((url, userAgent, contentDisposition, mimeType, length) ->
                new Thread(() -> {
                    try {
                        String saved = saveUrlToDownloads(url);
                        toast(t("已保存：", "Saved: ") + saved);
                    } catch (Throwable error) {
                        Log.e(TAG, "download failed", error);
                        toast(t("保存失败：", "Save failed: ") + error.getMessage());
                    }
                }, "memorydepot-download").start());

        root.removeAllViews();
        root.addView(webView, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        // 语言：优先用系统语言；用户手动切换过（cookie 里有 md_lang）就不再覆盖。
        String baseUrl = "http://127.0.0.1:" + port + "/";
        String url = baseUrl;
        String cookie = android.webkit.CookieManager.getInstance().getCookie(baseUrl);
        if (cookie == null || !cookie.contains("md_lang=")) {
            String language = java.util.Locale.getDefault().getLanguage();
            if (language != null && language.toLowerCase().startsWith("zh")) {
                url = baseUrl + "?lang=zh";
            } else {
                url = baseUrl + "?lang=en";
            }
        }
        webView.loadUrl(url);
    }

    private void startPicker(int requestCode) {
        Intent intent = new Intent(Intent.ACTION_GET_CONTENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("*/*");
        try {
            intent.putExtra(DocumentsContract.EXTRA_INITIAL_URI,
                    DocumentsContract.buildDocumentUri(
                            "com.android.externalstorage.documents", "primary:Download"));
        } catch (Exception ignored) {
        }
        try {
            startActivityForResult(Intent.createChooser(intent, t("选择备份 ZIP", "Choose a backup ZIP")), requestCode);
        } catch (Exception error) {
            Log.e(TAG, "file chooser failed", error);
            fileCallback = null;
            toast(t("无法打开文件选择器", "Cannot open the file picker"));
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        if (requestCode == REQ_FILE) {
            Uri[] result = null;
            if (resultCode == RESULT_OK && data != null && data.getData() != null) {
                result = new Uri[]{data.getData()};
            }
            if (fileCallback != null) {
                fileCallback.onReceiveValue(result);
                fileCallback = null;
            }
            return;
        }
        if (requestCode == REQ_DIR) {
            if (resultCode == RESULT_OK && data != null && data.getData() != null) {
                Uri tree = data.getData();
                int flags = data.getFlags() & (Intent.FLAG_GRANT_READ_URI_PERMISSION
                        | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
                try {
                    getContentResolver().takePersistableUriPermission(tree, flags);
                } catch (Exception error) {
                    Log.w(TAG, "persist folder permission failed", error);
                }
                saveTreeUri = tree;
                saveTreeLabel = queryTreeLabel(tree);
                getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                        .putString(KEY_TREE, tree.toString())
                        .putString(KEY_TREE_LABEL, saveTreeLabel)
                        .apply();
                pushSaveDir();
                toast(t("保存位置已改为：", "Save location changed to: ") + saveTreeLabel);
            }
            return;
        }
        if (requestCode == REQ_PICK) {
            if (resultCode != RESULT_OK || data == null || data.getData() == null) {
                return;
            }
            final Uri uri = data.getData();
            new Thread(() -> preparePicked(uri), "memorydepot-pick").start();
            return;
        }
        super.onActivityResult(requestCode, resultCode, data);
    }

    private void preparePicked(Uri uri) {
        try {
            pickedUri = null;
            pickedSize = -1;
            if (pickedCache != null && pickedCache.isFile()) {
                //noinspection ResultOfMethodCallIgnored
                pickedCache.delete();
            }
            pickedCache = null;
            String name = queryString(uri, OpenableColumns.DISPLAY_NAME);
            if (name == null || name.isEmpty()) {
                name = "backup.zip";
            }
            long size = queryLong(uri, OpenableColumns.SIZE);
            File cache = null;
            if (size <= 0) {
                // 某些网盘/文件提供方不返回大小，先落到缓存拿到真实长度。
                cache = copyToCache(uri);
                size = cache.length();
            }
            pickedUri = uri;
            pickedCache = cache;
            pickedName = name;
            pickedSize = size;
            final String jsName = name;
            final long jsSize = size;
            js("window.androidOnFile(" + JSONObject.quote(jsName) + "," + jsSize + ")");
        } catch (Throwable error) {
            Log.e(TAG, "prepare picked failed", error);
            fail(t("无法读取所选文件：", "Cannot read the selected file: ") + error.getMessage());
        }
    }

    private File copyToCache(Uri uri) throws IOException {
        File dir = new File(getCacheDir(), "picked");
        if (!dir.exists() && !dir.mkdirs()) {
            throw new IOException(t("无法创建缓存目录", "Cannot create the cache directory"));
        }
        File file = File.createTempFile("backup-", ".zip", dir);
        InputStream in = getContentResolver().openInputStream(uri);
        if (in == null) {
            throw new IOException(t("文件提供方无法读取该文件", "The file provider cannot read this file"));
        }
        try (InputStream source = in; OutputStream out = new FileOutputStream(file)) {
            copy(source, out, 0, null);
        }
        return file;
    }

    private String queryString(Uri uri, String column) {
        try (Cursor cursor = getContentResolver().query(uri, new String[]{column},
                null, null, null)) {
            if (cursor != null && cursor.moveToFirst()) {
                int index = cursor.getColumnIndex(column);
                if (index >= 0 && !cursor.isNull(index)) {
                    return cursor.getString(index);
                }
            }
        } catch (Exception ignored) {
        }
        return null;
    }

    private long queryLong(Uri uri, String column) {
        try (Cursor cursor = getContentResolver().query(uri, new String[]{column},
                null, null, null)) {
            if (cursor != null && cursor.moveToFirst()) {
                int index = cursor.getColumnIndex(column);
                if (index >= 0 && !cursor.isNull(index)) {
                    return cursor.getLong(index);
                }
            }
        } catch (Exception ignored) {
        }
        return -1;
    }

    private InputStream openStream(Uri uri) throws IOException {
        return openStreamFor(uri, null);
    }

    private InputStream openStreamFor(Uri uri, File cache) throws IOException {
        if (cache != null && cache.isFile()) {
            return new java.io.FileInputStream(cache);
        }
        InputStream in = getContentResolver().openInputStream(uri);
        if (in == null) {
            throw new IOException(t("文件提供方无法读取该文件", "The file provider cannot read this file"));
        }
        return in;
    }

    private void androidInspect() {
        try {
            final Uri uri = pickedUri;
            final long size = pickedSize;
            final File cache = pickedCache;
            String body = postPicked("/inspect?lang=" + langParam(), null, uri, size, cache);
            js("window.androidOnInspect(" + JSONObject.quote(body) + ")");
        } catch (Throwable error) {
            Log.e(TAG, "inspect failed", error);
            fail(t("识别失败：", "Detection failed: ") + error.getMessage());
        }
    }

    /** 原生请求带上当前界面语言，避免英文界面下报告/错误仍是中文。 */
    private String langParam() {
        try {
            String base = "http://127.0.0.1:" + port + "/";
            String cookie = android.webkit.CookieManager.getInstance().getCookie(base);
            if (cookie != null) {
                for (String part : cookie.split(";")) {
                    String item = part.trim();
                    if (item.startsWith("md_lang=")) {
                        String value = item.substring("md_lang=".length()).trim();
                        if (value.startsWith("en") || value.startsWith("zh")) {
                            return value.substring(0, 2);
                        }
                    }
                }
            }
        } catch (Throwable ignored) {
        }
        String language = java.util.Locale.getDefault().getLanguage();
        return language != null && language.toLowerCase().startsWith("zh") ? "zh" : "en";
    }

    private void androidConvert(String to, String profile, boolean reset, boolean fork,
                                boolean keepCopy, String appVersion) {
        synchronized (MainActivity.class) {
            if (busy) {
                fail(t("正在转换，请稍等", "Converting, please wait"));
                return;
            }
            busy = true;
        }
        pendingResultCall = null;
        final Uri uriSnapshot = pickedUri;
        final long sizeSnapshot = pickedSize;
        final File cacheSnapshot = pickedCache;
        final String nameSnapshot = pickedName;
        boolean okFlag = false;
        String doneText = t("转换完成", "Conversion complete");
        runOnUiThread(() -> getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON));
        try {
            ConvertService.start(this);
            acquireWakeLock();
        } catch (Throwable serviceError) {
            // 前台服务起不来（极少数系统限制）也要保证转换本身继续跑。
            Log.w(TAG, "foreground service start failed", serviceError);
        }
        startProgressPoller();
        try {
            if (uriSnapshot == null || sizeSnapshot <= 0) {
                throw new IOException(t("没有选择备份文件", "No backup file selected"));
            }
            StringBuilder path = new StringBuilder("/convert?to=")
                    .append(URLEncoder.encode(to, "UTF-8"))
                    .append("&profile=").append(URLEncoder.encode(profile, "UTF-8"))
                    .append("&lang=").append(langParam());
            if (appVersion != null && !appVersion.isEmpty()) {
                path.append("&app_version=")
                        .append(URLEncoder.encode(appVersion, "UTF-8"));
            }
            if (reset) {
                path.append("&reset=1");
            }
            if (fork) {
                path.append("&fork=1");
            }
            Progress progress = (done, total) ->
                    js("window.androidOnProgress(" + done + "," + total + ")");
            String body;
            try {
                body = postPicked(path.toString(), progress, uriSnapshot, sizeSnapshot, cacheSnapshot);
            } catch (IOException first) {
                if (cacheSnapshot != null) {
                    throw first;
                }
                // 部分网盘/文件提供方的流会中途断掉：落到本地缓存再试一次。
                Log.w(TAG, "upload failed, retry with local cache", first);
                js("window.androidOnStatus('" + t("上传中断，正在准备本地副本后重试…", "Upload interrupted; preparing a local copy and retrying…") + "')");
                File cache = copyToCache(uriSnapshot);
                Uri retryUri = Uri.fromFile(cache);
                long retrySize = cache.length();
                body = postPicked(path.toString(), progress, retryUri, retrySize, cache);
            }
            JSONObject result = new JSONObject(body);
            if (!result.has("download")) {
                deliverCall("window.androidOnConvertResult(" + JSONObject.quote(body) + ")");
                doneText = t("转换失败", "Conversion failed");
                return;
            }
            String downloadUrl = "http://127.0.0.1:" + port + result.getString("download");
            String saved = saveUrlToDownloads(downloadUrl);
            result.put("saved", saved);
            if (keepCopy) {
                try {
                    result.put("original_saved",
                            copyOriginalToDownloads(uriSnapshot, nameSnapshot, cacheSnapshot));
                } catch (Throwable copyError) {
                    Log.e(TAG, "copy original failed", copyError);
                    result.put("copy_error", String.valueOf(copyError.getMessage()));
                }
            }
            deliverCall("window.androidOnConvertResult(" + JSONObject.quote(result.toString()) + ")");
            okFlag = true;
            doneText = result.optString("saved", t("转换完成", "Conversion complete"));
        } catch (Throwable error) {
            Log.e(TAG, "convert failed", error);
            String message = t("转换失败：", "Conversion failed: ") + error.getMessage();
            deliverCall("window.androidOnError(" + JSONObject.quote(message) + ")");
            doneText = message;
        } finally {
            busy = false;
            stopProgressPoller();
            releaseWakeLock();
            ConvertService.finish(okFlag, doneText);
            runOnUiThread(() -> getWindow().clearFlags(
                    WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON));
        }
    }

    private void startProgressPoller() {
        pollProgress = true;
        Thread thread = new Thread(() -> {
            while (pollProgress) {
                HttpURLConnection conn = null;
                try {
                    conn = (HttpURLConnection) new URL(
                            "http://127.0.0.1:" + port + "/progress?lang=" + langParam()).openConnection();
                    conn.setConnectTimeout(3000);
                    conn.setReadTimeout(3000);
                    if (conn.getResponseCode() == 200) {
                        String body = readAll(conn.getInputStream());
                        JSONObject state = new JSONObject(body);
                        if (state.optBoolean("running")) {
                            int percent = (int) Math.round(state.optDouble("percent", 0));
                            String label = state.optString("label", t("正在转换…", "Converting…"));
                            ConvertService.update(percent, label);
                            js("window.androidOnConvertProgress(" + percent + ","
                                    + JSONObject.quote(label) + ")");
                        } else if (!busy) {
                            pollProgress = false;
                            return;
                        }
                    }
                } catch (Throwable ignored) {
                    // 转换结束/服务重启时读取失败是正常的。
                } finally {
                    if (conn != null) {
                        conn.disconnect();
                    }
                }
                try {
                    Thread.sleep(1500);
                } catch (InterruptedException stop) {
                    return;
                }
            }
        }, "memorydepot-progress");
        thread.setDaemon(true);
        progressPoller = thread;
        thread.start();
    }

    private void stopProgressPoller() {
        pollProgress = false;
        Thread thread = progressPoller;
        if (thread != null) {
            thread.interrupt();
        }
        progressPoller = null;
    }

    private void acquireWakeLock() {
        if (wakeLock != null && wakeLock.isHeld()) {
            return;
        }
        PowerManager power = (PowerManager) getSystemService(POWER_SERVICE);
        if (power == null) {
            return;
        }
        wakeLock = power.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,
                "memorydepot:convert");
        wakeLock.setReferenceCounted(false);
        wakeLock.acquire(2 * 60 * 60 * 1000L);
    }

    private void releaseWakeLock() {
        if (wakeLock != null && wakeLock.isHeld()) {
            wakeLock.release();
        }
        wakeLock = null;
    }

    private void pushBackgroundStatus() {
        if (webView == null) {
            return;
        }
        boolean allowed = true;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            PowerManager power = (PowerManager) getSystemService(POWER_SERVICE);
            allowed = power == null
                    || power.isIgnoringBatteryOptimizations(getPackageName());
        }
        js("window.androidOnBackground(" + allowed + ")");
    }

    private void requestBackgroundPermission() {
        runOnUiThread(() -> {
            if (isFinishing() || (Build.VERSION.SDK_INT >= Build.VERSION_CODES.JELLY_BEAN_MR1
                    && isDestroyed())) {
                return;
            }
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                PowerManager power = (PowerManager) getSystemService(POWER_SERVICE);
                if (power != null && power.isIgnoringBatteryOptimizations(getPackageName())) {
                    toast(t("已经允许后台运行", "Background running is allowed"));
                    pushBackgroundStatus();
                    return;
                }
            }
            new AlertDialog.Builder(this)
                    .setTitle(t("允许后台运行", "Allow background running"))
                    .setMessage(t("转换大备份需要几分钟。允许后台运行后，切到其他应用或锁屏也能继续转换。\n\n", "Large backups take a few minutes. With background running allowed, conversion continues when you switch apps or lock the screen.\n\n")
                            + t("点「去允许」后在系统弹窗里选择允许；部分手机还需要在系统设置里", "Tap Allow below and confirm in the system dialog; some phones also need")
                            + t("打开本应用的「自启动/后台运行」权限。", "the autostart/background permission enabled in system settings."))
                    .setPositiveButton(t("去允许", "Allow"), (dialog, which) -> openBatterySetting())
                    .setNeutralButton(t("应用设置", "App settings"), (dialog, which) -> openAppSettings())
                    .setNegativeButton(t("取消", "Cancel"), null)
                    .show();
        });
    }

    private void openBatterySetting() {
        try {
            Intent intent = new Intent(
                    Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,
                    Uri.parse("package:" + getPackageName()));
            startActivity(intent);
        } catch (Throwable error) {
            try {
                startActivity(new Intent(
                        Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS));
            } catch (Throwable ignored) {
                openAppSettings();
            }
        }
    }

    private void openAppSettings() {
        try {
            startActivity(new Intent(
                    Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                    Uri.parse("package:" + getPackageName())));
        } catch (Throwable error) {
            toast(t("请到系统设置里允许本应用后台运行", "Allow background running for this app in system settings"));
        }
    }

    private interface Progress {
        void update(long done, long total);
    }

    private String postPicked(String path, Progress progress,
                              Uri uri, long size, File cache) throws IOException {
        HttpURLConnection conn = (HttpURLConnection) new URL(
                "http://127.0.0.1:" + port + path).openConnection();
        conn.setConnectTimeout(15000);
        conn.setReadTimeout(7200000);
        conn.setRequestMethod("POST");
        conn.setDoOutput(true);
        conn.setFixedLengthStreamingMode(size);
        conn.setRequestProperty("Content-Type", "application/zip");
        conn.setRequestProperty("Content-Length", Long.toString(size));

        try (InputStream in = openStreamFor(uri, cache);
             OutputStream out = conn.getOutputStream()) {
            byte[] buffer = new byte[256 * 1024];
            long sent = 0;
            long lastReport = 0;
            int read;
            while ((read = in.read(buffer)) > 0) {
                out.write(buffer, 0, read);
                sent += read;
                if (progress != null && sent - lastReport >= 8 * 1024 * 1024) {
                    lastReport = sent;
                    progress.update(sent, size);
                }
            }
            if (sent != size) {
                conn.disconnect();
                throw new IOException(t("文件读取不完整（已读 ", "File read was incomplete (read ") + sent + " / " + size
                        + t(" 字节），可能文件被移动，或云盘文件还没下载完", " bytes); the file may have moved, or the cloud copy is not downloaded yet"));
            }
            if (progress != null) {
                progress.update(size, size);
            }
        }

        int code = conn.getResponseCode();
        InputStream response = code >= 400 ? conn.getErrorStream() : conn.getInputStream();
        String body = readAll(response);
        if (body == null || body.isEmpty()) {
            throw new IOException(t("服务没有返回内容（HTTP ", "The service returned nothing (HTTP ") + code + "）");
        }
        if (body.charAt(0) != '{') {
            throw new IOException(t("服务返回异常（HTTP ", "The service returned an error (HTTP ") + code + "）");
        }
        return body;
    }

    /** 把所选原备份另存一份到下载目录；只读原文件，绝不改动它。 */
    private String copyOriginalToDownloads(Uri uri, String name, File cache) throws IOException {
        // 原样保留扩展名：Chatbox 是 .json、Operit 可能是 .db，不能强行改成 .zip。
        String safeName = name == null ? "backup.zip" : name;
        String outName = t("原备份-", "original-") + safeName;
        try (InputStream in = openStreamFor(uri, cache)) {
            return saveStream(in, outName);
        }
    }

    private String saveUrlToDownloads(String url) throws IOException {
        HttpURLConnection conn = (HttpURLConnection) new URL(url).openConnection();
        conn.setConnectTimeout(15000);
        conn.setReadTimeout(7200000);
        conn.connect();
        int code = conn.getResponseCode();
        if (code >= 400) {
            throw new IOException(t("下载转换结果失败（HTTP ", "Failed to download the conversion result (HTTP ") + code + "）");
        }
        String name = null;
        String disposition = conn.getHeaderField("Content-Disposition");
        if (disposition != null) {
            int index = disposition.indexOf("filename=\"");
            if (index >= 0) {
                String value = disposition.substring(index + 10);
                int end = value.indexOf('"');
                if (end > 0) {
                    name = value.substring(0, end);
                }
            }
        }
        if (name == null || name.isEmpty()) {
            name = t("MemoryDepot-转换-", "MemoryDepot-convert-")
                    + new SimpleDateFormat("yyyyMMdd-HHmmss", Locale.US).format(new Date())
                    + ".zip";
        }
        try (InputStream in = conn.getInputStream()) {
            return saveStream(in, name);
        }
    }

    private static String mimeFor(String name) {
        String lower = name == null ? "" : name.toLowerCase(Locale.ROOT);
        if (lower.endsWith(".json")) return "application/json";
        if (lower.endsWith(".md") || lower.endsWith(".markdown")) {
            return "text/markdown";
        }
        if (lower.endsWith(".txt")) return "text/plain";
        return "application/zip";
    }

    /** 按当前保存位置写文件：自定义 SAF 文件夹优先，否则写 下载/MemoryDepot。 */
    private String saveStream(InputStream in, String name) throws IOException {
        String mime = mimeFor(name);
        if (saveTreeUri != null) {
            Uri parent = DocumentsContract.buildDocumentUriUsingTree(saveTreeUri,
                    DocumentsContract.getTreeDocumentId(saveTreeUri));
            Uri doc = DocumentsContract.createDocument(getContentResolver(), parent,
                    mime, name);
            if (doc == null) {
                throw new IOException(t("无法在所选文件夹创建文件", "Cannot create a file in the selected folder"));
            }
            try (OutputStream out = getContentResolver().openOutputStream(doc)) {
                if (out == null) {
                    throw new IOException(t("无法写入所选文件夹", "Cannot write to the selected folder"));
                }
                copy(in, out, 0, null);
            } catch (Throwable error) {
                // 写失败时删掉刚创建的空/半截文件，避免用户看到坏 ZIP。
                try {
                    DocumentsContract.deleteDocument(getContentResolver(), doc);
                } catch (Exception ignored) {
                }
                throw error;
            }
            lastSavedUri = doc;
            lastSavedPath = (saveTreeLabel != null ? saveTreeLabel : t("所选文件夹", "Selected folder"))
                    + "/" + name;
            return lastSavedPath;
        }
        if (Build.VERSION.SDK_INT >= 29) {
            ContentValues values = new ContentValues();
            values.put(MediaStore.Downloads.DISPLAY_NAME, name);
            values.put(MediaStore.Downloads.MIME_TYPE, mime);
            values.put(MediaStore.Downloads.RELATIVE_PATH,
                    Environment.DIRECTORY_DOWNLOADS + "/MemoryDepot");
            values.put(MediaStore.Downloads.IS_PENDING, 1);
            Uri target = getContentResolver().insert(
                    MediaStore.Downloads.EXTERNAL_CONTENT_URI, values);
            if (target == null) {
                throw new IOException(t("无法创建下载项", "Cannot create the download entry"));
            }
            boolean finished = false;
            try (OutputStream out = getContentResolver().openOutputStream(target)) {
                if (out == null) {
                    throw new IOException(t("无法写入下载目录", "Cannot write to the download folder"));
                }
                copy(in, out, 0, null);
                finished = true;
            } finally {
                if (!finished) {
                    // 未完成就删除 pending 项，避免留下看不见的坏文件。
                    try {
                        getContentResolver().delete(target, null, null);
                    } catch (Exception ignored) {
                    }
                }
            }
            values.clear();
            values.put(MediaStore.Downloads.IS_PENDING, 0);
            getContentResolver().update(target, values, null, null);
            lastSavedUri = target;
            lastSavedPath = t("下载/MemoryDepot/", "Download/MemoryDepot/") + name;
            return lastSavedPath;
        }
        File dir = new File(getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS),
                "MemoryDepot");
        if (!dir.exists() && !dir.mkdirs()) {
            throw new IOException(t("无法创建下载目录", "Cannot create the download folder"));
        }
        File file = new File(dir, name);
        File part = new File(dir, name + ".part");
        try (OutputStream out = new FileOutputStream(part)) {
            copy(in, out, 0, null);
        } catch (IOException error) {
            part.delete();
            throw error;
        }
        if (file.exists() && !file.delete()) {
            part.delete();
            throw new IOException(t("无法覆盖已有文件", "Cannot overwrite the existing file"));
        }
        if (!part.renameTo(file)) {
            part.delete();
            throw new IOException(t("无法保存到下载目录", "Cannot save to the download folder"));
        }
        lastSavedUri = Uri.fromFile(file);
        lastSavedPath = file.getAbsolutePath();
        return lastSavedPath;
    }

    private String queryTreeLabel(Uri tree) {
        try {
            Uri doc = DocumentsContract.buildDocumentUriUsingTree(tree,
                    DocumentsContract.getTreeDocumentId(tree));
            String name = queryString(doc, DocumentsContract.Document.COLUMN_DISPLAY_NAME);
            if (name != null && !name.isEmpty()) {
                return name;
            }
        } catch (Exception ignored) {
        }
        return t("已选文件夹", "Selected folder");
    }

    private String saveDirJson() {
        try {
            JSONObject info = new JSONObject();
            if (saveTreeUri != null) {
                info.put("path", saveTreeLabel != null ? saveTreeLabel : t("已选文件夹", "Selected folder"));
                info.put("custom", true);
            } else {
                info.put("path", t("下载/MemoryDepot", "Download/MemoryDepot"));
                info.put("custom", false);
            }
            return info.toString();
        } catch (Exception error) {
            return "{\"path\":\"" + t("下载/MemoryDepot", "Download/MemoryDepot")
                    + "\",\"custom\":false}";
        }
    }

    private void pushSaveDir() {
        js("window.androidOnSaveDir(" + JSONObject.quote(saveDirJson()) + ")");
    }

    private void openDirPicker() {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION
                | Intent.FLAG_GRANT_WRITE_URI_PERMISSION
                | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        try {
            Uri initial;
            if (saveTreeUri != null) {
                initial = DocumentsContract.buildDocumentUriUsingTree(saveTreeUri,
                        DocumentsContract.getTreeDocumentId(saveTreeUri));
            } else {
                initial = DocumentsContract.buildDocumentUri(
                        "com.android.externalstorage.documents",
                        "primary:Download/MemoryDepot");
            }
            intent.putExtra(DocumentsContract.EXTRA_INITIAL_URI, initial);
        } catch (Exception ignored) {
        }
        try {
            startActivityForResult(intent, REQ_DIR);
        } catch (Exception error) {
            toast(t("无法打开文件夹选择器", "Cannot open the folder picker"));
        }
    }

    private void openSavedLocation() {
        Uri folder = null;
        if (saveTreeUri != null) {
            folder = DocumentsContract.buildDocumentUriUsingTree(saveTreeUri,
                    DocumentsContract.getTreeDocumentId(saveTreeUri));
        } else if (Build.VERSION.SDK_INT >= 29) {
            folder = DocumentsContract.buildDocumentUri(
                    "com.android.externalstorage.documents", "primary:Download/MemoryDepot");
        }
        if (folder != null && openFolderIntent(folder)) {
            return;
        }
        toast(t("已保存到 ", "Saved to ")
                + (lastSavedPath != null ? lastSavedPath : t("下载/MemoryDepot", "Download/MemoryDepot"))
                + t("，请用文件管理器查看", ". Open it with a file manager."));
    }

    /** 优先用 DocumentsUI 的 FilesActivity 精确打开文件夹，避免被解压软件接走。 */
    private boolean openFolderIntent(Uri folder) {
        String[][] components = new String[][]{
                {"com.google.android.documentsui", "com.android.documentsui.files.FilesActivity"},
                {"com.android.documentsui", "com.android.documentsui.files.FilesActivity"}
        };
        for (String[] component : components) {
            Intent intent = new Intent(Intent.ACTION_VIEW);
            intent.setComponent(new ComponentName(component[0], component[1]));
            intent.setDataAndType(folder, DocumentsContract.Document.MIME_TYPE_DIR);
            intent.addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP
                    | Intent.FLAG_ACTIVITY_NEW_TASK);
            if (intent.resolveActivity(getPackageManager()) == null) {
                continue;
            }
            try {
                startActivity(intent);
                return true;
            } catch (Exception ignored) {
            }
        }
        // 再试一次隐式目录浏览（部分 OEM 文件管理器只认隐式 Intent）。
        try {
            Intent implicit = new Intent(Intent.ACTION_VIEW);
            implicit.setDataAndType(folder, DocumentsContract.Document.MIME_TYPE_DIR);
            implicit.addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP
                    | Intent.FLAG_ACTIVITY_NEW_TASK);
            if (implicit.resolveActivity(getPackageManager()) != null) {
                startActivity(implicit);
                return true;
            }
        } catch (Exception ignored) {
        }
        // 退路：打开文档选择器并定位到该文件夹，不会落到解压软件。
        try {
            Intent pick = new Intent(Intent.ACTION_OPEN_DOCUMENT);
            pick.setType("*/*");
            pick.putExtra(DocumentsContract.EXTRA_INITIAL_URI, folder);
            pick.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(pick);
            return true;
        } catch (Exception ignored) {
        }
        return false;
    }

    private void copy(InputStream in, OutputStream out, long total, Progress progress)
            throws IOException {
        byte[] buffer = new byte[256 * 1024];
        long done = 0;
        int read;
        while ((read = in.read(buffer)) > 0) {
            out.write(buffer, 0, read);
            done += read;
            if (progress != null && total > 0 && done % (8 * 1024 * 1024) < buffer.length) {
                progress.update(done, total);
            }
        }
    }

    private String readAll(InputStream in) throws IOException {
        if (in == null) {
            return "";
        }
        java.io.ByteArrayOutputStream buffer = new java.io.ByteArrayOutputStream();
        byte[] chunk = new byte[8192];
        int read;
        while ((read = in.read(chunk)) > 0) {
            buffer.write(chunk, 0, read);
        }
        return buffer.toString("UTF-8");
    }

    private void js(String script) {
        WebView view = webView;
        if (view == null) {
            return;
        }
        try {
            view.post(() -> {
                try {
                    view.evaluateJavascript(script, null);
                } catch (Throwable ignored) {
                    // 页面已经销毁时忽略即可。
                }
            });
        } catch (Throwable ignored) {
            // 页面已经销毁时忽略即可。
        }
    }

    private void fail(String message) {
        deliverCall("window.androidOnError(" + JSONObject.quote(message) + ")");
    }

    /** 结果/错误先存一份；页面在后台/重建时，回到前台或新页面加载后补发。 */
    private void deliverCall(String call) {
        MainActivity target = currentActivity;
        if (target != null && target.resumed && target.pageLoaded
                && target.webView != null) {
            target.js(call);
            pendingResultCall = null;
        } else {
            pendingResultCall = call;
        }
    }

    /** 系统语言是中文就返回中文，否则返回英文。 */
    private static String t(String zh, String en) {
        String language = java.util.Locale.getDefault().getLanguage();
        return language != null && language.toLowerCase().startsWith("zh") ? zh : en;
    }

    private void toast(String message) {
        runOnUiThread(() -> Toast.makeText(this, message, Toast.LENGTH_LONG).show());
    }

    public class Bridge {
        @JavascriptInterface
        public void pickFile() {
            runOnUiThread(() -> startPicker(REQ_PICK));
        }

        @JavascriptInterface
        public String saveDirInfo() {
            return saveDirJson();
        }

        @JavascriptInterface
        public void pickSaveDir() {
            runOnUiThread(MainActivity.this::openDirPicker);
        }

        @JavascriptInterface
        public void resetSaveDir() {
            runOnUiThread(() -> {
                saveTreeUri = null;
                saveTreeLabel = null;
                getSharedPreferences(PREFS, MODE_PRIVATE).edit()
                        .remove(KEY_TREE).remove(KEY_TREE_LABEL).apply();
                pushSaveDir();
                toast(t("已恢复默认保存位置", "Restored the default save location"));
            });
        }

        @JavascriptInterface
        public void openSaved() {
            runOnUiThread(MainActivity.this::openSavedLocation);
        }

        @JavascriptInterface
        public void backgroundStatus() {
            runOnUiThread(MainActivity.this::pushBackgroundStatus);
        }

        @JavascriptInterface
        public void requestBackgroundPermission() {
            MainActivity.this.requestBackgroundPermission();
        }

        @JavascriptInterface
        public void inspect() {
            new Thread(MainActivity.this::androidInspect, "memorydepot-inspect").start();
        }

        @JavascriptInterface
        public void convert(String to, String profile, boolean reset, boolean fork,
                            boolean keepCopy, String appVersion) {
            new Thread(() -> androidConvert(to, profile, reset, fork, keepCopy, appVersion),
                    "memorydepot-convert").start();
        }
    }

    @Override
    public void onBackPressed() {
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onDestroy() {
        pageLoaded = false;
        if (currentActivity == this) {
            currentActivity = null;
        }
        WebView view = webView;
        webView = null;
        if (view != null) {
            root.removeView(view);
            view.destroy();
        }
        super.onDestroy();
    }
}
