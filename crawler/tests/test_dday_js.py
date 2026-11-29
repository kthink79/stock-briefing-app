# -*- coding: utf-8 -*-
"""주요 이벤트 D-Day 엔진(dday.js) 테스트.

dday.js 는 DOM 없이 동작하는 순수 계산 모듈이다. quickjs 로 파일을 그대로
실행해 KST 기준 D-Day 계산·정렬·필터·대표 일정 선택을 검증한다.
quickjs 가 없는 환경에서는 건너뛴다.
"""
import json
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DDay_JS = os.path.join(ROOT, "dday.js")

try:  # pragma: no cover
    import quickjs
    HAVE_JS = True
except Exception:  # pragma: no cover
    HAVE_JS = False

CALENDAR = [
    {"id": "1", "title": "11월 시카고 PMI ★", "market": "us", "date": "2026-11-30",
     "time": "23:45", "datetime": "2026-11-30T23:45:00+09:00", "note": "이전: 55.3 예측: 55",
     "importance": 1},
    {"id": "2", "title": "엔비디아 젠슨 황 CEO 하원 청문회 (비공개)", "market": "us",
     "date": "2026-12-01", "time": "23:30", "datetime": "2026-12-01T23:30:00+09:00",
     "note": "", "importance": 0},
    {"id": "3", "title": "12월 FOMC 금리 결정 ★★★", "market": "us", "date": "2026-12-10",
     "time": "04:00", "datetime": "2026-12-10T04:00:00+09:00", "note": "", "importance": 3},
    {"id": "4", "title": "삼성전자 4분기 실적 발표 ★★", "market": "kr", "date": "2027-01-07",
     "time": "09:00", "datetime": "2027-01-07T09:00:00+09:00", "note": "", "importance": 2},
    {"id": "5", "title": "지난주 배당락", "market": "kr", "date": "2026-11-27", "time": "09:00",
     "datetime": "2026-11-27T09:00:00+09:00", "note": "", "importance": 2},
    {"id": "6", "title": "날짜 없는 일정", "market": "us", "note": "", "importance": 3},
]

NOW = "2026-11-29T12:50:00+09:00"


@unittest.skipUnless(HAVE_JS, "quickjs 없음")
class DDayTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = "var window = {};" + open(DDay_JS, encoding="utf-8").read()
        cls.ctx = quickjs.Context()
        cls.ctx.eval(src)
        assert cls.ctx.eval("typeof StockDday") == "object"
        cls.ctx.eval("var __cal = " + json.dumps(CALENDAR, ensure_ascii=False) + ";")
        cls.ctx.eval("var __now = Date.parse(" + json.dumps(NOW) + ");")

    def call(self, expr):
        return json.loads(self.ctx.eval(expr))

    def test_upcoming_is_sorted_and_excludes_past(self):
        out = self.call("JSON.stringify(StockDday.upcoming(__cal, {now: __now}))")
        ids = [e["id"] for e in out]
        self.assertEqual(["1", "2", "3", "4"], ids)

    def test_past_only_when_requested(self):
        out = self.call(
            "JSON.stringify(StockDday.upcoming(__cal, {now: __now, includePast: true}))"
        )
        ids = [e["id"] for e in out]
        self.assertIn("5", ids)
        self.assertEqual(ids[0], "5")

    def test_dday_labels(self):
        out = self.call("JSON.stringify(StockDday.upcoming(__cal, {now: __now}))")
        by_id = {e["id"]: e for e in out}
        self.assertEqual("D-1", by_id["1"]["dday"])
        self.assertEqual("D-2", by_id["2"]["dday"])
        self.assertEqual("D-11", by_id["3"]["dday"])
        self.assertEqual("D-39", by_id["4"]["dday"])

    def test_label_helper(self):
        self.assertEqual("D-DAY", self.ctx.eval("StockDday.label(0)"))
        self.assertEqual("D-3", self.ctx.eval("StockDday.label(3)"))
        self.assertEqual("D+1", self.ctx.eval("StockDday.label(-1)"))

    def test_categories(self):
        self.assertEqual("fomc", self.ctx.eval("StockDday.categorize('12월 FOMC 금리 결정').key"))
        self.assertEqual("earnings", self.ctx.eval("StockDday.categorize('삼성전자 잠정실적 발표').key"))
        self.assertEqual("hearing", self.ctx.eval("StockDday.categorize('CEO 청문회').key"))
        self.assertEqual("dividend", self.ctx.eval("StockDday.categorize('배당락일').key"))
        self.assertEqual("macro", self.ctx.eval("StockDday.categorize('11월 ISM 제조업 PMI').key"))

    def test_events_without_date_are_dropped(self):
        out = self.call("JSON.stringify(StockDday.upcoming(__cal, {now: __now, limit: 50}))")
        self.assertNotIn("6", [e["id"] for e in out])

    def test_pick_main_is_nearest_within_a_day(self):
        out = self.call("JSON.stringify(StockDday.upcoming(__cal, {now: __now}))")
        main = self.call("JSON.stringify(StockDday.pickMain(" + json.dumps(out, ensure_ascii=False) + "))")
        self.assertEqual("1", main["id"], "대표는 가장 가까운 날짜(하루 뒤까지)에서 골라야 한다")

    def test_pick_main_prefers_important_on_same_or_next_day(self):
        cal = [
            {"id": "a", "title": "단순 일정", "date": "2026-11-30", "importance": 0},
            {"id": "b", "title": "FOMC 금리 결정 ★★★", "date": "2026-11-30", "importance": 3},
        ]
        out = self.call(
            "JSON.stringify(StockDday.upcoming(" + json.dumps(cal, ensure_ascii=False) +
            ", {now: __now}))"
        )
        main = self.call("JSON.stringify(StockDday.pickMain(" + json.dumps(out, ensure_ascii=False) + "))")
        self.assertEqual("b", main["id"])

    def test_summary_line(self):
        out = self.call("JSON.stringify(StockDday.upcoming(__cal, {now: __now}))")
        summary = self.ctx.eval("StockDday.summary(" + json.dumps(out[0], ensure_ascii=False) + ")")
        self.assertTrue(summary.startswith("D-1 · 11/30(월) 23:45"))
        self.assertIn("시카고 PMI", summary)

    def test_limit_and_min_importance(self):
        out = self.call("JSON.stringify(StockDday.upcoming(__cal, {now: __now, limit: 2}))")
        self.assertEqual(2, len(out))
        out = self.call("JSON.stringify(StockDday.upcoming(__cal, {now: __now, minImportance: 2}))")
        self.assertEqual(["3", "4"], [e["id"] for e in out])

    def test_empty_calendar(self):
        self.assertEqual("[]", self.ctx.eval("JSON.stringify(StockDday.upcoming([], {}))"))
        self.assertEqual("null", self.ctx.eval("JSON.stringify(StockDday.pickMain([]))"))


if __name__ == "__main__":
    unittest.main()
