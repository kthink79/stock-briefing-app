# -*- coding: utf-8 -*-
"""릴리스 가드(v3.6 도입 → v3.7 버전 문자열 갱신) — 알림 권한·오프라인 assets·D-Day·신호 알림이
빠지지 않게 고정한다.

화면 눈으로만 확인하던 항목(권한 요청 코드, 캐시 쿼리, assets 동기화, 서비스 워커)을
파일 수준에서 검사해 다음 빌드에서 조용히 되돌아가는 것을 막는다.
"""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


class TestAndroidNotificationPermission(unittest.TestCase):
    def test_manifest_declares_post_notifications_and_no_cleartext(self):
        manifest = read(os.path.join("android", "app", "src", "main", "AndroidManifest.xml"))
        self.assertIn("android.permission.POST_NOTIFICATIONS", manifest)
        self.assertNotIn("usesCleartextTraffic", manifest, "HTTPS 전용으로 바꿨다")

    def test_main_activity_requests_runtime_permission_and_shows_banner(self):
        kotlin = read(
            os.path.join(
                "android", "app", "src", "main", "java", "com", "kthink79",
                "stockbriefing", "MainActivity.kt",
            )
        )
        self.assertIn("Manifest.permission.POST_NOTIFICATIONS", kotlin)
        self.assertIn("requestPermissions(", kotlin)
        self.assertIn("onRequestPermissionsResult", kotlin)
        self.assertIn("permissionBanner", kotlin, "거부 시 안내 배너가 있어야 한다")
        self.assertIn("allowFileAccessFromFileURLs = true", kotlin)
        self.assertIn('addJavascriptInterface', kotlin)
        self.assertIn('"AndroidApp"', kotlin)

    def test_signal_notifier_posts_notification(self):
        notifier = read(
            os.path.join(
                "android", "app", "src", "main", "java", "com", "kthink79",
                "stockbriefing", "notification", "SignalNotifier.kt",
            )
        )
        self.assertIn("stock_signal_channel", notifier)
        self.assertIn("manager.notify(", notifier)


class TestGradleAssetsSync(unittest.TestCase):
    def test_build_copies_web_assets_and_data(self):
        gradle = read(os.path.join("android", "app", "build.gradle"))
        self.assertIn("syncWebApp", gradle)
        self.assertIn("syncWebData", gradle)
        for name in ("index.html", "app.js", "signal-engine.js", "dday.js", "sw.js"):
            self.assertIn(name, gradle, "빌드 때 APK assets 로 복사해야 한다: " + name)
        self.assertIn("include 'signal/h/*.json'", gradle)
        self.assertIn("dependsOn(syncWebApp, syncWebData)", gradle)
        self.assertIn("versionName '3.7.0'", gradle)


class TestWebCacheAndOffline(unittest.TestCase):
    def test_index_points_to_v36_scripts(self):
        html = read("index.html")
        self.assertIn("dday.js?v=3.7.0", html)
        self.assertIn("signal-engine.js?v=3.7.0", html)
        self.assertIn("app.js?v=3.7.0", html)
        self.assertIn("v3.7", html)

    def test_service_worker_exists_and_caches_shell_and_data(self):
        sw = read("sw.js")
        self.assertIn("index.html", sw)
        self.assertIn("signal-engine.js", sw)
        self.assertIn("dday.js", sw)
        self.assertIn("DATA_CACHE", sw)
        self.assertIn(".json", sw, "data/*.json 캐시 규칙이 있어야 한다")
        self.assertIn("v3.7.0", sw)

    def test_app_registers_service_worker_only_on_https(self):
        js = read("app.js")
        self.assertIn("serviceWorker.register('sw.js')", js)
        self.assertIn("location.protocol !== 'https:'", js)

    def test_file_protocol_uses_xhr_fallback(self):
        js = read("app.js")
        self.assertIn("function xhrJSON(", js)
        self.assertIn("location.protocol === 'file:'", js)
        engine = read("signal-engine.js")
        self.assertIn("function xhrJSON(", engine)


class TestHomeSummaryAndAlerts(unittest.TestCase):
    def test_home_summary_has_three_lines(self):
        html = read("index.html")
        block = re.search(r'id="home-summary-lines"(.*?)</ol>', html, re.S)
        self.assertIsNotNone(block)
        self.assertEqual(3, block.group(1).count("<li>"))

    def test_dday_card_present(self):
        html = read("index.html")
        self.assertIn('id="dday-card"', html)
        self.assertIn('id="dday-main"', html)
        self.assertIn("dday.js?v=3.7.0", html)

    def test_app_renders_dday_and_signal_scan(self):
        js = read("app.js")
        self.assertIn("function renderDdayCard(", js)
        self.assertIn("function renderHomeSummary(", js)
        self.assertIn("function runSignalCheck(", js)
        self.assertIn("StockSignal.evaluateAlerts", js)
        self.assertIn("sendSystemNotification", js)
        self.assertIn("requestNotificationPermission", js)

    def test_threshold_alerts_wired_in_engine(self):
        engine = read("signal-engine.js")
        self.assertIn("evaluateAlerts: evaluateAlerts", engine)
        self.assertIn("ALERT_BUY = 70", engine)
        self.assertIn("ALERT_SELL = 30", engine)


if __name__ == "__main__":
    unittest.main()
