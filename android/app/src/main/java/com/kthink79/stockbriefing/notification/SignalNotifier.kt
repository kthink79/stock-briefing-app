package com.kthink79.stockbriefing.notification

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.content.ContextCompat
import com.kthink79.stockbriefing.MainActivity

/**
 * 매수·매도 신호 급변 알림을 기기 알림으로 띄운다.
 *
 * 웹앱(app.js)이 계산한 점수를 AndroidApp 브릿지로 넘겨 주면, 이 객체가
 * 알림 채널을 만들고 상태 표시줄 알림을 게시한다. 점수 계산은 웹앱이 하므로
 * 여기서는 '받은 내용을 알림으로 보여 주는 일'만 한다(없는 값을 만들지 않는다).
 */
object SignalNotifier {
    const val CHANNEL_SIGNAL = "stock_signal_channel"
    const val PERMISSION_POST_NOTIFICATIONS = "android.permission.POST_NOTIFICATIONS"

    /** Android 13+ 런타임 권한과 시스템 알림 차단 상태를 모두 확인한다. */
    fun hasPermission(context: Context): Boolean {
        val enabled = notificationManager(context)?.areNotificationsEnabled() ?: false
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            val granted = ContextCompat.checkSelfPermission(
                context, PERMISSION_POST_NOTIFICATIONS
            ) == PackageManager.PERMISSION_GRANTED
            return granted && enabled
        }
        return enabled
    }

    private fun notificationManager(context: Context): NotificationManager? =
        context.getSystemService(Context.NOTIFICATION_SERVICE) as? NotificationManager

    fun ensureChannel(context: Context) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        val manager = notificationManager(context) ?: return
        if (manager.getNotificationChannel(CHANNEL_SIGNAL) != null) return
        val channel = NotificationChannel(
            CHANNEL_SIGNAL,
            "관심종목 매수·매도 신호",
            NotificationManager.IMPORTANCE_HIGH
        ).apply {
            description = "관심종목 점수가 매수 기준(70↑)·매도 기준(30↓)을 통과할 때 알립니다."
            enableVibration(true)
        }
        manager.createNotificationChannel(channel)
    }

    /** 신호 알림 게시. 권한이 없으면 false를 돌려 웹앱이 화면 배너로 대신 알린다. */
    fun notifySignal(context: Context, title: String, body: String): Boolean {
        if (!hasPermission(context)) return false
        ensureChannel(context)
        val manager = notificationManager(context) ?: return false

        val openIntent = Intent(context, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP
            putExtra(MainActivity.EXTRA_OPEN_TAB, "company")
        }
        val notificationId = ("signal:" + title + "|" + body).hashCode() and 0x7fffffff
        val contentIntent = PendingIntent.getActivity(
            context,
            notificationId,
            openIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )

        val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Notification.Builder(context, CHANNEL_SIGNAL)
        } else {
            @Suppress("DEPRECATION")
            Notification.Builder(context)
        }
        val notification = builder
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setContentTitle(title)
            .setContentText(body)
            .setStyle(Notification.BigTextStyle().bigText(body))
            .setAutoCancel(true)
            .setContentIntent(contentIntent)
            .build()

        manager.notify(notificationId, notification)
        return true
    }
}
