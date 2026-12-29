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
  let mac = /Mac/.test(navigator.platform || navigator.userAgent || "");   // 맥 시험판: 창 단추는 맥 기본, 창 이동은 drag_start/drag_move
  if (mac) document.documentElement.classList.add("is-mac");
  let macDrag = null;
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
    let next = null, random = false;
    try { random = localStorage.getItem("otalarm.random") === "1"; } catch (e) { /* 무시 */ }
    for (let i = 0; i < 3 && !next; i++) {
      const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() + i);
      for (const h of hoursFor(d)) {
        const at = new Date(d.getFullYear(), d.getMonth(), d.getDate(), h, minute);
        if (at > now) { next = (i === 0 ? "오늘" : i === 1 ? "내일" : DAYS[at.getDay()] + "요일") + " " + (random ? h + "시 중 랜덤 (0분~55분)" : pad(h) + ":" + pad(minute)); break; }
      }
    }
    return {
      date: now.getFullYear() + "년 " + (now.getMonth() + 1) + "월 " + now.getDate() + "일 " + DAYS[now.getDay()] + "요일",
      holiday, reason: holiday && ov === null ? (now.getDay() === 6 ? "토요일" : "일요일") : null, minute, random, next, last_done: previewDone,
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
    $("#day-swap").setAttribute("aria-label", st.holiday ? "평일 전환" : "휴일 전환");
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
    const rnd = !!st.random;
    $("#minute-rnd").checked = rnd;
    $(".stepper").classList.toggle("is-rnd", rnd);
    $$(".stepper__btn").forEach((b) => { b.disabled = rnd; });
    inp.disabled = rnd;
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
    if (window.Diary) window.Diary.pause();
    if (window.Memo) window.Memo.flush();   // 창을 내리면 미뤄 둔 메모를 바로 올림
    let i = greetIdx;
    while (i === greetIdx) i = Math.floor(Math.random() * GREETINGS.length);
    greetIdx = i;
    $("#greet").textContent = GREETINGS[i];
    refresh();
    if (window.Files) window.Files.pause();   // 안 보이는 동안 파일 목록을 다시 찾지 않음
  };
  window.onShown = function () { if (window.Diary) window.Diary.resume(); if (window.Files) window.Files.resume(); if (window.Keep) window.Keep.resume(); };

  // ---------- 조작 ----------
  function wire() {
    // 탭 메뉴만(로그인·내 계정 버튼은 탭이 아님)
    $$(".navitem[data-tab]").forEach((b) => b.addEventListener("click", () => {
      $$(".navitem[data-tab]").forEach((x) => x.classList.toggle("navitem--active", x === b));
      document.body.dataset.tab = b.dataset.tab;   // 탭별 박스 폭 규칙(style.css)
      $("#panel-alarm").hidden = b.dataset.tab !== "alarm";
      $("#panel-keylock").hidden = b.dataset.tab !== "keylock";
      $("#panel-calendar").hidden = b.dataset.tab !== "calendar";
      $("#panel-todo").hidden = b.dataset.tab !== "todo";
      $("#panel-memo").hidden = b.dataset.tab !== "memo";
      $("#panel-diary").hidden = b.dataset.tab !== "diary";
      $("#panel-files").hidden = b.dataset.tab !== "files";
      $("#panel-keep").hidden = b.dataset.tab !== "keep";
      if (b.dataset.tab === "calendar") renderCal(); else closePop();
      if (window.Todo) { if (b.dataset.tab === "todo") window.Todo.show(); else window.Todo.hide(); }
      if (window.Memo) { if (b.dataset.tab === "memo") window.Memo.show(); else window.Memo.hide(); }
      if (window.Diary) { if (b.dataset.tab === "diary") window.Diary.show(); else window.Diary.hide(); }
      if (window.Files) { if (b.dataset.tab === "files") window.Files.show(); else window.Files.hide(); }
      if (window.Keep) { if (b.dataset.tab === "keep") window.Keep.show(); else window.Keep.hide(); }
      $("#topbar-title").textContent = b.textContent.trim();
    }));

    // 직접 만든 제목줄 버튼
    $("#tb-snap-l").addEventListener("click", () => { if (!preview) { try { api().snap("left"); } catch (e) { /* 무시 */ } } });
    $("#tb-snap-r").addEventListener("click", () => { if (!preview) { try { api().snap("right"); } catch (e) { /* 무시 */ } } });
    $("#tb-min").addEventListener("click", () => { if (!preview) { try { api().minimize(); } catch (e) { /* 무시 */ } } });
    $("#tb-close").addEventListener("click", () => { if (!preview) { try { api().close_window(); } catch (e) { /* 무시 */ } } });
    // 맥: 빨(Dock 으로) · 노(최소화) · 초(확대/축소), 다른 창을 보면 회색
    $("#tl-close").addEventListener("click", () => { if (!preview) { try { api().close_window(); } catch (e) { /* 무시 */ } } });
    $("#tl-min").addEventListener("click", () => { if (!preview) { try { api().minimize(); } catch (e) { /* 무시 */ } } });
    $("#tl-zoom").addEventListener("click", () => { if (!preview) { try { api().toggle_maximize(); } catch (e) { /* 무시 */ } } });
    window.addEventListener("blur", () => document.documentElement.classList.add("is-blur"));
    window.addEventListener("focus", () => document.documentElement.classList.remove("is-blur"));
    // 맨 윗줄(버튼 제외): 누른 채 4px 이상 움직이면 창 이동(윈도우 기본 창 끌기 — 화면 끝 붙이기·
    // 위로 끌어 최대화 포함), 더블클릭하면 최대화 ↔ 원래 크기.
    // 누르자마자 창 끌기를 시작하면 윈도우가 클릭을 가로채 더블클릭이 안 잡히므로, 움직일 때 시작한다.
    let tbDown = null;
    const onTitlebar = (e) => e.button === 0 && !e.target.closest(".titlebar__btn, .mac-tl") && !preview;
    $(".titlebar").addEventListener("mousedown", (e) => {
      if (!onTitlebar(e)) return;
      e.preventDefault();
      tbDown = { x: e.screenX, y: e.screenY };
    });
    window.addEventListener("mousemove", (e) => {
      if (macDrag) {
        if (!(e.buttons & 1)) { macDrag = null; return; }
        try { api().drag_move(e.screenX - macDrag.x, e.screenY - macDrag.y); } catch (x) { /* 무시 */ }
        return;
      }
      if (!tbDown) return;
      if (!(e.buttons & 1)) { tbDown = null; return; }
      if (Math.abs(e.screenX - tbDown.x) < 4 && Math.abs(e.screenY - tbDown.y) < 4) return;
      const from = tbDown;
      tbDown = null;
      if (mac) {
        macDrag = from;
        try { api().drag_start(); } catch (x) { /* 무시 */ }
        return;
      }
      try { api().drag(); } catch (x) { /* 무시 */ }
    });
    window.addEventListener("mouseup", () => { tbDown = null; macDrag = null; });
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

    $("#minute-rnd").addEventListener("change", async (e) => {
      const on = e.target.checked;
      if (preview) { try { localStorage.setItem("otalarm.random", on ? "1" : "0"); } catch (x) { /* 무시 */ } render(previewStatus()); return; }
      try { render(await api().set_random(on)); } catch (x) { refresh(); }
    });

    // 창이 가려지면 켜진 상자의 흐름을 멈춤
    document.addEventListener("visibilitychange", () => document.documentElement.classList.toggle("is-away", document.hidden));

    // 키 비활성화 — for-officer 와 동일
    KL_KEYS.forEach((k) => {
      $("#kl-" + k).addEventListener("change", async () => {
        flowTogether();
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

  /** 나중에 켠 줄도 먼저 켠 줄과 같은 자리에서 흐르게 */
  function flowTogether() {
    const on = document.getAnimations().filter((a) => a.animationName === "onFlow" && a.playState === "running");
    const lead = on.find((a) => a.startTime !== null);
    if (lead) on.forEach((a) => { if (a.startTime === null) a.startTime = lead.startTime; });
  }

  // ---------- 이전 버전 막기(서버 설정) ----------
  const blk = { timer: null, busy: false, mode: "" };
  function showBlock(p) {
    const mode = p.mode;
    blk.mode = mode;
    $("#block").hidden = false;
    $("#polwarn").hidden = true;
    const card = $("#block .block__card"), btn = $("#block-btn");
    card.classList.toggle("is-ban", mode === "ban");
    $("#block-ic").innerHTML = mode === "ban"
      ? '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8.5" /><path d="M6 6l12 12" /></svg>'
      : mode === "stale"
        ? '<svg viewBox="0 0 24 24"><path d="M20 12a8 8 0 1 1-2.34-5.66" /><path d="M20 4v5h-5" /></svg>'
        : '<svg viewBox="0 0 24 24"><path d="M12 3v12M7 10l5 5 5-5" /><path d="M5 20h14" /></svg>';
    $("#block-err").textContent = "";
    $("#block-prog").hidden = true;
    const msg = $("#block-msg");
    msg.textContent = p.msg || ""; msg.hidden = !p.msg;
    $("#block-cur").textContent = "지금 " + (p.current || "");
    $("#block-need").textContent = (p.need || "") + " 이상";
    $("#block-ver").hidden = mode !== "update" || !p.need;
    btn.hidden = false; btn.disabled = false;
    if (mode === "ban") {
      $("#block-title").textContent = "사용할 수 없는 버전입니다";
      $("#block-hint").textContent = "이 버전은 더 이상 쓸 수 없어요. 프로그램을 받은 곳에 문의해 주세요.";
      $("#block-note").textContent = "지금 버전 " + (p.current || "");
      btn.textContent = "끝내기";
    } else if (mode === "stale") {
      $("#block-title").textContent = "버전 확인이 필요해요";
      $("#block-hint").textContent = "일주일 넘게 버전을 확인하지 못했어요. 인터넷에 연결한 뒤 다시 확인해 주세요. 일정과 메모는 그대로 있어요.";
      $("#block-note").textContent = "";
      btn.textContent = "다시 확인";
    } else {
      $("#block-title").textContent = "새 버전으로 업데이트해 주세요";
      $("#block-hint").textContent = "지금 버전은 더 이상 쓸 수 없어요. 업데이트해도 일정과 메모는 그대로 남아 있어요.";
      $("#block-note").textContent = "업데이트가 끝나면 자동으로 다시 켜져요";
      btn.textContent = "지금 업데이트";
    }
  }
  function showPolWarn(p) {
    const w = $("#polwarn");
    if (!p || p.mode !== "warn") { w.hidden = true; return; }
    $("#polwarn-text").textContent = "버전 확인을 못 한 지 오래됐어요 · " + (p.days_left || 1) + "일 안에 인터넷에 연결해 주세요";
    w.hidden = false;
  }
  async function blockAction() {
    const btn = $("#block-btn"), err = $("#block-err");
    if (blk.busy) return;
    if (blk.mode === "ban") { try { await api().close_window(); } catch (x) { /* 무시 */ } return; }
    if (blk.mode === "stale") {
      blk.busy = true; btn.disabled = true; btn.textContent = "확인 중…"; err.textContent = "";
      let p = null;
      try { p = await api().policy_recheck(); } catch (x) { p = null; }
      blk.busy = false; btn.disabled = false;
      if (p && !["update", "ban", "stale"].includes(p.mode)) { location.reload(); return; }
      if (p && p.mode !== "stale") { showBlock(p); return; }
      btn.textContent = "다시 확인"; err.textContent = "아직 확인하지 못했어요. 인터넷 연결을 확인해 주세요";
      return;
    }
    blk.busy = true; btn.disabled = true; err.textContent = "";
    $("#block-title").textContent = "새 버전을 받고 있어요";
    $("#block-hint").textContent = "잠시만 기다려 주세요. 다 받으면 자동으로 다시 켜져요.";
    $("#block-ver").hidden = true; $("#block-msg").hidden = true;
    $("#block-prog").hidden = false; btn.hidden = true; $("#block-note").textContent = "";
    const fail = (m) => {
      clearInterval(blk.timer); blk.busy = false;
      $("#block-prog").hidden = true; btn.hidden = false; btn.disabled = false; btn.textContent = "다시 시도";
      err.textContent = m || "업데이트하지 못했어요";
    };
    let r = null;
    try { r = await api().update_start(); } catch (x) { r = null; }
    if (!r || !r.ok) { fail(r && r.error); return; }
    clearInterval(blk.timer);
    blk.timer = setInterval(async () => {
      let p = null;
      try { p = await api().update_progress(); } catch (x) { return; }
      if (!p) return;
      const pct = p.state === "applying" ? 100 : (p.pct || 0);
      $("#block-bar").style.width = pct + "%";
      $("#block-pct").textContent = pct + "%";
      $("#block-st").textContent = p.state === "applying" ? "다시 시작하는 중" : "내려받는 중";
      if (p.state === "latest") fail("받을 새 버전이 아직 없어요. 잠시 뒤 다시 시도해 주세요");
      else if (p.state === "error") fail(p.error);
    }, 300);
  }
  window.onPolicy = (p) => {
    if (!p) return;
    if (["update", "ban", "stale"].includes(p.mode)) { if (!blk.busy) showBlock(p); return; }
    if (!$("#block").hidden) { location.reload(); return; }   // 풀림 → 처음부터 다시
    showPolWarn(p);
  };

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

  // ----- 곁두리 계정(구글 로그인 · 캘린더 동기화) -----
  // 로그인: 기본 브라우저에서 구글 로그인 → 프로그램이 받아서 저장(main.py · cloud.py)
  const loginStep = (s) => ["start", "wait", "acct"].forEach((k) => { $("#login-step-" + k).hidden = k !== s; });
  function openLogin(step) { loginStep(step); $("#login-dlg").hidden = false; }
  let acct = null, justLogged = false, acctKey = "";
  function setAccount(u) {
    acct = u || null;
    // 동기화할 때마다 불리므로, 계정이 그대로면 다시 그리지 않음(사진을 지웠다 다시 불러오면 깜빡임)
    const key = u ? JSON.stringify([u.uid, u.name, u.email, u.photo]) : "";
    if (u && key === acctKey) return;
    acctKey = key;
    const on = !!u;
    $("#login-btn").hidden = on;
    $("#acct-btn").hidden = !on;
    if (!on) return;
    const ini = (u.name || u.email || "곁").slice(0, 1);
    ["#acct-ava", "#acct-ava-lg"].forEach((s) => {
      const el = $(s);
      el.textContent = ini;
      if (u.photo) {
        const img = new Image();
        img.alt = ""; img.referrerPolicy = "no-referrer";
        img.onload = () => { if (acctKey === key) { el.textContent = ""; el.appendChild(img); } };
        img.onerror = () => { if (acctKey === key) acctKey = ""; };   // 오프라인 등: 다음 동기화 때 다시 불러옴
        img.src = u.photo;
      }
    });
    $("#acct-name").textContent = $("#acct-name-lg").textContent = u.name || u.email || "내 계정";
    $("#acct-mail").textContent = u.email || "";
  }
  const SYNC_TXT = { idle: "동기화 준비 중", syncing: "동기화 중…", offline: "오프라인 — 인터넷이 연결되면 다시 맞춰요" };
  let dotTimer = 0;
  function setSync(s) {
    s = s || {};
    let cls = "", t = SYNC_TXT[s.state] || "";
    if (s.state === "ok") t = "동기화됨 · " + (s.at || "방금");
    if (s.state === "syncing") cls = "is-pending";
    if (s.state === "offline") cls = "is-off";
    if (s.state === "error") { cls = "is-err"; t = "동기화 오류: " + (s.error || "알 수 없음"); }
    $("#sync-dot").className = "acct__dot " + cls;
    // 사이드바 점: 금방 끝나는 동기화엔 색을 바꾸지 않음(1초 넘게 걸릴 때만 주황)
    const side = () => { dotTimer = 0; $("#acct-dot").className = "acct__dot " + cls; $("#acct-dot").title = t; };
    if (s.state !== "syncing") { clearTimeout(dotTimer); side(); }
    else if (!dotTimer) dotTimer = setTimeout(side, 1000);
    $("#sync-text").textContent = t;
    if (justLogged && s.state === "ok" && s.uploaded !== null && s.uploaded !== undefined) {
      justLogged = false;
      $("#login-done").textContent = s.uploaded ? "연결됐어요! 이 PC 일정 " + s.uploaded + "개를 계정에 올렸어요." : "연결됐어요! 일정을 맞췄어요.";
    }
  }
  // 파이썬 → 화면: 계정·로그인·동기화 상태
  function applyCloud(info) {
    if (!info) return;
    setAccount(info.account);
    if (window.Memo) window.Memo.setAccount(!!info.account);
    if (window.Diary) window.Diary.cloud(info);
    const lg = info.login || {};
    const err = $("#login-err");
    if (lg.state === "done" && info.account && !$("#login-step-wait").hidden) {
      justLogged = true;
      $("#login-done").textContent = "연결됐어요! 일정을 맞추는 중…";
      $("#login-done").hidden = false;
      openLogin("acct");
    } else if (lg.state === "error" && !$("#login-step-wait").hidden) {
      err.textContent = lg.error || "로그인하지 못했어요";
      err.hidden = false;
      loginStep("start");
    }
    if (!info.account && !$("#login-step-acct").hidden && !$("#login-dlg").hidden) loginStep("start");
    setSync(info.sync);
  }
  window.onCloudStatus = applyCloud;
  // 구글 캘린더 일정 가져오기 상태(파이썬 → 화면)
  let gcalInfo = null;
  function applyGcal(g) {
    if (!g) return;
    gcalInfo = g;
    const s = g.status || {};
    let t = "구글 캘린더 일정 가져오기", cls = "is-off", btn = "가져오기", busy = false;
    if (!g.configured) t = "구글 캘린더 · 이 버전에선 쓸 수 없어요";
    else if (s.state === "waiting") { t = "브라우저에서 구글 허락을 마쳐 주세요"; cls = "is-pending"; btn = "취소"; }
    else if (s.state === "importing") { t = "구글 일정 가져오는 중…"; cls = "is-pending"; busy = true; }
    else if (s.state === "done") { t = s.n ? "구글 일정 " + s.n + "개를 가져왔어요" : "새로 가져올 구글 일정이 없어요"; cls = ""; }
    else if (s.state === "error") { t = "가져오지 못했어요 · " + (s.error || "알 수 없음"); cls = "is-err"; }
    $("#gcal-dot").className = "acct__dot " + cls;
    $("#gcal-text").textContent = t;
    $("#gcal-status").title = s.state === "error" ? t : "";
    $("#gcal-btn").textContent = btn;
    $("#gcal-btn").disabled = !g.configured || busy;
  }
  window.onGcalStatus = applyGcal;
  // 다른 기기에서 바뀐 일정이 이 PC 에 들어옴 → 다시 불러와 그림
  window.onCloudChanged = () => {
    calLoaded = false; lunLoaded = false;
    if (!$("#panel-calendar").hidden) renderCal(); else loadEvents();
    if (window.Memo) window.Memo.reload();
    if (window.Diary) window.Diary.reload();
  };
  function wireLogin() {
    const call = async (name) => { const a = api(); if (!a || !a[name]) return null; try { return await a[name](); } catch (e) { return null; } };
    $("#login-btn").addEventListener("click", () => { $("#login-err").hidden = true; openLogin("start"); });
    $("#acct-btn").addEventListener("click", () => { $("#login-done").hidden = true; openLogin("acct"); });
    $("#login-close").addEventListener("click", () => {
      if (!$("#login-step-wait").hidden) call("login_cancel");
      $("#login-dlg").hidden = true;
    });
    $("#login-go").addEventListener("click", async () => {
      $("#login-err").hidden = true;
      loginStep("wait");
      if (!api()) return;   // 미리보기(브라우저)
      applyCloud(await call("login_start"));
    });
    $("#login-reopen").addEventListener("click", () => call("login_reopen"));
    $("#login-cancel").addEventListener("click", async () => { await call("login_cancel"); loginStep("start"); });
    $("#sync-now").addEventListener("click", async () => applyCloud(await call("sync_now")));
    $("#login-out").addEventListener("click", async () => {
      $("#login-dlg").hidden = true;
      const r = await call("logout");
      applyCloud(r || { account: null });
    });
    call("account_info").then(applyCloud);
    $("#gcal-btn").addEventListener("click", async () => {
      const g = gcalInfo || {};
      if ((g.status || {}).state === "waiting") return applyGcal(await call("gcal_cancel"));
      applyGcal(await call("gcal_import"));
    });
    call("gcal_info").then(applyGcal);
    // 미리보기(브라우저)에서 화면 확인용: window.__loginDemo("start" | "wait" | "done" | "acct")
    window.__loginDemo = (s) => {
      if (s === "done" || s === "acct") {
        applyCloud({ account: { name: "홍길동", email: "gildong@gmail.com" }, sync: { state: "ok", at: "14:05" } });
        $("#login-done").textContent = "연결됐어요! 이 PC 일정 12개를 계정에 올렸어요.";
        $("#login-done").hidden = s !== "done";
        openLogin("acct");
      } else openLogin(s);
    };
  }

  function wireSettings(st) {
    $("#ver-current").textContent = "v" + ((st && st.version) || "1.0");
    $("#upd-auto").checked = !st || st.update_auto !== false;
    $("#gear").addEventListener("click", openSettings);
    wireLogin();
    // 사이드바 접기·펼치기(이 컴퓨터에 기억). 내용 폭이 바뀌니 캘린더는 다 줄어든 뒤 다시 그림
    const sideMin = (on, anim) => {
      const root = document.documentElement;
      if (!anim) root.classList.add("no-anim");
      root.classList.toggle("is-side-min", on);
      const t = on ? "사이드바 펼치기" : "사이드바 접기";
      $("#side-tog").title = t; $("#side-tog").setAttribute("aria-label", t);
      if (!anim) requestAnimationFrame(() => requestAnimationFrame(() => root.classList.remove("no-anim")));
      try { localStorage.setItem("otalarm.sideMin", on ? "1" : ""); } catch (e) { /* 무시 */ }
    };
    // 사이드바 접기: 일단 꺼 둠(늘 펼친 상태, 접기 버튼 숨김). 다시 켜려면 true
    const SIDE_MIN_ENABLED = false;
    let sideMinOn = false;
    if (SIDE_MIN_ENABLED) { try { sideMinOn = localStorage.getItem("otalarm.sideMin") === "1"; } catch (e) { sideMinOn = false; } }
    else $("#side-tog").hidden = true;
    sideMin(sideMinOn, false);
    // 접힌 상태에서는 > 버튼으로 펼침
    $("#side-open").addEventListener("click", () => { if (sideMinOn) $("#side-tog").click(); });
    $("#side-tog").addEventListener("click", () => {
      sideMinOn = !sideMinOn;
      closePop(); closeLun();
      sideMin(sideMinOn, true);
      setTimeout(() => { if (!$("#panel-calendar").hidden) renderCal(); }, 320);
    });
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
  const PREVIEW_HOL = { "2026-12-25": "성탄절", "2027-01-01": "신정", "2027-02-06": "설날 연휴",
    "2027-02-07": "설날", "2027-02-08": "설날 연휴", "2027-02-09": "대체공휴일" };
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
    await loadLunar();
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

  // ---------- 음력 일정 ----------
  // 음력은 브라우저 내장 한국 음력(dangi) 달력으로 계산. [{ id, title, color, lm, ld, yearly, ly }]
  let lunEvents = [], lunLoaded = false;
  const LUN_F = (() => { try { return new Intl.DateTimeFormat("ko-KR-u-ca-dangi", { year: "numeric", month: "numeric", day: "numeric" }); } catch (e) { return null; } })();
  const lunCache = {};
  // 양력 날짜 키 → 음력 { y, m, leap(윤달), d }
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
  // 그 양력 날이 음력 일정 날인지(윤달은 빼고, 30일이 없는 달은 29일에)
  function lunHits(ev, key) {
    const L = lunarOf(key);
    if (!L || L.leap || L.m !== +ev.lm) return false;
    if (!ev.yearly && L.y !== +ev.ly) return false;
    if (L.d === +ev.ld) return true;
    return +ev.ld === 30 && L.d === 29 && lunarOf(addDays(key, 1)).d === 1;
  }
  // 음력 y년 m월 d일 → 양력 날짜 키(없으면 null)
  function lunSolar(y, m, d) {
    let k = d2k(new Date(y, m - 1, 1));
    for (let i = 0; i < 90; i++, k = addDays(k, 1)) if (lunHits({ lm: m, ld: d, ly: y }, k)) return k;
    return null;
  }
  // 오늘부터 처음 오는 그 음력 날(양력 키 + 음력 해)
  function lunNext(m, d) {
    const t = d2k(new Date()), L = lunarOf(t);
    const y0 = L ? L.y : new Date().getFullYear();
    for (let y = y0 - 1; y <= y0 + 2; y++) { const k = lunSolar(y, m, d); if (k && k >= t) return { key: k, y }; }
    return null;
  }
  async function loadLunar() {
    if (lunLoaded) return;
    lunLoaded = true;
    let r = null;
    if (preview || !api() || !api().lunar_load) {
      try { r = JSON.parse(localStorage.getItem("otalarm.lunar") || "[]"); } catch (e) { r = []; }
    } else {
      try { r = await api().lunar_load(); } catch (e) { r = []; }
    }
    lunEvents = Array.isArray(r) ? r : [];
  }
  async function saveLunar() {
    if (preview || !api() || !api().lunar_save) {
      try { localStorage.setItem("otalarm.lunar", JSON.stringify(lunEvents)); } catch (e) { /* 무시 */ }
      return true;
    }
    try { return !!(await api().lunar_save(lunEvents)); } catch (e) { return false; }
  }

  // 일정을 만든 때(id 앞 8자리 = 만든 시각). 알 수 없으면 0(맨 앞)
  function made(ev) {
    const id = String(ev.id || "");
    return /^[0-9a-z]{12}$/.test(id) ? parseInt(id.slice(0, 8), 36) : 0;
  }
  const newId = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
  // 날짜 키 "YYYY-MM-DD" ↔ Date, 며칠 더하기·차이
  const k2d = (k) => { const [a, b, c] = k.split("-").map(Number); return new Date(a, b - 1, c); };
  const d2k = (d) => ymd(d.getFullYear(), d.getMonth(), d.getDate());
  const addDays = (k, n) => { const d = k2d(k); d.setDate(d.getDate() + n); return d2k(d); };
  const diffDays = (a, b) => Math.round((k2d(b) - k2d(a)) / 86400000);   // b - a (일)
  // 기간 일정 길이(일). 끝날이 없으면 1
  const spanLen = (base, ev) => (ev.end && ev.end > base ? Math.min(366, diffDays(base, ev.end) + 1) : 1);
  // 반복 규칙상 s 날에 시작하는지(s >= 시작일)
  function startsOn(base, ev, s) {
    const r = ev.repeat || "";
    if (!r) return s === base;
    const sd = k2d(s), bd = k2d(base);
    if (r === "weekly") return (ev.days && ev.days.length ? ev.days : [bd.getDay()]).includes(sd.getDay());
    if (r === "monthly") return sd.getDate() === bd.getDate();
    if (r === "yearly") return sd.getDate() === bd.getDate() && sd.getMonth() === bd.getMonth();
    return false;
  }
  // 그날(key)이 걸리는 회차의 시작일(없으면 null)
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
  // 그날 보이는 일정(기간·반복 포함) [{ base: 원래 날짜, ev, start, end: 이번 회차 시작·끝 }]
  // — 하루 종일 먼저(먼저 넣은 게 위), 그다음 시간순
  function occ(key) {
    const out = [];
    Object.keys(calEvents).forEach((b) => {
      if (b > key) return;
      calEvents[b].forEach((ev) => {
        const s = occStart(b, ev, key);
        if (s) out.push({ base: b, ev, start: s, end: addDays(s, spanLen(b, ev) - 1) });
      });
    });
    lunEvents.forEach((ev) => { if (lunHits(ev, key)) out.push({ base: "lunar", ev, start: key, end: key }); });
    // 할 일(캘린더 표시를 켠 것) — todo.js
    if (window.Todo) window.Todo.occ(key).forEach((o) => out.push(o));
    return out.sort((a, b) => (a.ev.time || "").localeCompare(b.ev.time || "") || made(a.ev) - made(b.ev));
  }
  const ICO_BELL = '<svg class="ev-ico" viewBox="0 0 24 24"><path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9" /><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" /></svg>';
  const ESC_MAP = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" };
  function chipHtml(ev) {
    const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ESC_MAP[c]);
    // 칸에는 제목만(시간 있는 일정은 앞에 작은 점: is-timed). 시간·알림·반복은 입력창 목록에서
    // 할 일: 앞에 작은 체크 상자(완료면 체크)
    return (ev.todo ? '<i class="cal__ck"></i>' : "") + esc(ev.title);
  }

  // 칸 위에 일정·기간 막대·휴일 이름·'+N'을 줄(lane) 단위로 얹음(막대가 여러 칸에 이어지도록)
  // 줄 높이 24 = 꼬리표 21 + 간격 3. 첫 줄은 칸 윗선에서 33(여백 4 + 날짜 26 + 간격 3)
  const LANE = 24, LANE_TOP = 33, PAD = 3;   // PAD: 칸 옆선과 막대 사이(막대끼리 위아래 간격과 같음)
  let calOrder = {};   // 날짜 → 그 칸에 위에서부터 보이는 일정 순서
  async function renderCal() {
    await loadEvents();
    const y = calY, m = calM;
    $("#cal-month").textContent = (m + 1) + "월";
    $("#cal-year").textContent = y;
    const hol = await loadHol(y, m);
    const first = new Date(y, m, 1).getDay();
    const today = new Date();
    const grid = $("#cal-grid"), layer = $("#cal-layer");
    // 6번째 줄이 전부 다음 달이면 5줄만(그만큼 칸이 커짐)
    const ROWS = first + new Date(y, m + 1, 0).getDate() > 35 ? 6 : 5;
    grid.style.gridTemplateRows = `repeat(${ROWS}, minmax(0, 1fr))`;
    // 칸 높이에 들어가는 만큼 일정 표시(창이 커지면 더 많이)
    const cellH = (grid.clientHeight - (ROWS - 1) * (parseFloat(getComputedStyle(grid).rowGap) || 0)) / ROWS;
    const avail0 = cellH > 0 ? cellH - LANE_TOP : 44;
    grid.textContent = "";
    layer.textContent = "";
    const days = [];
    calOrder = {};
    for (let i = 0; i < ROWS * 7; i++) {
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
      const holName = inMonth && hol[d.getDate()] ? hol[d.getDate()].split(";")[0] : "";
      if (holName) cell.classList.add("is-hol");
      cell.addEventListener("mousedown", (x) => startRange(x, key, inMonth));
      cell.addEventListener("click", () => {
        if (picking) { if (cell.classList.contains("is-pickable")) endPick(key); return; }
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
      days.push({ key, inMonth, cell, holName, list: occ(key) });
    }
    // 일정 층을 칸 격자와 같은 자리·크기로 맞추고, 위치는 격자 대비 %로(창 크기를 바꾸는 동안 칸과 함께 움직이게)
    const calEl = $(".cal");
    const sup = $("#cal-sup");   // 슈퍼 일정: 칸을 합쳐 흐르는 색으로 채우는 층
    sup.textContent = "";
    sup.style.setProperty("--d", -(performance.now() % 2800) + "ms");   // 다시 그려도 흐르던 자리에서 이어지게
    [layer, $("#cal-flow"), sup].forEach((el) => {
      el.style.top = grid.offsetTop + "px";
      el.style.left = grid.offsetLeft + "px";
      el.style.right = (calEl.clientWidth - grid.offsetLeft - grid.offsetWidth) + "px";
      el.style.bottom = (calEl.clientHeight - grid.offsetTop - grid.offsetHeight) + "px";
    });
    const gs = getComputedStyle(grid);
    const GX = parseFloat(gs.columnGap) || 0, GY = parseFloat(gs.rowGap) || 0;
    const colX = (c) => `(100% - ${6 * GX}px) * ${c / 7} + ${c * GX}px`;
    // r줄 c0~c1칸, lane번째 줄. padL·padR = 칸 안쪽 여백(이어지는 쪽은 0)
    const put = (el, r, c0, c1, lane, padL, padR) => {
      el.style.left = `calc(${colX(c0)} + ${padL}px)`;
      el.style.width = `calc((100% - ${6 * GX}px) * ${(c1 - c0 + 1) / 7} + ${(c1 - c0) * GX - padL - padR}px)`;
      el.style.top = `calc((100% - ${(ROWS - 1) * GY}px) * ${r / ROWS} + ${r * GY + LANE_TOP + lane * LANE}px)`;
      layer.appendChild(el);
    };
    for (let r = 0; r < ROWS; r++) {
      // 1) 이 주(7칸)의 일정 조각: 같은 회차는 이어진 한 조각(c0~c1)
      const segs = [], byId = {};
      for (let c = 0; c < 7; c++) {
        days[r * 7 + c].list.forEach((o) => {
          const sid = o.base + "|" + o.ev.id + "|" + o.start;
          if (byId[sid]) byId[sid].c1 = c;
          else { byId[sid] = { o, c0: c, c1: c }; segs.push(byId[sid]); }
        });
      }
      // 2) 줄 배정: 휴일 이름은 그 칸 첫 줄, 기간 막대(긴 것 먼저) → 하루 일정(하루 종일 먼저, 먼저 넣은 순·시간순)
      const used = Array.from({ length: 7 }, () => new Set());
      for (let c = 0; c < 7; c++) if (days[r * 7 + c].holName) used[c].add(0);
      const multi = segs.filter((s) => s.o.start !== s.o.end);
      const single = segs.filter((s) => s.o.start === s.o.end);
      multi.sort((a, b) => a.c0 - b.c0 || (b.c1 - b.c0) - (a.c1 - a.c0) || made(a.o.ev) - made(b.o.ev));
      [...multi, ...single].forEach((s) => {
        let lane = 0;
        const free = (l) => { for (let c = s.c0; c <= s.c1; c++) if (used[c].has(l)) return false; return true; };
        while (!free(lane)) lane++;
        s.lane = lane;
        for (let c = s.c0; c <= s.c1; c++) used[c].add(lane);
      });
      // 입력창 일정 목록도 칸에 보이는 순서(줄 순서) 그대로
      for (let c = 0; c < 7; c++) {
        calOrder[days[r * 7 + c].key] = segs.filter((s) => s.c0 <= c && c <= s.c1).sort((a, b) => a.lane - b.lane)
          .map((s) => s.o.base + "|" + s.o.ev.id + "|" + s.o.start);
      }
      // 3) 칸마다 보이는 줄 수: 다 들어가면 다, 넘치면 들어가는 만큼 + 마지막 줄 '+N'
      const limit = used.map((u) => {
        const need = u.size ? Math.max(...u) + 1 : 0;
        return need * LANE <= avail0 ? need : Math.max(0, Math.floor((avail0 - 18) / LANE));
      });
      // 4) 휴일 이름
      for (let c = 0; c < 7; c++) {
        const dd = days[r * 7 + c];
        if (!dd.holName || limit[c] < 1) continue;
        const h = document.createElement("span");
        h.className = "cal__hol";
        h.textContent = dd.holName;
        put(h, r, c, c, 0, PAD, PAD);
      }
      // 4-1) 슈퍼 일정: 그 날들의 칸을 합쳐 흐르는 색으로 채움(같은 날 겹치면 먼저 시작한 일정이 채움)
      const filled = new Set();
      segs.filter((s) => s.o.ev.color === "super").sort((a, b) => (a.o.start < b.o.start ? -1 : a.o.start > b.o.start ? 1 : 0)).forEach((s) => {
        let from = 0, last = -2;   // 색이 시작된 칸 · 방금 채운 칸(달 경계에서 나뉘어도 색은 이어지게)
        for (let c = s.c0; c <= s.c1; c++) {
          if (filled.has(c)) continue;
          const inM = days[r * 7 + c].inMonth, own = (k) => k <= s.c1 && !filled.has(k);
          const joinL = last === c - 1;
          let e = c;
          while (own(e + 1) && days[r * 7 + e + 1].inMonth === inM) e++;
          const joinR = own(e + 1);
          if (!joinL) from = c;
          const el = document.createElement("div");
          if (!inM) el.className = "is-out";
          const L = joinL || (c === s.c0 && days[r * 7 + c].key > s.o.start), R = joinR || (e === s.c1 && days[r * 7 + e].key < s.o.end);
          el.style.left = `calc(${colX(c)} - ${joinL ? GX : 0}px)`;
          el.style.width = `calc((100% - ${6 * GX}px) * ${(e - c + 1) / 7} + ${(e - c + (joinL ? 1 : 0)) * GX}px)`;
          el.style.top = `calc((100% - ${(ROWS - 1) * GY}px) * ${r / ROWS} + ${r * GY}px)`;
          el.style.height = `calc((100% - ${(ROWS - 1) * GY}px) / ${ROWS})`;
          el.style.borderRadius = [L, R, R, L].map((x) => (x ? "0" : "10px")).join(" ");
          if (joinL) el.style.setProperty("--o", -((c - from) * ((sup.clientWidth - 6 * GX) / 7 + GX) - GX) + "px");
          for (let k = c; k <= e; k++) filled.add(k);
          sup.appendChild(el);
          c = last = e;
        }
      });
      // 5) 일정·막대: 보이는 칸이 이어진 만큼씩 그림(주가 바뀌거나 가려진 칸에서 끊김 → 그쪽 모서리는 각지게)
      segs.forEach((s) => {
        let c = s.c0;
        while (c <= s.c1) {
          if (s.lane >= limit[c]) { c++; continue; }
          let e = c;
          const inM = days[r * 7 + c].inMonth;   // 이번 달 칸 / 전달·다음 달 칸은 따로 그림(바깥 칸은 흐리게)
          while (e + 1 <= s.c1 && s.lane < limit[e + 1] && days[r * 7 + e + 1].inMonth === inM) e++;
          const kA = days[r * 7 + c].key, kB = days[r * 7 + e].key;
          const contL = kA > s.o.start, contR = kB < s.o.end;
          const ev = s.o.ev, base = s.o.base;
          const el = document.createElement("span");
          el.className = "cal__ev cal-c" + (ev.color ? " cal-c--" + ev.color : "") + (ev.time ? " is-timed" : "") +
            (s.o.start !== s.o.end ? " is-bar" : "") + (contL ? " is-cl" : "") + (contR ? " is-cr" : "") + (base === "lunar" ? " is-lunar" : "") + (inM ? "" : " is-out") +
            (base === "todo" ? " is-todo" + (ev.done ? " is-done" : "") : "");
          // 같은 줄에 이번 달 부분이 보이면 바깥 달 부분은 제목 없이 막대만
          const hasIn = !inM && days.slice(r * 7 + s.c0, r * 7 + s.c1 + 1).some((d, i) => d.inMonth && s.lane < limit[s.c0 + i]);
          el.innerHTML = hasIn ? "&nbsp;" : chipHtml(ev);
          if (hasIn) el.classList.add("is-bare");   // 제목 없는 막대엔 시간 점·'음'도 없이
          el.title = (ev.time ? ev.time + (ev.etime ? "~" + ev.etime : "") + " " : "") + ev.title + (ev.memo ? "\n" + ev.memo : "");   // 마우스를 올리면 메모도
          if (base !== "lunar" && base !== "todo") el.addEventListener("mousedown", (x) => startDrag(x, el, base, ev, s.o.start));
          else el.addEventListener("mousedown", (x) => x.stopPropagation());   // 음력 일정·할 일은 끌어서 옮기지 않음
          // 일정을 누르면 그 일정 수정(전월·다음월 칸은 칸 클릭처럼 달만 이동). 같은 일정을 다시 누르면 닫힘
          el.addEventListener("click", (x) => {
            x.stopPropagation();
            if (dragJustEnded) return;
            const cell = cellAt(x.clientX, x.clientY);
            const ck = cell ? cell.dataset.key : kA;
            if (cell && cell.classList.contains("is-out")) { cell.click(); return; }
            if (base === "lunar") { openLun(ev.id); return; }   // 음력 일정 → 음력 일정 창에서 수정
            if (base === "todo") { closePop(); $('.navitem[data-tab="todo"]').click(); window.Todo.openItem(ev.tid); return; }   // 할 일 → 할 일 탭에서 펼침
            if (!$("#calpop").hidden && pop.id === ev.id && pop.key === ck) { closePop(); return; }
            calSel = ck;
            openPop(ck, ev.id, base);
          });
          // 달 경계에서 나뉜 곳: 이번 달 부분이 칸 사이 틈 + 바깥 칸 앞쪽 FADE px까지 덮고, 그 구간에서 흐린 색으로 그라데이션
          // (바깥 달 부분은 그만큼 짧게 → 겹치지 않음)
          const FADE = 28;
          const nbL = c > s.c0 && s.lane < limit[c - 1], nbR = e < s.c1 && s.lane < limit[e + 1];
          const fl = nbL ? (inM ? -(GX + FADE) : FADE) : null, fr = nbR ? (inM ? -(GX + FADE) : FADE) : null;
          if (inM && (nbL || nbR)) {
            const W = GX + FADE;
            const m = `linear-gradient(to right, ${nbL ? `rgba(0,0,0,.45) 0, #000 ${W}px` : "#000 0"}, ${nbR ? `#000 calc(100% - ${W}px), rgba(0,0,0,.45) 100%` : "#000 100%"})`;
            el.style.webkitMaskImage = el.style.maskImage = m;
            if (nbL) el.style.paddingLeft = (6 + W) + "px";    // 제목은 이번 달 칸에서 시작(흐린 쪽 말고)
            if (nbR) el.style.paddingRight = (6 + W) + "px";
          }
          const pl = fl !== null ? fl : contL ? 0 : PAD, pr = fr !== null ? fr : contR ? 0 : PAD;
          // 나뉜 막대의 그라데이션은 그 주의 막대 전체에 걸쳐 한 번만(나뉜 곳에서 색이 다시 시작하지 않게)
          const col = (layer.clientWidth - 6 * GX) / 7;
          if ((nbL || nbR) && col > 0) {
            const at = (i, pad) => i * (col + GX) + pad, to = (i, pad) => i * (col + GX) + col - pad;
            const f0 = at(s.c0, s.o.start < days[r * 7 + s.c0].key ? 0 : PAD), full = to(s.c1, s.o.end > days[r * 7 + s.c1].key ? 0 : PAD) - f0;
            const x0 = at(c, pl), own = to(e, pr) - x0;
            el.style.backgroundSize = full / own * 100 + "% 100%";
            el.style.backgroundPosition = (x0 - f0) / (full - own) * 100 + "% 0";
          }
          for (let k = c; k <= e; k++) if (filled.has(k)) el.classList.add("on-sup");
          put(el, r, c, e, s.lane, pl, pr);
          c = e + 1;
        }
      });
      // 6) '+N': 그 칸에서 가려진 일정 수
      for (let c = 0; c < 7; c++) {
        const hidden = segs.filter((s) => s.c0 <= c && c <= s.c1 && s.lane >= limit[c]).length;
        if (!hidden) continue;
        const mo = document.createElement("span");
        mo.className = "cal__more" + (days[r * 7 + c].inMonth ? "" : " is-out");
        mo.textContent = "+" + hidden;
        put(mo, r, c, c, limit[c], PAD, PAD);
      }
    }
    // 창 크기가 바뀌어 다시 그렸으면 열린 입력창의 칸 테두리·위치도 다시
    if (!$("#calpop").hidden && pop.key) markSel(); else markRange(null);
    if (picking) {
      pickTo = null;
      markPickable();
      const s = grid.querySelector('.cal__cell[data-key="' + pop.from + '"]');
      if (s) s.classList.add("is-sel");
    }
  }

  // ----- 검색(search.js): 모든 일정(음력 포함)을 앞으로 올 것 먼저(가까운 순), 지난 것은 뒤에(최근 순) -----
  function calAll() {
    const t0 = d2k(new Date()), out = [];
    // 반복 일정이 다음에 오는 날(오늘 진행 중이면 오늘). 2월 29일도 있어 넉넉히 8년
    const next = (base, ev) => {
      if (!ev.repeat) return t0 > base && occStart(base, ev, t0) ? t0 : base;
      if (occStart(base, ev, t0)) return t0;
      for (let i = 0, k = t0 > base ? t0 : base; i < 2930; i++, k = addDays(k, 1)) if (startsOn(base, ev, k)) return k;
      return base;
    };
    const when = (key, ev) => {
      const n = diffDays(t0, key), y = +key.slice(0, 4);
      return (n === 0 ? "오늘" : n === 1 ? "내일" : (y === new Date().getFullYear() ? "" : y + "년 ") + longDate(key)) + (ev.time ? " " + ev.time : "");
    };
    const add = (base, ev, find) => {
      let key = null;                    // 날짜는 찾은 것만 셈(음력·반복은 계산이 있음)
      const at = () => key || (key = find() || t0);
      out.push({ id: ev.id, base, ev, at, title: ev.title, text: ev.memo || "", right: () => when(at(), ev) });
    };
    Object.keys(calEvents).forEach((b) => calEvents[b].forEach((ev) => add(b, ev, () => next(b, ev))));
    lunEvents.forEach((ev) => add("lunar", ev, () => { const r = ev.yearly ? lunNext(+ev.lm, +ev.ld) : null; return r ? r.key : ev.yearly ? null : lunSolar(+ev.ly, +ev.lm, +ev.ld); }));
    return out;
  }
  const calSort = (list) => {
    const t0 = d2k(new Date());
    return list.sort((a, b) => {
      const x = a.at(), y = b.at(), px = x < t0, py = y < t0;
      return px - py || (px ? y.localeCompare(x) : x.localeCompare(y)) || (a.ev.time || "").localeCompare(b.ev.time || "");
    });
  };
  async function calOpen(x) {
    const key = x.at();
    closePop(); closeLun();
    calY = +key.slice(0, 4); calM = +key.slice(5, 7) - 1; calSel = key;
    goTab("calendar");
    await renderCal();
    if (x.base === "lunar") openLun(x.id); else openPop(key, x.id, x.base);
  }
  const goTab = (t) => $('.navitem[data-tab="' + t + '"]').click();
  function wireFind() {
    window.Find.init({
      ready: loadEvents,
      groups: [
        { name: "일정", all: calAll, sort: calSort, open: calOpen },
        { name: "할 일", all: () => window.Todo.all(), open: (x) => { goTab("todo"); window.Todo.openItem(x.id); } },
        { name: "메모", all: () => window.Memo.all(), open: (x) => { goTab("memo"); window.Memo.openItem(x.id); } },
      ],
      files: (q) => { goTab("files"); window.Files.find(q); },
    });
  }

  // ----- 일정 끌어서 다른 날로 옮기기(Ctrl 누르고 놓으면 복사) -----
  // (브라우저 기본 끌기 대신 마우스로 직접: 4px 이상 움직이면 시작, 놓은 칸으로 이동)
  let drag = null, dragJustEnded = false;
  function startDrag(x, el, base, ev, start) {
    if (x.button !== 0) return;
    x.preventDefault();
    x.stopPropagation();   // 칸 끌어서 기간 선택과 겹치지 않게
    const c = cellAt(x.clientX, x.clientY);
    drag = { el, base, ev, from: c ? c.dataset.key : start, x0: x.clientX, y0: x.clientY, on: false, ghost: null, over: null };
  }
  // 그 자리의 칸(일정 꼬리표가 위에 얹혀 있어도 아래 칸을 찾음)
  function cellAt(x, y) {
    for (const t of document.elementsFromPoint(x, y)) { const c = t.closest && t.closest(".cal__cell"); if (c) return c; }
    return null;
  }
  const setCopy = (on) => { if (drag && drag.ghost) drag.ghost.classList.toggle("is-copy", !!on); };
  document.addEventListener("keydown", (e) => { if (e.key === "Control") setCopy(true); });
  document.addEventListener("keyup", (e) => { if (e.key === "Control") setCopy(false); });
  document.addEventListener("mousemove", (x) => {
    if (!drag) return;
    if (!drag.on) {
      if (Math.abs(x.clientX - drag.x0) + Math.abs(x.clientY - drag.y0) < 4) return;
      drag.on = true;
      closePop();
      const g = document.createElement("div");
      g.className = "cal__ghost cal-c" + (drag.ev.color ? " cal-c--" + drag.ev.color : "") + (drag.ev.time ? " is-timed" : "");
      g.innerHTML = chipHtml(drag.ev) + '<span class="cal__ghost-tag">Ctrl 복사</span>';
      document.body.appendChild(g);
      drag.ghost = g;
      document.body.classList.add("is-caldrag");
    }
    setCopy(x.ctrlKey);
    drag.el.classList.toggle("is-dragging", !x.ctrlKey);   // 복사면 원래 것은 그대로
    drag.ghost.style.left = (x.clientX + 10) + "px";
    drag.ghost.style.top = (x.clientY - 10) + "px";
    const c = cellAt(x.clientX, x.clientY);
    if (c !== drag.over) {
      if (drag.over) drag.over.classList.remove("is-drop");
      drag.over = c;
      if (c && c.dataset.key !== drag.from) c.classList.add("is-drop");
    }
  });
  document.addEventListener("mouseup", async (x) => {
    if (range) { endRange(); return; }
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
    d.el.classList.remove("is-dragging");
    if (!to || to === d.from) return;
    const delta = diffDays(d.from, to);
    if (x.ctrlKey) {
      // 복사: 놓은 날에 같은 일정 하나(반복은 빼고, 기간 일정은 같은 길이로)
      const s = occStart(d.base, d.ev, d.from) || d.base, L = spanLen(d.base, d.ev);
      const ns = addDays(s, delta);
      const cp = Object.assign({}, d.ev, { id: newId(), repeat: "", days: [], end: L > 1 ? addDays(ns, L - 1) : "" });
      (calEvents[ns] = calEvents[ns] || []).push(cp);
    } else {
      // 옮기기: 일정 전체(기간·반복 포함)를 끈 날수만큼 밀기
      const nb = addDays(d.base, delta);
      calEvents[d.base] = (calEvents[d.base] || []).filter((e) => e.id !== d.ev.id);
      if (d.ev.end) d.ev.end = addDays(d.ev.end, delta);
      if (d.ev.repeat === "weekly" && d.ev.days && d.ev.days.length) d.ev.days = d.ev.days.map((w) => (((w + delta) % 7) + 7) % 7).sort();
      (calEvents[nb] = calEvents[nb] || []).push(d.ev);
    }
    calSel = to;
    await saveEvents();
    renderCal();
  });

  // ----- 칸을 누르고 끌어서 여러 날 선택 → 놓으면 기간이 채워진 입력창 -----
  let range = null;
  function startRange(x, key, inMonth) {
    if (x.button !== 0 || !inMonth || picking) return;
    x.preventDefault();   // 끄는 동안 글자 선택 안 되게
    range = { k0: key, k1: key, on: false };
  }
  function markRange(a, b) {
    const lo = a < b ? a : b, hi = a < b ? b : a, cells = Array.from($$(".cal__cell"));
    const on = cells.map((c) => !!a && c.dataset.key >= lo && c.dataset.key <= hi);
    cells.forEach((c, i) => c.classList.toggle("is-range", on[i]));
    drawFlow(cells, on.includes(true) ? a : null, b);
  }
  // 고른 칸들을 잇는 흐르는 띠: 여러 주에 걸쳐도 하나로 이어진 끈. 누른 칸(from)은 처음부터 꽉 차 있고, 다른 쪽 끝(at)만 커서가 있는 칸(to)으로 미끄러짐.
  // 자리는 날짜 번호(소수 = 칸 사이)로 세어, 줄을 넘을 때도 한 주를 다 지난 뒤 다음 주로 넘어감
  const flow = { from: null, to: 0, at: 0, day0: 0, rows: 0, raf: 0, t: 0 };
  const dayNo = (k) => { const a = k.split("-"); return Math.round(Date.UTC(+a[0], +a[1] - 1, +a[2]) / 864e5); };
  function drawFlow(cells, a, b) {
    const box = $("#cal-flow"), on = a !== null;
    box.classList.toggle("is-on", on);
    if (!on) {
      cancelAnimationFrame(flow.raf);
      flow.raf = 0; flow.from = null;
      Array.from(box.children).forEach((el) => el.classList.remove("is-on"));
      return;
    }
    let from = dayNo(a), to = dayNo(b);
    if (flow.from === to && flow.to === from) [from, to] = [to, from];   // 같은 기간을 앞뒤만 바꿔 부름(거꾸로 끌다 놓을 때): 움직이던 대로 둠
    flow.day0 = dayNo(cells[0].dataset.key);
    flow.rows = cells.length / 7;
    if (flow.from !== from) flow.at = Math.max(from, Math.min(to, flow.day0));   // 새로 시작: 누른 칸부터(앞 달에서 시작했으면 달력 첫 칸부터)
    flow.from = from; flow.to = to;
    while (box.children.length < flow.rows) box.appendChild(document.createElement("div"));
    const grid = $("#cal-grid"), GY = parseFloat(getComputedStyle(grid).rowGap) || 0, R = flow.rows;
    Array.from(box.children).forEach((el, r) => {
      el.style.top = `calc((100% - ${(R - 1) * GY}px) * ${r / R} + ${r * GY}px)`;
      el.style.height = `calc((100% - ${(R - 1) * GY}px) / ${R})`;
      el.style.setProperty("--o", -r * grid.clientWidth + "px");
    });
    if (document.documentElement.classList.contains("no-anim") || matchMedia("(prefers-reduced-motion: reduce)").matches) flow.at = to;
    cutFlow();
    if (!flow.raf && flow.at !== flow.to) { flow.t = performance.now(); flow.raf = requestAnimationFrame(slideFlow); }
  }
  function slideFlow(t) {
    const d = flow.to - flow.at;
    flow.at += d * (1 - Math.exp(-Math.max(0, t - flow.t) / 42));   // 커서를 바로 뒤쫓되 툭툭 끊기지 않게
    flow.t = t;
    if (Math.abs(flow.to - flow.at) < 0.01) flow.at = flow.to;
    cutFlow();
    flow.raf = flow.at === flow.to ? 0 : requestAnimationFrame(slideFlow);
  }
  /** 띠를 지금 자리만큼 줄마다 잘라 보여 줌 */
  function cutFlow() {
    const GX = parseFloat(getComputedStyle($("#cal-grid")).columnGap) || 0;
    const x = (c) => `(100% - ${6 * GX}px) * ${(c / 7).toFixed(5)} + ${(c * GX).toFixed(2)}px`;   // 왼쪽에서 c번째 칸 자리(창 크기를 바꾸는 동안에도 칸과 함께 움직이게 %로)
    const lo = Math.min(flow.from, flow.at) - flow.day0, hi = Math.max(flow.from, flow.at) + 1 - flow.day0;
    Array.from($("#cal-flow").children).forEach((el, r) => {
      const a = lo - r * 7, b = hi - r * 7, c0 = Math.max(0, a), c1 = Math.min(7, b);
      const show = r < flow.rows && c1 - c0 > 0.05;
      el.classList.toggle("is-on", show);
      if (!show) return;
      const rl = a >= 0 ? 11 : 0, rr = b <= 7 ? 11 : 0;   // 시작·끝만 둥글게(칸 10 + 위아래로 넓힌 1)
      // 위아래는 1px 넓게 자름: 칸 높이가 소수일 때 clip-path 가 가장자리를 흐리게 만들어 턱이 비침(칸 높이대로 자르는 건 overflow)
      el.style.clipPath = `inset(-1px calc(${x(7 - c1)}) -1px calc(${x(c0)}) round ${rl}px ${rr}px ${rr}px ${rl}px)`;
    });
  }
  document.addEventListener("mousemove", (x) => {
    if (!range) return;
    const c = cellAt(x.clientX, x.clientY);
    if (!c || c.dataset.key === range.k1) return;
    range.k1 = c.dataset.key;
    if (!range.on && range.k1 !== range.k0) { range.on = true; closePop(); }
    if (range.on) markRange(range.k0, range.k1);
  });
  function endRange() {
    const r = range;
    range = null;
    if (!r.on) return;                       // 한 칸만 → 칸 클릭으로 처리
    dragJustEnded = true;
    setTimeout(() => { dragJustEnded = false; }, 0);
    const lo = r.k0 < r.k1 ? r.k0 : r.k1, hi = r.k0 < r.k1 ? r.k1 : r.k0;
    if (lo === hi) { markRange(null); return; }
    calSel = lo;
    openPop(lo, null, null, { from: lo, to: hi, anchor: r.k1 });
  }

  // ----- 일정 입력창 -----
  // from·to: 기간(끝날 없으면 ""), rep: ""|weekly|monthly|yearly, days: 매주 요일(0=일), open: 다중 설정 펼침
  // hl: 칸 끌어서 고른 기간(테두리 표시), anchor: 입력창을 붙일 칸
  const POP0 = { key: null, id: null, base: null, color: "", from: null, to: "", rep: "", days: [], open: false, hl: null, anchor: null };
  let pop = Object.assign({}, POP0);
  function setPopColor(c) {
    pop.color = c || "";
    $$("#calpop-colors .calpop__color").forEach((b) => b.classList.toggle("is-on", (b.dataset.color || "") === pop.color));
  }
  function syncWhen() {
    // 하루 종일이면 시간 칩·알림은 흐리게(시간 칩을 누르면 하루 종일이 꺼짐)
    const all = $("#calpop-allday").checked;
    $("#calpop").classList.toggle("is-allday", all);
    $("#calpop-before").disabled = all;
  }
  // 다중 설정: 오른쪽 칸에 현재 반복, 펼치면 반복 고르기(기간은 위 '기간 설정' 줄)
  const md = (k) => { const d = k2d(k); return (d.getMonth() + 1) + "/" + d.getDate(); };
  const longDate = (k) => { const d = k2d(k); return (d.getMonth() + 1) + "월 " + d.getDate() + "일 (" + DAYS[d.getDay()] + ")"; };
  const DOW_ORDER = [1, 2, 3, 4, 5, 6, 0];   // 월 … 일 순서로 표시
  function syncMulti() {
    // 기간을 정하면 반복은 자동으로 '반복 안 함'(매주·매월·매년은 못 누름)
    if (pop.to) { pop.rep = ""; pop.days = []; }
    // 오른쪽 상태 칸: 매주 / 매월 / 매년 / 반복 안 함
    $("#calpop-rep").value = pop.rep;
    $("#calpop-from-t").textContent = longDate(pop.from || pop.key);
    $("#calpop-to-t").textContent = longDate(pop.to || pop.from || pop.key);
    $("#calpop-to-b").classList.toggle("is-ph", !pop.to);
    $("#calpop-to-x").hidden = !pop.to;
    $("#calpop-span").classList.toggle("is-filled", !!pop.to);
    $("#calpop-multi").classList.toggle("is-filled", !!pop.rep);
    $$("#calpop-rep option").forEach((o) => { o.disabled = !!pop.to && o.value !== ""; });   // 기간 일정은 반복 없음
    $("#calpop-days-fold").classList.toggle("is-open", pop.rep === "weekly");
    const ds = pop.days.length ? pop.days : [k2d(pop.from).getDay()];
    $$("#calpop-days button").forEach((b) => b.classList.toggle("is-on", ds.includes(+b.dataset.d)));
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

  // 누른 칸 테두리(칸을 끌어서 고른 기간이면 그 칸들 모두)
  function markSel() {
    $$(".cal__cell.is-sel").forEach((c) => c.classList.remove("is-sel"));
    if (pop.hl) { markRange(pop.hl[0], pop.hl[1]); return; }
    markRange(null);
    const c = $('.cal__cell[data-key="' + pop.key + '"]');
    if (c) c.classList.add("is-sel");
  }
  // 창 위쪽 그날 일정 카드(휴대폰 앱 카드와 같은 모양) — 누르면 아래 칸에서 고침, 마우스를 올리면 휴지통(바로 삭제)
  const ampm = (t) => { const [h, m] = t.split(":").map(Number); return (h < 12 ? "오전 " : "오후 ") + (h % 12 || 12) + ":" + pad(m); };
  function ampmRange(a, b) {
    if (!b) return ampm(a);
    const same = (+a.slice(0, 2) < 12) === (+b.slice(0, 2) < 12);   // 같은 오전/오후면 뒤쪽은 숫자만
    return ampm(a) + "~" + (same ? ampm(b).slice(3) : ampm(b));
  }
  const beforeText = (n) => (!n ? "정시" : n >= 60 ? n / 60 + "시간 전" : n + "분 전");
  const ICO_CAL = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="5" width="16" height="15" rx="3"/><path d="M4 10h16M9 3v4M15 3v4"/></svg>';
  const ICO_CLOCK = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/></svg>';
  const ICO_MOON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/></svg>';
  const ICO_REP = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M17 3l3 3-3 3"/><path d="M4 12V9a3 3 0 0 1 3-3h13"/><path d="M7 21l-3-3 3-3"/><path d="M20 12v3a3 3 0 0 1-3 3H4"/></svg>';
  const ICO_PLUS = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>';
  const escHtml = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  function renderPopList() {
    const key = pop.key;
    const ord = calOrder[key] || [];
    const at = (o) => { const i = ord.indexOf(o.base + "|" + o.ev.id + "|" + o.start); return i < 0 ? 1e9 : i; };
    const evs = occ(key).filter((o) => o.base !== "todo").sort((a, b) => at(a) - at(b));   // 할 일은 할 일 탭에서
    const list = $("#calpop-list");
    list.textContent = "";
    $("#calpop-cnt").hidden = !evs.length;
    $("#calpop-cnt").textContent = "일정 " + evs.length + "개";
    $("#calpop-sec").textContent = pop.id ? "일정 고치기" : "새 일정";
    const dot = (k) => md(k).replace("/", ".");
    evs.forEach(({ base: b, ev, start, end }) => {
      const lunar = b === "lunar";
      const c = document.createElement("div");
      c.className = "dcard cal-c" + (ev.color ? " cal-c--" + ev.color : "") + (ev.id === pop.id ? " is-edit" : "");
      c.tabIndex = 0;
      const tag = lunar ? ICO_MOON + "음력 " + ev.lm + "." + ev.ld : ev.time ? ICO_CLOCK + ampmRange(ev.time, ev.etime) : ICO_CAL + "하루 종일";
      const subs = [];
      if (lunar) { if (ev.yearly) subs.push("매년"); }
      else {
        if (start !== end) {
          const dn = Math.round((k2d(key) - k2d(start)) / 864e5) + 1;
          subs.push((start === key ? "~" : dot(start) + "~") + dot(end) + " · " + dn + "일째");
        }
        const days = ev.days || [];
        const r = { weekly: days.length > 1 ? "매주 " + DOW_ORDER.filter((w) => days.includes(w)).map((w) => DAYS[w]).join("·") : "매주", monthly: "매월", yearly: "매년" }[ev.repeat];
        if (r) subs.push(ICO_REP + r);
        if (ev.alarm && ev.time) subs.push(ICO_BELL + beforeText(ev.before));
      }
      c.innerHTML = '<span class="dcard__tag">' + tag + '</span><span class="dcard__t">' + escHtml(ev.title) + "</span>" +
        (subs.length ? '<span class="dcard__s">' + subs.join(" · ") + "</span>" : "");
      const del = document.createElement("button");
      del.type = "button";
      del.className = "calpop__trash dcard__del";
      del.setAttribute("aria-label", "삭제");
      del.innerHTML = ICO_TRASH;
      del.addEventListener("click", (x) => { x.stopPropagation(); if (lunar) delLun(ev.id); else deleteEv(b, ev.id); });
      c.appendChild(del);
      const open = () => (lunar ? openLun(ev.id) : openPop(key, ev.id, b));
      c.addEventListener("click", open);
      c.addEventListener("keydown", (x) => { if (x.key === "Enter") open(); });
      list.appendChild(c);
    });
    const nw = document.createElement("button");
    nw.type = "button";
    nw.className = "dcard dcard--new" + (pop.id ? "" : " is-on");
    nw.innerHTML = ICO_PLUS + "<span>새 일정</span>";
    nw.addEventListener("click", () => { if (pop.id) openPop(key); else $("#calpop-title").focus(); });
    list.appendChild(nw);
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
  // opts: { from, to, anchor, open } — 칸을 끌어서 고른 기간으로 새 일정
  // ---------- 음력 일정 창 ----------
  let lun = { id: null, color: "", yearly: true };
  function lunText(ev) { return "음력 " + ev.lm + "." + ev.ld + (ev.yearly ? " · 매년" : ""); }
  function syncLun() {
    $$("#lun-colors .calpop__color").forEach((b) => b.classList.toggle("is-on", (b.dataset.color || "") === lun.color));
    $("#lun-rep").textContent = lun.yearly ? "매년" : "반복 안 함";
    $("#lun-rep").classList.toggle("is-on", lun.yearly);
    const m = +$("#lun-m").value, d = +$("#lun-d").value;
    const cur = lunEvents.find((e) => e.id === lun.id);
    if (!(m >= 1 && m <= 12 && d >= 1 && d <= 30)) { $("#lun-hint").textContent = ""; return; }
    let k = null;
    if (!lun.yearly && cur && !cur.yearly && +cur.lm === m && +cur.ld === d) k = lunSolar(+cur.ly, m, d);   // 한 번만: 저장한 그해
    else { const n = lunNext(m, d); k = n && n.key; }
    const dt = k && k2d(k);
    $("#lun-hint").textContent = dt ? "양력 " + dt.getFullYear() + "년 " + (dt.getMonth() + 1) + "월 " + dt.getDate() + "일 (" + DAYS[dt.getDay()] + ")" : "";
  }
  function renderLunList() {
    const list = $("#lun-list");
    list.textContent = "";
    list.hidden = lunEvents.length === 0;
    lunEvents.slice().sort((a, b) => a.lm - b.lm || a.ld - b.ld).forEach((ev) => {
      const li = document.createElement("li");
      if (ev.id === lun.id) li.className = "is-edit";
      const dot = document.createElement("i");
      dot.className = "cal-c" + (ev.color ? " cal-c--" + ev.color : "");
      const t = document.createElement("span");
      t.textContent = ev.title;
      const em = document.createElement("em");
      em.textContent = lunText(ev);
      const del = document.createElement("button");
      del.type = "button"; del.className = "calpop__trash"; del.setAttribute("aria-label", "삭제"); del.innerHTML = ICO_TRASH;
      del.addEventListener("click", (x) => { x.stopPropagation(); delLun(ev.id); });
      li.append(dot, t, em, del);
      li.addEventListener("click", () => openLun(ev.id));
      list.appendChild(li);
    });
  }
  function placeLun() {
    const el = $("#lunpop"), cr = $(".cal").getBoundingClientRect(), r = $("#cal-lun").getBoundingClientRect();
    el.style.top = (r.bottom + 8 - cr.top) + "px";
    el.style.left = Math.max(0, r.right - el.offsetWidth - cr.left) + "px";
  }
  function openLun(id) {
    closePop();
    const cur = lunEvents.find((e) => e.id === id);
    lun = { id: cur ? cur.id : null, color: cur ? cur.color || "" : "", yearly: cur ? !!cur.yearly : true };
    const L = lunarOf(d2k(new Date()));
    $("#lun-title").value = cur ? cur.title : "";
    $("#lun-m").value = String(cur ? cur.lm : (L ? L.m : 1));
    $("#lun-d").value = String(cur ? cur.ld : (L ? L.d : 1));
    $("#lun-del").hidden = !cur;
    $$(".lunnum").forEach((x) => x.classList.remove("is-error"));
    renderLunList(); syncLun();
    $("#lunpop").hidden = false;
    $("#cal-lun").classList.add("is-on");
    placeLun();
    $("#lun-title").focus();
  }
  function closeLun() { $("#lunpop").hidden = true; $("#cal-lun").classList.remove("is-on"); }
  async function saveLun() {
    const title = $("#lun-title").value.trim();
    if (!title) { $("#lun-title").focus(); return; }
    const m = +$("#lun-m").value, d = +$("#lun-d").value;
    for (const [s, v, max] of [["#lun-m", m, 12], ["#lun-d", d, 30]]) {
      if (!(v >= 1 && v <= max)) { $(s).parentNode.classList.add("is-error"); $(s).focus(); return; }
    }
    const cur = lunEvents.find((e) => e.id === lun.id);
    let ly;
    if (!lun.yearly) {
      if (cur && !cur.yearly && +cur.lm === m && +cur.ld === d) ly = cur.ly;
      else { const n = lunNext(m, d); ly = n ? n.y : (lunarOf(d2k(new Date())) || { y: new Date().getFullYear() }).y; }
    }
    const ev = { id: cur ? cur.id : newId(), title, color: lun.color, lm: m, ld: d, yearly: lun.yearly };
    if (!lun.yearly) ev.ly = ly;
    lunEvents = cur ? lunEvents.map((e) => (e.id === cur.id ? ev : e)) : lunEvents.concat(ev);
    await saveLunar();
    openLun(null);           // 저장하면 목록에 추가되고 새 입력으로
    await renderCal();
  }
  async function delLun(id) {
    lunEvents = lunEvents.filter((e) => e.id !== id);
    await saveLunar();
    if (!$("#lunpop").hidden) { if (lun.id === id) openLun(null); else renderLunList(); }
    if (!$("#calpop").hidden && pop.key) renderPopList();
    await renderCal();
  }
  function wireLun() {
    $("#cal-lun").addEventListener("click", (x) => { x.stopPropagation(); if ($("#lunpop").hidden) openLun(null); else closeLun(); });
    $("#lunpop-x").addEventListener("click", closeLun);
    $("#lun-cancel").addEventListener("click", closeLun);
    $("#lun-save").addEventListener("click", saveLun);
    $("#lun-del").addEventListener("click", () => lun.id && delLun(lun.id));
    $$("#lun-colors .calpop__color").forEach((b) => b.addEventListener("click", () => { lun.color = b.dataset.color || ""; syncLun(); $("#lun-title").focus(); }));
    $("#lun-rep").addEventListener("click", () => { lun.yearly = !lun.yearly; syncLun(); });   // 누를 때마다 반복 안 함 ↔ 매년
    // 월·일 칸: 숫자만, 벗어나면 1~12 / 1~30으로 맞춤
    [["#lun-m", 12], ["#lun-d", 30]].forEach(([s, max]) => {
      const el = $(s);
      el.addEventListener("input", () => { el.value = el.value.replace(/\D/g, "").slice(0, 2); el.parentNode.classList.remove("is-error"); syncLun(); });
      el.addEventListener("focus", () => el.select());
      el.addEventListener("blur", () => { if (el.value) { el.value = String(Math.max(1, Math.min(max, +el.value))); syncLun(); } });
      el.addEventListener("keydown", (e) => { if (e.key === "Enter") saveLun(); else if (e.key === "Escape") closeLun(); });
    });
    $("#lun-title").addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); saveLun(); }
      else if (e.key === "Escape") closeLun();
    });
    $("#lunpop").addEventListener("mousedown", (e) => e.stopPropagation());
    document.addEventListener("mousedown", (e) => {
      if ($("#lunpop").hidden || e.target.closest("#cal-lun") || e.target.closest(".cal__ev.is-lunar") || e.target.closest("#calpop-list")) return;
      closeLun();
    });
    window.addEventListener("resize", () => { if (!$("#lunpop").hidden) placeLun(); });
  }

  function openPop(key, id, base, opts) {
    closeLun();
    const [yy, mm, dd] = key.split("-").map(Number);
    const dt = new Date(yy, mm - 1, dd);
    pop = Object.assign({}, POP0, { key, id: id || null, base: base || key });
    const cur = (calEvents[pop.base] || []).find((e) => e.id === pop.id);
    // 반복이 있는 일정은 다중 일정을 펼친 채로 열림
    if (cur) Object.assign(pop, { from: pop.base, to: cur.end || "", rep: cur.repeat || "", days: (cur.days || []).slice(), open: !!cur.repeat });
    else if (opts) Object.assign(pop, { from: opts.from, to: opts.to, hl: [opts.from, opts.to], anchor: opts.anchor || null, open: !!opts.open });
    else pop.from = key;
    $("#calpop-date").textContent = opts && opts.to ? spanHead(opts.from, opts.to) : mm + "월 " + dd + "일 (" + DAYS[dt.getDay()] + ")";
    renderPopList();
    $(".dlg__body").scrollTop = 0;
    $("#calpop-title").value = cur ? cur.title : "";
    setPopColor(cur ? cur.color : "");
    // 하루 종일이어도 시간 칩엔 09:00~10:00(하루 종일을 끄면 이 시간으로) — 휴대폰 앱과 같음
    const tm0 = (cur && cur.time) || "";
    $("#calpop-allday").checked = !tm0;
    $("#calpop-time").value = tm0 || "09:00";
    $("#calpop-time").classList.remove("is-error");
    $("#calpop-etime").value = tm0 ? (cur.etime || "") : "10:00";
    $("#calpop-etime").classList.remove("is-error");
    $("#calpop-before").value = cur && cur.alarm ? String(cur.before || 0) : "";
    $("#calpop-memo").value = (cur && cur.memo) || "";
    $("#calpop-del").hidden = !cur;
    $("#calpop-save").textContent = cur ? "수정" : "저장";
    const pe = $("#calpop");
    pe.classList.add("is-instant");
    pe.hidden = false;
    $("#calpop-dim").hidden = false;
    markSel();
    syncMulti();
    syncWhen();
    requestAnimationFrame(() => requestAnimationFrame(() => pe.classList.remove("is-instant")));
    const ti = $("#calpop-title");
    ti.focus();
    ti.select();
  }
  const spanHead = (a, b) => longDate(a) + " ~ " + (k2d(b).getMonth() === k2d(a).getMonth() ? "" : (k2d(b).getMonth() + 1) + "월 ") + k2d(b).getDate() + "일";

  // ----- 끝나는 날 고르기: 입력창을 잠시 숨기고, 고를 수 있는 칸이 하얗게 깜빡임 → 누르면 설정 -----
  let picking = false, pickTo = null;   // pickTo: 지금 띠가 이어진 칸
  function markPickable() {
    const max = pop.from ? addDays(pop.from, 365) : "";
    $$(".cal__cell").forEach((c) => c.classList.toggle("is-pickable", picking && c.dataset.key > pop.from && c.dataset.key <= max));
  }
  // 고르는 중 커서를 올린 칸까지 시작일부터 띠로 이음(칸 사이 틈에서는 그대로, 달력 밖·시작일 앞이면 지움)
  document.addEventListener("mousemove", (x) => {
    if (!picking) return;
    const c = cellAt(x.clientX, x.clientY), g = $("#cal-grid").getBoundingClientRect();
    if (!c && x.clientX >= g.left && x.clientX <= g.right && x.clientY >= g.top && x.clientY <= g.bottom) return;
    const k = c && c.classList.contains("is-pickable") ? c.dataset.key : null;
    if (k === pickTo) return;
    pickTo = k;
    if (k) markRange(pop.from, k); else markRange(null);
  });
  function startPick() {
    pickTo = null;
    picking = true;
    $("#calpop").hidden = true;
    $("#calpop-dim").hidden = true;
    markRange(null);
    $$(".cal__cell.is-sel").forEach((c) => c.classList.remove("is-sel"));
    const s = $("#cal-grid").querySelector('.cal__cell[data-key="' + pop.from + '"]');
    if (s) s.classList.add("is-sel");                 // 시작일은 테두리로 표시
    $(".cal").classList.add("is-pick");
    markPickable();
  }
  function endPick(key) {                             // key 없으면 취소(그대로 돌아감)
    if (!picking) return;
    picking = false;
    $(".cal").classList.remove("is-pick");
    $$(".cal__cell.is-pickable").forEach((c) => c.classList.remove("is-pickable"));
    if (key) {
      pop.to = key;
      pop.hl = [pop.from, key];
      pop.anchor = key;
      $("#calpop-date").textContent = spanHead(pop.from, key);
    }
    $("#calpop").hidden = false;
    $("#calpop-dim").hidden = false;
    markSel();
    syncMulti();
  }
  function closePop() {
    if (picking) { picking = false; $(".cal").classList.remove("is-pick"); $$(".cal__cell.is-pickable").forEach((c) => c.classList.remove("is-pickable")); }
    $("#calpop").hidden = true;
    $("#calpop-dim").hidden = true;
    pop = Object.assign({}, POP0);
    $$(".cal__cell.is-sel").forEach((c) => c.classList.remove("is-sel"));
    markRange(null);
  }
  async function savePop() {
    const title = $("#calpop-title").value.trim();
    if (!pop.key) return;
    if (!title) { $("#calpop-title").focus(); return; }
    const timed = !$("#calpop-allday").checked;
    const tm = timed ? normTime($("#calpop-time").value.trim()) : "";
    if (timed && !tm) { $("#calpop-time").classList.add("is-error"); $("#calpop-time").focus(); return; }
    // 끝 시간(선택): 하루짜리면 시작보다 늦어야
    const ev2 = $("#calpop-etime").value.trim(), etm = timed ? normTime(ev2) : "";
    const toKey = pop.to && pop.to > (pop.from || pop.key) ? pop.to : "";
    if (timed && ev2 && (!etm || (!toKey && etm <= tm))) { $("#calpop-etime").classList.add("is-error"); $("#calpop-etime").focus(); return; }
    const alarm = timed && $("#calpop-before").value !== "";
    const from = pop.from || pop.key;
    const fields = {
      title, color: pop.color,
      time: timed ? tm : "",
      repeat: pop.rep,
      days: pop.rep === "weekly" ? (pop.days.length ? pop.days.slice().sort() : [k2d(from).getDay()]) : [],
      end: pop.to && pop.to > from ? pop.to : "",
      alarm,
      before: alarm ? parseInt($("#calpop-before").value, 10) || 0 : 0,
      etime: etm || "",
      memo: (() => { const m = $("#calpop-memo").value; return m.trim() ? m.slice(0, 1000) : ""; })(),
    };
    const cur = (calEvents[pop.base] || []).find((e) => e.id === pop.id);
    if (cur) {
      Object.assign(cur, fields);
      if (from !== pop.base) {   // 시작일을 바꿨으면 그 날로 옮김
        calEvents[pop.base] = calEvents[pop.base].filter((e) => e.id !== cur.id);
        (calEvents[from] = calEvents[from] || []).push(cur);
      }
    } else (calEvents[from] = calEvents[from] || []).push(Object.assign({ id: newId() }, fields));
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
      const tm = document.createElement("em"); tm.textContent = ev.time ? ev.time + (ev.etime ? "~" + ev.etime : "") : "종일";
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
    const go = (dm) => { if (!picking) closePop(); const d = new Date(calY, calM + dm, 1); calY = d.getFullYear(); calM = d.getMonth(); renderCal(); };
    $("#cal-prev").addEventListener("click", () => go(-1));
    $("#cal-next").addEventListener("click", () => go(1));
    $("#cal-today").addEventListener("click", () => { if (!picking) closePop(); const t = new Date(); calY = t.getFullYear(); calM = t.getMonth(); calSel = null; renderCal(); });
    wireLun();
    // 색을 고르면 바로 제목 칸으로(이어서 입력)
    $$("#calpop-colors .calpop__color").forEach((b) => b.addEventListener("click", () => { setPopColor(b.dataset.color); $("#calpop-title").focus(); }));
    $("#calpop-save").addEventListener("click", savePop);
    $("#calpop-cancel").addEventListener("click", closePop);
    $("#calpop-x").addEventListener("click", closePop);
    $("#calpop-del").addEventListener("click", deletePop);
    // '~까지' → 캘린더에서 끝나는 날 고르기. ×는 끝나는 날 지우기(하루짜리)
    $("#calpop-to-b").addEventListener("click", (e) => { if (!e.target.closest("#calpop-to-x")) startPick(); });
    $("#calpop-to-x").addEventListener("click", (e) => {
      e.stopPropagation();
      pop.to = "";
      if (pop.hl) pop.hl = null;
      $("#calpop-date").textContent = longDate(pop.key);
      markSel(); syncMulti();
    });
    // 고르는 동안 Esc·캘린더 밖 누르면 취소(마우스 올린 칸 보라색은 CSS)
    document.addEventListener("keydown", (e) => { if (picking && e.key === "Escape") { e.stopImmediatePropagation(); endPick(null); } });   // 뒤의 Esc(입력창 닫기)까지 가면 쓰던 창이 닫힘
    document.addEventListener("mousedown", (e) => {
      if (!picking) return;
      if (e.target.closest(".cal__cell") || e.target.closest("#cal-prev") || e.target.closest("#cal-next") || e.target.closest("#cal-today")) return;
      endPick(null);
    });
    $("#calpop-rep").addEventListener("change", (e) => {
      pop.rep = e.target.value;
      if (pop.rep === "weekly" && !pop.days.length) pop.days = [k2d(pop.from).getDay()];
      syncMulti();
    });
    $$("#calpop-days button").forEach((b) => b.addEventListener("click", () => {
      const w = +b.dataset.d;
      if (!pop.days.length) pop.days = [k2d(pop.from).getDay()];
      pop.days = pop.days.includes(w) ? pop.days.filter((x) => x !== w) : pop.days.concat(w);
      syncMulti();
    }));
    // 24시간제 시간 입력: 숫자만 쳐도 '14:30' 모양으로, 칸을 벗어나면 맞는 시간으로 정리
    ["#calpop-time", "#calpop-etime"].forEach((sel) => {   // 시작 · 끝 시간 칸 모두
      const tIn = $(sel);
      tIn.addEventListener("input", () => {
        tIn.classList.remove("is-error");
        const d = tIn.value.replace(/\D/g, "").slice(0, 4);
        tIn.value = d.length > 2 ? d.slice(0, 2) + ":" + d.slice(2) : d;
      });
      tIn.addEventListener("focus", () => {
        if ($("#calpop-allday").checked) { $("#calpop-allday").checked = false; syncWhen(); }   // 흐린 시간 칩을 누르면 시간 지정으로
        tIn.select();
      });
      tIn.addEventListener("blur", () => { const t = normTime(tIn.value); if (t) tIn.value = t; else if (tIn.value) tIn.classList.add("is-error"); });
      tIn.addEventListener("keydown", (e) => { if (e.key === "Enter") savePop(); });
    });
    $("#calpop-allday").addEventListener("change", () => {
      syncWhen();
      if (!$("#calpop-allday").checked) $("#calpop-time").focus();
    });
    $("#calpop-dim").addEventListener("mousedown", closePop);
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !picking && !$("#calpop").hidden) closePop(); });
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
      if (e.target.closest("#calpop") || e.target.closest(".cal__cell") || e.target.closest(".cal__ev")) return;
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
        $("#block-btn").addEventListener("click", blockAction);
        $("#polwarn-btn").addEventListener("click", async () => {
          let p = null;
          try { p = await api().policy_recheck(); } catch (x) { p = null; }
          if (p) window.onPolicy(p);
        });
        const st = await api().get_state();
        if (st && st.blocked) {
          showBlock(st.blocked);
          return;                          // 막힌 버전: 아무것도 열지 않음
        }
        try { showPolWarn(await api().policy_state()); } catch (x) { /* 무시 */ }
        kl = st.keylock || {};
        desktop = !!st.desktop;
        mac = !!st.mac;
        document.documentElement.classList.toggle("is-mac", mac);
        render(st);
        wireSettings(st);
      } catch (e) { /* 무시 */ }
    }
    KL_KEYS.forEach((k) => { $("#kl-" + k).checked = !!kl[k]; });
    // 할 일: 바뀌면 캘린더도 다시(캘린더가 보일 때)
    if (window.Todo) {
      window.Todo.onChange = () => { if (!$("#panel-calendar").hidden) renderCal(); };
      window.Todo.init(preview ? null : api(), preview);
    }
    if (window.Memo) window.Memo.init(preview ? null : api(), preview);
    if (window.Diary) window.Diary.init(preview ? null : api(), preview);
    if (window.Files) window.Files.init(preview ? null : api(), preview);
    if (window.Keep) window.Keep.init(preview ? null : api(), preview);
    wireFind();
    $("#keylock-unavail").hidden = desktop;
    setInterval(refresh, 30000);
  }

  // 앱 창(Windows WebView2 · 맥 WKWebView) 안이면 연결(pywebview)이 늦게 붙어도 끝까지 기다림.
  // pywebview 는 글꼴·그림까지 다 읽은 뒤에 연결을 붙여서, 컴퓨터가 바쁘면 1초를 넘기기도 함
  // (예전엔 0.9초 안에 안 붙으면 '웹 미리보기'로 굳어 버려 동기화·키 잠금·닫기가 모두 안 됐음).
  // 미리보기는 일반 브라우저에서 열었을 때만.
  const inAppWindow = !!(window.chrome && window.chrome.webview) || !!(window.webkit && window.webkit.messageHandlers);
  if (api()) boot(false);
  else {
    window.addEventListener("pywebviewready", () => boot(false));
    const poll = setInterval(() => { if (api()) { clearInterval(poll); boot(false); } }, 200);   // 알림을 놓쳐도
    if (!inAppWindow) setTimeout(() => { if (!api()) { clearInterval(poll); boot(true); } }, 900);
  }
})();
