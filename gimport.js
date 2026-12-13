/* 곁두리 캘린더(웹) — 구글 캘린더 일정 가져오기(한 번 복사하고 끝)
   PC 곁두리 데스크(app/gcal.py)와 같은 규칙:
   - 구글 '기본 캘린더'의 1년 전부터 앞으로 일정을 읽어 곁두리 일정으로 넣음
   - 곁두리 id = "g" + sha1(구글 일정 번호) 앞 16자, 구글 번호는 gid 칸에 → 어느 기기에서 가져와도 하나
   - 이미 있는 gid · 이 기기에서 전에 가져온 gid(가져온 뒤 지운 것)는 건너뜀
   - 매일·매주(요일)·매월(같은 날)·매년 반복은 반복 일정 하나로, 격주·횟수/끝날 있는 반복 등은 회차마다(앞으로 1년) */
(function (root) {
  const SCOPE = "https://www.googleapis.com/auth/calendar.events";
  const API = "https://www.googleapis.com/calendar/v3/calendars/primary/events";
  const DOW = ["SU", "MO", "TU", "WE", "TH", "FR", "SA"];
  const COLOR = { 2: "green", 3: "prism", 4: "pink", 5: "amber", 6: "amber", 7: "teal", 9: "blue", 10: "green", 11: "red" };
  const BEFORES = [0, 5, 10, 30, 60];
  const DAY = 86400000;
  const pad = (n) => String(n).padStart(2, "0");
  const key = (d) => d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate());
  const hm = (d) => pad(d.getHours()) + ":" + pad(d.getMinutes());
  const k2d = (k) => { const [a, b, c] = k.split("-").map(Number); return new Date(a, b - 1, c); };
  const addDays = (k, n) => { const d = k2d(k); d.setDate(d.getDate() + n); return key(d); };

  async function appId(gid) {
    const h = await crypto.subtle.digest("SHA-1", new TextEncoder().encode(gid));
    return "g" + Array.from(new Uint8Array(h)).map((b) => b.toString(16).padStart(2, "0")).join("").slice(0, 16);
  }

  // 예전 양방향 연동이 구글에 올린 곁두리 일정 복사본(gdk + base32hex(곁두리 id))
  function oldCopy(gid) {
    if (!/^gdk[0-9a-v]+$/.test(gid)) return false;
    const s = gid.slice(3).toUpperCase(), A = "0123456789ABCDEFGHIJKLMNOPQRSTUV";
    let bits = "", out = [];
    for (const ch of s) bits += A.indexOf(ch).toString(2).padStart(5, "0");
    for (let i = 0; i + 8 <= bits.length; i += 8) out.push(parseInt(bits.slice(i, i + 8), 2));
    try {
      const t = new TextDecoder("utf-8", { fatal: true }).decode(new Uint8Array(out));
      return t.length > 0 && t.length <= 24 && !/[\x00-\x1f]/.test(t);
    } catch (e) { return false; }
  }

  // 구글 반복 → { repeat, days, ok }
  function parseRule(rec, base) {
    const rules = (rec || []).map(String).filter((x) => /^RRULE:/i.test(x));
    if (!rules.length) return { repeat: "", days: [], ok: true };
    if (rules.length > 1) return { ok: false };
    const p = {};
    rules[0].slice(6).toUpperCase().split(";").forEach((kv) => { const i = kv.indexOf("="); if (i > 0) p[kv.slice(0, i)] = kv.slice(i + 1); });
    const f = p.FREQ; delete p.FREQ; delete p.WKST;
    if ((p.INTERVAL || "1") !== "1" || p.COUNT || p.UNTIL) return { ok: false };
    delete p.INTERVAL;
    const ks = Object.keys(p).sort().join(",");
    const bd = k2d(base);
    if (f === "DAILY" && !ks) return { repeat: "weekly", days: [0, 1, 2, 3, 4, 5, 6], ok: true };
    if (f === "WEEKLY" && (!ks || ks === "BYDAY")) {
      const ds = (p.BYDAY || "").split(",").map((x) => x.trim()).filter(Boolean);
      if (ds.some((d) => DOW.indexOf(d) < 0)) return { ok: false };
      const days = Array.from(new Set(ds.map((d) => DOW.indexOf(d)))).sort();
      return { repeat: "weekly", days: days.length ? days : [bd.getDay()], ok: true };
    }
    if (f === "MONTHLY" && (!ks || (ks === "BYMONTHDAY" && p.BYMONTHDAY === String(bd.getDate())))) return { repeat: "monthly", days: [], ok: true };
    if (f === "YEARLY" && (!ks || (ks === "BYMONTH" && p.BYMONTH === String(bd.getMonth() + 1)) ||
      (ks === "BYMONTH,BYMONTHDAY" && p.BYMONTH === String(bd.getMonth() + 1) && p.BYMONTHDAY === String(bd.getDate())))) return { repeat: "yearly", days: [], ok: true };
    return { ok: false };
  }

  // 구글 일정 → { base, ev(id 없음), ok } | null
  function fromGoogle(g) {
    const s = g.start || {}, e = g.end || {};
    let base, time = "", end = "", etime = "";
    if (s.date) {
      base = s.date;
      const ed = e.date ? addDays(e.date, -1) : base;
      if (ed > base) end = ed;
    } else if (s.dateTime) {
      const sd = new Date(s.dateTime);
      if (isNaN(sd)) return null;
      base = key(sd); time = hm(sd);
      const ee = e.dateTime ? new Date(e.dateTime) : sd;
      if (ee > sd) {
        const ed = key(new Date(ee - 60000));   // 자정에 끝나면 그 전날까지
        if (ed > base) end = ed;
        etime = key(ee) > ed ? "23:59" : hm(ee);
        if (!end && etime <= time) etime = "";
      }
    } else return null;
    if (!/^\d{4}-\d{2}-\d{2}$/.test(base)) return null;
    const r = parseRule(g.recurrence, base);
    const rem = g.reminders || {};
    const pops = (rem.overrides || []).filter((o) => o.method === "popup" && Number.isInteger(o.minutes)).map((o) => o.minutes);
    const alarm = !!time && pops.length > 0 && !rem.useDefault;
    const m = alarm ? Math.min.apply(null, pops) : 0;
    const before = alarm ? BEFORES.reduce((a, b) => (Math.abs(b - m) < Math.abs(a - m) ? b : a)) : 0;
    const ev = { title: String(g.summary || "").trim() || "(제목 없음)", color: COLOR[g.colorId] || "" };
    if (time) ev.time = time;
    if (r.ok && r.repeat) { ev.repeat = r.repeat; if (r.repeat === "weekly") ev.days = r.days; }
    if (end) ev.end = end;
    if (alarm) { ev.alarm = true; ev.before = before; }
    if (etime) ev.etime = etime;
    return { base, ev, ok: r.ok };
  }

  async function getAll(url, q, token) {
    const items = [];
    let page = null;
    for (;;) {
      if (page) q.pageToken = page;
      const res = await fetch(url + "?" + new URLSearchParams(q), { headers: { Authorization: "Bearer " + token } });
      if (res.status === 403) throw new Error("캘린더 권한에 체크하고 다시 해 주세요");
      if (!res.ok) throw new Error("구글 캘린더를 읽지 못했어요 (" + res.status + ")");
      const r = await res.json();
      (r.items || []).forEach((x) => items.push(x));
      page = r.nextPageToken;
      if (!page) return items;
    }
  }

  // 구글 기본 캘린더 → [{ gid, base, ev }]
  async function collect(token) {
    const now = Date.now();
    const tMin = new Date(now - 365 * DAY).toISOString(), tMax = new Date(now + 365 * DAY).toISOString();
    const out = [];
    for (const g of await getAll(API, { timeMin: tMin, maxResults: "250", singleEvents: "false" }, token)) {
      const gid = g.id || "";
      if (!gid || g.status === "cancelled" || g.recurringEventId || oldCopy(gid)) continue;
      const c = fromGoogle(g);
      if (!c) continue;
      if (c.ok) { out.push({ gid, base: c.base, ev: c.ev }); continue; }
      const inst = await getAll(API + "/" + encodeURIComponent(gid) + "/instances", { timeMin: tMin, timeMax: tMax, maxResults: "250" }, token);
      inst.slice(0, 400).forEach((i) => {
        if (i.status === "cancelled" || !i.id) return;
        const ci = fromGoogle(Object.assign({}, i, { recurrence: null }));
        if (ci) out.push({ gid: i.id, base: ci.base, ev: ci.ev });
      });
    }
    return out;
  }

  // events({날짜: [일정]})에 넣기 → 새로 넣은 개수. done: 이 기기에서 전에 가져온 gid(Set, 고쳐 씀)
  async function merge(events, found, done) {
    const have = new Set(), ids = new Set();
    Object.keys(events).forEach((b) => (events[b] || []).forEach((e) => { ids.add(e.id); if (e.gid) have.add(e.gid); }));
    let n = 0;
    for (const f of found) {
      const id = await appId(f.gid);
      if (have.has(f.gid) || done.has(f.gid) || ids.has(id)) { done.add(f.gid); continue; }
      (events[f.base] = events[f.base] || []).push(Object.assign({ id }, f.ev, { gid: f.gid }));
      have.add(f.gid); ids.add(id); done.add(f.gid); n++;
    }
    return n;
  }

  function revoke(token) {
    fetch("https://oauth2.googleapis.com/revoke?token=" + encodeURIComponent(token), { method: "POST" }).catch(() => {});
  }

  root.GImport = { SCOPE, appId, oldCopy, parseRule, fromGoogle, collect, merge, revoke };
})(typeof window !== "undefined" ? window : globalThis);
