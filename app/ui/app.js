/* OVERDRIVE — 프론트엔드
   데스크톱(pywebview)에서는 window.pywebview.api 로 파이썬과 통신하고,
   일반 브라우저로 열면 localStorage 목업으로 화면만 미리 볼 수 있다. */
(function () {
  "use strict";

  const $ = (s) => document.querySelector(s);
  const $$ = (s) => Array.from(document.querySelectorAll(s));

  const DEFAULT_URL = "http://98.4.1.67:8001/sso/passni21/user/sso_redirect.jsp?app_id=nexin";
  const WEEKDAY_HOURS = [18, 19, 20, 21, 22, 23];
  const WEEKEND_HOURS = Array.from({ length: 24 }, (_, i) => i);
  const DAYS = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"];
  const DAYS_KO = ["일", "월", "화", "수", "목", "금", "토"];

  const S = {
    config: null,
    keylock: { numlock: false, capslock: false, scrolllock: false, insert: false, f1: false },
    desktop: false,
    frozen: false,
    preview: false,
    editing: "weekday",
    sound: true,
  };

  // ------------------------------------------------------------ 저장소/통신
  const api = () => (window.pywebview && window.pywebview.api) || null;
  const PREVIEW_KEY = "overdrive.preview.v1";
  const SOUND_KEY = "overdrive.sound";

  function defaultConfig() {
    return {
      url: DEFAULT_URL, autostart: true,
      weekday: { enabled: true, minute: 5, hours: WEEKDAY_HOURS.slice() },
      weekend: { enabled: true, minute: 5, hours: WEEKDAY_HOURS.slice() },
    };
  }
  function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* 무시 */ } }

  let saveTimer = null;
  function save() {
    clearTimeout(saveTimer);
    saveTimer = setTimeout(async () => {
      if (S.preview) { lsSet(PREVIEW_KEY, JSON.stringify({ config: S.config, keylock: S.keylock })); return; }
      try {
        const r = await api().save_config(S.config);
        if (r && r.config) S.config = r.config;
      } catch (e) { /* 무시 */ }
      renderStatus();
    }, 180);
    renderStatus();
  }

  // ------------------------------------------------------------ 소리(똑딱)
  let ac = null;
  function sfx(kind) {
    if (!S.sound) return;
    try {
      ac = ac || new (window.AudioContext || window.webkitAudioContext)();
      if (ac.state === "suspended") ac.resume();
      const t = ac.currentTime;
      const P = {
        up:    { len: 0.022, f: 4300, q: 3.0, g: 0.55, decay: 7 },
        down:  { len: 0.026, f: 3100, q: 2.6, g: 0.55, decay: 7 },
        tick:  { len: 0.010, f: 5200, q: 4.0, g: 0.25, decay: 9 },
        stomp: { len: 0.060, f: 1700, q: 0.9, g: 0.9, decay: 4 },
        push:  { len: 0.030, f: 2400, q: 1.6, g: 0.5, decay: 6 },
      }[kind] || { len: 0.02, f: 3000, q: 2, g: 0.4, decay: 7 };
      const n = Math.max(1, Math.floor(ac.sampleRate * P.len));
      const buf = ac.createBuffer(1, n, ac.sampleRate);
      const d = buf.getChannelData(0);
      for (let i = 0; i < n; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / n, P.decay);
      const src = ac.createBufferSource(); src.buffer = buf;
      const bp = ac.createBiquadFilter(); bp.type = "bandpass"; bp.frequency.value = P.f; bp.Q.value = P.q;
      const g = ac.createGain(); g.gain.value = P.g;
      src.connect(bp).connect(g).connect(ac.destination);
      src.start(t);
      if (kind === "stomp") { // 묵직한 '쿵'
        const o = ac.createOscillator(); const og = ac.createGain();
        o.frequency.setValueAtTime(140, t); o.frequency.exponentialRampToValueAtTime(55, t + 0.09);
        og.gain.setValueAtTime(0.5, t); og.gain.exponentialRampToValueAtTime(0.001, t + 0.11);
        o.connect(og).connect(ac.destination); o.start(t); o.stop(t + 0.12);
      }
    } catch (e) { /* 오디오 불가 시 무음 */ }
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
  let alertUntil = 0;
  function renderClock() {
    const now = new Date();
    $("#lcd-clock").textContent = pad(now.getHours()) + ":" + pad(now.getMinutes()) + ":" + pad(now.getSeconds());
    $("#lcd-date").textContent = pad(now.getMonth() + 1) + "." + pad(now.getDate()) + " " + DAYS[now.getDay()];
    if (!S.config) return;
    const mode = modeOf(now);
    $("#lcd-mode").textContent = mode === "weekend" ? "주말 MODE" : "평일 MODE";
    const lcd = $(".lcd");
    if (Date.now() < alertUntil) return;
    lcd.classList.remove("is-alert");
    const nx = nextSlot(now);
    if (!nx) { $("#lcd-next").textContent = "예약 없음"; return; }
    const sameDay = nx.toDateString() === now.toDateString();
    const label = (sameDay ? "" : DAYS_KO[nx.getDay()] + " ") + pad(nx.getHours()) + ":" + pad(nx.getMinutes());
    $("#lcd-next").textContent = label + " · " + relText(nx - now);
  }

  function renderStatus() {
    if (!S.config) return;
    const today = modeOf(new Date());
    const tm = S.config[today];
    $("#power-led").classList.toggle("on", !!(tm.enabled && tm.hours.length));
    renderClock();
  }

  function renderAB() {
    const b = S.editing === "weekend";
    $("#ab-switch").classList.toggle("is-b", b);
    $("#ab-switch").setAttribute("aria-checked", String(b));
    const today = modeOf(new Date());
    $$(".ab__side").forEach((el) => {
      el.classList.toggle("is-on", el.dataset.side === S.editing);
      el.querySelector(".ab__today").hidden = el.dataset.side !== today;
    });
  }

  function renderKnob() {
    const m = S.config[S.editing].minute;
    const ang = -135 + (m / 59) * 270;
    $("#knob-skirt").style.transform = "rotate(" + ang + "deg)";
    const k = $("#knob");
    k.setAttribute("aria-valuenow", String(m));
    k.setAttribute("aria-valuetext", m + "분");
    const inp = $("#minute-input");
    if (document.activeElement !== inp) inp.value = pad(m);
  }

  function renderEngage() {
    const m = S.config[S.editing];
    $("#engage-led").classList.toggle("on", m.enabled);
    $("#engage").setAttribute("aria-checked", String(m.enabled));
    $("#engage-label").textContent = (S.editing === "weekend" ? "주말" : "평일") + " · " + (m.enabled ? "ON" : "BYPASS");
  }

  function batHTML() { return '<span class="bat__nut"></span><span class="bat__lever"></span>'; }
  function setBat(el, on) { el.classList.toggle("on", !!on); el.setAttribute("aria-checked", String(!!on)); }

  function renderBank() {
    const bank = $("#hour-bank");
    const all = S.editing === "weekend" ? WEEKEND_HOURS : WEEKDAY_HOURS;
    bank.classList.toggle("bank--compact", all.length > 6);
    const sel = new Set(S.config[S.editing].hours);
    bank.innerHTML = all.map((h) =>
      '<div class="hour"><button class="bat" type="button" role="switch" data-h="' + h + '" aria-label="' + h + '시">' +
      batHTML() + '</button><span class="hour__num">' + pad(h) + "<small>시</small></span></div>").join("");
    bank.querySelectorAll(".bat").forEach((b) => setBat(b, sel.has(+b.dataset.h)));
  }

  function renderHowto() {
    const el = $("#howto");
    el.hidden = S.editing !== "weekday";
    const mm = pad(S.config.weekday.minute);
    el.innerHTML = "켜 둔 시각의 <b>:" + mm + "분</b>마다 윈도우 알림 <b>‘초과근무 기록 할 시간입니다!’</b>이 뜨고 " +
      "초과근무 페이지가 열립니다. 창을 닫아도 트레이에서 계속 동작합니다.";
  }

  function renderCH1() { renderAB(); renderKnob(); renderEngage(); renderBank(); renderHowto(); renderStatus(); }

  function renderKeylock() {
    ["numlock", "capslock", "scrolllock", "insert", "f1"].forEach((k) => setBat($("#kl-" + k), S.keylock[k]));
    $("#keylock-unavail").hidden = S.desktop;
  }

  function renderFoot() {
    $("#opt-autostart .led").classList.toggle("on", !!S.config.autostart);
    $("#opt-autostart").setAttribute("aria-checked", String(!!S.config.autostart));
    $("#opt-autostart").title = S.frozen ? "로그인 시 트레이로 자동 실행" : "설치형(exe)에서만 자동 실행이 등록됩니다";
    $("#opt-sound .led").classList.toggle("on", S.sound);
    $("#opt-sound").setAttribute("aria-checked", String(S.sound));
  }

  // ------------------------------------------------------------ 조작
  function setMinute(v, withSound) {
    v = Math.max(0, Math.min(59, Math.round(v)));
    const m = S.config[S.editing];
    if (m.minute === v) return;
    m.minute = v;
    if (withSound) sfx("tick");
    renderKnob(); renderHowto(); save();
  }

  function wireKnob() {
    const ticks = $("#knob-ticks");
    let html = "";
    for (let i = 0; i <= 12; i++) {
      const ang = -135 + i * 22.5;
      html += '<i class="' + (i % 3 === 0 ? "major" : "") + '" style="transform:rotate(' + ang + 'deg)"></i>';
    }
    [[0, -135], [15, -66.4], [30, 2.3], [45, 71], [59, 135]].forEach(([v, a]) => {
      const r = 56, rad = (a - 90) * Math.PI / 180;
      html += '<b style="left:' + (48 + r * Math.cos(rad)) + "px;top:" + (48 + r * Math.sin(rad)) + 'px">' + pad(v) + "</b>";
    });
    ticks.innerHTML = html;

    const knob = $("#knob");
    let drag = null;
    knob.addEventListener("pointerdown", (e) => {
      drag = { y: e.clientY, x: e.clientX, v: S.config[S.editing].minute };
      knob.setPointerCapture(e.pointerId);
      knob.focus();
    });
    knob.addEventListener("pointermove", (e) => {
      if (!drag) return;
      const delta = (drag.y - e.clientY) + (e.clientX - drag.x);
      setMinute(drag.v + delta / 4, true);
    });
    const end = () => { drag = null; };
    knob.addEventListener("pointerup", end);
    knob.addEventListener("pointercancel", end);
    knob.addEventListener("wheel", (e) => {
      e.preventDefault();
      setMinute(S.config[S.editing].minute + (e.deltaY < 0 ? 1 : -1), true);
    }, { passive: false });
    knob.addEventListener("keydown", (e) => {
      const m = S.config[S.editing].minute;
      const map = { ArrowUp: 1, ArrowRight: 1, ArrowDown: -1, ArrowLeft: -1, PageUp: 5, PageDown: -5 };
      if (e.key in map) { e.preventDefault(); setMinute(m + map[e.key], true); }
      else if (e.key === "Home") { e.preventDefault(); setMinute(0, true); }
      else if (e.key === "End") { e.preventDefault(); setMinute(59, true); }
    });

    $$(".nudge").forEach((b) => b.addEventListener("click", () => {
      sfx("push");
      const m = S.config[S.editing].minute;
      setMinute((m + +b.dataset.d + 60) % 60, false);
    }));

    const inp = $("#minute-input");
    inp.addEventListener("input", () => { inp.value = inp.value.replace(/\D/g, "").slice(0, 2); });
    const commit = () => {
      const v = parseInt(inp.value, 10);
      if (!isNaN(v)) setMinute(v, true);
      inp.value = pad(S.config[S.editing].minute);
    };
    inp.addEventListener("change", commit);
    inp.addEventListener("blur", commit);
    inp.addEventListener("keydown", (e) => { if (e.key === "Enter") inp.blur(); });
  }

  function wireCH1() {
    const switchTo = (side) => {
      if (S.editing === side) return;
      S.editing = side; sfx("down"); renderCH1();
    };
    $("#ab-switch").addEventListener("click", () => switchTo(S.editing === "weekday" ? "weekend" : "weekday"));
    $$(".ab__side").forEach((el) => el.addEventListener("click", () => switchTo(el.dataset.side)));

    const stomp = $("#engage");
    const press = () => { stomp.classList.add("is-down"); };
    const release = () => { stomp.classList.remove("is-down"); };
    stomp.addEventListener("pointerdown", press);
    stomp.addEventListener("pointerup", release);
    stomp.addEventListener("pointerleave", release);
    stomp.addEventListener("click", () => {
      const m = S.config[S.editing];
      m.enabled = !m.enabled;
      sfx("stomp"); renderEngage(); save();
    });

    $("#hour-bank").addEventListener("click", (e) => {
      const b = e.target.closest(".bat"); if (!b) return;
      const h = +b.dataset.h;
      const m = S.config[S.editing];
      const set = new Set(m.hours);
      const on = !set.has(h);
      on ? set.add(h) : set.delete(h);
      m.hours = Array.from(set).sort((a, b2) => a - b2);
      setBat(b, on); sfx(on ? "up" : "down"); save();
    });

    const flipAll = (on) => {
      const all = S.editing === "weekend" ? WEEKEND_HOURS : WEEKDAY_HOURS;
      S.config[S.editing].hours = on ? all.slice() : [];
      // 줄줄이 똑딱똑딱
      $$("#hour-bank .bat").forEach((b, i) => setTimeout(() => {
        if (b.classList.contains("on") !== on) { setBat(b, on); sfx(on ? "up" : "down"); }
      }, i * 28));
      save();
    };
    $("#hours-all").addEventListener("click", () => { sfx("push"); flipAll(true); });
    $("#hours-clr").addEventListener("click", () => { sfx("push"); flipAll(false); });

    $("#btn-test").addEventListener("click", async () => {
      sfx("push");
      if (S.preview) { window.onAlarmFired(pad(new Date().getHours()) + ":" + pad(new Date().getMinutes())); return; }
      try { await api().test_alarm(); } catch (e) { /* 무시 */ }
    });
  }

  async function applyKeylock(c) {
    if (!api() || !api().keylock_set) return null;
    try { return await api().keylock_set(c); } catch (e) { return null; }
  }
  function wireKeylock() {
    ["numlock", "capslock", "scrolllock", "insert", "f1"].forEach((k) => {
      $("#kl-" + k).innerHTML = batHTML();
      $("#kl-" + k).addEventListener("click", async () => {
        S.keylock[k] = !S.keylock[k];
        setBat($("#kl-" + k), S.keylock[k]);
        sfx(S.keylock[k] ? "up" : "down");
        const st = $("#keylock-status");
        if (S.preview) { save(); st.textContent = ""; return; }
        const r = await applyKeylock(Object.assign({}, S.keylock));
        st.textContent = S.desktop ? (r && r.ok ? "적용됨 ✓" : "적용 실패 — 관리자 권한이 필요할 수 있습니다") : "";
      });
    });
  }

  function wireChannels() {
    $$(".ch").forEach((b) => b.addEventListener("click", () => {
      if (b.classList.contains("is-on")) return;
      sfx("push");
      $$(".ch").forEach((x) => {
        const on = x === b;
        x.classList.toggle("is-on", on);
        x.setAttribute("aria-selected", String(on));
        x.querySelector(".led").classList.toggle("on", on);
      });
      $("#panel-1").hidden = b.dataset.ch !== "1";
      $("#panel-2").hidden = b.dataset.ch !== "2";
    }));
    $(".ch.is-on .led").classList.add("on");
  }

  function wireFoot() {
    $("#opt-autostart").addEventListener("click", () => {
      S.config.autostart = !S.config.autostart;
      sfx(S.config.autostart ? "up" : "down"); renderFoot(); save();
    });
    $("#opt-sound").addEventListener("click", () => {
      S.sound = !S.sound; lsSet(SOUND_KEY, S.sound ? "1" : "0");
      sfx("up"); renderFoot();
    });
    const drawer = $("#url-drawer");
    $("#btn-url").addEventListener("click", () => {
      sfx("push");
      $("#url-input").value = S.config.url;
      drawer.hidden = !drawer.hidden;
      if (!drawer.hidden) $("#url-input").focus();
    });
    $("#url-cancel").addEventListener("click", () => { sfx("push"); drawer.hidden = true; });
    $("#url-reset").addEventListener("click", () => { sfx("push"); $("#url-input").value = DEFAULT_URL; });
    $("#url-save").addEventListener("click", () => {
      sfx("push");
      S.config.url = $("#url-input").value.trim() || DEFAULT_URL;
      save(); drawer.hidden = true;
    });
  }

  // 파이썬에서 알람 발화 시 호출
  window.onAlarmFired = function (stamp) {
    alertUntil = Date.now() + 10000;
    const lcd = $(".lcd");
    lcd.classList.add("is-alert");
    $("#lcd-next").textContent = "▶ " + stamp + " 초과근무 기록!";
    const p = $("#pedal");
    p.classList.remove("is-fired"); void p.offsetWidth; p.classList.add("is-fired");
    const led = $("#power-led");
    led.classList.remove("blink"); void led.offsetWidth; led.classList.add("blink");
  };

  // ------------------------------------------------------------ 시작
  let booted = false;
  async function boot(preview) {
    if (booted) return;
    booted = true;
    S.preview = !!preview;
    S.sound = lsGet(SOUND_KEY) !== "0";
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
    S.editing = modeOf(new Date());
    wireKnob(); wireCH1(); wireKeylock(); wireChannels(); wireFoot();
    renderCH1(); renderKeylock(); renderFoot();
    setInterval(renderClock, 1000);
    setInterval(renderStatus, 60000);
  }

  if (api()) boot(false);
  else {
    window.addEventListener("pywebviewready", () => boot(false));
    // pywebview 가 없으면(일반 브라우저) 미리보기 모드
    setTimeout(() => { if (!window.pywebview) boot(true); }, 900);
  }
  renderClock();
})();
