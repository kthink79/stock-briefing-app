package com.kthink79.stockbriefing.signal

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class SignalAlertRulesTest {

    @Test
    fun `매수 기준 70을 처음 넘으면 buy`() {
        assertEquals("buy", SignalAlertRules.direction(69.9, 70.0))
        assertEquals("buy", SignalAlertRules.direction(52.0, 88.4))
    }

    @Test
    fun `이미 70 위에서 더 오르는 것은 돌파가 아니다`() {
        assertNull(SignalAlertRules.direction(71.0, 82.0))
        assertNull(SignalAlertRules.direction(70.0, 75.0))
    }

    @Test
    fun `매도 기준 30 아래로 내려가면 sell`() {
        assertEquals("sell", SignalAlertRules.direction(30.1, 30.0))
        assertEquals("sell", SignalAlertRules.direction(45.0, 12.2))
    }

    @Test
    fun `30 아래에서 더 내려가는 것은 돌파가 아니다`() {
        assertNull(SignalAlertRules.direction(29.0, 10.0))
    }

    @Test
    fun `중간 구간 움직임과 값 없음은 알리지 않는다`() {
        assertNull(SignalAlertRules.direction(40.0, 69.9))
        assertNull(SignalAlertRules.direction(null, 82.0))
        assertNull(SignalAlertRules.direction(50.0, null))
    }

    @Test
    fun `같은 방향 알림은 12시간 안에 한 번만`() {
        val now = 1_000_000_000_000L
        assertTrue(SignalAlertRules.shouldNotify("buy", null, null, now))
        assertTrue(SignalAlertRules.shouldNotify("buy", "sell", now - 1000, now))
        assertFalse(SignalAlertRules.shouldNotify("buy", "buy", now - 1000, now))
        assertTrue(SignalAlertRules.shouldNotify("buy", "buy", now - SignalAlertRules.COOLDOWN_MS, now))
        assertFalse(SignalAlertRules.shouldNotify(null, "buy", now - 1000, now))
    }

    @Test
    fun `방향 라벨`() {
        assertEquals("매수우위", SignalAlertRules.label("buy"))
        assertEquals("매도우위", SignalAlertRules.label("sell"))
        assertEquals("관망", SignalAlertRules.label(null))
    }
}
