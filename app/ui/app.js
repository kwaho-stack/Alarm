/* 초과근무 알리미 — 프론트엔드
   데스크톱(pywebview)에서는 window.pywebview.api 로 파이썬과 통신한다.
   일반 브라우저로 열면 화면만 미리 볼 수 있다(주말=휴일로 간이 계산). */
(function () {
  "use strict";

  const $ = (s) => document.querySelector(s);
  const $$ = (s) => Array.from(document.querySelectorAll(s));
  const api = () => (window.pywebview && window.pywebview.api) || null;
  const pad = (n) => String(n).padStart(2, "0");
  const KL_KEYS = ["numlock", "capslock", "scrolllock", "insert", "f1"];
  const DAYS = "일월화수목금토";

  let preview = false;
  let desktop = false;
  let minute = 5;

  // ---------- 미리보기용 간이 상태(브라우저) ----------
  function previewOt(now) {
    const last = new Date(now.getFullYear(), now.getMonth() + 1, 0).getDate();
    let excluded = 0;
    for (let d = now.getDate(); d <= last; d++) {
      const dow = new Date(now.getFullYear(), now.getMonth(), d).getDay();
      if (dow === 5 && ((d >= 8 && d <= 14) || (d >= 22 && d <= 28))) excluded++;
    }
    const days = last - now.getDate() + 1, usable = days - excluded;
    return { days, excluded, usable, hours: usable * 4, month: now.getMonth() + 1, last_day: last };
  }

  function previewStatus() {
    const now = new Date();
    const raw = now.getDay() === 0 || now.getDay() === 6;
    let ov = null;
    try { const o = JSON.parse(localStorage.getItem("otalarm.dayOverride") || "null"); if (o && o.date === now.toDateString()) ov = o.holiday; } catch (e) { /* 무시 */ }
    const holiday = ov === null ? raw : ov;
    const hoursFor = (d) => ((d.getDay() === 0 || d.getDay() === 6) ? [...Array(24).keys()] : [0, 1, 2, 3, 4, 5, 6, 7, 8, 18, 19, 20, 21, 22, 23]);
    let next = null;
    for (let i = 0; i < 3 && !next; i++) {
      const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() + i);
      for (const h of hoursFor(d)) {
        const at = new Date(d.getFullYear(), d.getMonth(), d.getDate(), h, minute);
        if (at > now) { next = (i === 0 ? "오늘" : i === 1 ? "내일" : DAYS[at.getDay()] + "요일") + " " + pad(h) + ":" + pad(minute); break; }
      }
    }
    return {
      date: now.getFullYear() + "년 " + (now.getMonth() + 1) + "월 " + now.getDate() + "일 " + DAYS[now.getDay()] + "요일",
      holiday, reason: holiday && ov === null ? (now.getDay() === 6 ? "토요일" : "일요일") : null, minute, next, last_done: previewDone,
      ot: previewOt(now),
      enabled: (() => { try { return localStorage.getItem("otalarm.enabled") !== "0"; } catch (e) { return true; } })(),
    };
  }

  // ---------- 렌더 ----------
  function render(st) {
    minute = st.minute;
    $("#date").textContent = st.date + (st.holiday && st.reason && !/요일$/.test(st.reason) ? " · " + st.reason : "");
    const today = $("#today");
    $("#today-text").innerHTML = "오늘은 <strong>" + (st.holiday ? "휴일" : "평일") + "</strong>입니다";
    today.classList.toggle("is-holiday", !!st.holiday);
    const sw = $("#day-swap"), tip = st.holiday ? "평일 전환" : "휴일 전환";
    sw.dataset.tip = tip;
    sw.setAttribute("aria-label", tip);
    $("#lead").textContent = "매 시각 자동으로 인사랑 페이지를 오픈합니다.";
    if (st.ot) {
      $("#ot-title").textContent = st.ot.month + "월 초과근무 가능 시간";
      $("#ot-hours").textContent = st.ot.hours;
      $("#ot-sub").textContent = "오늘부터 " + st.ot.month + "월 " + st.ot.last_day + "일까지 " + st.ot.usable + "일 × 4시간" +
        (st.ot.excluded ? " (둘째·넷째 금요일 " + st.ot.excluded + "일 제외)" : "");
    }
    const on = st.enabled !== false;
    showDone(on ? st.last_done : null);   // 자동 알람을 끄면 작동 완료도 숨김
    $("#alarm-on").checked = on;
    $(".alarm").classList.toggle("is-off", !on);
    $("#next-text").textContent = !on ? "자동 알람이 꺼져 있습니다" : (st.next ? "다음 알람 · " + st.next : "");
    const inp = $("#minute");
    if (document.activeElement !== inp) inp.value = pad(minute);
  }

  async function refresh() {
    if (preview) { render(previewStatus()); return; }
    try { render(await api().get_status()); } catch (e) { /* 무시 */ }
  }

  async function setMinute(v) {
    v = ((Math.round(v) % 60) + 60) % 60;
    minute = v;
    $("#minute").value = pad(v);
    if (preview) { try { localStorage.setItem("otalarm.minute", String(v)); } catch (e) { /* 무시 */ } render(previewStatus()); return; }
    try { render(await api().set_minute(v)); } catch (e) { /* 무시 */ }
  }

  // ---------- 작동 완료 표시(다음 알람 줄 뒤에 회색으로) ----------
  function showDone(hhmm) {
    const el = $("#done");
    el.hidden = !hhmm;
    el.textContent = hhmm ? hhmm + " 작동 완료 ✓" : "";
  }
  // 파이썬에서 알람이 작동하면 호출
  let previewDone = null;
  window.onAlarmFired = function (hhmm) { previewDone = hhmm; showDone(hhmm); refresh(); };

  // ---------- 인사말(트레이에서 열 때마다 바뀜, 처음엔 '안녕하세요') ----------
  const GREETINGS = [
    "안녕하세요 👋",
    "반갑습니다 👋",
    "기지개 한번 켜봐요 🧘‍♀️",
    "무엇이든 시켜보세요 🦾",
    "물 한 잔 마셔요 💧",
  ];
  let greetIdx = 0;
  // 창이 트레이로 내려갈 때 호출 — 안 보이는 동안 바꿔 두어 다시 열면 이미 바뀌어 있음
  window.onHidden = function () {
    let i = greetIdx;
    while (i === greetIdx) i = Math.floor(Math.random() * GREETINGS.length);
    greetIdx = i;
    $("#greet").textContent = GREETINGS[i];
    refresh();
  };

  // ---------- 조작 ----------
  function wire() {
    $$(".navitem").forEach((b) => b.addEventListener("click", () => {
      $$(".navitem").forEach((x) => x.classList.toggle("navitem--active", x === b));
      document.body.dataset.tab = b.dataset.tab;   // 탭별 박스 폭 규칙(style.css)
      $("#panel-alarm").hidden = b.dataset.tab !== "alarm";
      $("#panel-keylock").hidden = b.dataset.tab !== "keylock";
      $("#panel-calendar").hidden = b.dataset.tab !== "calendar";
      if (b.dataset.tab === "calendar") renderCal(); else closePop();
      $("#topbar-title").textContent = b.textContent.trim();
    }));

    // 직접 만든 제목줄 버튼
    $("#tb-snap-l").addEventListener("click", () => { if (!preview) { try { api().snap("left"); } catch (e) { /* 무시 */ } } });
    $("#tb-snap-r").addEventListener("click", () => { if (!preview) { try { api().snap("right"); } catch (e) { /* 무시 */ } } });
    $("#tb-min").addEventListener("click", () => { if (!preview) { try { api().minimize(); } catch (e) { /* 무시 */ } } });
    $("#tb-close").addEventListener("click", () => { if (!preview) { try { api().close_window(); } catch (e) { /* 무시 */ } } });
    // 맨 윗줄(버튼 제외): 누른 채 4px 이상 움직이면 창 이동(윈도우 기본 창 끌기 — 화면 끝 붙이기·
    // 위로 끌어 최대화 포함), 더블클릭하면 최대화 ↔ 원래 크기.
    // 누르자마자 창 끌기를 시작하면 윈도우가 클릭을 가로채 더블클릭이 안 잡히므로, 움직일 때 시작한다.
    let tbDown = null;
    const onTitlebar = (e) => e.button === 0 && !e.target.closest(".titlebar__btn") && !preview;
    $(".titlebar").addEventListener("mousedown", (e) => {
      if (!onTitlebar(e)) return;
      e.preventDefault();
      tbDown = { x: e.screenX, y: e.screenY };
    });
    window.addEventListener("mousemove", (e) => {
      if (!tbDown) return;
      if (!(e.buttons & 1)) { tbDown = null; return; }
      if (Math.abs(e.screenX - tbDown.x) < 4 && Math.abs(e.screenY - tbDown.y) < 4) return;
      tbDown = null;
      try { api().drag(); } catch (x) { /* 무시 */ }
    });
    window.addEventListener("mouseup", () => { tbDown = null; });
    $(".titlebar").addEventListener("dblclick", (e) => {
      if (!onTitlebar(e)) return;
      tbDown = null;
      try { api().toggle_maximize(); } catch (x) { /* 무시 */ }
    });
    // 위쪽 가장자리·위 모서리: 윈도우 기본 크기 조절 시작
    $$(".rz").forEach((el) => el.addEventListener("mousedown", (e) => {
      if (e.button !== 0 || preview) return;
      e.preventDefault();
      try { api().resize_edge(el.dataset.edge); } catch (x) { /* 무시 */ }
    }));
    // 최대화 중에는 위쪽 손잡이 숨김(맨 위·오른쪽 끝을 누르면 닫기 버튼이 눌리도록)
    const syncMax = () => {
      const max = window.innerWidth >= screen.availWidth - 1 && window.innerHeight >= screen.availHeight - 1;
      document.body.classList.toggle("is-maximized", max);
      const b = $("#tb-max");
      b.title = max ? "이전 크기로 복원" : "최대화";
      b.setAttribute("aria-label", b.title);
    };
    $("#tb-max").addEventListener("click", () => { if (!preview) { try { api().toggle_maximize(); } catch (x) { /* 무시 */ } } });
    window.addEventListener("resize", syncMax);
    syncMax();

    // 오늘 평일↔휴일 전환(오늘만)
    $("#day-swap").addEventListener("click", async () => {
      if (preview) {
        const st = previewStatus(), now = new Date(), raw = now.getDay() === 0 || now.getDay() === 6, nv = !st.holiday;
        try {
          if (nv === raw) localStorage.removeItem("otalarm.dayOverride");
          else localStorage.setItem("otalarm.dayOverride", JSON.stringify({ date: now.toDateString(), holiday: nv }));
        } catch (x) { /* 무시 */ }
        render(previewStatus()); return;
      }
      try { render(await api().toggle_day()); } catch (x) { /* 무시 */ }
    });

    $("#alarm-on").addEventListener("change", async (e) => {
      const on = e.target.checked;
      if (preview) {
        try { localStorage.setItem("otalarm.enabled", on ? "1" : "0"); } catch (x) { /* 무시 */ }
        render(previewStatus()); return;
      }
      try { render(await api().set_enabled(on)); } catch (x) { /* 무시 */ }
    });

    $("#open-page").addEventListener("click", async () => {
      if (preview) { window.open("http://98.4.1.67:8001/sso/passni21/user/sso_redirect.jsp?app_id=nexin", "_blank"); return; }
      try { await api().open_page(); } catch (e) { /* 무시 */ }
    });

    $$(".stepper__btn").forEach((b) => b.addEventListener("click", () => setMinute(minute + +b.dataset.d)));
    const inp = $("#minute");
    inp.addEventListener("input", () => { inp.value = inp.value.replace(/\D/g, "").slice(0, 2); });
    const commit = () => {
      const v = parseInt(inp.value, 10);
      if (isNaN(v)) inp.value = pad(minute);
      else if (Math.min(59, v) !== minute) setMinute(Math.min(59, v));
      else inp.value = pad(minute);
    };
    inp.addEventListener("blur", commit);
    inp.addEventListener("keydown", (e) => {
      if (e.key === "Enter") inp.blur();
      else if (e.key === "ArrowUp") { e.preventDefault(); setMinute(minute + 1); }
      else if (e.key === "ArrowDown") { e.preventDefault(); setMinute(minute - 1); }
    });

    // 키 비활성화 — for-officer 와 동일
    KL_KEYS.forEach((k) => {
      $("#kl-" + k).addEventListener("change", async () => {
        const c = {};
        KL_KEYS.forEach((x) => { c[x] = $("#kl-" + x).checked; });
        if (preview) { try { localStorage.setItem("otalarm.keylock", JSON.stringify(c)); } catch (e) { /* 무시 */ } return; }
        let r = null;
        try { r = await api().keylock_set(c); } catch (e) { r = null; }
        $("#keylock-status").textContent = desktop
          ? (r && r.ok ? "적용됨 ✓" : "적용 실패 — 관리자 권한이 필요할 수 있습니다") : "";
      });
    });
  }

  // ---------- 최초 1회 비밀번호 ----------
  function waitForUnlock() {
    return new Promise((resolve) => {
      const lock = $("#lock"), form = $("#lock-form"), pw = $("#lock-pw"), err = $("#lock-err"), btn = $("#lock-btn");
      lock.hidden = false;
      setTimeout(() => pw.focus(), 50);
      pw.addEventListener("input", () => { err.textContent = ""; pw.classList.remove("is-error"); });
      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        if (!pw.value) { pw.focus(); return; }
        btn.disabled = true; btn.textContent = "확인 중…";
        let ok = false;
        try { ok = preview ? true : !!(await api().unlock(pw.value)).ok; } catch (x) { ok = false; }
        btn.disabled = false; btn.textContent = "확인";
        if (ok) { lock.hidden = true; pw.value = ""; resolve(); return; }
        err.textContent = "비밀번호가 올바르지 않습니다";
        pw.classList.add("is-error"); pw.select();
      });
    });
  }

  // ---------- 설정(톱니바퀴): 업데이트 ----------
  const upd = { latest: null, busy: false, timer: null };

  function setUpd(status, opts) {
    const o = opts || {};
    const s = $("#upd-status"), b = $("#upd-btn");
    s.textContent = status;
    s.classList.toggle("settings__status--new", !!o.accent);
    b.textContent = o.btn || "업데이트 확인";
    b.classList.toggle("btn--primary", !!o.primary);
    b.disabled = !!o.disabled;
    $("#upd-bar").hidden = o.pct == null;
    if (o.pct != null) $("#upd-bar-fill").style.width = o.pct + "%";
  }

  function showLatestInfo(r) {
    if (r && r.ok && r.newer) {
      upd.latest = r.latest;
      $("#gear").classList.add("has-update");
      setUpd("새 버전 v" + r.latest + " 이 있습니다", { accent: true, primary: true, btn: "지금 업데이트" });
    } else if (r && r.ok) {
      upd.latest = null;
      $("#gear").classList.remove("has-update");
      setUpd("최신 버전입니다");
    } else {
      setUpd((r && r.error) || "새 버전을 확인하지 못했습니다", { btn: "다시 확인" });
    }
  }

  async function checkUpdate(fresh) {
    if (preview) { setUpd("최신 버전입니다"); return; }
    setUpd("확인 중…", { disabled: true });
    let r = null;
    try { r = await api().update_check(!!fresh); } catch (x) { r = null; }
    showLatestInfo(r);
  }

  async function startUpdate() {
    if (upd.busy) return;
    upd.busy = true;
    setUpd("내려받는 중… 0%", { accent: true, primary: true, btn: "지금 업데이트", disabled: true, pct: 0 });
    let r = null;
    try { r = await api().update_start(); } catch (x) { r = null; }
    if (!r || !r.ok) {
      upd.busy = false;
      setUpd((r && r.error) || "업데이트하지 못했습니다", { btn: "다시 시도", primary: true });
      return;
    }
    clearInterval(upd.timer);
    upd.timer = setInterval(async () => {
      let p = null;
      try { p = await api().update_progress(); } catch (x) { return; }
      if (!p) return;
      if (p.state === "downloading" || p.state === "checking") {
        setUpd("내려받는 중… " + (p.pct || 0) + "%", { accent: true, primary: true, btn: "지금 업데이트", disabled: true, pct: p.pct || 0 });
      } else if (p.state === "applying") {
        setUpd("다시 시작하는 중…", { accent: true, primary: true, btn: "지금 업데이트", disabled: true, pct: 100 });
      } else if (p.state === "latest") {
        clearInterval(upd.timer); upd.busy = false; showLatestInfo({ ok: true, newer: false });
      } else if (p.state === "error") {
        clearInterval(upd.timer); upd.busy = false;
        setUpd(p.error || "업데이트하지 못했습니다", { btn: "다시 시도", primary: true });
      }
    }, 300);
  }

  function openSettings() {
    $("#settings").hidden = false;
    if (!upd.busy && !upd.latest) checkUpdate();
  }
  function closeSettings() { $("#settings").hidden = true; }

  function wireSettings(st) {
    $("#ver-current").textContent = "v" + ((st && st.version) || "1.0");
    $("#upd-auto").checked = !st || st.update_auto !== false;
    $("#gear").addEventListener("click", openSettings);
    $("#settings-close").addEventListener("click", closeSettings);
    $("#settings").addEventListener("mousedown", (e) => { if (e.target === $("#settings")) closeSettings(); });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("#settings").hidden) closeSettings(); });
    $("#upd-btn").addEventListener("click", () => { if (upd.latest) startUpdate(); else checkUpdate(true); });
    $("#upd-auto").addEventListener("change", (e) => {
      if (!preview) { try { api().set_update_auto(e.target.checked); } catch (x) { /* 무시 */ } }
    });
    // 시작할 때 새 버전 확인 → 있으면 톱니바퀴에 점 표시
    if (!preview && st && st.update_auto !== false) {
      setTimeout(async () => {
        let r = null;
        try { r = await api().update_check(); } catch (x) { r = null; }
        if (r && r.ok) showLatestInfo(r);
      }, 3000);
    }
  }

  // ---------- 일정관리 · 캘린더 ----------
  const calNow = new Date();
  let calY = calNow.getFullYear(), calM = calNow.getMonth(), calSel = null;
  const calHol = {};            // "YYYY-MM" → { 일: 이름 }
  let calEvents = {};           // "YYYY-MM-DD" → [{ id, title, color }]
  let calLoaded = false;
  const PREVIEW_HOL = { "2026-12-25": "기독탄신일", "2027-01-01": "신정", "2027-02-06": "설날 전날",
    "2027-02-07": "설날", "2027-02-08": "설날 다음날", "2027-02-09": "설날 대체 휴일" };
  const ymd = (y, m, d) => y + "-" + pad(m + 1) + "-" + pad(d);

  async function loadHol(y, m) {
    const key = y + "-" + pad(m + 1);
    if (calHol[key]) return calHol[key];
    let r = {};
    if (preview || !api() || !api().get_holidays) {
      Object.keys(PREVIEW_HOL).forEach((k) => { if (k.startsWith(key)) r[+k.slice(8)] = PREVIEW_HOL[k]; });
    } else {
      try { r = (await api().get_holidays(y, m + 1)) || {}; } catch (e) { r = {}; }
    }
    calHol[key] = r;
    return r;
  }

  // 일정 불러오기·저장: 데스크톱은 %LOCALAPPDATA%\OTAlarm\events.json, 미리보기는 브라우저 저장소
  async function loadEvents() {
    if (calLoaded) return;
    calLoaded = true;
    let r = null;
    if (preview || !api()) {
      try { r = JSON.parse(localStorage.getItem("otalarm.events") || "{}"); } catch (e) { r = {}; }
    } else {
      try { r = await api().events_load(); } catch (e) { r = {}; }
    }
    calEvents = (r && typeof r === "object") ? r : {};
  }
  async function saveEvents() {
    Object.keys(calEvents).forEach((k) => { if (!calEvents[k] || !calEvents[k].length) delete calEvents[k]; });
    if (preview || !api()) {
      try { localStorage.setItem("otalarm.events", JSON.stringify(calEvents)); } catch (e) { /* 무시 */ }
      return true;
    }
    try { return !!(await api().events_save(calEvents)); } catch (e) { return false; }
  }

  // 일정을 만든 때(id 앞 8자리 = 만든 시각). 알 수 없으면 0(맨 앞)
  function made(ev) {
    const id = String(ev.id || "");
    return /^[0-9a-z]{12}$/.test(id) ? parseInt(id.slice(0, 8), 36) : 0;
  }
  // 그날 보이는 일정(매주·매월 반복 포함) [{ base: 원래 날짜, ev }] — 하루 종일 먼저(먼저 넣은 게 위), 그다음 시간순
  function occ(key) {
    const out = (calEvents[key] || []).map((ev) => ({ base: key, ev }));
    const [yy, mm, dd] = key.split("-").map(Number);
    const dow = new Date(yy, mm - 1, dd).getDay();
    Object.keys(calEvents).forEach((b) => {
      if (b >= key) return;
      const [by, bm, bd] = b.split("-").map(Number);
      calEvents[b].forEach((ev) => {
        if ((ev.repeat === "weekly" && new Date(by, bm - 1, bd).getDay() === dow) || (ev.repeat === "monthly" && bd === dd))
          out.push({ base: b, ev });
      });
    });
    return out.sort((a, b) => (a.ev.time || "").localeCompare(b.ev.time || "") || made(a.ev) - made(b.ev));
  }
  const ICO_BELL = '<svg class="ev-ico" viewBox="0 0 24 24"><path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9" /><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" /></svg>';
  const ESC_MAP = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" };
  function chipHtml(ev) {
    const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ESC_MAP[c]);
    // 칸에는 제목만(시간 있는 일정은 앞에 작은 점: is-timed). 시간·알림·반복은 입력창 목록에서
    return esc(ev.title);
  }

  async function renderCal() {
    await loadEvents();
    const y = calY, m = calM;
    $("#cal-month").textContent = (m + 1) + "월";
    $("#cal-year").textContent = y;
    const hol = await loadHol(y, m);
    const first = new Date(y, m, 1).getDay();
    const today = new Date();
    const grid = $("#cal-grid");
    // 칸 높이에 들어가는 만큼 일정 표시(창이 커지면 더 많이)
    // 칸 = 위아래 여백 7 + 날짜 26 / 일정 한 줄 = 간격 3 + 21 / 공휴일 이름·'+N' 한 줄 = 간격 3 + 15
    const cellH = (grid.clientHeight - 5 * (parseFloat(getComputedStyle(grid).rowGap) || 0)) / 6;
    const avail0 = cellH > 0 ? cellH - 33 : 44;
    grid.textContent = "";
    for (let i = 0; i < 42; i++) {
      const d = new Date(y, m, 1 - first + i);
      const inMonth = d.getMonth() === m;
      const key = ymd(d.getFullYear(), d.getMonth(), d.getDate());
      const cell = document.createElement("div");
      cell.className = "cal__cell";
      cell.dataset.key = key;
      if (d.getDay() === 0) cell.classList.add("is-sun");
      if (d.getDay() === 6) cell.classList.add("is-sat");
      if (!inMonth) cell.classList.add("is-out");
      if (d.toDateString() === today.toDateString()) cell.classList.add("is-today");
      const num = document.createElement("span");
      num.className = "cal__num";
      num.textContent = d.getDate();
      cell.appendChild(num);
      if (inMonth && hol[d.getDate()]) {
        cell.classList.add("is-hol");
        const h = document.createElement("span");
        h.className = "cal__hol";
        h.textContent = hol[d.getDate()].split(";")[0];
        cell.appendChild(h);
      }
      const evs = occ(key);
      // 다 들어가면 다 보이고, 넘치면 들어가는 만큼 + 마지막 줄 '+N'
      const avail = avail0 - (hol[d.getDate()] && inMonth ? 18 : 0);
      const shown = evs.length * 24 <= avail ? evs.length : Math.max(0, Math.floor((avail - 18) / 24));
      evs.slice(0, shown).forEach(({ base, ev }) => {
        const e = document.createElement("span");
        e.className = "cal__ev cal-c" + (ev.color ? " cal-c--" + ev.color : "") + (ev.time ? " is-timed" : "");
        e.innerHTML = chipHtml(ev);
        e.title = (ev.time ? ev.time + " " : "") + ev.title;
        e.addEventListener("mousedown", (x) => startDrag(x, e, base, ev));
        // 일정을 누르면 그 일정 수정(전월·다음월 칸은 칸 클릭처럼 달만 이동). 같은 일정을 다시 누르면 닫힘
        if (inMonth) e.addEventListener("click", (x) => {
          x.stopPropagation();
          if (dragJustEnded) return;
          if (!$("#calpop").hidden && pop.id === ev.id && pop.key === key) { closePop(); return; }
          calSel = key;
          openPop(key, ev.id, base);
        });
        cell.appendChild(e);
      });
      if (evs.length > shown) {
        const more = document.createElement("span");
        more.className = "cal__more";
        more.textContent = "+" + (evs.length - shown);
        cell.appendChild(more);
      }
      cell.addEventListener("click", () => {
        if (dragJustEnded) return;
        // 전월·다음월 칸: 달만 넘어감
        if (!inMonth) { closePop(); calY = d.getFullYear(); calM = d.getMonth(); renderCal(); return; }
        // 열린 칸을 다시 누르면 테두리·입력창 해제
        if (!$("#calpop").hidden && pop.key === key) { closePop(); return; }
        // 다시 그리지 않음(누를 때 칸 색이 깜빡이지 않게)
        calSel = key;
        openPop(key);
      });
      grid.appendChild(cell);
    }
    // 창 크기가 바뀌어 다시 그렸으면 열린 입력창의 칸 테두리·위치도 다시
    if (!$("#calpop").hidden && pop.key) { markSel(pop.key); placePop(pop.key); }
  }

  // ----- 일정 끌어서 다른 날로 옮기기 -----
  // (브라우저 기본 끌기 대신 마우스로 직접: 4px 이상 움직이면 시작, 놓은 칸으로 이동)
  let drag = null, dragJustEnded = false;
  function startDrag(x, el, key, ev) {
    if (x.button !== 0) return;
    x.preventDefault();
    drag = { el, key, ev, x0: x.clientX, y0: x.clientY, on: false, ghost: null, over: null };
  }
  function cellAt(x, y) {
    const t = document.elementFromPoint(x, y);
    return t ? t.closest(".cal__cell") : null;
  }
  document.addEventListener("mousemove", (x) => {
    if (!drag) return;
    if (!drag.on) {
      if (Math.abs(x.clientX - drag.x0) + Math.abs(x.clientY - drag.y0) < 4) return;
      drag.on = true;
      closePop();
      const g = document.createElement("div");
      g.className = "cal__ghost cal-c" + (drag.ev.color ? " cal-c--" + drag.ev.color : "") + (drag.ev.time ? " is-timed" : "");
      g.innerHTML = chipHtml(drag.ev);
      document.body.appendChild(g);
      drag.ghost = g;
      drag.el.classList.add("is-dragging");
      document.body.classList.add("is-caldrag");
    }
    drag.ghost.style.left = (x.clientX + 10) + "px";
    drag.ghost.style.top = (x.clientY - 10) + "px";
    const c = cellAt(x.clientX, x.clientY);
    if (c !== drag.over) {
      if (drag.over) drag.over.classList.remove("is-drop");
      drag.over = c;
      if (c && c.dataset.key !== drag.key) c.classList.add("is-drop");
    }
  });
  document.addEventListener("mouseup", async () => {
    if (!drag) return;
    const d = drag;
    drag = null;
    if (!d.on) return;                       // 그냥 누른 것 → 일정 클릭(수정)으로 처리
    dragJustEnded = true;
    setTimeout(() => { dragJustEnded = false; }, 0);
    if (d.ghost) d.ghost.remove();
    document.body.classList.remove("is-caldrag");
    if (d.over) d.over.classList.remove("is-drop");
    const to = d.over && d.over.dataset.key;
    if (!to || to === d.key) { d.el.classList.remove("is-dragging"); return; }
    calEvents[d.key] = (calEvents[d.key] || []).filter((e) => e.id !== d.ev.id);
    (calEvents[to] = calEvents[to] || []).push(d.ev);
    calSel = to;
    await saveEvents();
    renderCal();
  });

  // ----- 일정 입력창 -----
  let pop = { key: null, id: null, base: null, color: "" };
  function setPopColor(c) {
    pop.color = c || "";
    $$(".calpop__color").forEach((b) => b.classList.toggle("is-on", (b.dataset.color || "") === pop.color));
  }
  function segVal(id) { const b = $("#" + id + " .is-on"); return b ? b.dataset.v : ""; }
  function setSeg(id, v) { $$("#" + id + " button").forEach((b) => b.classList.toggle("is-on", b.dataset.v === (v || ""))); }
  function syncWhen() {
    // 시간칸에 뭐라도 적혀 있으면 시간 지정(알림 줄 보임), 비어 있으면 하루 종일
    const timed = $("#calpop-time").value.trim() !== "";
    $("#calpop-tseg").classList.toggle("is-filled", timed);
    $("#calpop-alarm-row").hidden = !timed;
    $("#calpop-before").disabled = !$("#calpop-alarm").checked;
    if (!$("#calpop").hidden && pop.key) placePop(pop.key);
  }
  // 24시간제 시간 입력: "930" → 09:30, "1430" → 14:30, "9" → 09:00. 틀리면 ""
  function normTime(v) {
    const d = String(v || "").replace(/\D/g, "");
    let h, m;
    if (d.length <= 2) { h = d; m = "0"; } else if (d.length === 3) { h = d.slice(0, 1); m = d.slice(1); } else { h = d.slice(0, 2); m = d.slice(2, 4); }
    if (!h) return "";
    h = parseInt(h, 10); m = parseInt(m, 10);
    if (!(h >= 0 && h <= 23 && m >= 0 && m <= 59)) return "";
    return pad(h) + ":" + pad(m);
  }

  function markSel(key) {
    $$(".cal__cell.is-sel").forEach((c) => c.classList.remove("is-sel"));
    const c = $('.cal__cell[data-key="' + key + '"]');
    if (c) c.classList.add("is-sel");
  }
  // 누른 칸 옆에 뜨는 말풍선(폭 300px, 높이는 내용만큼). 오른쪽에 자리가 없으면 왼쪽,
  // 양옆 다 없으면(작은 모니터) 칸 위에 겹쳐서. 위아래는 칸 윗선 근처, 캘린더 밖으로 안 나가게.
  function placePop(key) {
    const el = $("#calpop"), cal = $(".cal");
    const cell = $("#cal-grid").querySelector('.cal__cell[data-key="' + key + '"]');
    const cr = cal.getBoundingClientRect();
    const r = (cell || $("#cal-add")).getBoundingClientRect();
    el.classList.remove("is-tail-r", "is-tail-l");
    el.style.height = ""; el.style.width = "";
    const w = el.offsetWidth, h = el.offsetHeight, gap = 10;
    let left, tail = "";
    if (cell && r.right + gap + w <= cr.right) { left = r.right + gap; tail = "is-tail-r"; }
    else if (cell && r.left - gap - w >= cr.left) { left = r.left - gap - w; tail = "is-tail-l"; }
    else left = Math.max(cr.left, Math.min(r.left + r.width / 2 - w / 2, cr.right - w));
    const top = Math.max(cr.top, Math.min(r.top - 14, cr.bottom - h));
    el.style.left = (left - cr.left) + "px";
    el.style.top = (top - cr.top) + "px";
    if (tail) {
      el.classList.add(tail);
      el.style.setProperty("--tail-y", Math.max(12, Math.min(r.top + 16 - top, h - 24)) + "px");
    }
  }
  // 입력창 위쪽 그날 일정 목록(줄 누르면 수정, 오른쪽 휴지통은 바로 삭제)
  function renderPopList() {
    const key = pop.key;
    const evs = occ(key);
    const list = $("#calpop-list");
    list.textContent = "";
    list.hidden = evs.length === 0;
    evs.forEach(({ base: b, ev }) => {
      const li = document.createElement("li");
      if (ev.id === pop.id) li.className = "is-edit";
      const dot = document.createElement("i");
      dot.className = "cal-c" + (ev.color ? " cal-c--" + ev.color : "");
      const t = document.createElement("span");
      t.textContent = ev.title;
      li.append(dot, t);
      if (ev.time || ev.repeat) {
        const tm = document.createElement("em");
        tm.innerHTML = (ev.repeat === "weekly" ? "매주 " : ev.repeat === "monthly" ? "매월 " : "") + (ev.time || "") + (ev.alarm ? ICO_BELL : "");
        li.appendChild(tm);
      }
      const del = document.createElement("button");
      del.type = "button";
      del.className = "calpop__trash";
      del.setAttribute("aria-label", "삭제");
      del.innerHTML = ICO_TRASH;
      del.addEventListener("click", (x) => { x.stopPropagation(); deleteEv(b, ev.id); });
      li.appendChild(del);
      li.addEventListener("click", () => openPop(key, ev.id, b));
      list.appendChild(li);
    });
  }
  // 휴지통: 바로 삭제하고 입력창은 그대로(고치던 일정을 지웠으면 새 일정 입력으로, 쓰던 내용은 유지)
  async function deleteEv(base, id) {
    const key = pop.key;
    calEvents[base] = (calEvents[base] || []).filter((e) => e.id !== id);
    await saveEvents();
    if (key && pop.id === id) openPop(key);
    else if (key) renderPopList();
    await renderCal();   // 칸 다시 그림 + 열린 입력창 위치·크기 다시 맞춤
  }
  function openPop(key, id, base) {
    const [yy, mm, dd] = key.split("-").map(Number);
    const dt = new Date(yy, mm - 1, dd);
    pop = { key, id: id || null, base: base || key, color: "" };
    $("#calpop-date").textContent = mm + "월 " + dd + "일 (" + DAYS[dt.getDay()] + ")";
    renderPopList();
    const cur = (calEvents[pop.base] || []).find((e) => e.id === pop.id);
    $("#calpop-title").value = cur ? cur.title : "";
    setPopColor(cur ? cur.color : "");
    $("#calpop-time").value = (cur && cur.time) || "";
    $("#calpop-time").classList.remove("is-error");
    setSeg("calpop-repeat", cur ? cur.repeat : "");
    $("#calpop-alarm").checked = !!(cur && cur.alarm);
    $("#calpop-before").value = String((cur && cur.before) || 0);
    $("#calpop-del").hidden = !cur;
    $("#calpop-save").textContent = cur ? "수정" : "저장";
    $("#calpop").hidden = false;
    markSel(key);
    syncWhen();
    placePop(key);
    const ti = $("#calpop-title");
    ti.focus();
    ti.select();
  }
  function closePop() {
    $("#calpop").hidden = true;
    pop = { key: null, id: null, base: null, color: "" };
    $$(".cal__cell.is-sel").forEach((c) => c.classList.remove("is-sel"));
  }
  async function savePop() {
    const title = $("#calpop-title").value.trim();
    if (!pop.key) return;
    if (!title) { $("#calpop-title").focus(); return; }
    const tv = $("#calpop-time").value.trim(), tm = normTime(tv);
    if (tv && !tm) { $("#calpop-time").classList.add("is-error"); $("#calpop-time").focus(); return; }
    const timed = !!tm;
    // 반복: 고른 버튼 값. 예전 '매월' 일정은 버튼이 없으니 다른 걸 누르지 않으면 그대로 둠
    const rb = $("#calpop-repeat .is-on");
    const curEv = (calEvents[pop.base] || []).find((e) => e.id === pop.id);
    const alarm = timed && $("#calpop-alarm").checked;
    const fields = {
      title, color: pop.color,
      time: timed ? tm : "",
      repeat: rb ? rb.dataset.v : (curEv && curEv.repeat) || "",
      alarm,
      before: alarm ? parseInt($("#calpop-before").value, 10) || 0 : 0,
    };
    const cur = (calEvents[pop.base] || []).find((e) => e.id === pop.id);
    if (cur) Object.assign(cur, fields);
    else (calEvents[pop.key] = calEvents[pop.key] || []).push(Object.assign({ id: Date.now().toString(36) + Math.random().toString(36).slice(2, 6) }, fields));
    const key = pop.key;
    closePop();
    await saveEvents();
    calSel = key;
    renderCal();
  }
  const ICO_TRASH = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3"/></svg>';
  async function deletePop() {
    if (!pop.base || !pop.id) return;
    calEvents[pop.base] = (calEvents[pop.base] || []).filter((e) => e.id !== pop.id);
    closePop();
    await saveEvents();
    renderCal();
  }

  // ----- 지금 일정(알림 시각에 파이썬이 호출) -----
  let evnowDue = [];
  window.onEventDue = function (p) {
    if (!p || !p.due || !p.due.length) return;
    evnowDue = p.due;
    const d0 = p.due[0];
    $("#evnow-label").textContent = d0.before ? d0.before + "분 뒤 일정" : "지금 일정";
    $("#evnow-time").textContent = d0.time;
    const t = $("#evnow-title");
    t.textContent = d0.title;
    t.className = "evnow__title cal-c" + (d0.color ? " cal-c--" + d0.color : "");
    const more = $("#evnow-more");
    more.textContent = "";
    p.due.slice(1).forEach((d) => { const li = document.createElement("li"); li.textContent = d.time + "  " + d.title; more.appendChild(li); });
    more.hidden = p.due.length < 2;
    const list = $("#evnow-list");
    list.textContent = "";
    const dueIds = p.due.map((d) => d.id);
    (p.today || []).forEach((ev) => {
      const li = document.createElement("li");
      if (dueIds.includes(ev.id)) li.className = "is-now";
      else if (ev.past) li.className = "is-past";
      const tm = document.createElement("em"); tm.textContent = ev.time || "종일";
      const dot = document.createElement("i"); dot.className = "cal-c" + (ev.color ? " cal-c--" + ev.color : "");
      const nm = document.createElement("span"); nm.textContent = ev.title;
      li.append(tm, dot, nm);
      list.appendChild(li);
    });
    closePop();
    $("#evnow").hidden = false;
    setTimeout(() => $("#evnow-ok").focus(), 0);
  };
  function closeEvnow() { $("#evnow").hidden = true; evnowDue = []; }

  function wireCal() {
    // 창 크기가 바뀌면 칸 크기에 맞춰 일정 줄 수 다시 계산
    let calResizeT = 0;
    window.addEventListener("resize", () => {
      clearTimeout(calResizeT);
      calResizeT = setTimeout(() => { if (!$("#panel-calendar").hidden) renderCal(); }, 150);
    });
    const go = (dm) => { closePop(); const d = new Date(calY, calM + dm, 1); calY = d.getFullYear(); calM = d.getMonth(); renderCal(); };
    $("#cal-prev").addEventListener("click", () => go(-1));
    $("#cal-next").addEventListener("click", () => go(1));
    $("#cal-today").addEventListener("click", () => { closePop(); const t = new Date(); calY = t.getFullYear(); calM = t.getMonth(); calSel = null; renderCal(); });
    $("#cal-add").addEventListener("click", (x) => {
      x.stopPropagation();
      const t = new Date();
      let key = calSel;
      if (!key) { key = ymd(t.getFullYear(), t.getMonth(), t.getDate()); }
      const [yy, mm] = key.split("-").map(Number);
      if (yy !== calY || mm - 1 !== calM) { calY = yy; calM = mm - 1; }
      calSel = key;
      renderCal().then(() => openPop(key));
    });
    // 색을 고르면 바로 제목 칸으로(이어서 입력)
    $$(".calpop__color").forEach((b) => b.addEventListener("click", () => { setPopColor(b.dataset.color); $("#calpop-title").focus(); }));
    $("#calpop-save").addEventListener("click", savePop);
    $("#calpop-cancel").addEventListener("click", closePop);
    $("#calpop-x").addEventListener("click", closePop);
    $("#calpop-del").addEventListener("click", deletePop);
    $$("#calpop-repeat button").forEach((b) => b.addEventListener("click", () => setSeg("calpop-repeat", b.dataset.v)));
    // 24시간제 시간 입력: 숫자만 쳐도 '14:30' 모양으로, 칸을 벗어나면 맞는 시간으로 정리
    const tIn = $("#calpop-time");
    tIn.addEventListener("input", () => {
      tIn.classList.remove("is-error");
      const d = tIn.value.replace(/\D/g, "").slice(0, 4);
      tIn.value = d.length > 2 ? d.slice(0, 2) + ":" + d.slice(2) : d;
      syncWhen();
    });
    tIn.addEventListener("focus", () => tIn.select());
    tIn.addEventListener("blur", () => { const t = normTime(tIn.value); if (t) tIn.value = t; else if (tIn.value) tIn.classList.add("is-error"); });
    tIn.addEventListener("keydown", (e) => { if (e.key === "Enter") savePop(); });
    $("#calpop-alarm").addEventListener("change", syncWhen);
    $("#evnow-ok").addEventListener("click", closeEvnow);
    $("#evnow-snooze").addEventListener("click", () => {
      if (!preview && api()) evnowDue.forEach((d) => { try { api().event_snooze(d.id, 10); } catch (e) { /* 무시 */ } });
      closeEvnow();
    });
    $("#evnow").addEventListener("keydown", (e) => { if (e.key === "Escape") closeEvnow(); });
    // 제목은 한 줄 글(줄바꿈 없이) — 붙여넣은 줄바꿈은 띄어쓰기로
    $("#calpop-title").addEventListener("input", (e) => {
      const t = e.target;
      if (!/[\r\n]/.test(t.value)) return;
      // 한글 입력 중 Enter로 줄바꿈이 들어온 경우 → 줄바꿈 지우고 저장
      if (e.inputType === "insertLineBreak" || e.inputType === "insertParagraph") { t.value = t.value.replace(/\r?\n/g, ""); savePop(); return; }
      const p = t.selectionStart; t.value = t.value.replace(/\r?\n/g, " "); t.selectionStart = t.selectionEnd = p;
    });
    $("#calpop-title").addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); savePop(); }
      else if (e.key === "Escape") closePop();
    });
    $("#calpop").addEventListener("click", (e) => e.stopPropagation());
    // 입력창 바깥(캘린더 칸 제외)을 누르면 닫힘
    document.addEventListener("mousedown", (e) => {
      if ($("#calpop").hidden) return;
      if (e.target.closest("#calpop") || e.target.closest(".cal__cell") || e.target.closest("#cal-add")) return;
      closePop();
    });
  }

  // ---------- 시작 ----------
  let booted = false;
  async function boot(isPreview) {
    if (booted) return;
    booted = true;
    preview = isPreview;
    wire();
    wireCal();
    let kl = {};
    if (preview) {
      try { minute = parseInt(localStorage.getItem("otalarm.minute"), 10); } catch (e) { minute = NaN; }
      if (isNaN(minute)) minute = 5;
      try { kl = JSON.parse(localStorage.getItem("otalarm.keylock") || "{}"); } catch (e) { kl = {}; }
      render(previewStatus());
      wireSettings(null);
    } else {
      // 창 도우미가 없으면(크기 고정 창) 최대화 버튼 숨김
      try { if (!(await api().can_maximize())) $("#tb-max").hidden = true; } catch (x) { /* 무시 */ }
      try {
        let st = await api().get_state();
        if (st && st.locked) {
          await waitForUnlock();          // 최초 1회 비밀번호
          st = await api().get_state();
        }
        kl = st.keylock || {};
        desktop = !!st.desktop;
        render(st);
        wireSettings(st);
      } catch (e) { /* 무시 */ }
    }
    KL_KEYS.forEach((k) => { $("#kl-" + k).checked = !!kl[k]; });
    $("#keylock-unavail").hidden = desktop;
    setInterval(refresh, 30000);
  }

  if (api()) boot(false);
  else {
    window.addEventListener("pywebviewready", () => boot(false));
    setTimeout(() => { if (!window.pywebview) boot(true); }, 900);
  }
})();
