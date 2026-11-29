package com.kthink79.stockbriefing.signal

/**
 * 관심종목 신호 급변 알림 규칙 (웹 signal-engine.js 의 evaluateAlerts 와 같은 기준).
 *
 * 점수가 기준선을 '통과'한 순간만 알린다.
 *   · 매수: 직전 점수 < 70, 이번 점수 >= 70
 *   · 매도: 직전 점수 > 30, 이번 점수 <= 30
 * 처음 계산된 종목(직전 값 없음)과 기준선 안쪽 움직임은 알리지 않는다.
 * 같은 방향 알림은 쿨다운(기본 12시간) 안에서 한 번만 보낸다.
 */
object SignalAlertRules {
    const val BUY_THRESHOLD = 70.0
    const val SELL_THRESHOLD = 30.0
    const val COOLDOWN_MS = 12L * 60L * 60L * 1000L

    /** 'buy' | 'sell' | null */
    fun direction(
        previous: Double?,
        current: Double?,
        buy: Double = BUY_THRESHOLD,
        sell: Double = SELL_THRESHOLD
    ): String? {
        if (previous == null || current == null) return null
        if (previous.isNaN() || current.isNaN()) return null
        return when {
            previous < buy && current >= buy -> "buy"
            previous > sell && current <= sell -> "sell"
            else -> null
        }
    }

    /** 쿨다운을 고려해 이번에 알림을 보낼지 판단한다. */
    fun shouldNotify(
        direction: String?,
        lastDirection: String?,
        lastAtMs: Long?,
        nowMs: Long,
        cooldownMs: Long = COOLDOWN_MS
    ): Boolean {
        if (direction == null) return false
        if (lastDirection != direction) return true
        if (lastAtMs == null) return true
        return (nowMs - lastAtMs) >= cooldownMs
    }

    fun label(direction: String?): String = when (direction) {
        "buy" -> "매수우위"
        "sell" -> "매도우위"
        else -> "관망"
    }
}
