/* ============================================================================
   Stock Briefing App — Service Worker (v3.6.0)
   ----------------------------------------------------------------------------
   · 목적 : 웹(GitHub Pages)·모바일 웹앱에서 네트워크가 끊겨도 마지막으로 받은
            화면(셸)과 데이터(JSON)를 그대로 보여 준다.
   · 전략 : 데이터·화면 문서는 네트워크 우선(6초 뒤 캐시), 정적 셸 파일은
            캐시 우선. 외부 도메인 요청은 가로채지 않는다.
   · 버전이 바뀌면 이전 캐시는 activate 단계에서 지운다.
   ========================================================================== */
const VERSION = 'v3.6.0';
const SHELL_CACHE = 'stock-briefing-shell-' + VERSION;
const DATA_CACHE = 'stock-briefing-data-' + VERSION;
const SHELL_FILES = ['./', './index.html', './app.js', './signal-engine.js', './dday.js'];
const NETWORK_TIMEOUT_MS = 6000;

self.addEventListener('install', function (event) {
  event.waitUntil(
    caches.open(SHELL_CACHE)
      .then(function (cache) {
        return Promise.all(SHELL_FILES.map(function (file) {
          return cache.add(file).catch(function () { /* 한 파일 실패는 넘어간다 */ });
        }));
      })
      .then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener('activate', function (event) {
  event.waitUntil(
    caches.keys()
      .then(function (keys) {
        return Promise.all(keys.map(function (key) {
          if (key.indexOf('stock-briefing-') === 0 && key !== SHELL_CACHE && key !== DATA_CACHE) {
            return caches.delete(key);
          }
          return null;
        }));
      })
      .then(function () { return self.clients.claim(); })
  );
});

function withTimeout(promise, ms) {
  return new Promise(function (resolve, reject) {
    const timer = setTimeout(function () { reject(new Error('timeout')); }, ms);
    promise.then(function (value) { clearTimeout(timer); resolve(value); },
                 function (err) { clearTimeout(timer); reject(err); });
  });
}

function networkFirst(request, cacheName, fallbackUrl) {
  const cachePromise = caches.open(cacheName);
  return withTimeout(fetch(request), NETWORK_TIMEOUT_MS)
    .then(function (response) {
      if (response && (response.ok || response.type === 'opaque')) {
        cachePromise.then(function (cache) { cache.put(request, response.clone()); }).catch(function () {});
      }
      return response;
    })
    .catch(function () {
      return cachePromise.then(function (cache) {
        return cache.match(request, { ignoreSearch: true }).then(function (hit) {
          if (hit) return hit;
          if (fallbackUrl) return cache.match(fallbackUrl, { ignoreSearch: true });
          return Response.error();
        });
      });
    });
}

function cacheFirst(request, cacheName) {
  return caches.open(cacheName).then(function (cache) {
    return cache.match(request, { ignoreSearch: true }).then(function (hit) {
      if (hit) return hit;
      return fetch(request).then(function (response) {
        if (response && response.ok) cache.put(request, response.clone()).catch(function () {});
        return response;
      });
    });
  });
}

self.addEventListener('fetch', function (event) {
  const request = event.request;
  if (request.method !== 'GET') return;

  let url;
  try { url = new URL(request.url); } catch (e) { return; }
  if (url.origin !== self.location.origin) return;   // 외부 API(네이버 금융 등)는 그대로 통과

  const isData = /\/data\/.+\.json$/.test(url.pathname) || /manifest\.json$/.test(url.pathname);
  if (isData) {
    event.respondWith(networkFirst(request, DATA_CACHE));
    return;
  }
  if (request.mode === 'navigate') {
    event.respondWith(networkFirst(request, SHELL_CACHE, './index.html'));
    return;
  }
  event.respondWith(cacheFirst(request, SHELL_CACHE));
});
