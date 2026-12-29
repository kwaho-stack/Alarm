/* 임시 파일 보관함 — 웹·메일에서 바로 연 문서를 고쳐 저장하면 남겨 둔 사본 보기·꺼내기.
   사본을 만들고 지우는 일은 파이썬(tempkeep.py)이 하고, 여기서는 보여 주고 부탁만 함. 이 PC 안에만 있음.
   - 날짜별로 묶고 파일마다 상자 하나 · 누르면 저장 기록이 상자 안에 펼쳐짐
   - 꺼져 있고 남긴 문서도 없으면 '처음 켜는 화면'
   미리보기(브라우저)는 예시 문서로 동작. */
(function () {
  "use strict";

  const $ = (s) => document.querySelector(s);
  const ESC_MAP = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" };
  const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ESC_MAP[c]);
  const WEEK = "일월화수목금토";
  const KIND = { hwp: ["HWP", "#2f7cf6"], xls: ["XLS", "#1f9d63"], ppt: ["PPT", "#e07a1f"], doc: ["DOC", "#4a6fe3"] };

  let api = null, preview = false, wired = false, shown = false, first = true;
  let st = null, q = "", open = "", busy = false, seq = 0;
  let sure = "", sureT = null, note = "", noteT = null;   // sure = '한 번 더 누르면 삭제' 중인 것
  const icons = {};                                      // 확장자 → 실제 아이콘(data URL) | ""

  const call = async (name, ...a) => { try { return await api[name](...a); } catch (e) { return null; } };
  const ext = (n) => { const i = n.lastIndexOf("."); return i > 0 ? n.slice(i + 1).toLowerCase() : ""; };

  function fmtSize(s) {
    if (s < 1024) return s + " B";
    if (s < 1048576) return Math.ceil(s / 1024) + " KB";
    if (s < 1073741824) return (s / 1048576).toFixed(s < 10485760 ? 1 : 0) + " MB";
    return (s / 1073741824).toFixed(1) + " GB";
  }
  function fmtTime(t) {
    const d = new Date(t * 1000), h = d.getHours();
    return `${h < 12 ? "오전" : "오후"} ${h % 12 || 12}:${String(d.getMinutes()).padStart(2, "0")}`;
  }
  const dayKey = (t) => { const d = new Date(t * 1000); return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime(); };
  function dayHead(k) {
    const d = new Date(k), diff = Math.round((dayKey(Date.now() / 1000) - k) / 86400000);
    const md = `${d.getMonth() + 1}월 ${d.getDate()}일`, w = WEEK[d.getDay()] + "요일";
    return diff === 0 ? `오늘 <em>${md} ${w}</em>` : diff === 1 ? `어제 <em>${md} ${w}</em>` : `${md} <em>${w}</em>`;
  }
  function icon(name) {
    const x = ext(name), u = icons[x];
    if (u) return `<i class="kp-ic"><img src="${u}" alt=""></i>`;
    const [t, c] = KIND[x.slice(0, 3)] || ["", "#8a8a94"];
    return `<i class="kp-ic"><svg viewBox="0 0 22 26" aria-hidden="true"><path d="M3 0h11l8 8v15a3 3 0 0 1-3 3H3a3 3 0 0 1-3-3V3a3 3 0 0 1 3-3z" fill="${c}"/><path d="M14 0l8 8h-6a2 2 0 0 1-2-2z" fill="#fff" opacity=".45"/></svg><u>${t}</u></i>`;
  }
  async function loadIcons() {
    const want = Array.from(new Set((st.docs || []).map((d) => ext(d.name)))).filter((x) => x && icons[x] === undefined);
    if (!want.length || preview) return;
    want.forEach((x) => { icons[x] = ""; });
    const got = (await call("ff_icons", want.map((x) => "e." + x))) || {};
    want.forEach((x) => { icons[x] = got["e." + x] || ""; });
    if (want.some((x) => icons[x])) list();
  }

  // ---------- 불러오기 ----------
  async function load() {
    const my = ++seq;
    const s = await call("keep_state");
    if (my !== seq || !s) return;
    apply(s);
  }
  function apply(s) {
    if (!s || !s.docs) return;
    st = s;
    if (first && st.docs.length) { first = false; open = st.docs[0].id; }   // 처음 열면 맨 위(가장 최근) 문서를 펼쳐 둠
    draw();
    loadIcons();
  }
  async function change(c) {
    if (busy) return;
    busy = true;
    seq++;
    const s = c.pick ? await call("keep_pick", c.pick) : await call("keep_set", c);
    busy = false;
    fail(s ? s.error : "설정을 바꾸지 못했어요");
    if (s && s.docs) apply(s); else draw();
  }
  function fail(t) {
    const m = t === "locked" ? "지금은 쓸 수 없는 버전이에요" : t || "";
    $("#kp-err").textContent = m;
    $("#kp-dlg-err").textContent = m;
    if (m && !$("#kp-main").hidden && $("#kp-dlg").hidden) say(m);
  }
  function say(t) {                     // 아래 한 줄에 잠깐 알림
    note = t;
    clearTimeout(noteT);
    noteT = setTimeout(() => { note = ""; foot(); }, 4000);
    foot();
  }

  // ---------- 그리기 ----------
  function draw() {
    if (!st) return;
    const intro = !st.on && !st.docs.length;
    $("#kp-off").hidden = !intro;
    $("#kp-main").hidden = intro;
    $("#kp-toggle").checked = !!st.on;
    $("#kp-first").innerHTML = rowDir() + rowDays() + rowGb();
    $("#kp-opts").innerHTML = rowDir() + rowDays() + rowGb() + rowExtra() +
      `<div class="kp-row"><span>보관한 문서 ${st.docs.length}개</span><span class="v">` +
      (st.docs.length ? `<button class="kp-link${sure === "*" ? " sure" : ""}" type="button" data-a="clear">${sure === "*" ? "한 번 더 누르면 모두 삭제" : "모두 삭제"}</button>` : "없음") + "</span></div>";
    list();
    foot();
  }
  const seg = (a, vals, now, unit) => `<span class="kp-seg">${vals.map((v) => `<button type="button" data-${a}="${v}" class="${v === now ? "on" : ""}" aria-pressed="${v === now}">${v}${unit}</button>`).join("")}</span>`;
  const rowDir = () => `<div class="kp-row"><span>보관 폴더</span><span class="v"><span class="path" title="${esc(st.dir || "")}">${esc(st.dir || "")}</span><button class="kp-link" type="button" data-pick="dir">변경</button></span></div>`;
  const rowDays = () => `<div class="kp-row"><span>보관 기간</span>${seg("days", [7, 14, 30], st.days, "일")}</div>`;
  const rowGb = () => `<div class="kp-row"><span>최대 용량</span>${seg("gb", [1, 2, 5, 10], st.gb, "GB")}</div>`;
  const rowExtra = () => `<div class="kp-row"><span>살펴볼 폴더</span><span class="v"><span class="path">윈도우 임시 폴더</span><button class="kp-link" type="button" data-pick="add">폴더 추가</button></span></div>` +
    (st.extra || []).map((p) => `<div class="kp-row"><span class="path v" title="${esc(p)}">${esc(p)}</span><button class="kp-link" type="button" data-remove="${esc(p)}">빼기</button></div>`).join("");

  function list() {
    const el = $("#kp-list");
    const words = q.toLowerCase().split(/\s+/).filter(Boolean);
    const docs = st.docs.filter((d) => { const n = d.name.toLowerCase(); return words.every((w) => n.includes(w)); });
    if (!docs.length) {
      el.innerHTML = '<div class="kp-none">' + (st.docs.length
        ? `<h3>‘${esc(q.trim())}’에 맞는 문서가 없어요</h3>`
        : "<h3>아직 보관한 문서가 없어요</h3><p>웹이나 메일에서 바로 연 문서를 고쳐서 저장하면<br>여기에 사본이 자동으로 남아요.</p>") + "</div>";
      return;
    }
    let html = "", day = null;
    docs.forEach((d) => {
      const v0 = d.vers[0], k = dayKey(v0.t), on = d.id === open;
      if (k !== day) { day = k; html += `<h3 class="kp-day">${dayHead(k)}</h3>`; }
      html += `<div class="kp-cd${on ? " open" : ""}" data-id="${d.id}"><div class="kp-r" role="button" tabindex="0" aria-expanded="${on}">` +
        `<span class="kp-nm">${icon(d.name)}<span title="${esc(d.name)}">${esc(d.name)}</span>${d.vers.length > 1 ? `<b>${d.vers.length}번 저장</b>` : ""}</span>` +
        `<span class="kp-sub from">${esc(d.from)}</span>` +
        (on ? '<span class="kp-act"><button class="kp-b" type="button" data-a="save">다른 곳에 저장</button><button class="kp-b pri" type="button" data-a="open">열기</button></span>'
          : `<span class="kp-sub r">${fmtTime(v0.t)}</span><span class="kp-sub r">${d.left}일 남음</span>`) + '<i class="kp-chev"></i></div>';
      if (on) {
        html += '<div class="kp-vs">' + d.vers.map((v, i) => {
          const same = dayKey(v.t) === k, dt = new Date(v.t * 1000);
          return `<div class="kp-v"><span><b>${same ? "" : `${dt.getMonth() + 1}월 ${dt.getDate()}일 `}${fmtTime(v.t)}</b>${i ? "" : "마지막 저장"}</span><span class="r">${fmtSize(v.size)}</span>` +
            `<span class="kp-two"><button class="fs-link" type="button" data-a="save" data-v="${v.k}">다른 곳에 저장</button><button class="fs-link" type="button" data-a="open" data-v="${v.k}">열기</button></span></div>`;
        }).join("") + `<div class="kp-v kp-del"><span class="ask" aria-live="polite">${sure === d.id ? `한 번 더 누르면 ${d.vers.length > 1 ? d.vers.length + "개 모두 " : ""}삭제` : ""}</span>` +
          `<span class="kp-two"><button class="fs-link" type="button" data-a="folder">폴더 열기</button><button class="fs-link${sure === d.id ? " sure" : ""}" type="button" data-a="del">지금 삭제</button></span></div></div>`;
      }
      html += "</div>";
    });
    const top = el.scrollTop;
    el.innerHTML = html;
    el.scrollTop = top;
  }
  function foot() {
    if (!st) return;
    const dot = $("#kp-dot"), bad = st.err || (st.on && !st.watching ? "임시 폴더를 살펴볼 수 없어요" : "");
    dot.classList.toggle("off", !st.on);
    dot.classList.toggle("bad", !!bad && st.on);
    const sum = `문서 ${st.docs.length}개 · ${fmtSize(st.bytes || 0)}`;
    $("#kp-stat").textContent = note || (st.on ? bad || `${sum} · ${st.days}일이 지나면 자동으로 지워요` : `${sum} · 자동 보관이 꺼져 있어요`);
  }

  // ---------- 조작 ----------
  function askTwice(k) {                // 지우기는 두 번 눌러야
    if (sure === k) { sure = ""; clearTimeout(sureT); return true; }
    sure = k;
    clearTimeout(sureT);
    sureT = setTimeout(() => { sure = ""; fail(""); draw(); }, 4000);
    draw();
    return false;
  }
  // 기간·용량을 줄여서 바로 지워질 사본이 있으면 한 번 더 눌러야 바뀜
  function shrink(k, v) {
    if (st[k] === v) return;
    const n = k === "days" ? st.docs.filter((d) => Date.now() / 1000 - d.vers[0].t >= v * 86400).length : 0;
    const over = k === "gb" && (st.bytes || 0) > v * 1073741824;
    if ((n || over) && !askTwice(k + v)) {
      fail((n ? `${v}일이 지난 문서 ${n}개가 바로 지워져요.` : `${v}GB를 넘는 만큼 오래된 사본부터 바로 지워져요.`) + " 한 번 더 누르면 바꿔요.");
      return;
    }
    change({ [k]: v });
  }
  async function act(a, id, v) {
    if (a === "open") { if (!(await call("keep_open", id, v || null))) { say("사본을 열지 못했어요"); load(); } }
    else if (a === "folder") { if (!(await call("keep_folder", id))) { say("폴더를 열지 못했어요"); load(); } }
    else if (a === "save") {
      if (busy) return;
      busy = true;
      const p = await call("keep_save_as", id, v || null);
      busy = false;
      if (p) say("저장했어요 · " + p); else if (p === null) say("저장하지 못했어요. 다른 곳을 골라 주세요");
    } else if (a === "del") {
      if (askTwice(id)) { await call("keep_delete", id); say("삭제했어요"); load(); }
    }
  }
  // 펼치기·접기: 새로 그린 뒤 '보이던 높이 → 새 높이'로 움직임. 접히는 기록은 잠깐 남겨 두었다가 치움
  const SLIDE = { duration: 240, easing: "cubic-bezier(0.2, 0, 0, 1)" };
  const still = () => matchMedia("(prefers-reduced-motion: reduce)").matches || document.documentElement.classList.contains("no-anim");
  function toggle(id) {
    const el = $("#kp-list"), was = {};
    el.querySelectorAll(".kp-vs").forEach((v) => { const cd = v.closest(".kp-cd"); was[cd.dataset.id] = [v, cd.offsetHeight]; });
    const top = el.scrollTop;
    open = open === id ? "" : id;
    sure = "";
    list();
    if (still()) return;
    el.querySelectorAll(".kp-cd").forEach((cd) => {
      const on = cd.classList.contains("open"), old = was[cd.dataset.id];
      if (!on && !old) return;
      const to = cd.offsetHeight, from = old ? old[1] : cd.querySelector(".kp-r").offsetHeight;
      const vs = on ? cd.querySelector(".kp-vs") : old[0];
      if (!on) { vs.classList.add("bye"); vs.inert = true; cd.append(vs); }
      cd.animate([{ height: from + "px" }, { height: to + "px" }], SLIDE).onfinish = () => { if (!on) vs.remove(); };
      vs.animate([{ opacity: on ? 0 : 1 }, { opacity: on ? 1 : 0 }], SLIDE);
      cd.querySelector(".kp-chev").animate([{ transform: `rotate(${on ? 45 : 225}deg) translate(-2px, -2px)` }, { transform: `rotate(${on ? 225 : 45}deg) translate(-2px, -2px)` }], SLIDE);
      cd.querySelectorAll(".kp-act, .kp-sub.r").forEach((x) => x.animate([{ opacity: 0 }, { opacity: 1 }], SLIDE));
      const box = [{ backgroundColor: "#fff", boxShadow: "inset 0 0 0 1px #e2e2e9" }, { backgroundColor: "#f4f4f7", boxShadow: "inset 0 0 0 1px #f4f4f7" }];
      cd.animate(on ? box : box.reverse(), SLIDE);
    });
    el.scrollTop = top;
  }
  function dlg(on) { $("#kp-dlg").hidden = !on; sure = ""; fail(""); draw(); if (on) $("#kp-dlg-close").focus(); }

  function wire() {
    if (wired) return;
    wired = true;
    $("#kp-q").addEventListener("input", (e) => { q = e.target.value; if (st) list(); });
    $("#kp-toggle").addEventListener("change", (e) => change({ on: e.target.checked }));
    $("#kp-start").addEventListener("click", () => change({ on: true }));
    $("#kp-folder").addEventListener("click", async () => { if (!(await call("keep_folder"))) say("아직 보관 폴더가 없어요"); });
    $("#kp-set").addEventListener("click", () => dlg(true));
    $("#kp-dlg-close").addEventListener("click", () => dlg(false));
    $("#kp-dlg").addEventListener("mousedown", (e) => { if (e.target === $("#kp-dlg")) dlg(false); });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("#kp-dlg").hidden) dlg(false); });
    [$("#kp-first"), $("#kp-opts")].forEach((el) => el.addEventListener("click", async (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      if (b.dataset.pick) change({ pick: b.dataset.pick });
      else if (b.dataset.days) shrink("days", +b.dataset.days);
      else if (b.dataset.gb) shrink("gb", +b.dataset.gb);
      else if (b.dataset.remove) change({ remove: b.dataset.remove });
      else if (b.dataset.a === "clear" && askTwice("*")) { await call("keep_delete", "*"); load(); }
    }));
    const el = $("#kp-list");
    el.addEventListener("click", (e) => {
      const cd = e.target.closest(".kp-cd");
      if (!cd) return;
      const b = e.target.closest("button[data-a]");
      if (b) act(b.dataset.a, cd.dataset.id, b.dataset.v);
      else if (e.target.closest(".kp-r")) toggle(cd.dataset.id);
    });
    el.addEventListener("keydown", (e) => {
      if ((e.key !== "Enter" && e.key !== " ") || !e.target.classList.contains("kp-r")) return;
      e.preventDefault();
      const id = e.target.closest(".kp-cd").dataset.id;
      toggle(id);
      const r = el.querySelector(`.kp-cd[data-id="${id}"] .kp-r`);
      if (r) r.focus();
    });
  }

  // ---------- 미리보기(브라우저)용 예시 ----------
  function fakeApi() {
    const day = (n, h, m) => { const d = new Date(); d.setDate(d.getDate() - n); d.setHours(h, m, 0, 0); return d.getTime() / 1000; };
    const mk = (id, name, from, n, ts) => ({ id, name, from, left: 30 - n, vers: ts.map(([h, m, s], i) => ({ k: id + i, t: day(n, h, m), size: s * 1024 })) });
    const s = { on: true, dir: "C:\\Users\\user\\곁두리 보관함", days: 30, gb: 2, extra: [], watching: true, err: "", docs: [
      mk("a", "민원 처리 결과 보고.hwp", "Edge에서 연 문서", 0, [[14, 32, 84], [14, 15, 83], [13, 58, 79]]),
      mk("b", "12월 예산 집행 현황.xlsx", "웹에서 연 문서", 0, [[11, 20, 36], [11, 2, 35]]),
      mk("c", "회의 자료(수정).hwpx", "아웃룩에서 연 문서", 0, [[9, 47, 120]]),
      mk("d", "협조 요청 공문.hwp", "Edge에서 연 문서", 1, [[17, 51, 64], [17, 30, 64], [17, 2, 60], [16, 40, 58]]),
      mk("e", "연말 성과 발표.pptx", "압축 파일에서 연 문서", 1, [[15, 8, 4300]]),
      mk("f", "근무 계획표.xlsx", "Edge에서 연 문서", 20, [[10, 12, 28], [9, 50, 27]])] };
    const snap = () => JSON.parse(JSON.stringify(Object.assign(s, { bytes: s.docs.reduce((a, d) => a + d.vers.reduce((b, v) => b + v.size, 0), 0) })));
    return {
      keep_state: async () => snap(),
      keep_set: async (c) => { if (c.on != null) s.on = c.on; if (c.days) s.days = c.days; if (c.gb) s.gb = c.gb; if (c.remove) s.extra = s.extra.filter((x) => x !== c.remove); return Object.assign(snap(), { error: "" }); },
      keep_pick: async (w) => { if (w === "add") s.extra.push("D:\\업무시스템\\temp"); else s.dir = "D:\\곁두리 보관함"; return Object.assign(snap(), { error: "" }); },
      keep_open: async () => true, keep_folder: async () => true, keep_save_as: async () => "C:\\Users\\user\\Desktop\\문서.hwp",
      keep_delete: async (id) => { s.docs = id === "*" ? [] : s.docs.filter((d) => d.id !== id); return true; },
    };
  }

  window.onKeepChanged = function () { if (shown) load(); };   // 새 사본이 생김(파이썬이 부름)
  window.Keep = {
    init(a, isPreview) { preview = !!isPreview; api = preview ? fakeApi() : a; wire(); },
    show() { shown = true; load(); },
    hide() { shown = false; if (!$("#kp-dlg").hidden) dlg(false); },
    resume() { if (shown) load(); },
  };
})();
