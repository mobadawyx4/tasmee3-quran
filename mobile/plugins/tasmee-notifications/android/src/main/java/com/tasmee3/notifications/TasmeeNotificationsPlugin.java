package com.tasmee3.notifications;

import android.Manifest;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Build;
import android.os.PowerManager;
import android.provider.Settings;

import org.json.JSONObject;

import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.PermissionState;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;

@CapacitorPlugin(
    name = "TasmeeNotifications",
    permissions = {
        @Permission(
            alias = "notifications",
            strings = { Manifest.permission.POST_NOTIFICATIONS }
        )
    }
)
public class TasmeeNotificationsPlugin extends Plugin {
    private static final int TEST_NOTIFICATION_ID = 1099;
    private String pendingAction = null;

    @Override
    public void load() {
        super.load();
        ReminderScheduler.ensureChannel(getContext());
        if (getActivity() != null && getActivity().getIntent() != null) {
            extractActionFromIntent(getActivity().getIntent(), false);
        }
    }

    @Override
    protected void handleOnNewIntent(Intent intent) {
        super.handleOnNewIntent(intent);
        extractActionFromIntent(intent, true);
    }

    private void extractActionFromIntent(Intent intent, boolean notifyListenersNow) {
        if (intent == null) return;
        String action = intent.getStringExtra(ReminderScheduler.EXTRA_ACTION);
        if (action != null && !action.isEmpty()) {
            intent.removeExtra(ReminderScheduler.EXTRA_ACTION);
            if (notifyListenersNow) {
                // Warm tap: deliver to the live JS listener (retained until consumed if
                // the WebView is still wiring up). Do not also leave it in pendingAction,
                // otherwise the same tap would replay again on the next cold start.
                pendingAction = null;
                JSObject data = new JSObject();
                data.put("action", action);
                notifyListeners("notificationAction", data, true);
            } else {
                // Cold start: app.js is not ready yet, queue for getPendingAction().
                pendingAction = action;
            }
        }
    }

    private JSObject buildStatusObject() {
        Context ctx = getContext();
        String notifState = "granted";
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            PermissionState st = getPermissionState("notifications");
            if (st == PermissionState.GRANTED) {
                notifState = "granted";
            } else if (st == PermissionState.DENIED) {
                notifState = "denied";
            } else {
                notifState = "prompt";
            }
        }

        boolean exactAlarm = ReminderScheduler.canScheduleExact(ctx);
        boolean batteryOptimized = false;
        PowerManager pm = (PowerManager) ctx.getSystemService(Context.POWER_SERVICE);
        if (pm != null) {
            batteryOptimized = !pm.isIgnoringBatteryOptimizations(ctx.getPackageName());
        }

