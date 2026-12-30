package com.tasmee3.notifications;

import android.Manifest;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.PowerManager;
import android.provider.Settings;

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
            pendingAction = action;
            if (notifyListenersNow) {
                JSObject data = new JSObject();
                data.put("action", action);
                notifyListeners("notificationAction", data, true);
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

        JSObject res = new JSObject();
        res.put("notifications", notifState);
        res.put("exactAlarm", exactAlarm);
        res.put("batteryOptimized", batteryOptimized);
        res.put("sdkInt", Build.VERSION.SDK_INT);
        return res;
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
