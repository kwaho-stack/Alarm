/* 초과근무 알리미 — 프론트엔드
   데스크톱(pywebview)에서는 window.pywebview.api 로 파이썬과 통신하고,
   일반 브라우저로 열면 localStorage 목업으로 화면만 미리 볼 수 있다. */
(function () {
  "use strict";

  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));

  const DEFAULT_URL = "http://98.4.1.67:8001/sso/passni21/user/sso_redirect.jsp?app_id=nexin";
  const HOURS = {
    weekday: [18, 19, 20, 21, 22, 23],
    weekend: Array.from({ length: 24 }, (_, i) => i),
  };
  const DAYS_KO = ["일", "월", "화", "수", "목", "금", "토"];
  const KL_KEYS = ["numlock", "capslock", "scrolllock", "insert", "f1"];

  const S = {
    config: null,
    keylock: { numlock: false, capslock: false, scrolllock: false, insert: false, f1: false },
    desktop: false,
    frozen: false,
    preview: false,
  };

  // ------------------------------------------------------------ 저장/통신
  const api = () => (window.pywebview && window.pywebview.api) || null;
  const PREVIEW_KEY = "otalarm.preview.v1";

  function defaultConfig() {
    return {
      url: DEFAULT_URL, autostart: true,
      weekday: { enabled: true, minute: 5, hours: HOURS.weekday.slice() },
      weekend: { enabled: true, minute: 5, hours: HOURS.weekday.slice() },
    };
  }
  function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* 무시 */ } }

  let saveTimer = null;
  function save() {
    renderNext();
    clearTimeout(saveTimer);
    saveTimer = setTimeout(async () => {
      if (S.preview) { lsSet(PREVIEW_KEY, JSON.stringify({ config: S.config, keylock: S.keylock })); return; }
      try {
        const r = await api().save_config(S.config);
        if (r && r.config) S.config = r.config;
      } catch (e) { /* 무시 */ }
    }, 200);
  }

  let toastTimer = null;
  function toast(msg) {
    const t = $("#toast");
    t.textContent = msg; t.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { t.hidden = true; }, 2600);
  }

  // ------------------------------------------------------------ 시간 계산(표시용)
  const pad = (n) => String(n).padStart(2, "0");
  const modeOf = (d) => (d.getDay() === 0 || d.getDay() === 6 ? "weekend" : "weekday");
  function slotsOn(day) {
    const m = S.config[modeOf(day)];
    if (!m || !m.enabled) return [];
    return m.hours.map((h) => new Date(day.getFullYear(), day.getMonth(), day.getDate(), h, m.minute, 0));
  }
  function nextSlot(now) {
    for (let i = 0; i < 8; i++) {
      const day = new Date(now.getFullYear(), now.getMonth(), now.getDate() + i);
      const list = slotsOn(day).filter((d) => d > now).sort((a, b) => a - b);
      if (list.length) return list[0];
    }
    return null;
  }
  function relText(ms) {
    const min = Math.ceil(ms / 60000);
    if (min < 60) return min + "분 후";
    const h = Math.floor(min / 60), m = min % 60;
    if (h < 24) return h + "시간" + (m ? " " + m + "분" : "") + " 후";
    return Math.floor(h / 24) + "일 후";
  }

  // ------------------------------------------------------------ 렌더
  let firedUntil = 0;
  function renderNext() {
    const now = new Date();
    $("#clock").textContent = (now.getMonth() + 1) + "월 " + now.getDate() + "일 (" + DAYS_KO[now.getDay()] + ") " +
      pad(now.getHours()) + ":" + pad(now.getMinutes());
    if (!S.config) return;
    $("#today-chip").textContent = modeOf(now) === "weekend" ? "오늘 주말" : "오늘 평일";
    if (Date.now() < firedUntil) return;
    const nx = nextSlot(now);
    if (!nx) {
      $("#next-time").textContent = "예약 없음";
      $("#next-rel").textContent = "켜 둔 시각이 없습니다";
      return;
    }
    const sameDay = nx.toDateString() === now.toDateString();
    const tomorrow = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1).toDateString() === nx.toDateString();
    const dayTxt = sameDay ? "오늘 " : tomorrow ? "내일 " : DAYS_KO[nx.getDay()] + "요일 ";
    $("#next-time").textContent = dayTxt + pad(nx.getHours()) + ":" + pad(nx.getMinutes());
    $("#next-rel").textContent = relText(nx - now);
  }

  function renderMode(mode) {
    const card = $('.card[data-mode="' + mode + '"]');
    const m = S.config[mode];
    $(".mode-on", card).checked = m.enabled;
    card.classList.toggle("is-off", !m.enabled);
    const inp = $(".stepper__input", card);
    if (document.activeElement !== inp) inp.value = pad(m.minute);
    const sel = new Set(m.hours);
    const box = $(".hours", card);
    if (!box.children.length) {
      box.innerHTML = HOURS[mode].map((h) =>
        '<button class="hour" type="button" data-h="' + h + '" aria-pressed="false">' + h + "시</button>").join("");
    }
    $$(".hour", box).forEach((b) => {
      const on = sel.has(+b.dataset.h);
      b.classList.toggle("on", on);
      b.setAttribute("aria-pressed", String(on));
    });
  }

  function renderSettings() {
    $("#opt-autostart").checked = !!S.config.autostart;
    $("#autostart-desc").textContent = S.frozen || S.preview
      ? "로그인하면 트레이에서 조용히 시작"
      : "설치형(exe)에서만 등록됩니다";
    if (document.activeElement !== $("#url-input")) $("#url-input").value = S.config.url;
  }

  function renderKeylock() {
    KL_KEYS.forEach((k) => { $("#kl-" + k).checked = !!S.keylock[k]; });
    $("#keylock-unavail").hidden = S.desktop;
  }

  function renderAll() {
    renderMode("weekday"); renderMode("weekend"); renderSettings(); renderKeylock(); renderNext();
  }

  // ------------------------------------------------------------ 조작
  function wireMode(mode) {
    const card = $('.card[data-mode="' + mode + '"]');
    const m = () => S.config[mode];
    const setMinute = (v) => {
      v = ((Math.round(v) % 60) + 60) % 60;
      m().minute = v; renderMode(mode); save();
    };

    $(".mode-on", card).addEventListener("change", (e) => {
      m().enabled = e.target.checked; renderMode(mode); save();
    });
    $$(".stepper__btn", card).forEach((b) => b.addEventListener("click", () => setMinute(m().minute + +b.dataset.d)));
    const inp = $(".stepper__input", card);
    inp.addEventListener("input", () => { inp.value = inp.value.replace(/\D/g, "").slice(0, 2); });
    const commit = () => {
      const v = parseInt(inp.value, 10);
      if (!isNaN(v)) setMinute(Math.min(59, v));
      inp.value = pad(m().minute);
    };
    inp.addEventListener("change", commit);
    inp.addEventListener("keydown", (e) => {
      if (e.key === "Enter") inp.blur();
      else if (e.key === "ArrowUp") { e.preventDefault(); setMinute(m().minute + 1); }
      else if (e.key === "ArrowDown") { e.preventDefault(); setMinute(m().minute - 1); }
    });
    inp.addEventListener("blur", commit);

    $(".hours", card).addEventListener("click", (e) => {
      const b = e.target.closest(".hour"); if (!b) return;
      const h = +b.dataset.h;
      const set = new Set(m().hours);
      set.has(h) ? set.delete(h) : set.add(h);
      m().hours = Array.from(set).sort((a, c) => a - c);
      renderMode(mode); save();
    });
    $$(".link", card).forEach((b) => b.addEventListener("click", () => {
      m().hours = b.dataset.all === "1" ? HOURS[mode].slice() : [];
      renderMode(mode); save();
    }));
  }

  function wireSettings() {
    $("#opt-autostart").addEventListener("change", (e) => {
      S.config.autostart = e.target.checked; save();
      toast(e.target.checked ? "Windows 시작 시 자동 실행합니다" : "자동 실행을 해제했습니다");
    });
    const url = $("#url-input");
    const commitUrl = () => {
      const v = url.value.trim() || DEFAULT_URL;
      if (v !== S.config.url) { S.config.url = v; save(); toast("페이지 주소를 저장했습니다"); }
      url.value = S.config.url;
    };
    url.addEventListener("change", commitUrl);
    url.addEventListener("keydown", (e) => { if (e.key === "Enter") url.blur(); });
    $("#url-reset").addEventListener("click", () => { url.value = DEFAULT_URL; commitUrl(); });

    $("#btn-test").addEventListener("click", async () => {
      if (S.preview) { window.onAlarmFired(pad(new Date().getHours()) + ":" + pad(new Date().getMinutes())); return; }
      try { await api().test_alarm(); } catch (e) { /* 무시 */ }
    });
  }

  // 키 비활성화 — for-officer 와 동일 동작
  async function applyKeylock(c) {
    if (!api() || !api().keylock_set) return null;
    try { return await api().keylock_set(c); } catch (e) { return null; }
  }
  function wireKeylock() {
    KL_KEYS.forEach((k) => {
      $("#kl-" + k).addEventListener("change", async () => {
        KL_KEYS.forEach((x) => { S.keylock[x] = $("#kl-" + x).checked; });
        if (S.preview) { save(); return; }
        const r = await applyKeylock(Object.assign({}, S.keylock));
        $("#keylock-status").textContent = S.desktop
          ? (r && r.ok ? "적용됨 ✓" : "적용 실패 — 관리자 권한이 필요할 수 있습니다") : "";
      });
    });
  }

  function wireTabs() {
    $$(".tab").forEach((b) => b.addEventListener("click", () => {
      $$(".tab").forEach((x) => {
        const on = x === b;
        x.classList.toggle("tab--active", on);
        x.setAttribute("aria-selected", String(on));
      });
      $("#panel-alarm").hidden = b.dataset.tab !== "alarm";
      $("#panel-keylock").hidden = b.dataset.tab !== "keylock";
      $(".content").scrollTop = 0;
    }));
  }

  // 파이썬에서 알람 발화 시 호출
  window.onAlarmFired = function (stamp) {
    firedUntil = Date.now() + 10000;
    $("#next-time").textContent = stamp + " 알람";
    $("#next-rel").textContent = "초과근무 기록 할 시간입니다!";
    const h = $(".hero");
    h.classList.remove("is-fired"); void h.offsetWidth; h.classList.add("is-fired");
    toast("초과근무 기록 할 시간입니다!");
    setTimeout(renderNext, 10100);
  };

  // ------------------------------------------------------------ 시작
  let booted = false;
  async function boot(preview) {
    if (booted) return;
    booted = true;
    S.preview = !!preview;
    if (S.preview) {
      let saved = null;
      try { saved = JSON.parse(lsGet(PREVIEW_KEY) || "null"); } catch (e) { saved = null; }
      S.config = Object.assign(defaultConfig(), (saved && saved.config) || {});
      Object.assign(S.keylock, (saved && saved.keylock) || {});
    } else {
      try {
        const st = await api().get_state();
        S.config = st.config;
        Object.assign(S.keylock, st.keylock || {});
        S.desktop = !!st.desktop;
        S.frozen = !!st.frozen;
      } catch (e) {
        S.config = defaultConfig();
      }
    }
    wireMode("weekday"); wireMode("weekend"); wireSettings(); wireKeylock(); wireTabs();
    renderAll();
    setInterval(renderNext, 15000);
  }

  if (api()) boot(false);
  else {
    window.addEventListener("pywebviewready", () => boot(false));
    // pywebview 가 없으면(일반 브라우저) 미리보기 모드
    setTimeout(() => { if (!window.pywebview) boot(true); }, 900);
  }
})();
