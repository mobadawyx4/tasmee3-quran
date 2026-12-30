package com.tasmee3.notifications;

import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.os.Build;

import androidx.core.app.NotificationCompat;
import androidx.core.content.ContextCompat;

public class ReminderReceiver extends BroadcastReceiver {
    // Warm brown/gold accent matching Tasmee3 brand palette
    private static final int ACCENT_COLOR = 0xFF8B6914;

    @Override
    public void onReceive(Context context, Intent intent) {
        if (intent == null) return;
        int id = intent.getIntExtra(ReminderScheduler.EXTRA_ID, 1001);
        String action = intent.getStringExtra(ReminderScheduler.EXTRA_ACTION);
        String title = intent.getStringExtra(ReminderScheduler.EXTRA_TITLE);
        String body = intent.getStringExtra(ReminderScheduler.EXTRA_BODY);

        postNotification(context, id, title, body, action);
        ReminderScheduler.scheduleNextDayAfterFire(context, id);
    }

    public static boolean postNotification(
        Context context,
        int id,
        String title,
        String body,
        String action
    ) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            if (ContextCompat.checkSelfPermission(
                    context,
                    android.Manifest.permission.POST_NOTIFICATIONS
                ) != PackageManager.PERMISSION_GRANTED) {
                return false;
            }
        }

        ReminderScheduler.ensureChannel(context);

        Intent launchIntent = context.getPackageManager().getLaunchIntentForPackage(context.getPackageName());
        if (launchIntent == null) {
            launchIntent = new Intent(Intent.ACTION_MAIN);
            launchIntent.setPackage(context.getPackageName());
        }
        launchIntent.addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_NEW_TASK);
        if (action != null && !action.isEmpty()) {
            launchIntent.putExtra(ReminderScheduler.EXTRA_ACTION, action);
        }

        PendingIntent contentIntent = PendingIntent.getActivity(
            context,
            id,
            launchIntent,
            PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE
        );

        NotificationCompat.Builder builder = new NotificationCompat.Builder(context, ReminderScheduler.CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_stat_tasmee3)
            .setColor(ACCENT_COLOR)
            .setContentTitle(title != null && !title.isEmpty() ? title : "سمّع")
            .setContentText(body != null ? body : "")
            .setStyle(new NotificationCompat.BigTextStyle().bigText(body != null ? body : ""))
            .setPriority(NotificationCompat.PRIORITY_DEFAULT)
            .setAutoCancel(true)
            .setContentIntent(contentIntent);

        int appIconRes = context.getApplicationInfo().icon;
        if (appIconRes != 0) {
            try {
                Bitmap largeIcon = BitmapFactory.decodeResource(context.getResources(), appIconRes);
                if (largeIcon != null) {
                    builder.setLargeIcon(largeIcon);
                }
            } catch (Exception ignored) {
                // Adaptive icon XML may not decode directly as Bitmap; small icon + color still renders cleanly.
            }
        }

        NotificationManager nm = (NotificationManager) context.getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm == null) return false;
        nm.notify(id, builder.build());
        return true;
    }
}
