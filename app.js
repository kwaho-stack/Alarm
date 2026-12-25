/* 곁두리 캘린더(웹) — 화면
   저장소는 Store 하나로 감쌈: 지금은 이 기기(localStorage), 다음 단계에서 Firebase(Firestore)로 바꿈 */
(function () {
  const C = window.GCore;
  const $ = (s) => document.querySelector(s);
  const $$ = (s) => Array.from(document.querySelectorAll(s));
  const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" };
  const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ESC[c]);
  const params = new URLSearchParams(location.search);

  // ---------- 저장소 ----------
  // 로그인하면 Firestore(users/{uid}/events·lunar), 시안(?demo·?login)은 이 기기(localStorage)
  const CLOUD = !!window.GFire && !params.has("demo") && !params.has("login");
  let UID = null;
  const synced = {};   // 마지막으로 서버와 맞춘 내용: "events|id" → JSON
  const evKeys = ["title", "color", "time", "repeat", "days", "end", "alarm", "before", "gid", "etime"];   // gid: 구글 일정 번호 · etime: 끝 시간
  const lunKeys = ["title", "color", "lm", "ld", "yearly", "ly"];
  const pick = (o, keys) => { const r = {}; keys.forEach((k) => { if (o[k] !== undefined && o[k] !== "" && o[k] !== null) r[k] = o[k]; }); return r; };
  // 지금 화면의 일정을 "col|id" → { col, id, data } 로 펼침
  function flat() {
    const out = {};
    Object.keys(Store.events).forEach((b) => (Store.events[b] || []).forEach((ev) => {
      out["events|" + ev.id] = { col: "events", id: ev.id, data: Object.assign({ base: b }, pick(ev, evKeys)) };
    }));
    Store.lunar.forEach((ev) => { out["lunar|" + ev.id] = { col: "lunar", id: ev.id, data: pick(ev, lunKeys) }; });
    return out;
  }
  const Store = {
    events: {}, lunar: [],
    // 서버에서 받은 것으로 화면 일정 갈아끼우기
    applyRemote(evDocs, lunDocs) {
      const events = {}, lunar = [];
      Object.keys(synced).forEach((k) => delete synced[k]);
      evDocs.forEach((d) => {
        if (d.deleted || !d.base || !d.id) return;
        const ev = Object.assign({ id: d.id }, pick(d, evKeys));
        (events[d.base] = events[d.base] || []).push(ev);
        synced["events|" + d.id] = JSON.stringify(Object.assign({ base: d.base }, pick(d, evKeys)));
      });
      lunDocs.forEach((d) => {
        if (d.deleted || !d.id) return;
        lunar.push(Object.assign({ id: d.id }, pick(d, lunKeys)));
        synced["lunar|" + d.id] = JSON.stringify(pick(d, lunKeys));
      });
      this.events = events; this.lunar = lunar;
    },
    async load() {
      try { this.events = JSON.parse(localStorage.getItem("gyeot.events") || "null"); } catch (e) { this.events = null; }
      try { this.lunar = JSON.parse(localStorage.getItem("gyeot.lunar") || "null"); } catch (e) { this.lunar = null; }
      if (!this.events && params.has("demo")) { this.events = demoEvents(); this.lunar = demoLunar(); }
      this.events = this.events || {}; this.lunar = this.lunar || [];
    },
    async save() {
      Object.keys(this.events).forEach((k) => { if (!this.events[k] || !this.events[k].length) delete this.events[k]; });
      if (CLOUD && UID) {
        // 바뀐 것만 올림(새로 만듦·고침 → 덮어쓰기, 없어짐 → deleted 표시)
        const now = flat(), ops = [];
        Object.keys(now).forEach((k) => { const j = JSON.stringify(now[k].data); if (synced[k] !== j) { ops.push(now[k]); synced[k] = j; } });
        Object.keys(synced).forEach((k) => { if (!now[k]) { const [col, id] = k.split("|"); ops.push({ col, id, data: null }); delete synced[k]; } });
        if (ops.length) window.GFire.write(UID, ops).catch((e) => setSync({ error: e }));
        return;
      }
      try { localStorage.setItem("gyeot.events", JSON.stringify(this.events)); localStorage.setItem("gyeot.lunar", JSON.stringify(this.lunar)); } catch (e) { /* 무시 */ }
    },
  };

  // 공휴일(데스크톱과 같은 표)
  let HOL = {};
  async function loadHol() {
    try { const r = await fetch("kr_holidays.json"); HOL = (await r.json()).holidays || {}; } catch (e) { HOL = {}; }
  }
  const holName = (k) => (HOL[k] ? String(HOL[k]).split(";")[0] : "");

  // ---------- 달력 ----------
  const now = new Date();
  let Y = now.getFullYear(), M = now.getMonth(), SEL = C.d2k(now);
  const LANE = 17, LANE_TOP = 25;   // 막대 줄 높이(15 + 간격 2), 첫 줄 = 칸 윗선 + 날짜(2 + 20) + 3

  function render() {
    $("#cal-month").textContent = (M + 1) + "월";
    $("#cal-year").textContent = Y;
    const first = new Date(Y, M, 1).getDay();
    const ROWS = first + new Date(Y, M + 1, 0).getDate() > 35 ? 6 : 5;
    const grid = $("#grid"), layer = $("#layer");
    grid.textContent = ""; layer.textContent = "";
    const todayK = C.d2k(new Date());
    const days = [];
    for (let i = 0; i < ROWS * 7; i++) {
      const d = new Date(Y, M, 1 - first + i), key = C.d2k(d), inMonth = d.getMonth() === M;
      const cell = document.createElement("div");
      cell.className = "cell" + (d.getDay() === 0 ? " is-sun" : "") + (d.getDay() === 6 ? " is-sat" : "") +
        (inMonth ? "" : " is-out") + (key === todayK ? " is-today" : "") + (key === SEL ? " is-sel" : "") + (holName(key) ? " is-hol" : "");
      cell.dataset.key = key;
      cell.innerHTML = '<span class="cell__num">' + d.getDate() + "</span>";
      cell.addEventListener("click", () => {
        if (!inMonth) { Y = d.getFullYear(); M = d.getMonth(); }
        SEL = key; render();
      });
      grid.appendChild(cell);
      days.push({ key, inMonth, hol: inMonth ? holName(key) : "", list: C.occ(Store.events, Store.lunar, key) });
    }
    const cellH = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--cell-h")) || 76;
    const MAXL = Math.floor((cellH - LANE_TOP + 2) / LANE);   // 칸에 들어가는 줄 수
    const G = parseFloat(getComputedStyle(grid).columnGap) || 0, P = 3;   // 칸 사이 간격, 막대 안쪽 여백
    const put = (el, r, c0, c1, lane, inL, inR) => {
      // 이어지는 쪽은 칸 사이 간격까지 덮음
      el.style.left = `calc((100% - ${6 * G}px) * ${c0 / 7} + ${c0 * G + (inL ? 0 : P)}px)`;
      el.style.width = `calc((100% - ${6 * G}px) * ${(c1 - c0 + 1) / 7} + ${(c1 - c0) * G - (inL ? 0 : P) - (inR ? 0 : P)}px)`;
      el.style.top = (r * (cellH + G) + LANE_TOP + lane * LANE) + "px";
      layer.appendChild(el);
    };
    for (let r = 0; r < ROWS; r++) {
      const segs = [], byId = {};
      for (let c = 0; c < 7; c++) {
        days[r * 7 + c].list.forEach((o) => {
          const sid = o.base + "|" + o.ev.id + "|" + o.start;
          if (byId[sid]) byId[sid].c1 = c; else { byId[sid] = { o, c0: c, c1: c }; segs.push(byId[sid]); }
        });
      }
      const used = Array.from({ length: 7 }, () => new Set());
      for (let c = 0; c < 7; c++) if (days[r * 7 + c].hol) used[c].add(0);
      const multi = segs.filter((s) => s.o.start !== s.o.end), single = segs.filter((s) => s.o.start === s.o.end);
      multi.sort((a, b) => a.c0 - b.c0 || (b.c1 - b.c0) - (a.c1 - a.c0) || C.made(a.o.ev) - C.made(b.o.ev));
      [...multi, ...single].forEach((s) => {
        let lane = 0;
        const free = (l) => { for (let c = s.c0; c <= s.c1; c++) if (used[c].has(l)) return false; return true; };
        while (!free(lane)) lane++;
        s.lane = lane;
        for (let c = s.c0; c <= s.c1; c++) used[c].add(lane);
      });
      // 넘치면 마지막 줄은 '+N'
      const limit = used.map((u) => { const need = u.size ? Math.max(...u) + 1 : 0; return need <= MAXL ? need : MAXL - 1; });
      for (let c = 0; c < 7; c++) {
        const dd = days[r * 7 + c];
        if (dd.hol && limit[c] > 0) { const h = document.createElement("span"); h.className = "bar is-hol"; h.textContent = dd.hol; put(h, r, c, c, 0, false, false); }
      }
      segs.forEach((s) => {
        let c = s.c0;
        while (c <= s.c1) {
          if (s.lane >= limit[c]) { c++; continue; }
          let e = c;
          const inM = days[r * 7 + c].inMonth;
          while (e + 1 <= s.c1 && s.lane < limit[e + 1] && days[r * 7 + e + 1].inMonth === inM) e++;
          const contL = days[r * 7 + c].key > s.o.start, contR = days[r * 7 + e].key < s.o.end;
          const ev = s.o.ev;
          const el = document.createElement("span");
          el.className = "bar cal-c" + (ev.color ? " cal-c--" + ev.color : "") + (contL ? " is-cl" : "") + (contR ? " is-cr" : "") +
            (s.o.base === "lunar" ? " is-lunar" : "") + (inM ? "" : " is-out");
          const hasIn = !inM && days.slice(r * 7 + s.c0, r * 7 + s.c1 + 1).some((d, i) => d.inMonth && s.lane < limit[s.c0 + i]);
          el.innerHTML = hasIn ? "&nbsp;" : esc(ev.title);   // 같은 줄에 이번 달 부분이 보이면 바깥 달 부분은 막대만
          put(el, r, c, e, s.lane, contL, contR);
          c = e + 1;
        }
      });
      for (let c = 0; c < 7; c++) {
        const hidden = segs.filter((s) => s.c0 <= c && c <= s.c1 && s.lane >= limit[c]).length;
        if (!hidden) continue;
        const mo = document.createElement("span");
        mo.className = "bar is-more"; mo.textContent = "+" + hidden;
        put(mo, r, c, c, limit[c], false, false);
      }
    }
    renderDay();
  }

  // ---------- 고른 날 목록 ----------
  function renderDay() {
    const d = C.k2d(SEL), L = C.lunarOf(SEL);
    $("#day-date").textContent = (d.getMonth() + 1) + "월 " + d.getDate() + "일 (" + C.DAYS[d.getDay()] + ")";
    $("#day-lunar").textContent = L ? "음력 " + (L.leap ? "윤" : "") + L.m + "." + L.d : "";
    const h = holName(SEL);
    $("#day-hol").hidden = !h; $("#day-hol").textContent = h;
    const list = C.occ(Store.events, Store.lunar, SEL);
    const ul = $("#day-list");
    ul.textContent = "";
    list.forEach((o) => {
      const ev = o.ev, li = document.createElement("li");
      li.className = "item cal-c" + (ev.color ? " cal-c--" + ev.color : "");
      const meta = [];
      if (o.start !== o.end) meta.push(fmtMD(o.start) + " ~ " + fmtMD(o.end));
      const rep = C.repText(o.base, ev); if (rep) meta.push(rep);
      if (ev.alarm) meta.push("🔔 " + beforeText(ev.before));
      li.innerHTML = '<span class="item__bar"></span><div class="item__body"><div class="item__title">' + esc(ev.title) + "</div>" +
        (meta.length ? '<div class="item__meta">' + meta.map((m) => "<span>" + esc(m) + "</span>").join("") + "</div>" : "") +
        '</div><span class="item__time">' + (ev.time ? ev.time + (ev.etime ? "~" + ev.etime : "") : "하루 종일") + "</span>";
      li.addEventListener("click", () => openSheet(o));
      ul.appendChild(li);
    });
    $("#day-empty").hidden = list.length > 0;
  }
  const fmtMD = (k) => { const d = C.k2d(k); return (d.getMonth() + 1) + "/" + d.getDate(); };
  const beforeText = (b) => ({ 0: "정시", 5: "5분 전", 10: "10분 전", 30: "30분 전", 60: "1시간 전" }[+b || 0] || b + "분 전");

  // ---------- 입력 시트 ----------
  let cur = null;   // { kind, base, id, color, rep, days, timed, alarm, yearly }
  function openSheet(o) {
    const ev = o ? o.ev : null, lunar = o && o.base === "lunar";
    cur = { kind: lunar ? "lunar" : "solar", base: o ? o.base : null, id: ev ? ev.id : null, color: ev ? ev.color || "" : "",
      rep: ev && !lunar ? ev.repeat || "" : "", days: ev && ev.days ? ev.days.slice() : [], timed: !!(ev && ev.time),
      alarm: !!(ev && ev.alarm), yearly: lunar ? !!ev.yearly : true, gid: ev && !lunar ? ev.gid || "" : "" };
    $("#ev-title").value = ev ? ev.title : "";
    $("#ev-date").value = o && !lunar ? o.base : SEL;
    $("#ev-end").value = ev && ev.end ? ev.end : "";
    $("#ev-time").value = ev && ev.time ? ev.time : "09:00";
    $("#ev-etime").value = ev && ev.etime ? ev.etime : "";
    $("#ev-before").value = String(ev && ev.before ? ev.before : 0);
    const L = C.lunarOf(SEL);
    $("#lun-m").value = lunar ? ev.lm : L ? L.m : "";
    $("#lun-d").value = lunar ? ev.ld : L ? L.d : "";
    $("#ev-del").hidden = !o;
    syncSheet();
    $("#scrim").hidden = false; $("#sheet").hidden = false;
  }
  function closeSheet() { $("#scrim").hidden = true; $("#sheet").hidden = true; cur = null; }
  function syncSheet() {
    $$("#kind button").forEach((b) => b.classList.toggle("is-on", b.dataset.kind === cur.kind));
    $("#rows-solar").hidden = cur.kind !== "solar"; $("#rows-lunar").hidden = cur.kind !== "lunar";
    $$("#ev-colors .dot").forEach((b) => b.classList.toggle("is-on", b.dataset.color === cur.color));
    $$("#ev-rep button").forEach((b) => b.classList.toggle("is-on", b.dataset.rep === cur.rep));
    $("#ev-days").hidden = cur.rep !== "weekly";
    const dd = cur.days.length ? cur.days : [C.k2d($("#ev-date").value || SEL).getDay()];
    $$("#ev-days button").forEach((b) => b.classList.toggle("is-on", dd.includes(+b.dataset.d)));
    setSw("#ev-timed", cur.timed); $("#ev-time").disabled = !cur.timed;
    $("#ev-erow").hidden = !cur.timed;
    setSw("#ev-alarm", cur.alarm); $("#ev-before").disabled = !cur.alarm;
    setSw("#lun-yearly", cur.yearly);
    const longK = (k) => { const d = C.k2d(k); return (d.getMonth() + 1) + "월 " + d.getDate() + "일 (" + C.DAYS[d.getDay()] + ")"; };
    const dv = $("#ev-date").value || SEL, ev2 = $("#ev-end").value;
    $("#ev-date-t").textContent = longK(dv);
    $("#ev-end-t").textContent = ev2 && ev2 > dv ? longK(ev2) : "없음";
    $("#ev-end-x").hidden = !(ev2 && ev2 > dv);
    const m = +$("#lun-m").value, d = +$("#lun-d").value;
    let hint = "";
    if (m >= 1 && m <= 12 && d >= 1 && d <= 30) {
      const n = C.lunNext(m, d);
      if (n) { const s = C.k2d(n.key); hint = "양력 " + s.getFullYear() + "년 " + (s.getMonth() + 1) + "월 " + s.getDate() + "일 (" + C.DAYS[s.getDay()] + ")"; }
    }
    $("#lun-hint").textContent = hint;
  }
  const setSw = (s, on) => { $(s).classList.toggle("is-on", on); $(s).setAttribute("aria-checked", on ? "true" : "false"); };

  async function saveSheet() {
    const title = $("#ev-title").value.trim();
    if (!title) { $("#ev-title").focus(); return; }
    if (cur.kind === "lunar") {
      const lm = +$("#lun-m").value, ld = +$("#lun-d").value;
      if (!(lm >= 1 && lm <= 12 && ld >= 1 && ld <= 30)) return;
      const item = { id: cur.base === "lunar" && cur.id ? cur.id : C.newId(), title, color: cur.color, lm, ld, yearly: cur.yearly };
      if (!cur.yearly) { const n = C.lunNext(lm, ld); item.ly = n ? n.y : (C.lunarOf(SEL) || {}).y; }
      removeCur();
      Store.lunar.push(item);
    } else {
      const date = $("#ev-date").value || SEL, end = $("#ev-end").value;
      const item = { id: cur.id && cur.base !== "lunar" ? cur.id : C.newId(), title, color: cur.color, time: cur.timed ? $("#ev-time").value : "",
        repeat: cur.rep, alarm: cur.alarm && cur.timed, before: cur.alarm ? +$("#ev-before").value : 0 };
      if (end && end > date) item.end = end;
      const et = $("#ev-etime").value;   // 끝 시간: 하루짜리면 시작보다 늦을 때만
      if (item.time && et && ((end && end > date) || et > item.time)) item.etime = et;
      if (cur.gid) item.gid = cur.gid;    // 구글 캘린더 일정 번호 그대로
      if (cur.rep === "weekly") item.days = cur.days.length ? cur.days : [C.k2d(date).getDay()];
      removeCur();
      (Store.events[date] = Store.events[date] || []).push(item);
    }
    await Store.save();
    closeSheet(); render();
  }
  function removeCur() {
    if (!cur.id) return;
    if (cur.base === "lunar") Store.lunar = Store.lunar.filter((e) => e.id !== cur.id);
    else if (cur.base && Store.events[cur.base]) Store.events[cur.base] = Store.events[cur.base].filter((e) => e.id !== cur.id);
  }

  function wire() {
    $("#cal-prev").addEventListener("click", () => step(-1));
    $("#cal-next").addEventListener("click", () => step(1));
    $("#cal-today").addEventListener("click", () => { const t = new Date(); Y = t.getFullYear(); M = t.getMonth(); SEL = C.d2k(t); render(); });
    $("#fab").addEventListener("click", () => openSheet(null));
    $("#scrim").addEventListener("click", closeSheet);
    $("#ev-cancel").addEventListener("click", closeSheet);
    $("#ev-save").addEventListener("click", saveSheet);
    $("#ev-del").addEventListener("click", async () => { removeCur(); await Store.save(); closeSheet(); render(); });
    $$("#kind button").forEach((b) => b.addEventListener("click", () => { cur.kind = b.dataset.kind; syncSheet(); }));
    $$("#ev-colors .dot").forEach((b) => b.addEventListener("click", () => { cur.color = b.dataset.color; syncSheet(); }));
    $$("#ev-rep button").forEach((b) => b.addEventListener("click", () => { cur.rep = b.dataset.rep; syncSheet(); }));
    $$("#ev-days button").forEach((b) => b.addEventListener("click", () => {
      const d = +b.dataset.d, base = cur.days.length ? cur.days : [C.k2d($("#ev-date").value || SEL).getDay()];
      cur.days = base.includes(d) ? base.filter((x) => x !== d) : base.concat(d);
      if (!cur.days.length) cur.days = [d];
      syncSheet();
    }));
    $("#ev-timed").addEventListener("click", () => { cur.timed = !cur.timed; if (!cur.timed) cur.alarm = false; syncSheet(); });
    $("#ev-alarm").addEventListener("click", () => { cur.alarm = !cur.alarm; if (cur.alarm) cur.timed = true; syncSheet(); });
    $("#lun-yearly").addEventListener("click", () => { cur.yearly = !cur.yearly; syncSheet(); });
    $("#ev-end-x").addEventListener("click", () => { $("#ev-end").value = ""; syncSheet(); });
    $("#ev-end").addEventListener("input", syncSheet);
    ["#lun-m", "#lun-d", "#ev-date"].forEach((s) => $(s).addEventListener("input", syncSheet));
    // 좌우로 밀어서 달 넘기기
    let sx = null, sy = 0;
    const g = $(".grid-wrap");
    g.addEventListener("touchstart", (e) => { sx = e.touches[0].clientX; sy = e.touches[0].clientY; }, { passive: true });
    g.addEventListener("touchend", (e) => {
      if (sx === null) return;
      const dx = e.changedTouches[0].clientX - sx, dy = e.changedTouches[0].clientY - sy;
      sx = null;
      if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy) * 1.5) step(dx < 0 ? 1 : -1);
    });
  }
  function step(n) { M += n; if (M < 0) { M = 11; Y--; } if (M > 11) { M = 0; Y++; } SEL = C.d2k(new Date(Y, M, 1)); render(); }

  // ---------- 시안용 예시 일정(?demo) ----------
  function demoEvents() {
    const k = (m, d) => C.ymd(Y, m, d), id = (n) => (Date.UTC(2026, 10, n) / 1000).toString(36).padStart(8, "0").slice(-8) + "demo";
    return {
      [k(M, 3)]: [{ id: id(1), title: "예산 결산", color: "green" }],
      [k(M, 1)]: [{ id: id(2), title: "주간 업무회의", time: "10:00", repeat: "weekly", days: [1], alarm: true, before: 10 }],
      [k(M, 8)]: [{ id: id(3), title: "연말정산 교육", color: "blue", end: k(M, 10) }],
      [k(M, 11)]: [{ id: id(4), title: "세종 출장", color: "teal", end: k(M, 14) }],
      [k(M, 7)]: [{ id: id(5), title: "치과", color: "pink", time: "18:30", alarm: true, before: 60 }, { id: id(6), title: "택배 반품", color: "amber" }],
      [k(M, 22)]: [{ id: id(7), title: "자료 취합", color: "amber" }],
      [k(M, 27)]: [{ id: id(8), title: "뭉탱이 여행", color: "prism", end: C.addDays(k(M, 27), 6) }],
      [k(M, 16)]: [{ id: id(9), title: "월례 보고", color: "red", repeat: "monthly" }],
    };
  }
  function demoLunar() { return [{ id: "lun1demo0000", title: "할머니 생신", color: "red", lm: 11, ld: 3, yearly: true }]; }

  // ---------- 동기화 상태 ----------
  let syncInfo = { pending: false, cache: false, error: null };
  function setSync(st) {
    syncInfo = Object.assign({}, syncInfo, st);
    const off = !navigator.onLine, dot = $("#sync");
    let cls = "", txt = "동기화됨";
    if (syncInfo.error) { cls = "is-err"; txt = "동기화 오류: " + (syncInfo.error.code || syncInfo.error.message || syncInfo.error); }
    else if (off) { cls = "is-off"; txt = "오프라인 — 연결되면 자동으로 올라가요"; }
    else if (syncInfo.pending) { cls = "is-pending"; txt = "올리는 중…"; }
    dot.className = "avatar__sync " + cls;
    dot.title = txt;
    $("#acct-sync").textContent = txt;
  }

  // ---------- 로그인 ----------
  const loginMsg = (t, err) => { const n = $("#login-note"); n.textContent = t; n.classList.toggle("is-err", !!err); };
  const LOGIN_ERR = {
    "auth/popup-closed-by-user": "로그인 창이 닫혔어요. 다시 눌러 주세요",
    "auth/cancelled-popup-request": "로그인 창이 닫혔어요. 다시 눌러 주세요",
    "auth/unauthorized-domain": "이 주소는 아직 로그인이 허용되지 않았어요(Firebase 승인된 도메인)",
    "auth/network-request-failed": "인터넷 연결을 확인해 주세요",
  };
  // 구글 캘린더 일정 가져오기(누를 때 한 번 복사하고 끝 — 구글 연결은 남기지 않음)
  const GIM_ERR = {
    "auth/popup-closed-by-user": "구글 창이 닫혔어요. 다시 눌러 주세요",
    "auth/cancelled-popup-request": "구글 창이 닫혔어요. 다시 눌러 주세요",
    "auth/popup-blocked": "팝업이 막혔어요. 팝업을 허용하고 다시 눌러 주세요",
    "auth/network-request-failed": "인터넷 연결을 확인해 주세요",
  };
  const gimNote = (t, err) => { const n = $("#gimp-note"); n.textContent = t; n.hidden = !t; n.classList.toggle("is-err", !!err); };
  async function importGoogle() {
    const b = $("#acct-gimp");
    if (!UID || b.disabled) return;
    b.disabled = true;
    gimNote("구글 창에서 계정을 골라 주세요");
    let token = null;
    const dk = "gyeot.gimport." + UID;   // 이 기기에서 전에 가져온 구글 번호(가져온 뒤 지운 일정이 되살아나지 않게)
    try {
      token = await window.GFire.calendarToken(window.GImport.SCOPE);
      gimNote("구글 일정 가져오는 중…");
      const found = await window.GImport.collect(token);
      let done;
      try { done = new Set(JSON.parse(localStorage.getItem(dk) || "[]")); } catch (e) { done = new Set(); }
      const n = await window.GImport.merge(Store.events, found, done);
      try { localStorage.setItem(dk, JSON.stringify(Array.from(done))); } catch (e) { /* 무시 */ }
      if (n) { await Store.save(); render(); }
      gimNote(n ? "구글 일정 " + n + "개를 가져왔어요" : "새로 가져올 구글 일정이 없어요");
    } catch (e) {
      gimNote(GIM_ERR[e && e.code] || (e && e.message && !e.code ? e.message : "가져오지 못했어요 (" + ((e && (e.code || e.message)) || "") + ")"), true);
    } finally {
      if (token) window.GImport.revoke(token);
      b.disabled = false;
    }
  }

  let unwatch = null;
  function startCloud() {
    $("#login-google").addEventListener("click", async () => {
      $("#login-google").disabled = true; loginMsg("로그인 중…");
      try { await window.GFire.login(); } catch (e) { loginMsg(LOGIN_ERR[e.code] || "로그인하지 못했어요 (" + (e.code || e.message) + ")", true); }
      $("#login-google").disabled = false;
    });
    $("#me").addEventListener("click", (e) => { e.stopPropagation(); $("#acct").hidden = !$("#acct").hidden; });
    document.addEventListener("click", (e) => { if (!$("#acct").hidden && !$("#acct").contains(e.target)) $("#acct").hidden = true; });
    $("#acct-out").addEventListener("click", async () => { $("#acct").hidden = true; await window.GFire.logout(); });
    $("#acct-gimp").addEventListener("click", importGoogle);
    window.addEventListener("online", () => setSync({}));
    window.addEventListener("offline", () => setSync({}));
    window.GFire.redirectResult().then((e) => { if (e) loginMsg(LOGIN_ERR[e.code] || "로그인하지 못했어요 (" + (e.code || e.message) + ")", true); });
    window.GFire.onUser((u) => {
      if (unwatch) { unwatch(); unwatch = null; }
      UID = u ? u.uid : null;
      if (!u) {
        Store.events = {}; Store.lunar = [];
        closeSheet(); $("#cal").hidden = true; $("#login").hidden = false; loginMsg("로그인하면 PC 곁두리 데스크와 일정이 이어져요");
        return;
      }
      $("#login").hidden = true; $("#cal").hidden = false;
      $("#acct-name").textContent = u.displayName || "내 계정";
      $("#acct-mail").textContent = u.email || "";
      $("#me").innerHTML = (u.photoURL ? '<img src="' + esc(u.photoURL) + '" alt="" referrerpolicy="no-referrer" />' : "<span>" + esc((u.displayName || "곁").slice(0, 1)) + "</span>") +
        '<i class="avatar__sync" id="sync"></i>';
      setSync({ error: null });
      render();
      unwatch = window.GFire.watch(u.uid, (ev, lun) => { Store.applyRemote(ev, lun); render(); }, setSync);
    });
  }

  // ---------- 시작 ----------
  async function start() {
    wire();
    await loadHol();
    if (CLOUD) { startCloud(); return; }
    await Store.load();
    // 시안: ?login 이면 로그인 화면, ?demo 면 예시 일정
    if (params.has("login")) { $("#login").hidden = false; return; }
    $("#cal").hidden = false;
    render();
    if (params.has("sheet")) {
      const o = C.occ(Store.events, Store.lunar, SEL)[0];
      openSheet(o || null);
    }
  }
  start();
})();
