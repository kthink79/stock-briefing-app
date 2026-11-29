/* ============================================================================
   주요 이벤트 D-Day 엔진 (dday.js) — v3.6.0
   ----------------------------------------------------------------------------
   · 입력 : SAVE 경제 캘린더(data/save_latest.json → calendar, news_latest.json
            → save.calendar)의 일정 목록. 항목: {title, date, time, datetime,
            importance, market, note}
   · 역할 : 실적 발표·배당락·FOMC·청문회·주요 거시지표를 골라 오늘(KST) 기준
            D-Day 라벨과 함께 가까운 순으로 정렬한다.
   · 원칙 : 날짜가 없는 일정은 버린다(추정일을 만들지 않는다). 지난 일정은
            기본으로 제외한다.
   ========================================================================== */
var StockDday = (function () {
  'use strict';

  var VERSION = '1.0.0';
  var KST_MS = 9 * 3600 * 1000;

  /* 일정 성격 분류 — 제목에 나타난 말로만 판단한다(없으면 '일정'). */
  var CATEGORIES = [
    { key: 'fomc', label: 'FOMC·금리', icon: '🏦', re: /(FOMC|연준|기준금리|금리\s*(인상|인하|동결)|의사록|파월|연설)/i },
    { key: 'earnings', label: '실적', icon: '📊', re: /(실적|어닝|earnings|분기\s*(매출|영업)|잠정실적)/i },
    { key: 'dividend', label: '배당', icon: '💰', re: /(배당|배당락|분배금)/ },
    { key: 'hearing', label: '청문회', icon: '⚖️', re: /(청문회|공청회|증언)/ },
    { key: 'macro', label: '거시지표', icon: '📉', re: /(PMI|고용|실업|CPI|PCE|물가|소비자심리|GDP|무역수지|재고|수급|청구건수|제조업|서비스업|기대인플레이션|금리결정|국채|입찰)/i },
    { key: 'event', label: '기업행사', icon: '🏢', re: /(GTC|컨퍼런스|주주총회|IPO|상장|발표회|데모데이)/i }
  ];

  function num(v) {
    if (v === null || v === undefined) return null;
    var n = typeof v === 'number' ? v : parseFloat(String(v).replace(/,/g, ''));
    return isFinite(n) ? n : null;
  }

  function pad2(n) { return (n < 10 ? '0' : '') + n; }

  /* KST 벽시계 기준 연/월/일 */
  function kstParts(ms) {
    var d = new Date(ms + KST_MS);
    return {
      y: d.getUTCFullYear(), m: d.getUTCMonth() + 1, d: d.getUTCDate(),
      hh: d.getUTCHours(), mm: d.getUTCMinutes(), dow: d.getUTCDay()
    };
  }

  function dateKeyFromMs(ms) {
    var p = kstParts(ms);
    return p.y + '-' + pad2(p.m) + '-' + pad2(p.d);
  }

  /* 'YYYY-MM-DD' → 그날 00:00(KST)의 epoch ms */
  function dateKeyToMs(key) {
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(key || ''));
    if (!m) return null;
    return Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3])) - KST_MS;
  }

  /* 일정의 날짜 키 — date 우선, 없으면 datetime을 KST로 변환 */
  function eventDateKey(ev) {
    if (!ev) return null;
    if (ev.date && dateKeyToMs(ev.date) !== null) return ev.date;
    if (ev.datetime) {
      var t = Date.parse(ev.datetime);
      if (!isNaN(t)) return dateKeyFromMs(t);
    }
    return null;
  }

  /* 일정의 실제 시각(ms) — datetime이 있으면 그 값, 없으면 그날 00:00 KST */
  function eventMs(ev) {
    if (!ev) return null;
    if (ev.datetime) {
      var t = Date.parse(ev.datetime);
      if (!isNaN(t)) return t;
    }
    var key = eventDateKey(ev);
    if (!key) return null;
    var base = dateKeyToMs(key);
    if (base === null) return null;
    var hm = /^(\d{1,2}):(\d{2})$/.exec(String(ev.time || ''));
    if (hm) base += (Number(hm[1]) * 60 + Number(hm[2])) * 60000;
    return base;
  }

  /* 오늘(KST)과 일정 날짜의 차이(일). 오늘=0, 내일=1 */
  function daysUntil(ev, nowMs) {
    var key = eventDateKey(ev);
    if (!key) return null;
    var today = dateKeyFromMs(nowMs === undefined || nowMs === null ? Date.now() : Number(nowMs));
    var a = dateKeyToMs(today), b = dateKeyToMs(key);
    if (a === null || b === null) return null;
    return Math.round((b - a) / 86400000);
  }

  function label(days) {
    if (days === null || days === undefined) return '';
    if (days === 0) return 'D-DAY';
    if (days > 0) return 'D-' + days;
    return 'D+' + Math.abs(days);
  }

  function categorize(title) {
    var t = String(title || '');
    for (var i = 0; i < CATEGORIES.length; i++) {
      if (CATEGORIES[i].re.test(t)) return CATEGORIES[i];
    }
    return { key: 'event', label: '일정', icon: '🗓', re: /$^/ };
  }

  /* 중요도: importance 필드와 제목의 ★ 개수 중 큰 값 (0~3) */
  function importance(ev) {
    var stars = (String((ev && ev.title) || '').match(/★/g) || []).length;
    var field = num(ev && ev.importance);
    var v = Math.max(stars, field === null ? 0 : field);
    return Math.max(0, Math.min(3, Math.round(v)));
  }

  /* 다가오는 주요 일정 — 가까운 순. opts: {now, limit, minImportance, includePast, includeToday} */
  function upcoming(calendar, opts) {
    opts = opts || {};
    var now = (opts.now === undefined || opts.now === null) ? Date.now() : Number(opts.now);
    var limit = opts.limit === undefined ? 6 : Math.max(0, Number(opts.limit) || 0);
    var minImp = opts.minImportance === undefined ? 0 : Number(opts.minImportance) || 0;
    var includePast = !!opts.includePast;
    var list = [];

    (calendar || []).forEach(function (ev) {
      if (!ev) return;
      var ms = eventMs(ev);
      if (ms === null) return;
      var days = daysUntil(ev, now);
      if (days === null) return;
      if (days < 0 && !includePast) return;
      var imp = importance(ev);
      if (imp < minImp) return;
      var cat = categorize(ev.title);
      list.push({
        id: ev.id === undefined ? null : ev.id,
        title: String(ev.title || '').replace(/★/g, '').trim(),
        rawTitle: String(ev.title || ''),
        date: eventDateKey(ev),
        time: ev.time || '',
        datetime: ev.datetime || '',
        ms: ms,
        days: days,
        dday: label(days),
        importance: imp,
        market: ev.market || '',
        note: ev.note || '',
        category: cat.key,
        categoryLabel: cat.label,
        icon: cat.icon
      });
    });

    list.sort(function (a, b) {
      if (a.ms !== b.ms) return a.ms - b.ms;
      return b.importance - a.importance;
    });

    return limit > 0 ? list.slice(0, limit) : list;
  }

  /* 대표 일정: 가장 가까운 날짜를 기준으로, 그날과 하루 뒤까지의 일정 중 중요도가 가장 높은 것.
     (목록은 날짜순으로 보여 주므로 대표도 가까운 날짜에서 고른다. 없으면 가장 가까운 일정) */
  function pickMain(list) {
    if (!list || !list.length) return null;
    var nearestDay = list[0].days;
    var best = null;
    for (var i = 0; i < list.length; i++) {
      if (list[i].days > nearestDay + 1) break;
      if (!best || list[i].importance > best.importance) best = list[i];
    }
    return best || list[0];
  }

  function weekdayKo(ms) {
    var names = ['일', '월', '화', '수', '목', '금', '토'];
    var p = kstParts(ms);
    return names[p.dow] || '';
  }

  /* 한 줄 요약: "D-1 · 11/30(월) 23:45 시카고 PMI" */
  function summary(ev) {
    if (!ev) return '';
    var p = kstParts(ev.ms);
    var when = (p.m) + '/' + p.d + '(' + weekdayKo(ev.ms) + ')';
    if (ev.time) when += ' ' + ev.time;
    var head = ev.dday ? ev.dday + ' · ' : '';
    return head + when + ' ' + ev.title;
  }

  return {
    version: VERSION,
    upcoming: upcoming,
    pickMain: pickMain,
    summary: summary,
    label: label,
    daysUntil: daysUntil,
    categorize: categorize,
    importance: importance,
    eventMs: eventMs,
    eventDateKey: eventDateKey,
    kstParts: kstParts,
    weekdayKo: weekdayKo,
    CATEGORIES: CATEGORIES
  };
})();

if (typeof window !== 'undefined') {
  window.StockDday = StockDday;
}
