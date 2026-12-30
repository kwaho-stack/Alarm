/* 파일 찾기 — 이 컴퓨터의 파일·폴더 이름을 치는 즉시 찾기(Everything 같은 방식).
   이름 목록(색인)은 파이썬(filefind.py)이 만들고 이 PC 안에만 저장. 화면은 보이는 줄만 받아 그림(백만 개도 가볍게).
   목록은 가만히 있을 때 저절로 바뀌지 않음: 탭을 열 때·글씨를 치기 시작할 때만 바뀐 폴더를 읽어 한 번 반영(sync).
   - 띄어쓰기 = 모두 포함 · \ 나 / 가 든 낱말은 위치(경로)에서도 찾음
   - 오른쪽 위 단추 = 파일 종류 · 찾을 곳(드라이브)
   - 칸 제목(위치 · 크기 · 수정한 날짜)을 끌면 자리 바꾸기, 경계를 끌면 너비 조절, 경계를 두 번 누르면 내용에 맞춤(모두 기억)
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
    ["pdf", "pdf"], ["doc", "doc docx docm rtf odt"], ["img", "jpg jpeg png gif bmp tif tiff webp heic ico svg psd"],
    ["zip", "zip 7z rar alz egg tar gz tgz iso cab"], ["media", "mp3 wav wma m4a aac flac ogg mp4 avi mkv mov wmv webm"]]
    .forEach(([f, xs]) => xs.split(" ").forEach((x) => { FAM[x] = f; }));
  const FACE = { hwp: ["#2b8ce6", "한"], xls: ["#1f8f55", "X"], pdf: ["#d93a3a", "P"], doc: ["#2f5fc4", "W"], ppt: ["#d2562b", "P"],
    img: ["#8a6fd8", "▲"], zip: ["#c79a2b", "Z"], media: ["#d2508a", "▶"], "": ["#a3a6b1", "≡"] };
  Object.keys(FACE).forEach((f) => {
    FACE[f] = `<svg viewBox="0 0 16 16" aria-hidden="true"><rect x="1" y="1" width="14" height="14" rx="3" fill="${FACE[f][0]}"/>` +
      `<text x="8" y="11.6" font-size="9.5" font-weight="700" text-anchor="middle" fill="#fff">${FACE[f][1]}</text></svg>`;
  });
  // 종류(filefind.py 의 CATS 와 같음)
  const KINDS = [["", "전체"], ["folder", "폴더"], ["hwp", "한글"], ["xls", "엑셀"], ["pdf", "PDF"], ["doc", "워드"], ["ppt", "PPT"],
    ["img", "이미지"], ["zip", "압축"], ["media", "영상·음악"], ["etc", "기타"]];
  const SELF_ICON = new Set(["exe", "lnk", "ico", "url", "msc", "cpl", "scr", "appref-ms"]);   // 파일마다 아이콘이 다른 것
  const COL_MIN = { name: 40, path: 26, size: 26, mtime: 26 };   // 더 줄일 수 없는 너비(… 만 보일 만큼)
  const COL = { name: ["c1", "이름", ".n"], path: ["", "위치", ".p"], size: ["c3", "크기", ".s"], mtime: ["c4", "수정한 날짜", ".d"] };   // 너비 · 이름 · 줄 안의 칸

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
  let W = { c1: 384, c3: 78, c4: 128 };
  let O = ["path", "mtime", "size"];   // 이름 다음 칸 순서
  let drag = null, resize = null, move = null, moved = false, msgT = null;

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
  // 파일은 확장자(.hwpx)를 흐리게
  function hl(name, file) {
    const x = file ? ext(name) : "", cut = x ? name.length - x.length - 1 : name.length;
    return paintTerms(name, 0, cut) + (x ? "<em>" + paintTerms(name, cut, name.length) + "</em>" : "");
  }
  function paintTerms(name, from, to) {
    if (!terms.length) return esc(name.slice(from, to));
    const low = name.toLowerCase();
    if (low.length !== name.length) return esc(name.slice(from, to));
    const on = new Uint8Array(name.length);
    terms.forEach((t) => { let i = low.indexOf(t); while (i >= 0) { on.fill(1, i, i + t.length); i = low.indexOf(t, i + t.length); } });
    let out = "", i = from;
    while (i < to) {
      let j = i;
      while (j < to && on[j] === on[i]) j++;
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
    const label = r.d ? FOLDER : FACE[FAM[ext(r.n)] || ""];
    return `<i class="ft${u ? " has-img" : ""}" data-sp="${esc(sp)}">${label}${u ? `<img src="${u}" alt="">` : ""}</i>`;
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
    kind();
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
        `<span class="n">${iconHtml(r)}<span title="${esc(r.n)}">${hl(r.n, !r.d)}</span></span>` +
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
    if (root && st.roots && !st.roots.includes(root)) { root = ""; run(false); }   // 고른 드라이브가 빠짐
    kind();
  }

  // ---------- 종류 · 찾을 곳(오른쪽 위 단추) ----------
  const driveName = (r) => (!r ? "모든 드라이브" : isWin ? r.replace(/\\$/, "") + " 드라이브" : /\/Applications$/.test(r) ? "응용 프로그램" : "홈 폴더");
  const nOf = (c) => (gen >= 0 && counts[c || "all"] != null ? fmtN(counts[c || "all"]) + (!c && more ? "+" : "") : "");
  function kind() {
    $("#fs-kname").textContent = KINDS.find((k) => k[0] === cat)[1] + (root ? " · " + (isWin ? root.replace(/\\$/, "") : driveName(root)) : "");
    $("#fs-kn").textContent = nOf(cat);
    if (!$("#fs-menu").hidden) drawKinds();
  }
  function drawKinds() {
    const m = $("#fs-menu"), at = m.contains(document.activeElement) ? document.activeElement.dataset : null;
    const item = (k, v, on, name, n) => `<button type="button" role="menuitemradio" aria-checked="${on}" data-k="${k}" data-v="${esc(v)}"${n === "0" ? ' class="zero"' : ""}>${esc(name)}${n ? `<span>${n}</span>` : ""}</button>`;
    let html = KINDS.map(([c, name]) => item("cat", c, c === cat, name, nOf(c))).join("");
    if ((st.roots || []).length > 1) html += "<hr><h5>찾을 곳</h5>" + ["", ...st.roots].map((r) => item("root", r, r === root, driveName(r), "")).join("");
    if (m._html === html) return;
    m.innerHTML = m._html = html;
    if (at) { const b = Array.from(m.querySelectorAll("button")).find((x) => x.dataset.k === at.k && x.dataset.v === at.v); if (b) b.focus(); }
  }
  function openKinds(focus) {
    const m = $("#fs-menu"), b = $("#fs-kind"), r = b.getBoundingClientRect();
    closeMenu();
    m.style.top = r.bottom + 6 + "px"; m.style.right = innerWidth - r.right + "px";
    m.hidden = false; b.setAttribute("aria-expanded", "true");
    drawKinds();
    if (focus) m.querySelector('[aria-checked="true"]').focus();
  }
  function closeKinds(back) {
    const m = $("#fs-menu");
    if (m.hidden) return;
    m.hidden = true; m._html = "";
    $("#fs-kind").setAttribute("aria-expanded", "false");
    if (back) $("#fs-kind").focus();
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
    const c = $("#fs-msg");
    c.textContent = what === "name" ? "이름을 복사했어요" : "경로를 복사했어요";
    c.hidden = false;
    clearTimeout(msgT);
    msgT = setTimeout(() => { c.hidden = true; }, 1300);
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

  // ---------- 칸 너비 · 자리 ----------
  const head = (c) => $(`#fs-head [data-s="${c}"]`);
  // 지금 창에서 실제로 보일 너비: 남는 폭은 위치 칸이 갖고, 모자라면 위치 → 이름 → 날짜 → 크기 순으로 줄임(W 는 그대로 둠)
  function widths() {
    const w = { name: W.c1, path: 0, size: W.c3, mtime: W.c4 };
    let left = $("#fs-body").clientWidth - w.name - w.size - w.mtime;
    if (left < COL_MIN.path) {
      let need = COL_MIN.path - left;
      left = COL_MIN.path;
      ["name", "mtime", "size"].forEach((c) => { const cut = Math.min(need, Math.max(0, w[c] - COL_MIN[c])); w[c] -= cut; need -= cut; });
    }
    w.path = left;
    return w;
  }
  function applyCols(w) {
    if (!w && !$("#fs-body").clientWidth) return;      // 아직 안 보임(보일 때 다시)
    w = w || widths();
    const p = $("#panel-files").style;
    p.setProperty("--cols", ["name", ...O].map((c) => w[c] + "px").join(" "));
    p.setProperty("--op", O.indexOf("path") + 1); p.setProperty("--os", O.indexOf("size") + 1); p.setProperty("--od", O.indexOf("mtime") + 1);
  }
  function setCols(w) { W = { c1: w.name, c3: w.size, c4: w.mtime }; applyCols(w); }
  function saveCols() { try { localStorage.setItem("otalarm.fs.cols", JSON.stringify(Object.assign({ o: O }, W))); } catch (e) { /* 무시 */ } }
  function loadCols() {
    try {
      const c = JSON.parse(localStorage.getItem("otalarm.fs.cols") || "null");
      if (!c) return;
      Object.keys(COL).forEach((n) => { const k = COL[n][0]; if (k && +c[k]) W[k] = Math.max(COL_MIN[n], Math.round(+c[k])); });
      if (Array.isArray(c.o) && c.o.slice().sort().join() === "mtime,path,size") O = c.o;
    } catch (e) { /* 무시 */ }
  }
  // 칸 c 의 왼쪽 경계를 dx 만큼 옮긴 너비들: 경계 양옆이 폭을 주고받고, 한 칸이 다 줄면 그 옆 칸까지 이어서 밀림
  function shift(w0, c, dx) {
    const all = ["name", ...O], i = all.indexOf(c), w = Object.assign({}, w0);
    const give = dx > 0 ? all.slice(i) : all.slice(0, i).reverse(), take = dx > 0 ? all[i - 1] : c;
    let d = Math.abs(Math.round(dx));
    give.forEach((x) => { const cut = Math.min(d, Math.max(0, w[x] - COL_MIN[x])); w[x] -= cut; w[take] += cut; d -= cut; });
    return w;
  }
  // 경계를 두 번 누르면 그 왼쪽 칸을 내용에 맞춤
  function fitCol(c) {
    const all = ["name", ...O], t = all[all.indexOf(c) - 1];
    let mx = 0;
    // 잘린 글자까지 재려고 글자 폭을 직접 잼(칸이 글보다 넓을 때도 맞춰 줄어들게)
    const rg = document.createRange();
    $$(t === "name" ? "#fs-rows .n > span" : "#fs-rows " + COL[t][2]).forEach((el) => { rg.selectNodeContents(el); mx = Math.max(mx, rg.getBoundingClientRect().width); });
    if (!mx) return;
    const w = widths();
    setCols(shift(w, c, Math.max(COL_MIN[t], Math.ceil(mx) + (t === "name" ? 17 + 8 + 16 : 22)) - w[t]));
    saveCols();
  }
  function startResize(e, c) {
    e.preventDefault(); e.stopPropagation();
    const grip = e.currentTarget;
    grip.classList.add("on");
    resize = { c, x: e.clientX, w: widths(), grip };
    document.body.classList.add("fs-resizing");
    const t = $("#fs-table").getBoundingClientRect();
    const gd = $("#fs-guide");
    gd.style.top = t.top + "px"; gd.style.height = t.height + "px";
    gd.hidden = false;
    moveResize(e);
  }
  function moveResize(e) {
    setCols(shift(resize.w, resize.c, e.clientX - resize.x));
    const r = resize.grip.getBoundingClientRect();
    const gx = r.left + r.width / 2, all = ["name", ...O], left = all[all.indexOf(resize.c) - 1];
    $("#fs-guide").style.left = gx + "px";
    const tip = $("#fs-tip");
    tip.textContent = `${COL[left][1]} 칸 ${head(left).offsetWidth}px`;
    tip.hidden = false;
    tip.style.left = Math.min(gx + 8, innerWidth - tip.offsetWidth - 8) + "px"; tip.style.top = $("#fs-table").getBoundingClientRect().top + 34 + "px";
  }
  function endResize() {
    resize.grip.classList.remove("on");
    resize = null;
    moved = true; setTimeout(() => { moved = false; }, 0);   // 경계를 놓은 자리의 제목이 눌린 것으로 치지 않게
    document.body.classList.remove("fs-resizing");
    $("#fs-guide").hidden = true; $("#fs-tip").hidden = true;
    saveCols();
  }
  // 칸 제목을 끌어 자리 바꾸기: 손에 든 제목의 앞쪽 끝이 옆 칸 가운데를 넘으면 바로 비켜 줌
  const still = () => matchMedia("(prefers-reduced-motion: reduce)").matches || document.documentElement.classList.contains("no-anim");
  function reorder(o) {
    const was = {};
    O.forEach((c) => { was[c] = head(c).getBoundingClientRect().left; });
    O = o;
    applyCols();
    if (still()) return;
    O.forEach((c) => {
      const el = head(c), dx = was[c] - el.offsetLeft - $("#fs-head").getBoundingClientRect().left;
      const mine = move && move.c === c;
      if (Math.abs(dx) < 1) return;
      const kf = mine ? [{ opacity: 0 }, {}] : [{ transform: `translateX(${dx}px)` }, { transform: "none" }];
      [el, ...$$("#fs-rows " + COL[c][2])].forEach((x) => {
        x.getAnimations().forEach((a) => { if (a.id === "col") a.cancel(); });
        x.animate(kf, { duration: 200, easing: "cubic-bezier(.2, .8, .2, 1)", id: "col" });
      });
    });
  }
  function moveCol(e) {
    const m = move;
    if (!m.chip) {
      if (Math.abs(e.clientX - m.x) < 5) return;
      const r = head(m.c).getBoundingClientRect(), chip = m.chip = document.createElement("div");
      m.off = m.x - r.left; m.w = r.width; m.o = O.slice();
      chip.className = "fs-chip" + (m.c === "path" ? "" : " r");
      chip.textContent = COL[m.c][1];
      chip.style.cssText = `top:${r.top}px;height:${r.height}px;width:${m.c === "path" ? 74 : r.width}px`;
      if (m.c === "path") { m.w = 74; m.off = Math.min(m.off, 60); }   // 위치 칸은 넓어서 손에 드는 제목만 작게
      document.body.append(chip);
      document.body.classList.add("fs-moving");
      $("#fs-table").classList.add("fs-moving-" + m.c);
      head(m.c).classList.add("drag");
    }
    const tb = $("#fs-table").getBoundingClientRect(), lo = tb.left + head("name").offsetWidth;
    const x = Math.max(lo, Math.min(e.clientX - m.off, tb.right - m.w));
    m.chip.style.left = x + "px";
    // 끄는 칸을 뺀 나머지를 차례로 놓았을 때의 가운데와 견줌(움직이는 중의 자리는 안 봄)
    const rest = O.filter((c) => c !== m.c), mineW = head(m.c).offsetWidth, i0 = O.indexOf(m.c);
    let left = lo, i = 0;
    rest.forEach((c, k) => {
      const w = head(c).offsetWidth, before = k < i0;               // before = 지금 끄는 칸의 왼쪽에 있음
      const mid = left + (before ? 0 : mineW) + w / 2;
      if (before ? x >= mid : x + m.w > mid) i = k + 1;
      left += w;
    });
    if (i !== i0) { const o = rest.slice(); o.splice(i, 0, m.c); reorder(o); }
  }
  function endMove(cancel) {
    const m = move;
    if (m.chip) {
      if (cancel) reorder(m.o); else saveCols();
      m.chip.remove();
      document.body.classList.remove("fs-moving");
      $("#fs-table").classList.remove("fs-moving-" + m.c);
      head(m.c).classList.remove("drag");
      moved = true; setTimeout(() => { moved = false; }, 0);         // 끌어 놓은 것은 누른 것(정렬)이 아님
    }
    move = null;
  }

  // ---------- 조작 ----------
  function wire() {
    if (wired) return;
    wired = true;
    const body = $("#fs-body");
    body.insertAdjacentHTML("beforeend", '<div id="fs-rows"></div>');
    loadCols();
    try { const s = JSON.parse(localStorage.getItem("otalarm.fs.sort2") || "null"); if (s && s.sort) { sort = s.sort; desc = !!s.desc; } } catch (e) { /* 무시 */ }
    applyCols(); markSort();
    new ResizeObserver(() => { if (!resize) applyCols(); }).observe($("#fs-body"));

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
    const kb = $("#fs-kind"), km = $("#fs-menu");
    kb.addEventListener("click", (e) => { if (km.hidden) openKinds(!e.detail); else closeKinds(); });   // detail 0 = 키보드로 누름
    kb.addEventListener("keydown", (e) => { if (e.key === "ArrowDown") { e.preventDefault(); openKinds(true); } });
    km.addEventListener("click", (e) => {
      const b = e.target.closest("button[data-k]");
      if (!b) return;
      if (b.dataset.k === "cat") cat = b.dataset.v; else root = b.dataset.v;
      closeKinds();
      kind();
      run(false);
      inp.focus();
    });
    km.addEventListener("keydown", (e) => {
      const bs = Array.from(km.querySelectorAll("button")), i = bs.indexOf(document.activeElement);
      const to = { ArrowDown: i + 1, ArrowUp: i - 1, Home: 0, End: bs.length - 1 }[e.key];
      if (to != null) { e.preventDefault(); bs[(to + bs.length) % bs.length].focus(); }
      else if (e.key === "Escape" || e.key === "Tab") { e.preventDefault(); e.stopPropagation(); closeKinds(true); }
    });
    $("#fs-rescan").addEventListener("click", () => { call("ff_rescan"); setTimeout(poll, 300); });

    // 칸 제목: 누르면 정렬, 끌면 자리 바꾸기, 경계를 끌면 너비
    $$("#fs-head .fs-grip").forEach((g) => {
      const c = g.parentNode.dataset.s;
      g.addEventListener("mousedown", (e) => { if (e.button === 0) startResize(e, c); });
      g.addEventListener("click", (e) => e.stopPropagation());
      g.addEventListener("dblclick", (e) => { e.stopPropagation(); fitCol(c); });
    });
    $$("#fs-head > span").forEach((h) => {
      h.addEventListener("mousedown", (e) => { if (e.button === 0 && h.dataset.s !== "name") { e.preventDefault(); move = { c: h.dataset.s, x: e.clientX }; } });
      h.addEventListener("click", () => {
        if (moved) return;
        const s = h.dataset.s;
        if (sort === s) desc = !desc; else { sort = s; desc = s === "mtime" || s === "size"; }
        try { localStorage.setItem("otalarm.fs.sort2", JSON.stringify({ sort, desc })); } catch (e) { /* 무시 */ }
        markSort();
        run(false);
      });
    });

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
      if (resize) { if (e.buttons & 1) moveResize(e); else endResize(); return; }
      if (move) { if (e.buttons & 1) moveCol(e); else endMove(); return; }   // 창 밖에서 놓았으면 끝냄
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
      if (move) { endMove(); return; }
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
    document.addEventListener("mousedown", (e) => {
      if (!e.target.closest("#fs-ctx")) closeMenu();
      if (!e.target.closest("#fs-menu, #fs-kind")) closeKinds();
    }, true);
    document.addEventListener("keydown", (e) => {
      if (e.key !== "Escape") return;
      if (move && move.chip) endMove(true);
      closeMenu(); closeKinds();
    });
    window.addEventListener("blur", () => { closeMenu(); closeKinds(); if (move) endMove(true); });
    window.addEventListener("resize", () => closeKinds());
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
    const catOf = (r) => (r.d ? "folder" : FAM[ext(r.n)] || "etc");
    let last = [], g = 0;
    const status = () => ({ state: "ready", count: all.length, ver: 1, updated: now - 30, roots: ["C:\\", "D:\\"], scan: {} });
    return {
      ff_start: async () => Object.assign(status(), { sep: "\\", win: true, drag: false }),
      ff_status: async () => status(),
      ff_search: async (qq, c, r, s, d) => {
        const ts = qq.toLowerCase().split(/\s+/).filter(Boolean);
        const counts = { all: 0 };
        KINDS.forEach(([c]) => { if (c) counts[c] = 0; });
        const hit = all.filter((x) => {
          const nm = x.n.toLowerCase(), fp = (x.p + "\\" + x.n).toLowerCase();
          if (r && !fp.startsWith(r.toLowerCase())) return false;
          if (!ts.every((t) => (/[\\/]/.test(t) ? fp.includes(t.replace(/\//g, "\\")) : nm.includes(t)))) return false;
          const cc = catOf(x); counts.all++; counts[cc]++;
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
      root = ""; cat = "";
      kind();
      schedule(0);
    },
    hide() {
      shown = false;
      clearTimeout(pollT);
      closeMenu(); closeKinds();
      if (move) endMove(true);
      // 다른 탭에 10초 넘게 있으면 목록을 메모리에서 내림. 금방 돌아오면 그대로
      clearTimeout(freeT);
      if (started) freeT = setTimeout(() => { stale = true; seq++; call("ff_release"); }, 10000);
    },
    // 창이 트레이로 내려감 / 다시 뜸(파이썬이 부름)
    pause() { paused = true; stale = gen >= 0; clearTimeout(pollT); closeMenu(); closeKinds(); if (move) endMove(true); },
    resume() {
      if (!paused) return;
      paused = false;
      if (!shown) return;
      enter();
    },
  };
})();
