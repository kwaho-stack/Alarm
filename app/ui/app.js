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
    const holiday = now.getDay() === 0 || now.getDay() === 6;
    const hoursFor = (d) => ((d.getDay() === 0 || d.getDay() === 6) ? [...Array(24).keys()] : [18, 19, 20, 21, 22, 23]);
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
      holiday, reason: holiday ? (now.getDay() === 6 ? "토요일" : "일요일") : null, minute, next, last_done: previewDone,
      ot: previewOt(now),
      enabled: (() => { try { return localStorage.getItem("otalarm.enabled") !== "0"; } catch (e) { return true; } })(),
    };
  }

  // ---------- 렌더 ----------
  function render(st) {
    minute = st.minute;
    $("#date").textContent = st.date + (st.holiday && st.reason && !/요일$/.test(st.reason) ? " · " + st.reason : "");
    const today = $("#today");
    today.innerHTML = "오늘은 <strong>" + (st.holiday ? "휴일" : "평일") + "</strong>입니다";
    today.classList.toggle("is-holiday", !!st.holiday);
    $("#lead").textContent = "매 시각 자동으로 인사랑 페이지를 오픈합니다.";
    if (st.ot) {
      $("#ot-title").textContent = st.ot.month + "월 초과근무 가능 시간";
      $("#ot-hours").textContent = st.ot.hours;
      $("#ot-sub").textContent = "오늘부터 " + st.ot.month + "월 " + st.ot.last_day + "일까지 " + st.ot.usable + "일 × 4시간" +
        (st.ot.excluded ? " (둘째·넷째 금요일 " + st.ot.excluded + "일 제외)" : "");
    }
    showDone(st.last_done);
    const on = st.enabled !== false;
    $("#alarm-on").checked = on;
    $(".alarm").classList.toggle("is-off", !on);
    $("#next").textContent = !on ? "자동 알람이 꺼져 있습니다" : (st.next ? "다음 알람 · " + st.next : "");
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

  // ---------- 작동 완료 표시(두 번째 박스 아래 글자만) ----------
  function showDone(hhmm) {
    const el = $("#done");
    el.hidden = !hhmm;
    el.textContent = hhmm ? hhmm + " 작동 완료" : "";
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
      $("#panel-alarm").hidden = b.dataset.tab !== "alarm";
      $("#panel-keylock").hidden = b.dataset.tab !== "keylock";
      $("#topbar-title").textContent = b.textContent.trim();
    }));

    // 직접 만든 제목줄 버튼
    $("#tb-min").addEventListener("click", () => { if (!preview) { try { api().minimize(); } catch (e) { /* 무시 */ } } });
    $("#tb-close").addEventListener("click", () => { if (!preview) { try { api().close_window(); } catch (e) { /* 무시 */ } } });
    // 맨 윗줄(버튼 제외)을 누르면 창 이동 — 윈도우 기본 창 끌기(화면 끝에 붙이기·위로 끌어 최대화 포함)
    $(".titlebar").addEventListener("mousedown", (e) => {
      if (e.button !== 0 || e.target.closest(".titlebar__btn") || preview) return;
      e.preventDefault();
      try { api().drag(); } catch (x) { /* 무시 */ }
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

  // ---------- 시작 ----------
  let booted = false;
  async function boot(isPreview) {
    if (booted) return;
    booted = true;
    preview = isPreview;
    wire();
    let kl = {};
    if (preview) {
      try { minute = parseInt(localStorage.getItem("otalarm.minute"), 10); } catch (e) { minute = NaN; }
      if (isNaN(minute)) minute = 5;
      try { kl = JSON.parse(localStorage.getItem("otalarm.keylock") || "{}"); } catch (e) { kl = {}; }
      render(previewStatus());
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
