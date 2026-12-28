/* 파일 찾기 — 이 컴퓨터의 파일·폴더 이름을 치는 즉시 찾기(Everything 같은 방식).
   이름 목록(색인)은 파이썬(filefind.py)이 만들고 이 PC 안에만 저장. 화면은 보이는 줄만 받아 그림(백만 개도 가볍게).
   목록은 가만히 있을 때 저절로 바뀌지 않음: 탭을 열 때·글씨를 치기 시작할 때만 바뀐 폴더를 읽어 한 번 반영(sync).
   - 띄어쓰기 = 모두 포함 · \ 나 / 가 든 낱말은 위치(경로)에서도 찾음
   - 칸 제목 경계를 끌면 너비 조절, 두 번 누르면 내용에 맞춤(너비 기억)
   - 두 번 누르기/Enter = 열기 · Ctrl+Enter = 폴더 열기 · Ctrl+C = 경로 복사 · 오른쪽 클릭 = 메뉴
   - 윈도우: 줄을 끌어 탐색기·바탕 화면에 놓으면 탐색기에서 끈 것과 같음(옮기기/복사) · 실제 아이콘
   미리보기(브라우저)는 예시 목록으로 동작. */
(function () {
  "use strict";

  const $ = (s) => document.querySelector(s);
  const $$ = (s) => Array.from(document.querySelectorAll(s));
  const ROW = 29, PAGE = 200;
  const ESC_MAP = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" };
  const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ESC_MAP[c]);
  const fmtN = (n) => Number(n || 0).toLocaleString("ko-KR");
  const pad = (n) => String(n).padStart(2, "0");
  const FOLDER = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 7.5A2.5 2.5 0 0 1 5.5 5h3.6l2 2.2h7.4A2.5 2.5 0 0 1 21 9.7v7.8a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 17.5z" fill="#f5b83d"/><path d="M3 10h18v7.5a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 17.5z" fill="#fcc955"/></svg>';
  // 실제 아이콘을 못 받을 때(맥·미리보기·받기 전) 대신 그리는 색 네모
  const FAM = {};
  [["hwp", "hwp hwpx hwt hml hwtx"], ["xls", "xls xlsx xlsm xlsb csv cell nxl ods"], ["ppt", "ppt pptx pptm pps ppsx show odp"],
    ["pdf", "pdf"], ["doc", "doc docx docm rtf odt"], ["txt", "txt md log ini json xml htm html"],
    ["img", "jpg jpeg png gif bmp tif tiff webp heic ico svg psd"], ["zip", "zip 7z rar alz egg tar gz tgz iso cab"],
    ["exe", "exe msi bat cmd com ps1 vbs scr app"], ["lnk", "lnk url"], ["media", "mp3 wav wma m4a aac flac ogg mp4 avi mkv mov wmv webm"]]
    .forEach(([f, xs]) => xs.split(" ").forEach((x) => { FAM[x] = f; }));
  const SELF_ICON = new Set(["exe", "lnk", "ico", "url", "msc", "cpl", "scr", "appref-ms"]);   // 파일마다 아이콘이 다른 것
  const COL_MIN = { c1: 120, c3: 72, c4: 112 };
  const COL_NAME = { 1: "이름", 2: "크기", 3: "크기" };

  // ---------- 상태 ----------
  let api = null, preview = false, wired = false, shown = false, started = false;
  let st = { state: "off" }, sep = "\\", isWin = true, canDrag = false;
  let q = "", cat = "", root = "", sort = "name", desc = false;   // 처음엔 Everything 처럼 이름 순
  let enterSeq = 0, settled = false, syncing = false, typedAt = 0, usedAt = 0;   // settled = 목록이 다 만들어진 뒤 한 번 찾음
  let ep = null, stale = false, paused = false, freeT = null, retryAt = 0, lastHtml = null;   // ep = 목록 번호(다르면 항목 번호를 못 씀)
  let gen = -1, total = 0, counts = {}, took = 0, more = false, seq = 0, searchedVer = -1, lastAuto = 0;
  let terms = [];                 // 이름에서 칠할 낱말(소문자)
  const pages = new Map();        // 쪽 번호 → 줄들 | "wait"
  const sel = new Set();          // 고른 항목 번호(k)
  let cur = -1, anchor = -1;      // 커서 줄 · Shift 기준 줄(줄 번호)
  const icons = new Map();        // 아이콘 spec → data URL | "" | null(받는 중)
  const iconWant = new Set();
  let iconT = null, pollT = null, searchT = null, paintQ = false;
  let W = { c1: 360, c3: 84, c4: 140 };
  let drag = null, resize = null;

  const ext = (n) => { const i = n.lastIndexOf("."); return i > 0 && i < n.length - 1 ? n.slice(i + 1).toLowerCase() : ""; };
  const full = (r) => r.fp || (r.p.endsWith(sep) ? r.p : r.p + sep) + r.n;   // fp = 드라이브(C:\ 등)
  function fmtSize(s) {
    if (s < 0) return "—";
    if (s < 1024) return fmtN(s) + " B";
    if (s < 1048576) return fmtN(Math.ceil(s / 1024)) + " KB";
    if (s < 1073741824) return (s / 1048576).toFixed(1) + " MB";
    return (s / 1073741824).toFixed(2) + " GB";
  }
  function fmtDate(m) {
    if (!m) return "";
    const d = new Date(m * 1000);
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
  }
  function ago(t) {
    const s = Math.max(0, Date.now() / 1000 - t);
    if (s < 90) return "방금";
    if (s < 3600) return Math.round(s / 60) + "분 전";
    if (s < 86400) return Math.round(s / 3600) + "시간 전";
    return Math.round(s / 86400) + "일 전";
  }
  const call = async (name, ...a) => { try { return await api[name](...a); } catch (e) { return null; } };

  // ---------- 이름 칠하기 ----------
  // 검색 문법(| ! "구절" * ? ext: size: …) 중 이름에 실제로 들어가는 글자만 골라 칠함
  function hlTerms(text) {
    const out = [];
    (text.match(/"[^"]*"|[^\s|]+/g) || []).forEach((tok) => {
      if (tok.startsWith("!")) return;
      let t = tok.toLowerCase();
      const fn = t.match(/^([a-z]+):(.*)$/);
      if (fn) { if (fn[1] !== "folder" && fn[1] !== "file") return; t = fn[2]; }
      if (t.startsWith('"')) { t = t.replace(/"/g, ""); if (t) out.push(t); return; }
      t = t.replace(/"/g, "");
      if (!t || /[\\/]/.test(t)) return;
      t.split(/[*?]+/).forEach((x) => { if (x) out.push(x); });
    });
    return out;
  }
  function hl(name) {
    if (!terms.length) return esc(name);
    const low = name.toLowerCase();
    if (low.length !== name.length) return esc(name);
    const on = new Uint8Array(name.length);
    terms.forEach((t) => { let i = low.indexOf(t); while (i >= 0) { on.fill(1, i, i + t.length); i = low.indexOf(t, i + t.length); } });
    let out = "", i = 0;
    while (i < name.length) {
      let j = i;
      while (j < name.length && on[j] === on[i]) j++;
      out += on[i] ? "<mark>" + esc(name.slice(i, j)) + "</mark>" : esc(name.slice(i, j));
      i = j;
    }
    return out;
  }

  // ---------- 아이콘 ----------
  function specOf(r) {
    if (r.drv) return "p" + r.fp;          // 드라이브는 실제 드라이브 아이콘
    if (r.d) return "f";
    const x = ext(r.n);
    return SELF_ICON.has(x) ? "p" + full(r) : "e" + (x ? "." + x : "");
  }
  function iconHtml(r) {
    const sp = specOf(r);
    let u = icons.get(sp);
    if (u === undefined && isWin && !preview) { icons.set(sp, null); iconWant.add(sp); u = null; }
    const x = ext(r.n), fam = r.d ? "dir" : FAM[x] || "";
    const label = r.d ? FOLDER : esc((x || "?").slice(0, 3).toUpperCase());
    return `<i class="ft ${fam}${u ? " has-img" : ""}" data-sp="${esc(sp)}">${label}${u ? `<img src="${u}" alt="">` : ""}</i>`;
  }
  function flushIcons() {
    iconT = null;
    if (!iconWant.size) return;
    const list = Array.from(iconWant).slice(0, 120);
    list.forEach((s) => iconWant.delete(s));
    call("ff_icons", list).then((res) => {
      res = res || {};
      list.forEach((s) => icons.set(s, res[s] || ""));
      lastHtml = null;
      $$("#fs-rows .ft").forEach((el) => {
        const u = icons.get(el.dataset.sp);
        if (u && !el.classList.contains("has-img")) { el.classList.add("has-img"); el.insertAdjacentHTML("beforeend", `<img src="${u}" alt="">`); }
      });
      if (icons.size > 4000) { for (const k of icons.keys()) { if (k[0] === "p") icons.delete(k); } }
      if (iconWant.size) iconT = setTimeout(flushIcons, 10);
    });
  }

  // ---------- 찾기 ----------
  function schedule(ms) { clearTimeout(searchT); searchT = setTimeout(() => run(false), ms == null ? 70 : ms); }
  async function run(keep) {
    const my = ++seq, ver = st.ver;
    terms = hlTerms(q);
    const r = await call("ff_search", q, cat, root, sort, desc);
    if (my !== seq || !r || r.wait) return;   // wait = 목록을 메모리에 올리는 중 → 다 되면 poll 이 다시 찾음
    // 보이는 줄까지 받은 뒤에 한 번에 바꿈(먼저 비우면 화면이 깜빡임)
    const fresh = new Map(), n = r.total || 0;
    if (n && r.gen >= 0) {
      const body = $("#fs-body"), h = body.clientHeight || 600;
      const top = keep ? Math.min(body.scrollTop, Math.max(0, n * ROW - h)) : 0;
      const a = Math.floor(Math.max(0, Math.floor(top / ROW) - 6) / PAGE), b = Math.floor(Math.min(n - 1, Math.ceil((top + h) / ROW) + 6) / PAGE);
      const nums = [];
      for (let i = a; i <= b; i++) nums.push(i);
      const got = await Promise.all(nums.map((i) => call("ff_rows", r.gen, i * PAGE, PAGE)));
      if (my !== seq) return;
      nums.forEach((i, j) => { if (got[j]) fresh.set(i, got[j]); });
    }
    searchedVer = ver; stale = false;
    gen = r.gen; total = n; counts = r.counts || {}; took = r.ms || 0; more = !!r.more;
    pages.clear();
    fresh.forEach((v, i) => pages.set(i, v));
    if (!keep || (ep !== null && r.ep !== ep)) { sel.clear(); cur = -1; anchor = -1; }
    ep = r.ep == null ? null : r.ep;
    if (keep && sel.size === 1) {          // 고른 파일의 줄 번호가 밀렸으면 따라감
      const k = sel.values().next().value;
      pages.forEach((pg, p) => { const j = pg.findIndex((x) => x.k === k); if (j >= 0) cur = anchor = p * PAGE + j; });
    }
    render(!keep);
  }
  // 그동안 바뀐 폴더만 읽고, 달라졌으면 한 번 다시 찾음. 그 사이 목록을 쓰기 시작했으면 줄을 움직이지 않음
  async function sync() {
    if (syncing) return;
    syncing = true;
    const t = Date.now();
    const r = await call("ff_sync");
    syncing = false;
    if (r && r.changed && shown && !paused && usedAt < t) run(true);
  }
  function loadPage(p) {
    if (pages.has(p) || gen < 0) return;
    pages.set(p, "wait");
    const g = gen;
    call("ff_rows", g, p * PAGE, PAGE).then((rows) => {
      if (g !== gen) return;
      if (!rows) {                       // 그 사이 목록이 새로 만들어졌거나 결과를 비움 → 다시 찾기
        pages.delete(p);
        if (Date.now() - retryAt > 1000) { retryAt = Date.now(); run(true); }
        return;
      }
      pages.set(p, rows);
      paint();
    });
  }
  const rowAt = (i) => { const pg = pages.get(Math.floor(i / PAGE)); return Array.isArray(pg) ? pg[i % PAGE] || null : null; };

  // ---------- 그리기 ----------
  function render(top) {
    const body = $("#fs-body");
    $("#fs-spacer").style.height = total * ROW + "px";
    if (top) body.scrollTop = 0;
    $$("#fs-seg b").forEach((b) => { const n = counts[b.dataset.n]; b.textContent = gen >= 0 && n != null ? fmtN(n) : ""; });
    $("#fs-cnt").innerHTML = gen < 0 ? "" : q.trim() ? `<b>${fmtN(total)}${more ? "+" : ""}</b>개 · ${(took / 1000).toFixed(2)}초` : `전체 <b>${fmtN(total)}</b>개`;
    $("#fs-x").hidden = !q;
    empty();
    paint();
  }
  function paint() {
    if (paintQ) return;
    paintQ = true;
    requestAnimationFrame(() => { paintQ = false; paintNow(); });
  }
  function paintNow() {
    const body = $("#fs-body"), box = $("#fs-rows");
    if (!body || !box) return;
    const top = body.scrollTop, h = body.clientHeight || 600;
    const a = Math.max(0, Math.floor(top / ROW) - 6), b = Math.min(total, Math.ceil((top + h) / ROW) + 6);
    let html = "";
    for (let i = a; i < b; i++) {
      if (i % PAGE === 0 || i === a) loadPage(Math.floor(i / PAGE));
      const r = rowAt(i);
      const cls = "fs-row" + (i % 2 ? " odd" : "") + (i === cur ? " cur" : "");
      if (!r) { html += `<div class="${cls}" style="top:${i * ROW}px"></div>`; continue; }
      html += `<div class="${cls}${sel.has(r.k) ? " sel" : ""}${r.a ? "" : " gone"}" data-i="${i}" data-k="${r.k}" style="top:${i * ROW}px">` +
        `<span class="n">${iconHtml(r)}<span title="${esc(r.n)}">${hl(r.n)}</span></span>` +
        `<span class="p" title="${esc(r.p)}">${esc(r.p)}</span>` +
        `<span class="s">${fmtSize(r.s)}</span><span class="d">${fmtDate(r.m)}</span></div>`;
    }
    if (html !== lastHtml) { lastHtml = html; box.innerHTML = html; }   // 그대로면 다시 그리지 않음
    if (iconWant.size && !iconT) iconT = setTimeout(flushIcons, 30);
  }
  function empty() {
    const el = $("#fs-empty");
    const busy = st.state === "scanning" || st.state === "loading";
    let html = "";
    if (st.state === "locked") {
      html = "<h3>지금은 쓸 수 없는 버전이에요</h3>";
    } else if (!q.trim()) {
      if (total > 0) {
        html = "";                          // 전체 목록이 보임(Everything 처럼)
      } else if (busy) {
        const sc = st.scan || {};
        const pct = sc.total ? Math.min(100, ((sc.done || 0) + (sc.part || 0)) / sc.total * 100) : 3;
        html = `<div class="ic"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg></div>` +
          `<h3>${st.state === "loading" ? "파일 목록을 읽고 있어요" : "이 컴퓨터의 파일 목록을 만들고 있어요"}</h3>` +
          `<p>처음 한 번만 몇 분 걸려요. 만드는 동안에도 바로 찾을 수 있어요.<br>목록은 이 PC 안에만 저장되고 밖으로 보내지 않아요.</p>` +
          `<div class="bar"><i style="width:${pct.toFixed(1)}%"></i></div>`;
      } else {
        html = `<div class="ic"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg></div>` +
          `<h3>${cat ? "이 종류의 파일이 없어요" : "아직 찾은 파일이 없어요"}</h3>` +
          `<p>띄어쓰기로 여러 낱말을 넣으면 모두 들어간 것만 · 예) <kbd>보고서 2026</kbd><br>` +
          `<kbd>${esc(sep)}</kbd> 를 넣으면 위치에서도 찾아요 · 예) <kbd>공유${esc(sep)} 양식</kbd><br>` +
          `<kbd>|</kbd> 또는 · <kbd>!</kbd> 빼기 · <kbd>*.hwp</kbd> · <kbd>ext:hwp;pdf</kbd> · <kbd>size:&gt;10mb</kbd> · <kbd>dm:today</kbd></p>`;
      }
    } else if (gen >= 0 && total === 0) {
      html = `<h3>‘${esc(q.trim())}’에 맞는 ${cat ? "항목이" : "파일이"} 없어요</h3><p>` +
        (busy ? "아직 목록을 만드는 중이라 조금 뒤에 나올 수 있어요." : cat ? "종류를 ‘전체’로 바꿔 보세요." : "다른 낱말로 찾아보세요.") + "</p>";
    }
    el.innerHTML = html;
    el.hidden = !html;
  }
  function foot() {
    const dot = $("#fs-dot"), t = $("#fs-stat");
    const busy = st.state === "scanning" || st.state === "loading";
    dot.classList.toggle("busy", busy);
    const drv = (st.roots || []).map((r) => (isWin ? r.replace(/\\$/, "") : r.split("/").pop() || r)).join(" ");
    if (st.state === "locked") t.textContent = "지금은 쓸 수 없는 버전이에요";
    else if (st.state === "loading") t.textContent = "저장해 둔 목록 읽는 중…";
    else if (st.state === "scanning") t.textContent = `목록 만드는 중 · ${fmtN(st.count)}개 · ${(st.scan && st.scan.root) || ""}`;
    else if (st.state === "ready") t.textContent = `파일 ${fmtN(st.count)}개 · ${drv} · ${st.rescanning ? "다시 훑는 중…" : isWin ? (st.missed ? "빠진 파일이 있을 수 있어요" : "검색할 때 바뀐 파일 반영") : ago(st.updated) + " 갱신"}`;
    else t.textContent = "목록 준비 중…";
    $("#fs-rescan").hidden = st.state !== "ready" || !!st.rescanning;
    dot.classList.toggle("busy", busy || !!st.rescanning);
    // 드라이브 고르기
    const sel2 = $("#fs-drv");
    const want = ["", ...(st.roots || [])];
    const have = Array.from(sel2.options).map((o) => o.value);
    if (want.join("|") !== have.join("|")) {
      sel2.innerHTML = want.map((r) => `<option value="${esc(r)}">${r ? esc(isWin ? r.replace(/\\$/, "") + " 드라이브" : (/\/Applications$/.test(r) ? "응용 프로그램" : "홈 폴더")) : "모든 드라이브"}</option>`).join("");
      sel2.value = root;
    }
  }

  // ---------- 상태 따라가기(보이는 동안 1초마다) ----------
  async function poll() {
    const s = await call("ff_status");
    if (s) {
      st = Object.assign(st, s);
      if (st.state === "parked" && shown && !paused) { settled = false; await call("ff_start"); st.state = "loading"; }
      foot();
      if (!q.trim()) empty();
      if (st.state === "ready") {
        // 다 만들어진 뒤에는 저절로 다시 찾지 않음(처음 한 번과 '다시 훑기'가 끝났을 때만)
        if (!settled) { settled = true; run(true).then(sync); }
        else if (ep !== null && st.ep !== ep) run(true);
      } else if (st.ver !== searchedVer) {
        // 처음 목록을 만드는 중: 검색어가 있으면 2.5초마다, 전체 목록은 15초마다
        const now = Date.now(), gap = q.trim() ? 2500 : 15000;
        if (now - lastAuto >= gap) { lastAuto = now; run(true); }
      }
    }
    clearTimeout(pollT);
    if (shown && !paused) pollT = setTimeout(poll, st.state === "loading" ? 120 : 1000);
  }
  // 탭에 들어올 때(또는 창이 다시 뜰 때): 내려 둔 목록을 메모리에 올림. 그동안 지난 목록은 그대로 보임
  async function enter() {
    const my = ++enterSeq;
    const s = await call("ff_start");
    if (my !== enterSeq || !shown || paused) return;
    if (s) {
      st = s;
      sep = s.sep || sep;
      isWin = s.win !== false;
      canDrag = !!s.drag;
    }
    foot(); empty();
    settled = st.state === "ready";
    if (st.state !== "loading") {
      const first = gen < 0 ? run(false) : stale || (ep !== null && st.ep !== ep) ? run(true) : null;   // 처음 열면 전체 목록 · 비워 둔 결과는 다시
      if (settled) Promise.resolve(first).then(sync);
    }
    poll();
  }

  // ---------- 고르기 · 열기 ----------
  function keys() {
    if (sel.size) return Array.from(sel);
    const r = rowAt(cur);
    return r ? [r.k] : [];
  }
  function selRows() {
    const out = [];
    pages.forEach((pg) => { if (Array.isArray(pg)) pg.forEach((r) => { if (sel.has(r.k)) out.push(r); }); });
    if (!out.length) { const r = rowAt(cur); if (r) out.push(r); }
    return out;
  }
  function pick(i, e) {
    const r = rowAt(i);
    if (!r) return;
    if (e && (e.ctrlKey || e.metaKey)) {
      if (sel.has(r.k)) sel.delete(r.k); else sel.add(r.k);
      anchor = i;
    } else if (e && e.shiftKey && anchor >= 0) {
      sel.clear();
      const [a, b] = anchor < i ? [anchor, i] : [i, anchor];
      for (let j = a; j <= b; j++) { const x = rowAt(j); if (x) sel.add(x.k); }
    } else {
      sel.clear(); sel.add(r.k); anchor = i;
    }
    cur = i;
    restyle();
  }
  // 고르기만 바뀔 때는 줄을 새로 그리지 않고 표시만 바꿈(두 번 누르기 도중 줄이 바뀌어 놓치지 않게)
  function restyle() {
    lastHtml = null;
    $$("#fs-rows .fs-row").forEach((el) => {
      const i = el.dataset.i == null ? -1 : +el.dataset.i;
      el.classList.toggle("cur", i === cur);
      if (el.dataset.k != null) el.classList.toggle("sel", sel.has(+el.dataset.k));
    });
  }
  function moveTo(i, e) {
    if (!total) return;
    i = Math.max(0, Math.min(total - 1, i));
    const body = $("#fs-body");
    if (i * ROW < body.scrollTop) body.scrollTop = i * ROW;
    else if ((i + 1) * ROW > body.scrollTop + body.clientHeight) body.scrollTop = (i + 1) * ROW - body.clientHeight;
    if (!rowAt(i)) { loadPage(Math.floor(i / PAGE)); cur = i; paint(); return; }
    pick(i, e && e.shiftKey ? { shiftKey: true } : null);
  }
  // 고른 파일에 할 일. 목록이 그 사이 통째로 바뀌었으면 파이썬이 거절하고, 화면은 곧 새로 찾음(poll)
  const act = (name) => { const k = keys(); if (k.length) call(name, k, ep); };
  const open = () => act("ff_open");
  const reveal = () => act("ff_reveal");
  async function copy(what) {
    const text = selRows().map((r) => (what === "name" ? r.n : full(r))).join("\r\n");
    if (!text) return;
    try { await navigator.clipboard.writeText(text); } catch (e) {
      const t = document.createElement("textarea");
      t.value = text; t.style.position = "fixed"; t.style.opacity = "0";
      document.body.appendChild(t); t.select();
      try { document.execCommand("copy"); } catch (x) { /* 무시 */ }
      t.remove();
    }
    const c = $("#fs-cnt"), old = c.innerHTML;
    c.innerHTML = `<b>${what === "name" ? "이름" : "경로"}</b>를 복사했어요`;
    setTimeout(() => { if (c.innerHTML.endsWith("복사했어요")) c.innerHTML = old; }, 1300);
  }

  // ---------- 오른쪽 클릭 메뉴 ----------
  function menu(x, y) {
    const m = $("#fs-ctx");
    const n = keys().length;
    m.innerHTML =
      `<button type="button" data-a="open">열기<em>Enter</em></button>` +
      `<button type="button" data-a="reveal">폴더 열기<em>Ctrl+Enter</em></button><hr>` +
      `<button type="button" data-a="path">${n > 1 ? `경로 ${n}개 복사` : "경로 복사"}<em>Ctrl+C</em></button>` +
      `<button type="button" data-a="name">이름 복사</button>` +
      (canDrag ? `<hr><button type="button" data-a="shell">Windows 메뉴 더 보기<em>Shift+F10</em></button>` : "");
    m.hidden = false;
    const w = m.offsetWidth, h = m.offsetHeight;
    m.style.left = Math.min(x, innerWidth - w - 8) + "px";
    m.style.top = Math.min(y, innerHeight - h - 8) + "px";
  }
  const closeMenu = () => { $("#fs-ctx").hidden = true; };

  // ---------- 칸 너비 ----------
  function applyCols() {
    const p = $("#panel-files");
    p.style.setProperty("--c1", W.c1 + "px");
    p.style.setProperty("--c3", W.c3 + "px");
    p.style.setProperty("--c4", W.c4 + "px");
  }
  function saveCols() { try { localStorage.setItem("otalarm.fs.cols", JSON.stringify(W)); } catch (e) { /* 무시 */ } }
  function fitCol(g) {
    const sel2 = g === 1 ? "#fs-rows .n > span" : g === 2 ? "#fs-rows .s" : "#fs-rows .d";
    let mx = 0;
    $$(sel2).forEach((el) => { mx = Math.max(mx, el.scrollWidth); });
    if (!mx) return;
    if (g === 1) W.c1 = Math.round(Math.max(COL_MIN.c1, Math.min(mx + 18 + 7 + 22, tableW() - W.c3 - W.c4 - 160, $("#fs-table").clientWidth * 0.46)));
    else if (g === 2) W.c3 = Math.max(COL_MIN.c3, mx + 22);
    else W.c4 = Math.max(COL_MIN.c4, mx + 22);
    applyCols(); saveCols();
  }
  const tableW = () => $("#fs-table").clientWidth - 24;
  function startResize(e, g) {
    e.preventDefault(); e.stopPropagation();
    const grip = e.currentTarget;
    grip.classList.add("on");
    resize = { g, x: e.clientX, w: Object.assign({}, W), grip };
    document.body.classList.add("fs-resizing");
    const t = $("#fs-table").getBoundingClientRect();
    const gd = $("#fs-guide");
    gd.style.top = t.top + "px"; gd.style.height = t.height + "px";
    gd.hidden = false;
    moveResize(e);
  }
  function moveResize(e) {
    const { g, x, w } = resize;
    const dx = e.clientX - x;
    if (g === 1) W.c1 = Math.round(Math.max(COL_MIN.c1, Math.min(w.c1 + dx, tableW() - W.c3 - W.c4 - 120, ($("#fs-table").clientWidth * 0.46))));
    else if (g === 2) W.c3 = Math.round(Math.max(COL_MIN.c3, Math.min(w.c3 - dx, 320)));
    else {
      const c3 = Math.max(COL_MIN.c3, Math.min(w.c3 + dx, w.c3 + w.c4 - COL_MIN.c4));
      W.c3 = Math.round(c3); W.c4 = Math.round(w.c3 + w.c4 - c3);
    }
    applyCols();
    const r = resize.grip.getBoundingClientRect();
    const gx = r.left + r.width / 2;
    $("#fs-guide").style.left = gx - 1 + "px";
    const tip = $("#fs-tip");
    const v = g === 1 ? W.c1 : W.c3;
    tip.textContent = `${COL_NAME[g]} 칸 ${v}px`;
    tip.hidden = false;
    const tb = $("#fs-table").getBoundingClientRect();
    tip.style.left = gx + 8 + "px"; tip.style.top = tb.top + 38 + "px";
  }
  function endResize() {
    resize.grip.classList.remove("on");
    resize = null;
    document.body.classList.remove("fs-resizing");
    $("#fs-guide").hidden = true; $("#fs-tip").hidden = true;
    saveCols();
  }

  // ---------- 조작 ----------
  function wire() {
    if (wired) return;
    wired = true;
    const body = $("#fs-body");
    body.insertAdjacentHTML("beforeend", '<div id="fs-rows"></div>');
    try { const c = JSON.parse(localStorage.getItem("otalarm.fs.cols") || "null"); if (c && c.c1) W = { c1: Math.max(COL_MIN.c1, +c.c1 || 360), c3: Math.max(COL_MIN.c3, +c.c3 || 84), c4: Math.max(COL_MIN.c4, +c.c4 || 140) }; } catch (e) { /* 무시 */ }
    try { const s = JSON.parse(localStorage.getItem("otalarm.fs.sort2") || "null"); if (s && s.sort) { sort = s.sort; desc = !!s.desc; } } catch (e) { /* 무시 */ }
    applyCols(); markSort();

    const inp = $("#fs-q");
    inp.addEventListener("input", () => {
      // 치기 시작할 때 한 번만(빈칸에서 첫 글자, 또는 5초 넘게 쉬었다가) 바뀐 폴더를 읽음 — 글자마다 읽지 않음
      const now = Date.now(), begin = !q || now - typedAt > 5000;
      typedAt = now;
      q = inp.value; $("#fs-x").hidden = !q; schedule();
      if (begin && q) sync();
    });
    inp.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && inp.value) { e.preventDefault(); inp.value = ""; q = ""; run(false); }
      else if (e.key === "ArrowDown" && total) { e.preventDefault(); body.focus(); moveTo(cur < 0 ? 0 : cur + 1); }
      else if (e.key === "Enter" && total) { e.preventDefault(); if (cur < 0) moveTo(0); if (e.ctrlKey) reveal(); else open(); }
    });
    $("#fs-x").addEventListener("click", () => { inp.value = ""; q = ""; run(false); inp.focus(); });
    $("#fs-drv").addEventListener("change", (e) => { root = e.target.value; run(false); });
    $("#fs-seg").addEventListener("click", (e) => {
      const b = e.target.closest("button[data-c]");
      if (!b) return;
      cat = b.dataset.c;
      $$("#fs-seg button").forEach((x) => x.classList.toggle("on", x === b));
      run(false);
    });
    $("#fs-rescan").addEventListener("click", () => { call("ff_rescan"); setTimeout(poll, 300); });

    // 칸 제목: 누르면 정렬, 경계를 끌면 너비
    $$("#fs-head .fs-grip").forEach((g) => {
      g.addEventListener("mousedown", (e) => { if (e.button === 0) startResize(e, +g.dataset.g); });
      g.addEventListener("click", (e) => e.stopPropagation());
      g.addEventListener("dblclick", (e) => { e.stopPropagation(); fitCol(+g.dataset.g); });
    });
    $$("#fs-head > span").forEach((h) => h.addEventListener("click", () => {
      const s = h.dataset.s;
      if (sort === s) desc = !desc; else { sort = s; desc = s === "mtime" || s === "size"; }
      try { localStorage.setItem("otalarm.fs.sort2", JSON.stringify({ sort, desc })); } catch (e) { /* 무시 */ }
      markSort();
      run(false);
    }));

    // 목록
    ["mousedown", "wheel", "keydown"].forEach((t) => body.addEventListener(t, () => { usedAt = Date.now(); }, { passive: true, capture: true }));
    body.addEventListener("scroll", () => { closeMenu(); paint(); }, { passive: true });
    body.addEventListener("dragstart", (e) => e.preventDefault());
    body.addEventListener("mousedown", (e) => {
      const row = e.target.closest(".fs-row[data-i]");
      if (!row) return;
      const i = +row.dataset.i, k = +row.dataset.k;
      if (e.button === 2) { if (!sel.has(k)) pick(i, null); return; }
      if (e.button !== 0) return;
      if (sel.has(k) && !e.ctrlKey && !e.shiftKey && !e.metaKey) { cur = i; drag = { x: e.clientX, y: e.clientY, i, k, late: true }; return; }
      pick(i, e);
      drag = { x: e.clientX, y: e.clientY, i, k };
    });
    body.addEventListener("dblclick", (e) => { if (e.target.closest(".fs-row[data-i]")) open(); });
    body.addEventListener("contextmenu", (e) => {
      if (!e.target.closest(".fs-row[data-i]")) return;
      e.preventDefault();
      menu(e.clientX, e.clientY);
    });
    body.addEventListener("keydown", (e) => {
      const pageN = Math.max(1, Math.floor(body.clientHeight / ROW) - 1);
      if (e.key === "ArrowDown") { e.preventDefault(); moveTo(cur + 1, e); }
      else if (e.key === "ArrowUp") { e.preventDefault(); if (cur <= 0 && !e.shiftKey) inp.focus(); else moveTo(cur - 1, e); }
      else if (e.key === "PageDown") { e.preventDefault(); moveTo(cur + pageN, e); }
      else if (e.key === "PageUp") { e.preventDefault(); moveTo(cur - pageN, e); }
      else if (e.key === "Home") { e.preventDefault(); moveTo(0, e); }
      else if (e.key === "End") { e.preventDefault(); moveTo(total - 1, e); }
      else if (e.key === "Enter") { e.preventDefault(); if (e.ctrlKey) reveal(); else open(); }
      else if ((e.ctrlKey || e.metaKey) && (e.key === "c" || e.key === "C")) { e.preventDefault(); copy(e.shiftKey ? "name" : "path"); }
      else if (e.key === "F10" && e.shiftKey || e.key === "ContextMenu") {
        e.preventDefault();
        const r = body.querySelector(".fs-row.cur") || body.querySelector(".fs-row.sel");
        const b = r ? r.getBoundingClientRect() : body.getBoundingClientRect();
        menu(b.left + 40, b.bottom);
      } else if (e.key === "Escape") { $("#fs-q").focus(); }
      else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) { inp.focus(); }   // 글자를 치면 검색창으로
    });
    document.addEventListener("mousemove", (e) => {
      if (resize) { moveResize(e); return; }
      if (!drag) return;
      if (!(e.buttons & 1)) { drag = null; return; }
      if (Math.abs(e.clientX - drag.x) + Math.abs(e.clientY - drag.y) < 6) return;
      const d = drag;
      drag = null;
      if (!canDrag) return;
      if (!sel.has(d.k)) pick(d.i, null);
      act("ff_drag");   // 윈도우 끌어 놓기(탐색기와 같은 옮기기/복사)
    });
    document.addEventListener("mouseup", (e) => {
      if (resize) { endResize(); return; }
      if (drag && drag.late) { const i = drag.i; drag = null; pick(i, e); return; }   // 고른 줄을 끌지 않고 눌렀다 뗌 → 그 줄만
      drag = null;
    });
    // 메뉴
    $("#fs-ctx").addEventListener("click", (e) => {
      const b = e.target.closest("button[data-a]");
      if (!b) return;
      closeMenu();
      const a = b.dataset.a;
      if (a === "open") open();
      else if (a === "reveal") reveal();
      else if (a === "path") copy("path");
      else if (a === "name") copy("name");
      else if (a === "shell") act("ff_menu");
    });
    document.addEventListener("mousedown", (e) => { if (!e.target.closest("#fs-ctx")) closeMenu(); }, true);
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeMenu(); });
    window.addEventListener("blur", closeMenu);
    window.addEventListener("resize", () => { if (shown) paint(); });
    window.addEventListener("focus", () => window.Files.resume());   // 알림을 놓쳐도 창을 쓰면 다시 따라감
  }
  function markSort() {
    $$("#fs-head > span").forEach((h) => {
      h.classList.toggle("srt", h.dataset.s === sort);
      h.classList.toggle("asc", h.dataset.s === sort && !desc);
    });
  }

  // ---------- 미리보기(브라우저)용 예시 목록 ----------
  function fakeApi() {
    const now = Math.floor(Date.now() / 1000);
    const D = [
      ["C:\\Users\\user\\Desktop", "보고서", 1], ["C:\\Users\\user\\Documents\\업무\\2026", "2026 업무보고서 최종.hwpx", 0, 86000],
      ["C:\\Users\\user\\Documents\\업무\\주간", "주간보고서_12월3주.xlsx", 0, 36000], ["D:\\공유\\기획팀\\연말", "연말 성과 보고서 v2.pptx", 0, 4200000],
      ["C:\\Users\\user\\Downloads", "보고서_참고자료.pdf", 0, 1800000], ["D:\\공유\\양식", "보고서 양식.hwp", 0, 52000],
      ["C:\\Users\\user\\Documents\\출장", "출장 보고서.docx", 0, 28000], ["C:\\Users\\user\\Pictures\\2026-11", "회의 보고서 사진.jpg", 0, 3100000],
      ["D:\\백업\\2025", "보고서 모음.zip", 0, 18600000], ["D:\\백업", "보고서_2025", 1], ["D:\\공유\\기획팀\\2026 상반기", "상반기 결과보고서.hwp", 0, 61000],
      ["C:\\Users\\user\\Documents\\예산", "예산 집행 보고서.xlsx", 0, 112000], ["C:\\Program Files\\Hnc\\Office", "Hwp.exe", 0, 5300000],
      ["C:\\Users\\user\\AppData\\Roaming\\Microsoft\\Windows\\Recent", "보고서 양식.hwp.lnk", 0, 1000], ["C:\\Users\\user\\Music", "회의 녹음 보고서.m4a", 0, 9100000],
    ];
    for (let i = 0; i < 3000; i++) D.push([`D:\\자료\\${2020 + (i % 7)}`, `자료_${String(i).padStart(4, "0")}${i % 9 === 0 ? " 보고서" : ""}.${["hwp", "xlsx", "pdf", "txt", "jpg"][i % 5]}`, 0, (i * 7919) % 900000]);
    const all = D.map((d, k) => ({ k, p: d[0], n: d[1], d: !!d[2], s: d[2] ? -1 : d[3], m: now - k * 3700 - (k % 13) * 86400, a: true }));
    const CAT = { doc: "hwp hwpx xlsx pptx pdf docx txt", img: "jpg png", zip: "zip", exe: "exe lnk", media: "m4a mp3 mp4" };
    const catOf = (r) => { if (r.d) return "folder"; const x = ext(r.n); for (const c in CAT) { if (CAT[c].split(" ").includes(x)) return c; } return ""; };
    let last = [], g = 0;
    const status = () => ({ state: "ready", count: all.length, ver: 1, updated: now - 30, roots: ["C:\\", "D:\\"], scan: {} });
    return {
      ff_start: async () => Object.assign(status(), { sep: "\\", win: true, drag: false }),
      ff_status: async () => status(),
      ff_search: async (qq, c, r, s, d) => {
        const ts = qq.toLowerCase().split(/\s+/).filter(Boolean);
        const counts = { all: 0, folder: 0, doc: 0, img: 0, zip: 0, exe: 0, media: 0 };
        const hit = all.filter((x) => {
          const nm = x.n.toLowerCase(), fp = (x.p + "\\" + x.n).toLowerCase();
          if (r && !fp.startsWith(r.toLowerCase())) return false;
          if (!ts.every((t) => (/[\\/]/.test(t) ? fp.includes(t.replace(/\//g, "\\")) : nm.includes(t)))) return false;
          const cc = catOf(x); counts.all++; if (cc) counts[cc]++;
          return !c || cc === c;
        });
        const key = { name: (x) => x.n.toLowerCase(), path: (x) => x.p.toLowerCase(), size: (x) => x.s, mtime: (x) => x.m }[s] || ((x) => x.m);
        hit.sort((a, b) => (key(a) < key(b) ? -1 : key(a) > key(b) ? 1 : 0) * (d ? -1 : 1));
        if (s === "name") hit.sort((a, b) => (b.d ? 1 : 0) - (a.d ? 1 : 0));
        if (!ts.length && (!c || c === "folder")) {
          const drv = ["C:\\", "D:\\"].filter((x) => !r || x === r).map((x, i) => ({ k: -(i + 1), n: x.slice(0, 2), p: "", fp: x, d: true, drv: true, s: -1, m: now - 99999, a: true }));
          hit.unshift(...drv); counts.all += drv.length; counts.folder += drv.length;
        }
        last = hit; g++;
        return { gen: g, total: hit.length, counts, ms: 0.4, more: false };
      },
      ff_rows: async (gg, start, count) => (gg !== g ? null : last.slice(start, start + count)),
      ff_icons: async () => ({}), ff_open: async () => true, ff_reveal: async () => true,
      ff_drag: async () => false, ff_menu: async () => false, ff_rescan: async () => true, ff_release: async () => { g++; return true; },
      ff_sync: async () => ({ changed: false }),
    };
  }

  // ---------- 밖에서 부르는 것 ----------
  window.Files = {
    init(a, isPreview) {
      preview = !!isPreview;
      api = preview ? fakeApi() : a;
      wire();
    },
    show() {
      shown = true;
      wire();
      clearTimeout(pollT);
      clearTimeout(freeT);
      started = true;
      paused = false;
      enter();
      setTimeout(() => { const i = $("#fs-q"); if (i && !$("#panel-files").hidden) { i.focus(); i.select(); } }, 30);
      paint();
    },
    // 왼쪽 위 검색칸에서 넘어옴(show 다음에 부름): 드라이브·종류 고른 것은 풀고 그 낱말로 찾음
    find(text) {
      q = text;
      $("#fs-q").value = text;
      root = ""; $("#fs-drv").value = "";
      cat = ""; $$("#fs-seg button").forEach((x) => x.classList.toggle("on", !x.dataset.c));
      schedule(0);
    },
    hide() {
      shown = false;
      clearTimeout(pollT);
      closeMenu();
      // 다른 탭에 10초 넘게 있으면 목록을 메모리에서 내림. 금방 돌아오면 그대로
      clearTimeout(freeT);
      if (started) freeT = setTimeout(() => { stale = true; seq++; call("ff_release"); }, 10000);
    },
    // 창이 트레이로 내려감 / 다시 뜸(파이썬이 부름)
    pause() { paused = true; stale = gen >= 0; clearTimeout(pollT); closeMenu(); },
    resume() {
      if (!paused) return;
      paused = false;
      if (!shown) return;
      enter();
    },
  };
})();
