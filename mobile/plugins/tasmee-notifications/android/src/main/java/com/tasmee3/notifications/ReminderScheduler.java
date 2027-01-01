package com.tasmee3.notifications;

import android.app.AlarmManager;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.Calendar;

public final class ReminderScheduler {
    private static final String TAG = "TasmeeNotifications";
    public static final String CHANNEL_ID = "tasmee3_reminders";
    public static final String PREFS_NAME = "tasmee3_local_notifications";
    public static final String KEY_SCHEDULED = "scheduled_reminders_json";
    public static final String KEY_LAST_SYNC_AT = "last_sync_at";

    public static final String EXTRA_ID = "tasmee3_notif_id";
    public static final String EXTRA_KEY = "tasmee3_notif_key";
    public static final String EXTRA_ACTION = "tasmee3_action";
    public static final String EXTRA_TITLE = "tasmee3_notif_title";
    public static final String EXTRA_BODY = "tasmee3_notif_body";
    public static final String EXTRA_IS_FOLLOWUP = "tasmee3_notif_followup";

    private static final int[] KNOWN_IDS = new int[]{
        1001, 1002, 1003, 1004, 1098,
        1105, 1106, 1107, 1108, 1109
    };
    private static final long DAY_MS = 24L * 60L * 60L * 1000L;

    private ReminderScheduler() {}

    public static void ensureChannel(Context context) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationManager nm = context.getSystemService(NotificationManager.class);
            if (nm == null) return;
            NotificationChannel existing = nm.getNotificationChannel(CHANNEL_ID);
            if (existing != null) return;

