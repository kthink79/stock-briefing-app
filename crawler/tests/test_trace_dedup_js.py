# -*- coding: utf-8 -*-
"""v3.7 — 키워드 트레이스 뉴스 중복 묶음(클러스터링) 정밀도 회귀 테스트.

2026-12-01 이란 안보수장의 "데이터센터 보복" 발언은 뉴스핌·신아일보·MBC 등
여러 매체가 같은 사건을 다뤘는데도, 말머리([이 시각 세계])·한자 약어(美 ↔ 미)·
어미(공격 ↔ 공격하면) 차이 때문에 묶이지 않고 따로 표시됐다. 여기서는 그 세 건이
한 묶음이 되는지, 그리고 종목·사건이 다른 기사까지 휩쓸지 않는지를 고정한다.

quickjs/esprima가 없는 환경에서는 건너뛴다(app.js 함수를 원문에서 뽑아 실행).
"""
import json
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
APP_JS = os.path.join(ROOT, "app.js")
NEWS_JSON = os.path.join(ROOT, "data", "news_latest.json")

try:  # pragma: no cover - 선택적 의존성
    import esprima
    import quickjs
    HAVE_JS = True
except Exception:  # pragma: no cover
    HAVE_JS = False

DEDUP_FUNCS = ["isTitleStopToken", "stripTitleAffixes", "normTitle", "normalizeTitleText",
               "titleTokens", "titleCoreTokens", "bigramMap", "charDice", "titleTokenMatch",
               "titleOverlap", "similarTitles", "clusterMatchesArticle", "buildTraceClusters",
               "normalizeKeyword"]
DEDUP_CONSTS = ["TITLE_BRACKET_RE", "TITLE_HANJA_SYNONYMS", "TITLE_SHORT_SYNONYMS",
                "TITLE_STOPWORD_STEMS"]

# 2026-12-01 실제 헤드라인 (data/news_latest.json → 뉴스핌·신아일보·MBC)
IRAN_PUMP = '이란 안보수장 "美 공격하면 우리는 데이터센터 겨냥…최악의 대공황 초래할 것"'
IRAN_SIA = '이란 안보수장 "美 전쟁 재개 시 중동 내 데이터센터 공격"'
IRAN_MBC = '[이 시각 세계] 이란 안보수장 "미 공격하면 데이터센터에 보복‥대공황 파국 올 것"'

# 같은 사건이 아닌 이란 기사 — 끌려 들어오면 안 된다
IRAN_TRUMP = '트럼프 "이스라엘 새 정부 구성 전 이란 공격 안돼" 네타냐후 제동(종합)'
IRAN_NETANYAHU = '"네타냐후, 아이젠코트에 이란 공격 설득 시도했지만 실패"'
IRAN_HORMUZ = "美 \"호르무즈 해협에 기뢰 설치하려던 이란 무인수상정 파괴\""


def _extract_dedup_source() -> str:
    """app.js에서 중복 판정 관련 상수·함수 선언만 원문 그대로 뽑아낸다."""
    with open(APP_JS, encoding="utf-8") as f:
        src = f.read()
    tree = esprima.parseScript(src, {"range": True})
    chunks = []
    found = set()
    for node in tree.body:
        kind = getattr(node, "type", "")
        if kind == "VariableDeclaration":
            names = [d.id.name for d in node.declarations if getattr(d, "id", None) is not None]
            if any(n in DEDUP_CONSTS for n in names):
                chunks.append(src[node.range[0]:node.range[1]])
                found.update(n for n in names if n in DEDUP_CONSTS)
        elif kind == "FunctionDeclaration" and node.id.name in DEDUP_FUNCS:
            chunks.append(src[node.range[0]:node.range[1]])
            found.add(node.id.name)
    missing = [n for n in DEDUP_CONSTS + DEDUP_FUNCS if n not in found]
    if missing:
        raise AssertionError("app.js에서 찾지 못한 중복 판정 정의: " + ", ".join(missing))
    return "\n\n".join(chunks)


