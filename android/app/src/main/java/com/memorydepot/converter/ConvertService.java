package com.memorydepot.converter;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.os.IBinder;

/**
 * 转换期间的前台服务：让进程在切到后台/锁屏后继续跑，并在通知栏显示进度。
 */
public class ConvertService extends Service {
    public static final String ACTION_START = "com.memorydepot.converter.START";
    public static final String ACTION_UPDATE = "com.memorydepot.converter.UPDATE";
    public static final String ACTION_FINISH = "com.memorydepot.converter.FINISH";
    public static final String EXTRA_PERCENT = "percent";
    public static final String EXTRA_LABEL = "label";
    public static final String EXTRA_TEXT = "text";
    public static final String EXTRA_OK = "ok";

    private static final String CHANNEL_ID = "memorydepot_convert";
    private static final int NOTIFICATION_ID = 42;

    private static volatile ConvertService instance;
    private static volatile boolean pendingFinish;
    private static volatile boolean pendingOk;
    private static volatile String pendingText;

    private NotificationManager manager;
    private boolean foregroundStarted;

    public static void start(Context context) {
        // 新一轮转换开始时作废上一次遗留的 pendingFinish，避免 onCreate
        // 把过期结果当成刚完成的转换立刻 stopSelf。
        pendingFinish = false;
        pendingText = null;
        Intent intent = new Intent(context, ConvertService.class).setAction(ACTION_START);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            context.startForegroundService(intent);
        } else {
            context.startService(intent);
        }
    }

    public static void update(int percent, String label) {
        ConvertService service = instance;
        if (service != null) {
            service.showProgress(percent, label, true);
        }
    }

    public static void finish(boolean ok, String text) {
        ConvertService service = instance;
        if (service != null) {
            service.showFinished(ok, text);
        } else {
            // 转换可能在系统完成 onCreate 之前就结束：先记下，等服务建好后再收尾。
            pendingOk = ok;
            pendingText = text;
            pendingFinish = true;
        }
    }

    @Override
    public void onCreate() {
        super.onCreate();
        instance = this;
        manager = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationChannel channel = new NotificationChannel(
                    CHANNEL_ID, t("备份转换", "Backup conversion"), NotificationManager.IMPORTANCE_LOW);
            channel.setDescription(t("转换进度通知", "Conversion progress"));
            channel.setShowBadge(false);
            manager.createNotificationChannel(channel);
        }
        startForegroundCompat(build(t("正在准备转换…", "Preparing conversion…"), -1, true));
        foregroundStarted = true;
        if (pendingFinish) {
            boolean ok = pendingOk;
            String text = pendingText;
            pendingFinish = false;
            pendingText = null;
            showFinished(ok, text);
        }
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        String action = intent != null ? intent.getAction() : null;
        if (ACTION_UPDATE.equals(action) && intent != null) {
            showProgress(intent.getIntExtra(EXTRA_PERCENT, 0),
                    intent.getStringExtra(EXTRA_LABEL), true);
        } else if (ACTION_FINISH.equals(action) && intent != null) {
            showFinished(intent.getBooleanExtra(EXTRA_OK, true),
                    intent.getStringExtra(EXTRA_TEXT));
        }
        return START_NOT_STICKY;
    }

    @Override
    public void onDestroy() {
        instance = null;
        super.onDestroy();
    }


    /** 系统语言是中文就返回中文，否则返回英文。 */
    private static String t(String zh, String en) {
        String language = java.util.Locale.getDefault().getLanguage();
        return language != null && language.toLowerCase().startsWith("zh") ? zh : en;
    }

    /** Python 侧传来的进度文案是中文；英文系统下改用通用英文，避免中英混排。 */
    private String localizeLabel(String label, int percent) {
        String language = java.util.Locale.getDefault().getLanguage();
        boolean english = language == null || !language.toLowerCase().startsWith("zh");
        if (!english) return label;
        for (int i = 0; i < label.length(); i++) {
            if (Character.UnicodeScript.of(label.charAt(i)) == Character.UnicodeScript.HAN) {
                return "Converting… " + percent + "%";
            }
        }
        return label;
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    private void startForegroundCompat(Notification notification) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            startForeground(NOTIFICATION_ID, notification,
                    android.content.pm.ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
        } else {
            startForeground(NOTIFICATION_ID, notification);
        }
    }

    private void showProgress(int percent, String label, boolean ongoing) {
        int value = Math.max(0, Math.min(100, percent));
        Notification notification = build(
                label != null && !label.isEmpty() ? localizeLabel(label, value) : t("正在转换…", "Converting…"),
                value, ongoing);
        if (!foregroundStarted) {
            startForegroundCompat(notification);
            foregroundStarted = true;
        } else {
            manager.notify(NOTIFICATION_ID, notification);
        }
    }

    private void showFinished(boolean ok, String text) {
        String label = text != null && !text.isEmpty()
                ? text
                : (ok ? t("转换完成", "Conversion complete") : t("转换失败", "Conversion failed"));
        Notification notification = build(label, 100, false);
        manager.notify(NOTIFICATION_ID, notification);
        stopForeground(STOP_FOREGROUND_DETACH);
        stopSelf();
    }

    private Notification build(String text, int percent, boolean ongoing) {
        Notification.Builder builder = Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
                ? new Notification.Builder(this, CHANNEL_ID)
                : new Notification.Builder(this);
        builder.setSmallIcon(android.R.drawable.stat_sys_download)
                .setContentTitle(t("枫桥", "MemoryDepot"))
                .setContentText(text)
                .setOngoing(ongoing)
                .setAutoCancel(!ongoing)
                .setOnlyAlertOnce(true)
                .setCategory(Notification.CATEGORY_PROGRESS)
                .setContentIntent(openAppIntent());
        if (percent >= 0) {
            builder.setProgress(100, percent, false);
        } else {
            builder.setProgress(0, 0, true);
        }
        return builder.build();
    }

    private PendingIntent openAppIntent() {
        Intent intent = new Intent(this, MainActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP);
        int flags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            flags |= PendingIntent.FLAG_IMMUTABLE;
        }
        return PendingIntent.getActivity(this, 0, intent, flags);
    }
}
