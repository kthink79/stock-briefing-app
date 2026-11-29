package com.kthink79.stockbriefing

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.webkit.JavascriptInterface
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import com.kthink79.stockbriefing.notification.AlarmScheduler
import com.kthink79.stockbriefing.notification.SignalNotifier

class MainActivity : Activity() {

    companion object {
        private const val REQ_POST_NOTIFICATIONS = 2001
        const val EXTRA_OPEN_TAB = "open_tab"
        private const val PREFS = "stock_briefing_prefs"
        private const val PREF_NOTIF_ASKED = "notif_permission_asked"
        private const val REMOTE_URL = "https://kthink79.github.io/stock-briefing-app/index.html"
    }

    private lateinit var webView: WebView
    private lateinit var permissionBanner: LinearLayout
    private lateinit var permissionText: TextView
    private lateinit var permissionButton: Button

    @SuppressLint("SetJavaScriptEnabled")
    @Suppress("DEPRECATION")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        // 매일 아침 8시 모닝 브리핑 알림
        try {
            AlarmScheduler.scheduleDaily8AMBriefing(this)
        } catch (e: Exception) {
            e.printStackTrace()
        }

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            layoutParams = ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
            )
        }

        permissionBanner = buildPermissionBanner()
        root.addView(permissionBanner)

        webView = WebView(this).apply {
            layoutParams = LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                0,
                1f
            )
            settings.apply {
                javaScriptEnabled = true
                domStorageEnabled = true
                cacheMode = WebSettings.LOAD_DEFAULT
                allowFileAccess = true
                allowContentAccess = true
                allowFileAccessFromFileURLs = true          // APK 오프라인 폴백(data/*.json) 읽기
                allowUniversalAccessFromFileURLs = false     // 원격 스크립트에 파일 접근은 주지 않는다
                loadWithOverviewMode = true
                useWideViewPort = true
                builtInZoomControls = false
                displayZoomControls = false
            }
            addJavascriptInterface(WebAppBridge(), "AndroidApp")
            webViewClient = object : WebViewClient() {
                override fun onReceivedError(
                    view: WebView?,
                    request: WebResourceRequest?,
                    error: WebResourceError?
                ) {
                    super.onReceivedError(view, request, error)
                    // 네트워크 오류 시 APK에 동봉한 최신(v3.6) 화면으로 폴백
                    if (request?.isForMainFrame == true) {
                        view?.loadUrl("file:///android_asset/index.html")
                    }
                }
            }
            loadUrl(REMOTE_URL)
        }
        root.addView(webView)

        setContentView(root)

        openRequestedTab(intent)
        requestNotificationPermissionIfNeeded(false)
    }

    override fun onNewIntent(intent: Intent?) {
        super.onNewIntent(intent)
        openRequestedTab(intent)
    }

    override fun onResume() {
        super.onResume()
        updatePermissionBanner()
        webView.evaluateJavascript(
            "if (typeof refreshNotificationBanner === 'function') refreshNotificationBanner();" +
                "if (typeof runSignalCheck === 'function') runSignalCheck(false);",
            null
        )
    }

    override fun onBackPressed() {
        @Suppress("DEPRECATION")
        if (this::webView.isInitialized && webView.canGoBack()) {
            webView.goBack()
        } else {
            @Suppress("DEPRECATION")
            super.onBackPressed()
        }
    }

    /* ------------------------------------------------------- 알림 권한 배너 */

    private fun buildPermissionBanner(): LinearLayout {
        val banner = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setBackgroundColor(0xFF3D2B00.toInt())
            setPadding(dp(12), dp(10), dp(12), dp(10))
            visibility = View.GONE
        }
        permissionText = TextView(this).apply {
            setTextColor(0xFFF0D48A.toInt())
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f)
            text = "🔔 알림 권한이 꺼져 있어 매수·매도 신호 알림을 받을 수 없습니다."
            layoutParams = LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)
        }
        permissionButton = Button(this).apply {
            text = "알림 켜기"
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f)
            setOnClickListener { handlePermissionButton() }
        }
        banner.addView(permissionText)
        banner.addView(permissionButton)
        return banner
    }

    private fun updatePermissionBanner() {
        if (SignalNotifier.hasPermission(this)) {
            permissionBanner.visibility = View.GONE
            return
        }
        permissionBanner.visibility = View.VISIBLE
        val permanentlyDenied = Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            wasAsked() && !shouldShowRequestPermissionRationale(Manifest.permission.POST_NOTIFICATIONS)
        permissionText.text = if (permanentlyDenied) {
            "🔔 알림이 꺼져 있어 매수·매도 신호 알림을 받을 수 없습니다. 기기 설정에서 알림을 허용해 주세요."
        } else {
            "🔔 알림을 켜면 관심종목 매수·매도 신호를 바로 받을 수 있습니다."
        }
        permissionButton.text = if (permanentlyDenied) "설정 열기" else "알림 켜기"
    }

    private fun handlePermissionButton() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            wasAsked() && !shouldShowRequestPermissionRationale(Manifest.permission.POST_NOTIFICATIONS) &&
            !SignalNotifier.hasPermission(this)
        ) {
            openNotificationSettings()
        } else {
            requestNotificationPermissionIfNeeded(true)
        }
    }

    private fun requestNotificationPermissionIfNeeded(force: Boolean) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) {
            updatePermissionBanner()
            return
        }
        if (SignalNotifier.hasPermission(this)) {
            updatePermissionBanner()
            return
        }
        if (!force && wasAsked()) {
            updatePermissionBanner()
            return
        }
        markAsked()
        requestPermissions(
            arrayOf(Manifest.permission.POST_NOTIFICATIONS),
            REQ_POST_NOTIFICATIONS
        )
    }

    override fun onRequestPermissionsResult(
        requestCode: Int,
        permissions: Array<out String>,
        grantResults: IntArray
    ) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == REQ_POST_NOTIFICATIONS) {
            updatePermissionBanner()
            if (grantResults.isNotEmpty() && grantResults[0] == PackageManager.PERMISSION_GRANTED) {
                webView.evaluateJavascript(
                    "if (typeof refreshNotificationBanner === 'function') refreshNotificationBanner();",
                    null
                )
            }
        }
    }

    private fun wasAsked(): Boolean =
        getSharedPreferences(PREFS, MODE_PRIVATE).getBoolean(PREF_NOTIF_ASKED, false)

    private fun markAsked() {
        getSharedPreferences(PREFS, MODE_PRIVATE).edit().putBoolean(PREF_NOTIF_ASKED, true).apply()
    }

    private fun openNotificationSettings() {
        val intent = Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).apply {
            putExtra(Settings.EXTRA_APP_PACKAGE, packageName)
        }
        try {
            startActivity(intent)
        } catch (e: Exception) {
            startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS).apply {
                data = Uri.fromParts("package", packageName, null)
            })
        }
    }

    private fun openRequestedTab(intent: Intent?) {
        val tab = intent?.getStringExtra(EXTRA_OPEN_TAB) ?: return
        if (!this::webView.isInitialized) return
        webView.post {
            webView.evaluateJavascript(
                "if (typeof switchTab === 'function') switchTab('$tab');",
                null
            )
        }
    }

    private fun permissionState(): String {
        if (SignalNotifier.hasPermission(this)) return "granted"
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) return "denied"
        val canAsk = !wasAsked() || shouldShowRequestPermissionRationale(Manifest.permission.POST_NOTIFICATIONS)
        return if (canAsk) "default" else "denied"
    }

    private fun dp(value: Int): Int =
        (value * resources.displayMetrics.density).toInt()

    /* ------------------------------------------------------- 웹앱 브릿지 */

    inner class WebAppBridge {
        @JavascriptInterface
        fun notifySignal(title: String, body: String): Boolean {
            ensureChannelSafely()
            return SignalNotifier.notifySignal(this@MainActivity, title, body)
        }

        @JavascriptInterface
        fun notificationPermission(): String = permissionState()

        @JavascriptInterface
        fun requestNotificationPermission() {
            runOnUiThread { requestNotificationPermissionIfNeeded(true) }
        }

        @JavascriptInterface
        fun openNotificationSettings() {
            runOnUiThread { openNotificationSettings() }
        }

        @JavascriptInterface
        fun platform(): String = "android"

        @JavascriptInterface
        fun appVersion(): String = BuildConfig.VERSION_NAME
    }

    private fun ensureChannelSafely() {
        try {
            SignalNotifier.ensureChannel(this)
        } catch (e: Exception) {
            e.printStackTrace()
        }
    }
}
