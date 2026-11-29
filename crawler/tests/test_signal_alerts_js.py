# -*- coding: utf-8 -*-
"""관심종목 매수·매도 신호 급변 알림(signal-engine.js evaluateAlerts) 테스트.

· 처음 계산(직전 점수 없음)은 알림이 아니라 기준선만 저장한다.
· 70↑ / 30↓ 를 '통과'한 순간만 알린다(이미 위/아래에서 더 움직이는 것은 제외).
· 같은 방향 알림은 쿨다운 안에서 한 번만 보낸다.
"""
import json
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ENGINE_JS = os.path.join(ROOT, "signal-engine.js")

try:  # pragma: no cover
    import quickjs
    HAVE_JS = True
except Exception:  # pragma: no cover
    HAVE_JS = False

NOW = 1_764_400_000_000  # 임의의 고정 시각


@unittest.skipUnless(HAVE_JS, "quickjs 없음")
class SignalAlertTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx = quickjs.Context()
        cls.ctx.eval("var window = {};" + open(ENGINE_JS, encoding="utf-8").read())
        assert cls.ctx.eval("typeof StockSignal") == "object"

    def evaluate(self, items, state=None, opts=None):
        expr = "JSON.stringify(StockSignal.evaluateAlerts(%s, %s, %s))" % (
            json.dumps(items, ensure_ascii=False),
            json.dumps(state or {}, ensure_ascii=False),
            json.dumps(opts or {"now": NOW}, ensure_ascii=False),
        )
        return json.loads(self.ctx.eval(expr))

    def test_first_observation_only_sets_baseline(self):
        out = self.evaluate([{"code": "005930", "name": "삼성전자", "score": 82.5}])
        self.assertEqual([], out["alerts"])
        self.assertEqual(82.5, out["scores"]["005930"])
        self.assertEqual(1, len(out["baseline"]))

    def test_buy_crossing(self):
        out = self.evaluate(
            [{"code": "005930", "name": "삼성전자", "score": 71.2}],
            {"scores": {"005930": 66.0}},
        )
        self.assertEqual(1, len(out["alerts"]))
        alert = out["alerts"][0]
        self.assertEqual("buy", alert["dir"])
        self.assertEqual(71.2, alert["score"])
        self.assertEqual(66.0, alert["prev"])
        self.assertEqual(70, alert["threshold"])
        self.assertEqual("매수우위", alert["grade"])

    def test_no_alert_when_already_above(self):
        out = self.evaluate(
            [{"code": "005930", "name": "삼성전자", "score": 78.0}],
            {"scores": {"005930": 72.0}},
        )
        self.assertEqual([], out["alerts"])

    def test_sell_crossing(self):
        out = self.evaluate(
            [{"code": "NVDA", "name": "엔비디아", "score": 28.4}],
            {"scores": {"NVDA": 35.0}},
        )
        alert = out["alerts"][0]
        self.assertEqual("sell", alert["dir"])
        self.assertEqual(30, alert["threshold"])
        self.assertEqual("매도우위", alert["grade"])

    def test_no_alert_when_already_below(self):
        out = self.evaluate(
            [{"code": "NVDA", "name": "엔비디아", "score": 20.0}],
            {"scores": {"NVDA": 25.0}},
        )
        self.assertEqual([], out["alerts"])

    def test_cooldown_holds_same_direction(self):
        state = {
            "scores": {"005930": 69.0},
            "alerts": {"005930": {"dir": "buy", "at": NOW - 60 * 60 * 1000, "score": 71.0}},
        }
        out = self.evaluate([{"code": "005930", "name": "삼성전자", "score": 74.0}], state)
        self.assertEqual([], out["alerts"])
        self.assertEqual("cooldown", out["held"][0]["reason"])

    def test_cooldown_expires(self):
        state = {
            "scores": {"005930": 69.0},
            "alerts": {"005930": {"dir": "buy", "at": NOW - 13 * 60 * 60 * 1000, "score": 71.0}},
        }
        out = self.evaluate([{"code": "005930", "name": "삼성전자", "score": 74.0}], state)
        self.assertEqual(1, len(out["alerts"]))

    def test_direction_change_not_held(self):
        state = {
            "scores": {"005930": 40.0},
            "alerts": {"005930": {"dir": "buy", "at": NOW - 60 * 1000, "score": 72.0}},
        }
        out = self.evaluate([{"code": "005930", "name": "삼성전자", "score": 22.0}], state)
        self.assertEqual("sell", out["alerts"][0]["dir"])

    def test_null_score_is_ignored(self):
        out = self.evaluate([
            {"code": "005930", "name": "삼성전자", "score": None},
            {"code": "000660", "name": "SK하이닉스", "score": 55.0},
        ], {"scores": {"005930": 60.0, "000660": 54.0}})
        self.assertEqual([], out["alerts"])
        self.assertNotIn("005930", out["scores"])
        self.assertEqual(55.0, out["scores"]["000660"])

    def test_alert_text(self):
        out = self.evaluate(
            [{"code": "005930", "name": "삼성전자", "score": 71.2}],
            {"scores": {"005930": 66.0}},
        )
        text = self.ctx.eval(
            "StockSignal.alertText(" + json.dumps(out["alerts"][0], ensure_ascii=False) + ")"
        )
        self.assertIn("매수", text)
        self.assertIn("삼성전자", text)
        self.assertIn("71.2", text)

    def test_thresholds_exported(self):
        self.assertEqual(70, json.loads(self.ctx.eval("JSON.stringify(StockSignal.ALERT.buy)")))
        self.assertEqual(30, json.loads(self.ctx.eval("JSON.stringify(StockSignal.ALERT.sell)")))


if __name__ == "__main__":
    unittest.main()