            NotificationChannel channel = new NotificationChannel(
                CHANNEL_ID,
                "تذكيرات سمّع المحلية",
                NotificationManager.IMPORTANCE_DEFAULT
            );
            channel.setDescription("تذكيرات محلية للأذكار والورد القرآني والصيام وسورة الكهف والصلاة على النبي ﷺ");
            channel.enableVibration(true);
            nm.createNotificationChannel(channel);
        }
    }

    public static boolean canScheduleExact(Context context) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.S) {
            return true;
        }
        AlarmManager am = (AlarmManager) context.getSystemService(Context.ALARM_SERVICE);
        return am != null && am.canScheduleExactAlarms();
    }

    public static int syncSchedule(Context context, JSONArray reminders) {
        ensureChannel(context);
        cancelAllKnown(context);

        SharedPreferences prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
        long now = System.currentTimeMillis();
        if (reminders == null || reminders.length() == 0) {
            prefs.edit()
                .remove(KEY_SCHEDULED)
                .putLong(KEY_LAST_SYNC_AT, now)
                .apply();
            return 0;
        }

        prefs.edit()
            .putString(KEY_SCHEDULED, reminders.toString())
            .putLong(KEY_LAST_SYNC_AT, now)
            .apply();

        int scheduled = 0;
        for (int i = 0; i < reminders.length(); i++) {
            JSONObject item = reminders.optJSONObject(i);
            if (item == null) continue;
            long triggerAtMs = item.optLong("triggerAtMs", 0L);
            if (triggerAtMs <= now) continue;
            if (scheduleOne(context, item, triggerAtMs)) {
                scheduled++;
            }
        }
        return scheduled;
    }

    public static void rescheduleAll(Context context) {
        ensureChannel(context);
        SharedPreferences prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
        String raw = prefs.getString(KEY_SCHEDULED, null);
        if (raw == null || raw.isEmpty()) return;

        try {
            JSONArray arr = new JSONArray(raw);
            JSONArray updated = new JSONArray();
            long now = System.currentTimeMillis();

            for (int i = 0; i < arr.length(); i++) {
                JSONObject item = arr.optJSONObject(i);
                if (item == null) continue;
                long triggerAtMs = item.optLong("triggerAtMs", 0L);
                boolean isFollowup = item.optBoolean("isFollowup", false);
                String localTime = item.optString("time", "");
                String key = item.optString("key", "");
                String repeatMode = item.optString("repeatMode", "");
                if (triggerAtMs <= now) {
                    if (isFollowup) {
                        continue;
                    }
                    triggerAtMs = nextTriggerForItem(key, repeatMode, localTime, triggerAtMs, now);
                    item.put("triggerAtMs", triggerAtMs);
                }
                scheduleOne(context, item, triggerAtMs);
                updated.put(item);
            }
            prefs.edit().putString(KEY_SCHEDULED, updated.toString()).apply();
        } catch (Exception e) {
            Log.w(TAG, "Failed to reschedule reminders", e);
        }
    }

    public static void scheduleNextDayAfterFire(Context context, int id) {
        SharedPreferences prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
        String raw = prefs.getString(KEY_SCHEDULED, null);
        if (raw == null || raw.isEmpty()) return;

        try {
            JSONArray arr = new JSONArray(raw);
            long now = System.currentTimeMillis();
            boolean changed = false;
            for (int i = 0; i < arr.length(); i++) {
                JSONObject item = arr.optJSONObject(i);
                if (item == null || item.optInt("id", -1) != id) continue;
                boolean isFollowup = item.optBoolean("isFollowup", false);
                if (isFollowup) {
                    // Never auto-repeat a follow-up without fresh schedule sync.
                    continue;
                }
                long triggerAtMs = item.optLong("triggerAtMs", now);
                String localTime = item.optString("time", "");
                String key = item.optString("key", "");
                String repeatMode = item.optString("repeatMode", "");
                triggerAtMs = nextTriggerForItem(key, repeatMode, localTime, triggerAtMs, Math.max(now, triggerAtMs));
                item.put("triggerAtMs", triggerAtMs);
                scheduleOne(context, item, triggerAtMs);
                changed = true;
                break;
            }
            if (changed) {
                prefs.edit().putString(KEY_SCHEDULED, arr.toString()).apply();
            }
        } catch (Exception e) {
            Log.w(TAG, "Failed to roll forward daily reminder", e);
        }
    }

    private static long nextTriggerForItem(
        String key,
        String repeatMode,
        String hhmm,
        long prevTriggerMs,
        long afterMs
    ) {
        boolean isFriday = "friday".equals(repeatMode)
            || "friday_kahf".equals(key)
            || "friday_salawat".equals(key);
        boolean isMonThu = "mon_thu".equals(repeatMode)
            || "fasting_mon_thu".equals(key);
        if (hhmm != null && !hhmm.isEmpty()) {
            try {
                String[] parts = hhmm.split(":");
                int hour = Integer.parseInt(parts[0].trim());
                int minute = Integer.parseInt(parts[1].trim());
                if (hour >= 0 && hour <= 23 && minute >= 0 && minute <= 59) {
                    Calendar cal = Calendar.getInstance();
                    cal.setTimeInMillis(afterMs);
                    cal.set(Calendar.HOUR_OF_DAY, hour);
                    cal.set(Calendar.MINUTE, minute);
                    cal.set(Calendar.SECOND, 0);
                    cal.set(Calendar.MILLISECOND, 0);
                    for (int guard = 0; guard < 14; guard++) {
                        if (cal.getTimeInMillis() > afterMs) {
                            int dow = cal.get(Calendar.DAY_OF_WEEK);
                            if (isFriday) {
                                if (dow == Calendar.FRIDAY) return cal.getTimeInMillis();
                            } else if (isMonThu) {
                                if (dow == Calendar.SUNDAY || dow == Calendar.WEDNESDAY) return cal.getTimeInMillis();
                            } else {
                                return cal.getTimeInMillis();
                            }
                        }
                        cal.add(Calendar.DAY_OF_MONTH, 1);
                    }
                }
            } catch (Exception ignored) {}
        }
        long step = isFriday ? (7L * DAY_MS) : DAY_MS;
        long t = prevTriggerMs > 0 ? prevTriggerMs : afterMs;
        while (t <= afterMs) {
            t += step;
        }
        return t;
    }

    private static long nextTriggerForLocalTime(String hhmm, long afterMs) {
        try {
            String[] parts = hhmm.split(":");
            int hour = Integer.parseInt(parts[0].trim());
            int minute = Integer.parseInt(parts[1].trim());
            if (hour < 0 || hour > 23 || minute < 0 || minute > 59) return afterMs + DAY_MS;
            Calendar cal = Calendar.getInstance();
            cal.setTimeInMillis(afterMs);
            cal.set(Calendar.HOUR_OF_DAY, hour);
            cal.set(Calendar.MINUTE, minute);
            cal.set(Calendar.SECOND, 0);
            cal.set(Calendar.MILLISECOND, 0);
            while (cal.getTimeInMillis() <= afterMs) {
                cal.add(Calendar.DAY_OF_MONTH, 1);
            }
            return cal.getTimeInMillis();
        } catch (Exception e) {
            return afterMs + DAY_MS;
        }
    }

    public static boolean scheduleOnePublic(Context context, JSONObject item, long triggerAtMs) {
        return scheduleOne(context, item, triggerAtMs);
    }

    private static boolean scheduleOne(Context context, JSONObject item, long triggerAtMs) {
        AlarmManager am = (AlarmManager) context.getSystemService(Context.ALARM_SERVICE);
        if (am == null) return false;

        int id = item.optInt("id", 1001);
        Intent intent = new Intent(context, ReminderReceiver.class);
        intent.putExtra(EXTRA_ID, id);
        intent.putExtra(EXTRA_KEY, item.optString("key", ""));
        intent.putExtra(EXTRA_ACTION, item.optString("action", ""));
        intent.putExtra(EXTRA_TITLE, item.optString("title", "سمّع"));
        intent.putExtra(EXTRA_BODY, item.optString("body", ""));
        intent.putExtra(EXTRA_IS_FOLLOWUP, item.optBoolean("isFollowup", false));

        int flags = PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE;
        PendingIntent pi = PendingIntent.getBroadcast(context, id, intent, flags);

        try {
            if (canScheduleExact(context)) {
                // setAlarmClock is the most reliable user-visible alarm: it survives Doze,
                // battery optimization and is exactly what alarm-clock apps use.
                Intent showIntent = context.getPackageManager().getLaunchIntentForPackage(context.getPackageName());
                if (showIntent == null) {
                    showIntent = new Intent(Intent.ACTION_MAIN);
                    showIntent.setPackage(context.getPackageName());
                }
                showIntent.setFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP);
                PendingIntent showPi = PendingIntent.getActivity(
                    context,
                    id,
                    showIntent,
                    PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE
                );
                AlarmManager.AlarmClockInfo clockInfo = new AlarmManager.AlarmClockInfo(triggerAtMs, showPi);
                am.setAlarmClock(clockInfo, pi);
            } else {
                am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, triggerAtMs, pi);
            }
            return true;
        } catch (SecurityException se) {
            Log.w(TAG, "Exact alarm denied, falling back to inexact alarm", se);
            am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, triggerAtMs, pi);
            return true;
        } catch (Exception e) {
            Log.w(TAG, "Failed to schedule alarm id=" + id, e);
            return false;
        }
    }

    public static void cancelAllKnown(Context context) {
        AlarmManager am = (AlarmManager) context.getSystemService(Context.ALARM_SERVICE);
        if (am == null) return;
        int flags = PendingIntent.FLAG_NO_CREATE | PendingIntent.FLAG_IMMUTABLE;
        for (int id : KNOWN_IDS) {
            Intent intent = new Intent(context, ReminderReceiver.class);
            PendingIntent pi = PendingIntent.getBroadcast(context, id, intent, flags);
            if (pi != null) {
                am.cancel(pi);
                pi.cancel();
            }
        }
    }
}