        boolean notificationsEnabled = true;
        boolean channelEnabled = true;
        NotificationManager nm = (NotificationManager) ctx.getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm != null) {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.N) {
                notificationsEnabled = nm.areNotificationsEnabled();
            }
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                NotificationChannel channel = nm.getNotificationChannel(ReminderScheduler.CHANNEL_ID);
                channelEnabled = channel != null
                    && channel.getImportance() != NotificationManager.IMPORTANCE_NONE;
            }
        }

        JSObject res = new JSObject();
        res.put("notifications", notifState);
        res.put("notificationsEnabled", notificationsEnabled);
        res.put("channelEnabled", channelEnabled);
        res.put("exactAlarm", exactAlarm);
        res.put("batteryOptimized", batteryOptimized);
        res.put("batteryExempt", !batteryOptimized);
        String manufacturer = (Build.MANUFACTURER == null ? "" : Build.MANUFACTURER).toLowerCase();
        boolean oemAggressive = manufacturer.contains("xiaomi")
            || manufacturer.contains("redmi")
            || manufacturer.contains("poco")
            || manufacturer.contains("oppo")
            || manufacturer.contains("realme")
            || manufacturer.contains("vivo")
            || manufacturer.contains("oneplus")
            || manufacturer.contains("huawei")
            || manufacturer.contains("honor");
        res.put("manufacturer", Build.MANUFACTURER == null ? "" : Build.MANUFACTURER);
        res.put("oemAggressive", oemAggressive);
        res.put("sdkInt", Build.VERSION.SDK_INT);
        return res;
    }

    @PluginMethod
    public void getDiagnostics(PluginCall call) {
        JSObject res = buildStatusObject();
        SharedPreferences prefs = getContext().getSharedPreferences(
            ReminderScheduler.PREFS_NAME,
            Context.MODE_PRIVATE
        );
        res.put("lastSyncAt", prefs.getLong(ReminderScheduler.KEY_LAST_SYNC_AT, 0L));
        res.put("scheduledJson", prefs.getString(ReminderScheduler.KEY_SCHEDULED, "[]"));
        call.resolve(res);
    }

    @PluginMethod
    public void openNotificationSettings(PluginCall call) {
        try {
            Intent intent;
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                intent = new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS);
                intent.putExtra(Settings.EXTRA_APP_PACKAGE, getContext().getPackageName());
            } else {
                intent = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS);
                intent.setData(Uri.parse("package:" + getContext().getPackageName()));
            }
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            getContext().startActivity(intent);
            call.resolve();
        } catch (Exception e) {
            call.reject("Could not open notification settings: " + e.getMessage());
        }
    }

    @PluginMethod
    @Override
    public void checkPermissions(PluginCall call) {
        call.resolve(buildStatusObject());
    }

    @PluginMethod
    @Override
    public void requestPermissions(PluginCall call) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) {
            call.resolve(buildStatusObject());
            return;
        }
        if (getPermissionState("notifications") == PermissionState.GRANTED) {
            call.resolve(buildStatusObject());
            return;
        }
        requestPermissionForAlias("notifications", call, "notificationsPermsCallback");
    }

    @PermissionCallback
    private void notificationsPermsCallback(PluginCall call) {
        call.resolve(buildStatusObject());
    }

    @PluginMethod
    public void openExactAlarmSettings(PluginCall call) {
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                Intent intent = new Intent(Settings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM);
                intent.setData(Uri.parse("package:" + getContext().getPackageName()));
                intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                getContext().startActivity(intent);
            }
            call.resolve();
        } catch (Exception e) {
            call.reject("Could not open exact alarm settings: " + e.getMessage());
        }
    }

    @PluginMethod
    public void openBatterySettings(PluginCall call) {
        try {
            Intent intent = new Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS);
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            getContext().startActivity(intent);
            call.resolve();
        } catch (Exception e) {
            call.reject("Could not open battery settings: " + e.getMessage());
        }
    }

    @PluginMethod
    public void requestBatteryExemption(PluginCall call) {
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                Intent intent = new Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS);
                intent.setData(Uri.parse("package:" + getContext().getPackageName()));
                intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                getContext().startActivity(intent);
            } else {
                Intent intent = new Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS);
                intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                getContext().startActivity(intent);
            }
            call.resolve();
        } catch (Exception e) {
            try {
                Intent fallback = new Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS);
                fallback.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                getContext().startActivity(fallback);
                call.resolve();
            } catch (Exception e2) {
                call.reject("Could not request battery exemption: " + e2.getMessage());
            }
        }
    }

    @PluginMethod
    public void openOemSettings(PluginCall call) {
        String manufacturer = (Build.MANUFACTURER == null ? "" : Build.MANUFACTURER).toLowerCase();
        String[][] candidates;
        if (manufacturer.contains("xiaomi") || manufacturer.contains("redmi") || manufacturer.contains("poco")) {
            candidates = new String[][] {
                {"com.miui.securitycenter", "com.miui.permcenter.autostart.AutoStartManagementActivity"},
                {"com.miui.securitycenter", "com.miui.powerkeeper.ui.HiddenAppsConfigActivity"}
            };
        } else if (manufacturer.contains("oppo") || manufacturer.contains("realme") || manufacturer.contains("oneplus")) {
            candidates = new String[][] {
                {"com.coloros.safecenter", "com.coloros.safecenter.permission.startup.StartupAppListActivity"},
                {"com.oplus.safecenter", "com.oplus.safecenter.permission.startup.StartupAppListActivity"},
                {"com.coloros.oppoguardelf", "com.coloros.powermanager.fuelgaue.PowerUsageModelActivity"}
            };
        } else if (manufacturer.contains("vivo")) {
            candidates = new String[][] {
                {"com.vivo.permissionmanager", "com.vivo.permissionmanager.activity.BgStartUpManagerActivity"},
                {"com.iqoo.secure", "com.iqoo.secure.ui.phoneoptimize.AddWhiteListActivity"},
                {"com.vivo.abe", "com.vivo.applicationbehaviorengine.ui.ExcessivePowerManagerActivity"}
            };
        } else if (manufacturer.contains("huawei") || manufacturer.contains("honor")) {
            candidates = new String[][] {
                {"com.huawei.systemmanager", "com.huawei.systemmanager.startupmgr.ui.StartupNormalAppListActivity"},
                {"com.huawei.systemmanager", "com.huawei.systemmanager.optimize.process.ProtectActivity"}
            };
        } else {
            candidates = new String[0][];
        }
        for (String[] pair : candidates) {
            try {
                Intent intent = new Intent();
                intent.setClassName(pair[0], pair[1]);
                intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                getContext().startActivity(intent);
                call.resolve();
                return;
            } catch (Exception ignored) {
                // try next OEM screen
            }
        }
        try {
            Intent intent = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS);
            intent.setData(Uri.parse("package:" + getContext().getPackageName()));
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            getContext().startActivity(intent);
            call.resolve();
        } catch (Exception e) {
            call.reject("Could not open app settings: " + e.getMessage());
        }
    }

    @PluginMethod
    public void scheduleTestReminder(PluginCall call) {
        int delaySeconds = call.getInt("delaySeconds", 60);
        if (delaySeconds < 5) delaySeconds = 5;
        if (delaySeconds > 300) delaySeconds = 300;
        String title = call.getString("title", "سمّع — تذكير تجريبي");
        String body = call.getString("body", "هذا تذكير تجريبي بعد دقيقة — التذكيرات تعمل.");
        String action = call.getString("action", "quran_wird");
        JSONObject item = new JSONObject();
        try {
            item.put("id", 1098);
            item.put("key", "test_reminder");
            item.put("action", action);
            item.put("title", title);
            item.put("body", body);
            item.put("isFollowup", false);
        } catch (Exception e) {
            call.reject("Could not build test reminder: " + e.getMessage());
            return;
        }
        long triggerAtMs = System.currentTimeMillis() + delaySeconds * 1000L;
        ReminderScheduler.ensureChannel(getContext());
        boolean scheduled = ReminderScheduler.scheduleOnePublic(getContext(), item, triggerAtMs);
        JSObject res = new JSObject();
        res.put("scheduled", scheduled);
        res.put("triggerAtMs", triggerAtMs);
        res.put("delaySeconds", delaySeconds);
        call.resolve(res);
    }

    @PluginMethod
    public void syncSchedule(PluginCall call) {
        JSArray reminders = call.getArray("reminders");
        int count = ReminderScheduler.syncSchedule(getContext(), reminders);
        JSObject res = new JSObject();
        res.put("scheduled", count);
        call.resolve(res);
    }

    @PluginMethod
    public void sendTestNotification(PluginCall call) {
        String title = call.getString("title", "سمّع — اختبار الإشعار");
        String body = call.getString("body", "تذكيرات الأذكار والورد تعمل بنجاح دون إنترنت.");
        String action = call.getString("action", "quran_wird");
        boolean sent = ReminderReceiver.postNotification(
            getContext(),
            TEST_NOTIFICATION_ID,
            title,
            body,
            action
        );
        JSObject res = new JSObject();
        res.put("sent", sent);
        call.resolve(res);
    }

    @PluginMethod
    public void getPendingAction(PluginCall call) {
        JSObject res = new JSObject();
        res.put("action", pendingAction);
        pendingAction = null;
        call.resolve(res);
    }
}
