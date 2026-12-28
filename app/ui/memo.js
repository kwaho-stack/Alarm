/* 메모장 — 왼쪽 메모 목록(고정됨 · 오늘 · 지난 7일 · 이전) + 오른쪽 편집(제목 · 본문, 적으면 바로 자동 저장).
   목록에서 메모를 열면 종이가 목록을 덮고 왼쪽 틈에 책갈피만 남음(누르면 다시 펼침).
   데스크톱은 %LOCALAPPDATA%\OTAlarm\memos.json(로그인하면 계정과 동기화 → 다른 PC 에서도 그대로),
   미리보기(브라우저)는 브라우저 저장소. */
(function () {
  "use strict";

  const $ = (s) => document.querySelector(s);
  const pad = (n) => String(n).padStart(2, "0");
  const DAYS = "일월화수목금토";
  const ESC_MAP = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" };
  const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ESC_MAP[c]);
  const newId = () => "m" + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
  const TITLE_MAX = 100, BODY_MAX = 20000;

  // ---------- 상태 ----------
  let api = null, preview = true, loaded = false, wired = false;
  let D = { items: [] };          // [{id, title, body, pin, at}]
  let curId = null;               // 열어 둔 메모
  let q = "";                     // 검색어
  let signed = false;             // 로그인했는지(저장 위치 안내)
  let delArm = 0;                 // 삭제: 한 번 더 누르면(타이머 번호)
  let saveT = null, savedT = null;
  let covered = false;            // 메모를 열어 종이가 목록을 덮었는지(아니면 목록만 보임)
  const FS_MIN = 12, FS_MAX = 28, FS_DEF = 15;
  let fs = FS_DEF;                // 본문 글씨 크기(이 PC 에만 기억)

  const memoOf = (id) => D.items.find((m) => m.id === id) || null;
  const isEmpty = (m) => !m.title.trim() && !m.body.trim();
  const firstLine = (m) => (m.body.split("\n").find((l) => l.trim()) || "").trim();
  const nameOf = (m) => m.title.trim() || firstLine(m) || "새 메모";
  // 카드 미리보기(세 줄까지): 제목이 있으면 본문 첫 줄부터, 없으면(첫 줄이 이름) 그다음 줄부터
  function previewOf(m) {
    const lines = m.body.split("\n").map((l) => l.trim()).filter(Boolean);
    if (!m.title.trim()) lines.shift();
    return lines.slice(0, 3).join("\n").slice(0, 160) || "추가 내용 없음";
  }

  function norm(r) {
    const seen = new Set();
    const items = ((r && r.items) || []).filter((m) => m && m.id && !seen.has(m.id) && seen.add(m.id)).map((m) => ({
      id: String(m.id), title: String(m.title || "").slice(0, TITLE_MAX), body: String(m.body || "").slice(0, BODY_MAX),
      pin: +m.pin || 0, at: +m.at || 0,
    }));
    return { items };
  }

  // ---------- 저장 ----------
  async function load() {
    let r = null;
    if (preview || !api) { try { r = JSON.parse(localStorage.getItem("otalarm.memos") || "null"); } catch (e) { r = null; } }
    else { try { r = await api.memos_load(); } catch (e) { r = null; } }
    loaded = true;
    return norm(r || {});
  }
  function save() {
    clearTimeout(saveT);
    setSaved("saving");
    saveT = setTimeout(saveNow, 450);
  }
  async function saveNow() {
    clearTimeout(saveT); saveT = null;
    const out = { items: D.items.filter((m) => !isEmpty(m)) };
    let ok = true;
    if (preview || !api) { try { localStorage.setItem("otalarm.memos", JSON.stringify(out)); } catch (e) { ok = false; } }
    else { try { ok = !!(await api.memos_save(out)); } catch (e) { ok = false; } }
    setSaved(ok ? "ok" : "err");
  }
  // 서버에 올리는 건 파이썬이 몰아서(10초 쉬면) — 넘어가거나 나갈 때는 바로 올려 달라고
  async function flush() {
    if (saveT) await saveNow();
    if (!preview && api && api.memos_flush) { try { await api.memos_flush(); } catch (e) { /* 무시 */ } }
  }
  function setSaved(st) {
    const el = $("#mm-saved");
    if (!el) return;
    clearTimeout(savedT);
    // 글씨 없이 점만: 회색(깜빡) = 저장 중 · 초록 = 저장됨 · 빨강 = 저장 못 함. 글씨는 마우스를 올리면
    el.className = "mm-saved is-" + st;
    el.innerHTML = "<i></i>";
    el.title = st === "saving" ? "저장 중" : st === "err" ? "저장하지 못했어요"
      : signed ? "저장됨 · 로그인한 다른 기기에서도 그대로 보여요" : "이 PC에 저장됨 · 로그인하면 다른 기기에서도 볼 수 있어요";
  }

  // ---------- 날짜 ----------
  const dayStart = (t) => { const d = new Date(t); d.setHours(0, 0, 0, 0); return d.getTime(); };
  function shortWhen(t) {
    if (!t) return "";
    const d = new Date(t), now = Date.now();
    const days = Math.round((dayStart(now) - dayStart(t)) / 86400000);
    if (days <= 0) { const h = d.getHours(); return (h < 12 ? "오전 " : "오후 ") + ((h % 12) || 12) + ":" + pad(d.getMinutes()); }
    if (days === 1) return "어제";
    if (days < 7) return DAYS[d.getDay()] + "요일";
    if (d.getFullYear() === new Date(now).getFullYear()) return (d.getMonth() + 1) + "." + d.getDate();
    return String(d.getFullYear()).slice(2) + "." + (d.getMonth() + 1) + "." + d.getDate();
  }
  function longWhen(t) {
    if (!t) return "";
    const d = new Date(t), h = d.getHours();
    return (d.getFullYear() === new Date().getFullYear() ? "" : d.getFullYear() + "년 ") + (d.getMonth() + 1) + "월 " + d.getDate() + "일 (" + DAYS[d.getDay()] + ") " +
      (h < 12 ? "오전 " : "오후 ") + ((h % 12) || 12) + ":" + pad(d.getMinutes());
  }
  // ---------- 그리기 ----------
  const hl = (text) => {
    const t = esc(text);
    if (!q) return t;
    const k = esc(q).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    return t.replace(new RegExp(k, "gi"), (s) => "<mark>" + s + "</mark>");
  };
  function sorted() {
    return D.items.slice().sort((a, b) => (b.pin ? 1 : 0) - (a.pin ? 1 : 0) || (b.at - a.at));
  }
  let filter = "all";   // 위 탭: 전체 · 고정됨
  function visibleItems() {
    const k = q.toLowerCase();
    return sorted().filter((m) => (filter !== "pin" || m.pin || (covered && m.id === curId && !q)) &&
      (m.id === curId && isEmpty(m) ? !q : (!q || (m.title + "\n" + m.body).toLowerCase().includes(k))));
  }
  function setFilter(f) {
    if (f === filter) return;
    flush();
    filter = f;
    document.querySelectorAll("#mm-seg button").forEach((b) => {
      const on = b.dataset.f === f;
      b.classList.toggle("is-on", on); b.setAttribute("aria-selected", on ? "true" : "false");
    });
    const v = visibleItems().filter((m) => f !== "pin" || m.pin);
    if (!v.some((m) => m.id === curId)) { dropEmpty(null); curId = v.length ? v[0].id : curId; }
    render();
  }
  const PIN_SVG = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 4h6l-1 6 3 3H7l3-3-1-6zM12 13v7" /></svg>';

  function renderList() {
    const box = $("#mm-list");
    const items = visibleItems();
    const pins = items.some((m) => m.pin);          // 고정한 게 있을 때만 '고정됨 · 메모'로 나눔
    let html = "", last = "";
    items.forEach((m) => {
      const g = !pins ? "" : m.pin ? "고정됨" : "메모";
      if (g !== last) { html += '<div class="mm-grp">' + g + "</div>"; last = g; }
      html += '<button type="button" class="mm-it' + (m.id === curId ? " is-on" : "") + '" data-id="' + esc(m.id) + '">' +
        '<span class="mm-it__t">' + (m.pin ? '<span class="mm-it__pin">' + PIN_SVG + "</span>" : "") + hl(nameOf(m)) + "</span>" +
        '<span class="mm-it__m"><time>' + esc(shortWhen(m.at)) + '</time><span class="mm-it__p">' + hl(previewOf(m)) + "</span></span></button>";
    });
    if (!items.length && q) html = '<div class="mm-none"><b>‘' + esc(q) + '’</b><br>검색 결과가 없어요</div>';
    else if (!items.length && filter === "pin") html = '<div class="mm-none"><b>고정한 메모가 없어요</b><br>메모 위 핀 버튼을 누르면 여기에 모여요</div>';
    box.innerHTML = html;
    box.classList.toggle("is-find", !!q);
    const real = D.items.filter((m) => !isEmpty(m));
    $("#mm-n-all").textContent = real.length;
    $("#mm-n-pin").textContent = real.filter((m) => m.pin).length;
    $("#mm-seg").hidden = !real.length && filter === "all";
    placeMark();
  }

  // ---------- 메모 열기(종이가 목록을 덮음) · 목록으로 · 책갈피 ----------
  function cover(on) {
    on = !!on && !!memoOf(curId);
    if (on === covered) return;
    covered = on;
    $("#mm-body").classList.toggle("is-cover", on);
    $("#mm-peek").tabIndex = on ? 0 : -1;
    if (on) { renderEditor(); placeMark(true); return; }
    flush();
    dropEmpty(null);
    render();
  }
  // 책갈피를 목록에서 열어 둔 메모가 있는 높이에. 목록에서 안 보이는 자리면 목록을 그만큼 굴림
  function placeMark(jump) {
    const mark = $("#mm-mark"), box = $("#mm-list");
    if (!covered || !box.clientHeight) return;
    const it = box.querySelector(".mm-it.is-on");
    mark.hidden = !it;
    if (!it) return;
    const r = it.getBoundingClientRect(), b = box.getBoundingClientRect();
    if (r.top < b.top) box.scrollTop -= b.top - r.top + 8;
    else if (r.bottom > b.bottom) box.scrollTop += r.bottom - b.bottom + 8;
    const c = it.getBoundingClientRect(), top = $("#mm-body").getBoundingClientRect().top;
    if (jump === true) mark.style.transition = "none";
    mark.style.transform = "translateY(" + Math.round(c.top + c.height / 2 - top - 14) + "px)";
    if (jump === true) { void mark.offsetWidth; mark.style.transition = ""; }
  }

  // ---------- 글씨 크기 ----------
  function setSize(n, keep) {
    fs = Math.max(FS_MIN, Math.min(FS_MAX, Math.round(+n) || FS_DEF));
    const t = $("#mm-text"), at = t.scrollHeight ? t.scrollTop / t.scrollHeight : 0;
    t.style.setProperty("--mm-fs", fs + "px");
    if (at) t.scrollTop = at * t.scrollHeight;      // 보던 자리 그대로
    $("#mm-fs-n").textContent = fs;
    $("#mm-fs-dn").disabled = fs <= FS_MIN;
    $("#mm-fs-up").disabled = fs >= FS_MAX;
    if (!keep) { try { localStorage.setItem("otalarm.memo.fs", String(fs)); } catch (e) { /* 무시 */ } }
  }

  function renderEditor(focus) {
    const m = memoOf(curId);
    const has = D.items.some((x) => !isEmpty(x) || x.id === curId);
    $("#mm-body").classList.toggle("is-empty", !has);
    $("#mm-empty").hidden = has;
    $("#mm-list").hidden = !has;
    $("#mm-ed").hidden = !has || !m;
    if (!m) { cover(false); return; }
    disarm();
    if (!covered) return;     // 닫히는 종이에 다음 메모가 비치지 않게 보던 내용 그대로 둠(열 때 cover 가 채움)
    if ($("#mm-title").value !== m.title) $("#mm-title").value = m.title;
    if ($("#mm-text").value !== m.body) $("#mm-text").value = m.body;
    $("#mm-pin").classList.toggle("is-on", !!m.pin);
    $("#mm-pin").title = m.pin ? "고정 풀기" : "맨 위에 고정";
    renderMeta(m);
    if (focus === "title") $("#mm-title").focus({ preventScroll: true });
    else if (focus === "body") { const t = $("#mm-text"); t.focus({ preventScroll: true }); t.setSelectionRange(t.value.length, t.value.length); }
  }
  function renderMeta(m) {
    $("#mm-when").textContent = isEmpty(m) ? "새 메모" : longWhen(m.at);
    const n = m.body.length;
    $("#mm-count").textContent = n ? n.toLocaleString() + "자" : "";
  }
  function render(focus) {
    if (curId && !memoOf(curId)) { curId = null; cover(false); }   // 열어 둔 메모가 없어짐 → 목록으로
    if (!curId) { const f = visibleItems()[0]; curId = f ? f.id : null; }
    renderList();
    renderEditor(focus);
  }

  // ---------- 조작 ----------
  function dropEmpty(exceptId) {
    const before = D.items.length;
    D.items = D.items.filter((m) => m.id === exceptId || !isEmpty(m));
    return before !== D.items.length;
  }
  function select(id, focus) {
    if (id === curId) return;
    flush();
    dropEmpty(id);
    curId = id;
    render(focus);
  }
  function create() {
    q = ""; $("#mm-q").value = "";
    if (filter !== "all") setFilter("all");
    dropEmpty(null);
    const m = { id: newId(), title: "", body: "", pin: 0, at: Date.now() };
    D.items.push(m);
    curId = m.id;
    // 새 메모는 움직임 없이 바로 빈 종이로(목록이 흐려지는 동안 빈 카드가 끼어들어 카드들이 밀려 보였음)
    const body = $("#mm-body");
    body.classList.add("is-now");
    cover(true);              // 종이가 보여야 제목에 커서가 감
    render("title");
    placeMark(true);          // 첫 메모면 목록이 이제야 보임 → 자리 다시 잼
    void body.offsetWidth;
    body.classList.remove("is-now");
  }
  function edit(field, value) {
    const m = covered && memoOf(curId);   // 닫히는 종이에서 누른 건 무시(다른 메모가 바뀌지 않게)
    if (!m) return;
    m[field] = value;
    m.at = Date.now();
    renderList();
    renderMeta(m);
    save();
  }
  function disarm() {
    clearTimeout(delArm); delArm = 0;
    const b = $("#mm-del");
    if (b) { b.classList.remove("is-armed"); b.querySelector("span").textContent = ""; }
  }
  function remove() {
    const m = covered && memoOf(curId);
    if (!m) return;
    const b = $("#mm-del");
    if (!delArm && !isEmpty(m)) {
      b.classList.add("is-armed"); b.querySelector("span").textContent = "한 번 더 눌러 삭제";
      delArm = setTimeout(disarm, 3000);
      return;
    }
    disarm();
    const list = visibleItems();
    const i = list.findIndex((x) => x.id === m.id);
    const next = list[i + 1] || list[i - 1] || null;
    D.items = D.items.filter((x) => x.id !== m.id);
    curId = next ? next.id : null;
    cover(false);          // 지운 뒤에는 목록을 보여 줌
    render();
    saveNow().then(flush);
  }
  function togglePin() {
    const m = covered && memoOf(curId);
    if (!m) return;
    m.pin = m.pin ? 0 : Date.now();
    render();
    if (!isEmpty(m)) saveNow().then(flush);
  }
  async function copy() {
    const m = memoOf(curId);
    if (!m) return;
    const text = (m.title.trim() ? m.title.trim() + "\n\n" : "") + m.body;
    let ok = false;
    try { await navigator.clipboard.writeText(text); ok = true; } catch (e) {
      try { const t = $("#mm-text"); const s = t.selectionStart, e2 = t.selectionEnd; t.value = text; t.select(); ok = document.execCommand("copy"); t.value = m.body; t.setSelectionRange(s, e2); } catch (x) { ok = false; }
    }
    const b = $("#mm-copy");
    b.classList.toggle("is-done", ok);
    b.title = ok ? "복사했어요" : "복사하지 못했어요";
    setTimeout(() => { b.classList.remove("is-done"); b.title = "내용 복사"; }, 1400);
  }

  // 목록 글머리(- · • · 1.)는 Enter 치면 다음 줄에도 이어서, 글머리만 있는 줄에서 Enter 면 글머리 지움
  function bulletEnter(e) {
    const t = e.target;
    if (t.selectionStart !== t.selectionEnd) return false;
    const pos = t.selectionStart, v = t.value;
    const ls = v.lastIndexOf("\n", pos - 1) + 1;
    const line = v.slice(ls, pos);
    const m = line.match(/^(\s*)([-•*·□※]|\d{1,3}[.)])\s/);
    if (!m) return false;
    e.preventDefault();
    if (line.trim() === m[0].trim()) {               // 빈 글머리 줄 → 글머리 지우고 끝
      t.setRangeText("", ls, pos, "end");
    } else {
      let mark = m[2];
      const num = mark.match(/^(\d+)([.)])$/);
      if (num) mark = (+num[1] + 1) + num[2];
      t.setRangeText("\n" + m[1] + mark + " ", pos, pos, "end");
    }
    edit("body", t.value);
    return true;
  }

  function wire() {
    if (wired) return;
    wired = true;
    $("#mm-new").addEventListener("click", create);
    $("#mm-empty-new").addEventListener("click", create);
    $("#mm-list").addEventListener("click", (e) => {
      const b = e.target.closest(".mm-it");
      if (!b) return;
      select(b.dataset.id);
      cover(true);
      if (!e.detail) $("#mm-text").focus({ preventScroll: true });   // 자판으로 열었으면 바로 본문으로
    });
    $("#mm-peek").addEventListener("click", () => { cover(false); });
    // 글씨 크기 단추는 적던 자리(커서)를 빼앗지 않음
    document.querySelector(".mm-fs").addEventListener("mousedown", (e) => e.preventDefault());
    $("#mm-fs-dn").addEventListener("click", () => setSize(fs - 1));
    $("#mm-fs-up").addEventListener("click", () => setSize(fs + 1));
    $("#mm-fs-n").addEventListener("click", () => setSize(FS_DEF));
    let saved = FS_DEF;
    try { saved = localStorage.getItem("otalarm.memo.fs") || FS_DEF; } catch (e) { /* 무시 */ }
    setSize(saved, true);
    new ResizeObserver(() => placeMark(true)).observe($("#mm-body"));
    $("#mm-q").addEventListener("input", (e) => {
      q = e.target.value.trim();
      if (!q) { renderList(); return; }
      cover(false);                // 찾은 메모가 보이게
      const v = visibleItems();
      if (v.length) curId = v[0].id;   // Enter 로 열 메모 = 맨 앞(테두리로 표시)
      render();
    });
    $("#mm-q").addEventListener("keydown", (e) => {
      if (e.key === "Escape") { e.target.value = ""; q = ""; renderList(); }
      else if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); if (q && visibleItems().length) { cover(true); $("#mm-text").focus({ preventScroll: true }); } }
      else if (e.key === "ArrowDown") { e.preventDefault(); const it = document.querySelector(".mm-it"); if (it && !covered) it.focus(); }
    });
    $("#mm-title").addEventListener("input", (e) => edit("title", e.target.value.replace(/\n/g, " ")));
    $("#mm-title").addEventListener("keydown", (e) => {
      if (e.key === "Enter" || (e.key === "ArrowDown" && !e.isComposing)) {
        if (e.isComposing) return;
        e.preventDefault();
        const t = $("#mm-text"); t.focus(); t.setSelectionRange(0, 0);
      }
    });
    $("#mm-text").addEventListener("input", (e) => edit("body", e.target.value));
    $("#mm-text").addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { bulletEnter(e); return; }
      if (e.key === "Tab") {   // 들여쓰기
        e.preventDefault();
        e.target.setRangeText("  ", e.target.selectionStart, e.target.selectionEnd, "end");
        edit("body", e.target.value);
      }
    });
    $("#mm-pin").addEventListener("click", togglePin);
    document.querySelectorAll("#mm-seg button").forEach((b) => b.addEventListener("click", () => { cover(false); setFilter(b.dataset.f); }));
    $("#mm-copy").addEventListener("click", copy);
    $("#mm-del").addEventListener("click", remove);
    document.addEventListener("keydown", (e) => {
      if ($("#panel-memo").hidden) return;
      const mod = e.ctrlKey || e.metaKey;
      if (mod && (e.key === "n" || e.key === "N")) { e.preventDefault(); create(); }
      else if (mod && (e.key === "f" || e.key === "F")) { e.preventDefault(); $("#mm-q").focus(); $("#mm-q").select(); }
      else if (mod && (e.key === "s" || e.key === "S")) { e.preventDefault(); flush(); }
      else if (!covered && !mod && /^Arrow/.test(e.key) && !e.target.closest("input, textarea")) {
        // 목록: 화살표로 카드 옮겨 다니기(Enter 로 열기)
        const all = Array.from(document.querySelectorAll(".mm-it")); if (!all.length) return;
        e.preventDefault();
        const i = all.indexOf(document.activeElement), c = all[i];
        let to = all[0];
        if (c && (e.key === "ArrowLeft" || e.key === "ArrowRight")) to = all[i + (e.key === "ArrowRight" ? 1 : -1)];
        else if (c) {
          const dir = e.key === "ArrowDown" ? 1 : -1, far = (x) => Math.abs(x.offsetTop - c.offsetTop) * 100 + Math.abs(x.offsetLeft - c.offsetLeft);
          to = all.filter((x) => (x.offsetTop - c.offsetTop) * dir > 0).sort((a, b) => far(a) - far(b))[0];
        }
        if (to) { to.focus({ preventScroll: true }); to.scrollIntoView({ block: "nearest" }); }
      }
      else if (!e.target.closest("input, textarea") && (e.key === "ArrowDown" || e.key === "ArrowUp")) {
        const v = visibleItems(); if (!v.length) return;
        e.preventDefault();
        const i = v.findIndex((m) => m.id === curId);
        const n = v[Math.max(0, Math.min(v.length - 1, i + (e.key === "ArrowDown" ? 1 : -1)))];
        if (n) { select(n.id); const it = document.querySelector('.mm-it[data-id="' + n.id + '"]'); if (it) it.scrollIntoView({ block: "nearest" }); }
      }
    });
    // 창을 닫거나 숨기기 직전에 남은 저장
    window.addEventListener("beforeunload", () => { flush(); });
    // 날짜가 바뀌면(자정) '오늘 · 어제' 표시 다시
    setInterval(() => { if (!$("#panel-memo").hidden) renderList(); }, 60000);
  }

  // ---------- 바깥(app.js)에서 쓰는 것 ----------
  const Memo = {
    async init(apiObj, isPreview) {
      api = apiObj; preview = !!isPreview;
      wire();
      D = await load();
      render();
      setSaved("ok");
    },
    async show() {
      if (!loaded) { D = await load(); }
      render();
      if (!D.items.length) $("#mm-empty-new").focus();
    },
    hide() { dropEmpty(null); flush(); disarm(); },
    flush,
    setAccount(on) {
      if (signed === !!on) return;
      signed = !!on;
      const el = $("#mm-saved");
      if (el && el.classList.contains("is-ok")) setSaved("ok");
    },
    // 검색(search.js): 고정 · 최근 순(목록과 같은 순서). 오른쪽엔 찾은 낱말 둘레 글
    all() {
      return sorted().filter((m) => !isEmpty(m)).map((m) => ({ id: m.id, title: nameOf(m), text: m.body,
        right: (ws) => window.Find.snippet(m.title.trim() ? m.body : m.body.replace(firstLine(m), ""), ws) }));
    },
    openItem(id) {
      if (!memoOf(id)) return;
      q = ""; $("#mm-q").value = "";
      setFilter("all");
      select(id);
      render();
      cover(true);
    },
    // 다른 PC 에서 바뀐 메모가 들어옴 → 다시 불러옴(지금 적고 있는 메모는 적던 그대로 둠)
    async reload() {
      if (!loaded) return;
      if (saveT) await saveNow();
      const fresh = await load();
      const typing = document.activeElement && (document.activeElement.id === "mm-title" || document.activeElement.id === "mm-text");
      const mine = memoOf(curId);
      if (typing && mine && !fresh.items.some((m) => m.id === mine.id)) fresh.items.push(mine);
      D = fresh;
      if ($("#panel-memo").hidden) return;
      renderList();
      if (!typing) renderEditor();
    },
  };
  window.Memo = Memo;
})();