def _article(title, source="테스트", minute=0, keyword="이란"):
    return {
        "keyword": keyword,
        "title": title,
        "source": source,
        "url": "https://example.com/" + str(minute),
        "date": "2026-12-01",
        "time": "0%d:%02d" % (8 - (minute // 60), minute % 60),
        "published_at": "2026-12-01T%02d:%02d:00+09:00" % (9 - (minute // 60), minute % 60),
    }


@unittest.skipUnless(HAVE_JS, "quickjs/esprima 미설치 — JS 로직 테스트 건너뜀")
class TestTraceDedupJs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx = quickjs.Context()
        cls.ctx.eval(_extract_dedup_source())

    # ------------------------------------------------------------------ 도우미
    def sim(self, a, b):
        return bool(self.ctx.eval("similarTitles(%s, %s)" % (
            json.dumps(a, ensure_ascii=False), json.dumps(b, ensure_ascii=False))))

    def norm(self, title):
        return self.ctx.eval("normalizeTitleText(%s)" % json.dumps(title, ensure_ascii=False))

    def clusters(self, articles):
        out = self.ctx.eval("JSON.stringify(buildTraceClusters(%s, 20))" % json.dumps(
            articles, ensure_ascii=False))
        return json.loads(out)

    def cluster_of(self, clusters, title):
        for idx, c in enumerate(clusters):
            for item in c["items"]:
                if item["title"] == title:
                    return idx
        return -1

    # -------------------------------------------------------------- 정규화 단계
    def test_prefix_suffix_brackets_are_removed(self):
        self.assertEqual("이란 안보수장 미국 공격하면 데이터센터에 보복 대공황 파국 올 것",
                         self.norm(IRAN_MBC))
        self.assertEqual("트럼프 이스라엘 새 정부 구성 전 이란 공격 안돼 네타냐후 제동",
                         self.norm(IRAN_TRUMP))
        self.assertEqual("", self.norm("[속보]"))

    def test_hanja_and_short_country_synonyms_are_unified(self):
        self.assertEqual(self.norm('美 공격하면 데이터센터 겨냥'),
                         self.norm('미 공격하면 데이터센터 겨냥'))
        self.assertEqual(self.norm('中 반도체 수출 규제'),
                         self.norm('중국 반도체 수출 규제'))
        self.assertEqual(self.norm('美·中 정상회담'), self.norm('미국·중국 정상회담'))

    def test_token_roots_match_inflected_words(self):
        self.assertTrue(self.ctx.eval("titleTokenMatch('공격', '공격하면')"))
        self.assertTrue(self.ctx.eval("titleTokenMatch('데이터센터', '데이터센터에')"))
        self.assertFalse(self.ctx.eval("titleTokenMatch('공격', '수출')"))

    # -------------------------------------------------------------- 회귀(12-01)
    def test_iran_datacenter_three_reports_are_one_cluster(self):
        """말머리·한자·어미가 달라도 같은 사건 3건은 한 묶음이어야 한다."""
        self.assertTrue(self.sim(IRAN_PUMP, IRAN_SIA))
        self.assertTrue(self.sim(IRAN_PUMP, IRAN_MBC))
        self.assertTrue(self.sim(IRAN_SIA, IRAN_MBC))

        clusters = self.clusters([
            _article(IRAN_PUMP, "뉴스핌", 0),
            _article(IRAN_SIA, "신아일보", 10),
            _article(IRAN_MBC, "MBC 뉴스", 30),
        ])
        self.assertEqual(1, len(clusters), "같은 사건 3건이 한 클러스터로 묶여야 한다")
        self.assertEqual(3, len(clusters[0]["items"]))
        self.assertEqual({"뉴스핌", "신아일보", "MBC 뉴스"}, set(clusters[0]["sources"]))

    def test_unrelated_iran_reports_stay_separate(self):
        """같은 키워드라도 사건이 다르면 따로 남는다."""
        clusters = self.clusters([
            _article(IRAN_PUMP, "뉴스핌", 0),
            _article(IRAN_TRUMP, "뉴스1", 20),
            _article(IRAN_NETANYAHU, "뉴시스", 40),
            _article(IRAN_HORMUZ, "MBC 뉴스", 60),
        ])
        pump = self.cluster_of(clusters, IRAN_PUMP)
        self.assertNotEqual(self.cluster_of(clusters, IRAN_TRUMP), pump)
        self.assertNotEqual(self.cluster_of(clusters, IRAN_NETANYAHU), pump)
        self.assertNotEqual(self.cluster_of(clusters, IRAN_HORMUZ), pump)

    def test_different_stock_feature_stories_are_not_merged(self):
        """[특징주] 기사는 양식어가 겹쳐도 종목이 다르면 한 묶음이 아니다."""
        a = "[특징주] 엔켐, 2차전지 소재주 매수세 유입에 장중 13% 넘게 올라"
        b = "[특징주] 코세스, SOFC 테마 매수세 유입에 강세…반도체·2차전지 장비 전문기업 부각"
        self.assertFalse(self.sim(a, b))
        clusters = self.clusters([_article(a, "와이드경제", keyword="2차전지"),
                                  _article(b, "와이드경제", 10, keyword="2차전지")])
        self.assertEqual(2, len(clusters))

    def test_cluster_compares_against_every_title_in_it(self):
        """대표 제목 하나만 보지 않고 클러스터 전체 기사·누적 토큰과 비교한다."""
        cluster = {
            "title": IRAN_PUMP,
            "items": [_article(IRAN_PUMP, "뉴스핌")],
            "sources": ["뉴스핌"],
            "tokens": self.ctx.eval("JSON.stringify(titleCoreTokens(%s))" %
                                    json.dumps(IRAN_PUMP, ensure_ascii=False)),
        }
        cluster["tokens"] = json.loads(cluster["tokens"])
        # 누적 토큰과만 겹치는 제목(개별 제목 비교로는 약함)도 클러스터에 붙는다
        self.assertTrue(self.ctx.eval(
            "clusterMatchesArticle(%s, %s)" % (
                json.dumps(cluster, ensure_ascii=False),
                json.dumps({"title": '이란 안보수장 "대공황 파국" 경고…데이터센터 보복 언급'},
                           ensure_ascii=False))))
        self.assertFalse(self.ctx.eval(
            "clusterMatchesArticle(%s, %s)" % (
                json.dumps(cluster, ensure_ascii=False),
                json.dumps({"title": IRAN_TRUMP}, ensure_ascii=False))))

    # ------------------------------------------------------ 실제 수집 데이터 회귀
    def test_live_snapshot_groups_same_event_when_present(self):
        """수집 스냅샷에 12-01 세 건이 남아 있으면 한 클러스터로 묶여야 한다.

        news_latest.json은 스케줄러가 계속 갱신하므로, 세 건이 아직 있을 때만 검사한다.
        """
        if not os.path.exists(NEWS_JSON):
            self.skipTest("news_latest.json 없음")
        with open(NEWS_JSON, encoding="utf-8") as f:
            data = json.load(f)
        articles = []

        def walk(node):
            if isinstance(node, dict):
                if isinstance(node.get("title"), str) and node.get("keyword") == "이란":
                    articles.append(node)
                for v in node.values():
                    walk(v)
            elif isinstance(node, list):
                for v in node:
                    walk(v)

        walk(data)
        titles = [a["title"] for a in articles]
        wanted = [t for t in (IRAN_PUMP, IRAN_SIA, IRAN_MBC) if t in titles]
        if len(wanted) < 3:
            self.skipTest("12-01 이란 안보수장 3건이 스냅샷에서 이미 빠짐")

        clusters = self.clusters(articles)
        same = [self.cluster_of(clusters, t) for t in wanted]
        self.assertEqual(1, len(set(same)), "같은 사건 3건이 서로 다른 클러스터로 갈렸다")
        cluster = clusters[same[0]]
        self.assertGreaterEqual(len(cluster["sources"]), 3)


if __name__ == "__main__":
    unittest.main()
