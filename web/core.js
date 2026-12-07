/* 곁두리 캘린더 — 일정 계산(화면과 무관한 부분)
   데스크톱(app/ui/app.js)과 같은 규칙: 날짜 키 "YYYY-MM-DD", 기간(end)·반복(weekly/monthly/yearly)·음력(dangi 달력) */
(function (root) {
  const pad = (n) => String(n).padStart(2, "0");
  const ymd = (y, m, d) => y + "-" + pad(m + 1) + "-" + pad(d);
  const k2d = (k) => { const [a, b, c] = k.split("-").map(Number); return new Date(a, b - 1, c); };
  const d2k = (d) => ymd(d.getFullYear(), d.getMonth(), d.getDate());
  const addDays = (k, n) => { const d = k2d(k); d.setDate(d.getDate() + n); return d2k(d); };
  const diffDays = (a, b) => Math.round((k2d(b) - k2d(a)) / 86400000);
  const newId = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
  const DAYS = "일월화수목금토";

  // 일정을 만든 때(id 앞 8자리 = 만든 시각). 알 수 없으면 0
  function made(ev) {
    const id = String(ev.id || "");
    return /^[0-9a-z]{12}$/.test(id) ? parseInt(id.slice(0, 8), 36) : 0;
  }

  // ----- 음력 -----
  const LUN_F = (() => { try { return new Intl.DateTimeFormat("ko-KR-u-ca-dangi", { year: "numeric", month: "numeric", day: "numeric" }); } catch (e) { return null; } })();
  const lunCache = {};
  function lunarOf(key) {
    if (key in lunCache) return lunCache[key];
    let r = null;
    if (LUN_F) {
      const p = {};
      LUN_F.formatToParts(k2d(key)).forEach((x) => { p[x.type] = x.value; });
      const ms = String(p.month || "");
      r = { y: +(p.relatedYear || p.year), m: parseInt(ms.replace(/\D/g, ""), 10), leap: /윤|bis/.test(ms), d: +p.day };
    }
    return (lunCache[key] = r);
  }
  function lunHits(ev, key) {
    const L = lunarOf(key);
    if (!L || L.leap || L.m !== +ev.lm) return false;
    if (!ev.yearly && L.y !== +ev.ly) return false;
    if (L.d === +ev.ld) return true;
    return +ev.ld === 30 && L.d === 29 && lunarOf(addDays(key, 1)).d === 1;
  }
  function lunSolar(y, m, d) {
    let k = d2k(new Date(y, m - 1, 1));
    for (let i = 0; i < 90; i++, k = addDays(k, 1)) if (lunHits({ lm: m, ld: d, ly: y }, k)) return k;
    return null;
  }
  function lunNext(m, d) {
    const t = d2k(new Date()), L = lunarOf(t);
    const y0 = L ? L.y : new Date().getFullYear();
    for (let y = y0 - 1; y <= y0 + 2; y++) { const k = lunSolar(y, m, d); if (k && k >= t) return { key: k, y }; }
    return null;
  }

  // ----- 기간·반복 -----
  const spanLen = (base, ev) => (ev.end && ev.end > base ? Math.min(366, diffDays(base, ev.end) + 1) : 1);
  function startsOn(base, ev, s) {
    const r = ev.repeat || "";
    if (!r) return s === base;
    const sd = k2d(s), bd = k2d(base);
    if (r === "weekly") return (ev.days && ev.days.length ? ev.days : [bd.getDay()]).includes(sd.getDay());
    if (r === "monthly") return sd.getDate() === bd.getDate();
    if (r === "yearly") return sd.getDate() === bd.getDate() && sd.getMonth() === bd.getMonth();
    return false;
  }
  function occStart(base, ev, key) {
    if (key < base) return null;
    const L = spanLen(base, ev);
    for (let o = 0; o < L; o++) {
      const s = addDays(key, -o);
      if (s < base) break;
      if (startsOn(base, ev, s)) return s;
    }
    return null;
  }
  // 그날 보이는 일정 [{ base, ev, start, end }] — 하루 종일 먼저, 그다음 시간순
  function occ(events, lunar, key) {
    const out = [];
    Object.keys(events).forEach((b) => {
      if (b > key) return;
      events[b].forEach((ev) => {
        const s = occStart(b, ev, key);
        if (s) out.push({ base: b, ev, start: s, end: addDays(s, spanLen(b, ev) - 1) });
      });
    });
    lunar.forEach((ev) => { if (lunHits(ev, key)) out.push({ base: "lunar", ev, start: key, end: key }); });
    return out.sort((a, b) => (a.ev.time || "").localeCompare(b.ev.time || "") || made(a.ev) - made(b.ev));
  }

  // 반복 설명(목록용)
  const DOW_ORDER = [1, 2, 3, 4, 5, 6, 0];
  function repText(base, ev) {
    if (base === "lunar") return "음력 " + ev.lm + "." + ev.ld + (ev.yearly ? " · 매년" : "");
    const r = ev.repeat || "";
    if (r === "weekly") {
      const ds = ev.days && ev.days.length ? ev.days : [k2d(base).getDay()];
      return "매주 " + DOW_ORDER.filter((d) => ds.includes(d)).map((d) => DAYS[d]).join("·");
    }
    if (r === "monthly") return "매월 " + k2d(base).getDate() + "일";
    if (r === "yearly") { const d = k2d(base); return "매년 " + (d.getMonth() + 1) + "월 " + d.getDate() + "일"; }
    return "";
  }

  root.GCore = { pad, ymd, k2d, d2k, addDays, diffDays, newId, made, DAYS, lunarOf, lunHits, lunSolar, lunNext, spanLen, occ, repText };
})(window);
