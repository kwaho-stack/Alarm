package com.gyeotduri.desk.alarm

import android.app.AlarmManager
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Build
import com.gyeotduri.desk.MainActivity
import com.gyeotduri.desk.R
import com.gyeotduri.desk.core.nextSlot
import com.gyeotduri.desk.data.Store
import java.time.LocalDateTime
import java.time.ZoneId

/** 매 시 초과근무 기록 알림 — 데스크톱과 같은 시각(평일 저녁 6시~아침 8시, 휴일 매 시)에 휴대폰 알림. */
object Alarms {
    private const val CHANNEL = "hourly"
    private const val REQ = 1
    private const val NOTI_ID = 1
    /** 앱의 매 시 알림 사용 여부(지금은 홈에 켜고 끌 곳이 없어 꺼 둠). */
    const val HOURLY = false

    private fun pending(ctx: Context): PendingIntent = PendingIntent.getBroadcast(
        ctx, REQ, Intent(ctx, AlarmReceiver::class.java),
        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
    )

    /** 다음 알림 예약(꺼져 있으면 취소). 설정을 바꾸거나 알림이 울린 뒤·재부팅 뒤 부름. */
    fun schedule(ctx: Context) {
        Store.init(ctx)
        val am = ctx.getSystemService(AlarmManager::class.java) ?: return
        val pi = pending(ctx)
        am.cancel(pi)
        if (!HOURLY || !Store.enabled) return
        // 30초 여유: 막 울린 그 시각을 다시 잡지 않게
        val at = nextSlot(Store.minute, LocalDateTime.now().plusSeconds(30)) { Store.info(it) } ?: return
        val ms = at.atZone(ZoneId.systemDefault()).toInstant().toEpochMilli()
        val exact = Build.VERSION.SDK_INT < 31 || am.canScheduleExactAlarms()
        try {
            if (exact) am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, ms, pi)
            else am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, ms, pi)
        } catch (e: SecurityException) {
            am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, ms, pi)
        }
    }

    fun notifyNow(ctx: Context) {
        val nm = ctx.getSystemService(NotificationManager::class.java) ?: return
        if (Build.VERSION.SDK_INT >= 26) {
            nm.createNotificationChannel(
                NotificationChannel(CHANNEL, "매 시 초과근무 기록 알림", NotificationManager.IMPORTANCE_HIGH).apply {
                    description = "매 시 정해진 분에 초과근무 기록을 알려줘요"
                }
            )
        }
        val open = PendingIntent.getActivity(
            ctx, 0, Intent(ctx, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val now = LocalDateTime.now()
        val n = android.app.Notification.Builder(ctx, CHANNEL)
            .setSmallIcon(R.drawable.ic_stat_bell)
            .setContentTitle("초과근무 기록 시간이에요")
            .setContentText("%02d:%02d · 인사랑에서 초과근무를 기록하세요".format(now.hour, now.minute))
            .setColor(0xFF8B6DFF.toInt())
            .setContentIntent(open)
            .setAutoCancel(true)
            .setCategory(android.app.Notification.CATEGORY_REMINDER)
            .build()
        try { nm.notify(NOTI_ID, n) } catch (e: SecurityException) { /* 알림 권한 없음 */ }
    }
}

class AlarmReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        Store.init(ctx)
        if (Alarms.HOURLY && Store.enabled) Alarms.notifyNow(ctx)
        Alarms.schedule(ctx)
    }
}

/** 재부팅·앱 업데이트·시간 변경 뒤 다시 예약. */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) = Alarms.schedule(ctx)
}
