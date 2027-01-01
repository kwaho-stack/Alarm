/* 할 일 — 위 입력칸 + 네모 하나에 할 일 하나. 네모를 누르면 그 자리에서 커지며 들어가 세부 할 일 · 날짜 · 메모를 고치고, ‹(Esc)로 돌아옴.
   오른쪽 위 메뉴에서 목록(업무·개인 …)과 순서를 고름.
   기간을 정한 할 일은 캘린더에 체크 상자 막대로 보임(app.js 가 Todo.occ 로 가져감).
   데스크톱은 %LOCALAPPDATA%\OTAlarm\todos.json, 미리보기(브라우저)는 브라우저 저장소. */
(function () {
  "use strict";

  const $ = (s) => document.querySelector(s);
  const pad = (n) => String(n).padStart(2, "0");
  const DAYS = "일월화수목금토";
  const COLORS = ["", "green", "amber", "blue", "red", "pink", "teal"];
  const COLOR_NAME = { "": "보라", green: "초록", amber: "주황", blue: "파랑", red: "연한 빨강", pink: "분홍", teal: "청록" };
  const SUB_MAX = 30;      // 할 일 하나의 세부 할 일 수(app/scheduler.py clean_todos 와 같음)
  const ESC_MAP = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" };
  const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ESC_MAP[c]);
  const newId = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 6);

  // ---------- 날짜 ----------
  const d2k = (d) => d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate());
  const k2d = (k) => { const [a, b, c] = k.split("-").map(Number); return new Date(a, b - 1, c); };
  const today = () => d2k(new Date());
  const addDays = (k, n) => { const d = k2d(k); d.setDate(d.getDate() + n); return d2k(d); };
  const diff = (a, b) => Math.round((k2d(b) - k2d(a)) / 86400000);   // b - a (일)
  const md = (k) => { const d = k2d(k); return (d.getMonth() + 1) + "." + d.getDate(); };
  const mdw = (k) => md(k) + " (" + DAYS[k2d(k).getDay()] + ")";

  // ---------- 글에서 날짜 읽기 ----------
  // "보고서 제출 금요일까지" · "자료 취합 다음주 월~수" · "12/15~12/20" · "12월 15일" · "15일까지" · "내일" …
  // → { start, end, rest(날짜 뺀 제목) } / 못 읽으면 null
  const WD = "일월화수목금토";
  function monthDay(m, d, t0) {
    if (m < 1 || m > 12 || d < 1 || d > 31) return "";
    const y = +t0.slice(0, 4);
    let dt = new Date(y, m - 1, d);
    if (dt.getMonth() !== m - 1) return "";
    if (diff(d2k(dt), t0) > 60) dt = new Date(y + 1, m - 1, d);   // 두 달 넘게 지난 날짜면 내년
    return d2k(dt);
  }
  // 그 주 월요일(월~일을 한 주로)
  const monday = (k) => addDays(k, -((k2d(k).getDay() + 6) % 7));
  function weekday(prefix, w, t0) {
    const wi = (WD.indexOf(w) + 6) % 7;   // 월=0 … 일=6
    if (prefix) {
      const p = prefix.replace(/\s/g, "");
      const off = p === "이번주" ? 0 : p === "다다음주" ? 14 : 7;
      return addDays(monday(t0), off + wi);
    }
    const t = (k2d(t0).getDay() + 6) % 7;
    return addDays(t0, (wi - t + 7) % 7);   // 오늘 이후 가장 가까운 그 요일(오늘 포함)
  }
  function parseWhen(text, t0) {
    t0 = t0 || today();
    const R = [
      // 12/15~12/20 · 12.15~20 · 12월 15일~20일
      [/(\d{1,2})\s*[\/.월]\s*(\d{1,2})\s*일?\s*(?:부터)?\s*[~\-–]\s*(?:(\d{1,2})\s*[\/.월]\s*)?(\d{1,2})\s*일?(?:\s*까지)?/, (m) => {
        const s = monthDay(+m[1], +m[2], t0); let e = monthDay(m[3] ? +m[3] : +m[1], +m[4], t0);
        if (s && e && e < s) e = monthDay(m[3] ? +m[3] : +m[1] + 1 > 12 ? 1 : +m[1] + 1, +m[4], s);
        return s && e ? [s, e] : null;
      }],
      // 다음주 월~수 · 월~금
      [/(이번\s*주|다음\s*주|담주|다다음\s*주)?\s*([월화수목금토일])(?:요일)?\s*[~\-–]\s*([월화수목금토일])(?:요일)?(?:\s*까지)?/, (m) => {
        const pre = m[1] ? m[1].replace("담주", "다음주") : "";
        const s = weekday(pre, m[2], t0);
        let e = pre ? weekday(pre, m[3], t0) : addDays(s, ((WD.indexOf(m[3]) - WD.indexOf(m[2])) + 7) % 7);
        if (e < s) e = addDays(e, 7);
        return [s, e];
      }],
      // 12/15 · 12.15 · 12월 15일
      [/(\d{1,2})\s*(?:[\/.]|월\s*)(\d{1,2})\s*일?(?:\s*까지)?/, (m) => { const k = monthDay(+m[1], +m[2], t0); return k ? [k, k] : null; }],
      // 15일까지
      [/(\d{1,2})\s*일\s*까지/, (m) => {
        const t = k2d(t0); let k = monthDay(t.getMonth() + 1, +m[1], t0);
        if (k && k < t0) k = monthDay(t.getMonth() + 2 > 12 ? 1 : t.getMonth() + 2, +m[1], t0);
        return k ? [k, k] : null;
      }],
      // 다음주 금요일 · 금요일까지 · 이번주 수
      [/(이번\s*주|다음\s*주|담주|다다음\s*주)\s*([월화수목금토일])(?:요일)?(?:\s*까지)?/, (m) => { const k = weekday(m[1].replace("담주", "다음주"), m[2], t0); return [k, k]; }],
      [/([월화수목금토일])요일(?:\s*까지)?/, (m) => { const k = weekday("", m[1], t0); return [k, k]; }],
      // 오늘 · 내일 · 모레 · 글피
      [/(오늘|내일|모레|글피)(?:\s*까지)?/, (m) => { const k = addDays(t0, { 오늘: 0, 내일: 1, 모레: 2, 글피: 3 }[m[1]]); return [k, k]; }],
      // 이번주까지 · 다음주까지(그 주 금요일)
      [/(이번\s*주|다음\s*주|담주)\s*(?:안에|중|까지)/, (m) => { const k = weekday(m[1].replace("담주", "다음주"), "금", t0); return [k, k]; }],
      // 이번 달까지 · 월말까지
      [/(이번\s*달|월말)\s*(?:안에|중|까지)?/, () => { const t = k2d(t0); const k = d2k(new Date(t.getFullYear(), t.getMonth() + 1, 0)); return [k, k]; }],
    ];
    for (const [re, fn] of R) {
      const m = text.match(re);
      if (!m) continue;
      const r = fn(m);
      if (!r) continue;
      const rest = (text.slice(0, m.index) + " " + text.slice(m.index + m[0].length)).replace(/\s+/g, " ").trim();
      if (!rest) return null;   // 날짜만 쓴 거면 그냥 제목으로
      return { start: r[0], end: r[1], rest };
    }
    return null;
  }

  // ---------- 상태 ----------
  let api = null, preview = true, loaded = false;
  let D = { lists: [{ id: "work", name: "업무", color: "" }], items: [], cur: "work", view: "all", by: "date", hide: false, fold: [] };   // cur 넣을 목록 · view 보고 있는 목록(all 전체) · by 날짜순 date/추가한 순 added
  let openId = null;      // 들어가 있는 할 일(없으면 네모 화면)
  let selId = null;       // 고른 할 일(키보드 Space·Del·Ctrl+→)
  let popId = null;       // 방금 넣은 할 일(네모가 톡 나타나는 움직임 한 번)
  let kbd = false;        // 화살표로 고르는 중 — 고른 네모에 테두리
  let shown = false;      // 할 일 탭이 보이는 중
  let draft = { start: "", end: "", cal: true };   // 입력칸 📅
  let adding = null;      // 묶음 끝 "…에 추가"를 눌러 적는 중 { list, t }
  let delArm = null;      // 목록 삭제: 한 번 더 누르면

  function norm(r) {
    const lists = (r.lists || []).filter((l) => l && l.id && l.name).map((l) => ({ id: String(l.id), name: String(l.name), color: COLORS.includes(l.color) ? l.color : "" }));
    if (!lists.length) lists.push({ id: "work", name: "업무", color: "" });
    const ids = lists.map((l) => l.id);
    const items = (r.items || []).filter((i) => i && i.id && i.title).map((i) => ({
      id: String(i.id), list: ids.includes(i.list) ? i.list : lists[0].id, title: String(i.title),
      done: !!i.done, doneAt: +i.doneAt || 0, star: !!i.star, pin: +i.pin || 0, start: i.start || "", end: i.end || i.start || "",
      cal: !!i.cal && !!i.start, color: COLORS.includes(i.color) ? i.color : "", memo: i.memo || "",
      subs: Array.isArray(i.subs) ? i.subs.filter((s) => s && s.t).map((s) => ({ id: s.id || newId(), t: String(s.t), done: !!s.done })) : [],
      order: +i.order || 0,
    }));
    return { lists, items, cur: ids.includes(r.cur) ? r.cur : lists[0].id, view: ids.includes(r.view) ? r.view : "all", by: r.by === "added" ? "added" : "date", hide: !!r.hide,   // hide: 완료한 일 접음
      fold: Array.isArray(r.fold) ? ids.filter((x) => r.fold.includes(x)) : [] };   // fold: 접은 목록
  }
  async function load() {
    if (loaded) return;
    loaded = true;
    let r = null;
    if (preview || !api) { try { r = JSON.parse(localStorage.getItem("otalarm.todos") || "null"); } catch (e) { r = null; } }
    else { try { r = await api.todos_load(); } catch (e) { r = null; } }
    if (r && typeof r === "object") D = norm(r);
  }
  let saveT = null;
  function save() {
    clearTimeout(saveT);
    saveT = setTimeout(saveNow, 200);
    if (Todo.onChange) { try { Todo.onChange(); } catch (e) { /* 무시 */ } }
  }
  async function saveNow() {
    if (preview || !api) { try { localStorage.setItem("otalarm.todos", JSON.stringify(D)); } catch (e) { /* 무시 */ } return; }
    try { await api.todos_save(D); } catch (e) { /* 무시 */ }
  }

  const listOf = (id) => D.lists.find((l) => l.id === id) || D.lists[0];
  const itemOf = (id) => D.items.find((i) => i.id === id) || null;
  const colorOf = (it) => listOf(it.list).color || "";   // 할 일 색 = 목록 색
  const visible = () => !$("#panel-todo").hidden;

  // ---------- 그리기 ----------
  const ICO = {
    cal: '<svg viewBox="0 0 24 24"><rect x="3.5" y="5" width="17" height="15" rx="3"/><path d="M3.5 10h17M8 3v4M16 3v4"/></svg>',
    pin: '<svg viewBox="0 0 24 24"><path d="M9.5 3.5h5l-.8 6.2 3.3 3.3H7l3.3-3.3z"/><path d="M12 13v7.5"/></svg>',
    star: '<svg viewBox="0 0 24 24"><path d="M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8-5.2-2.7-5.2 2.7 1-5.8-4.3-4.1 5.9-.9z"/></svg>',
    trash: '<svg viewBox="0 0 24 24"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3"/></svg>',
    x: '<svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg>',
    back: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14.5 5.5L8 12l6.5 6.5"/></svg>',
    next: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9.5 5.5L16 12l-6.5 6.5"/></svg>',
    plus: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>',
    down: '<svg viewBox="0 0 24 24"><path d="M7 10l5 5 5-5"/></svg>',
    more: '<svg viewBox="0 0 24 24"><circle cx="5" cy="12" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="19" cy="12" r="1.6"/></svg>',
  };

  // 네모 아래 날짜: 오늘 · 내일 · 1.2 (토) · 12.30 ~ 1.4 · 1일 지남
  function whenText(it) {
    if (!it.end) return "날짜 없음";
    const n = diff(today(), it.end);
    if (!it.done && n < 0) return -n + "일 지남";
    if (it.start !== it.end) return md(it.start) + " ~ " + md(it.end);
    return n === 0 ? "오늘" : n === 1 ? "내일" : mdw(it.end);
  }
  // 남은 날 표시: [글, 급함?]
  function badge(it) {
    if (it.done || !it.end) return null;
    const t0 = today();
    if (it.start > t0) {
      const n = diff(t0, it.start);
      return [n === 1 ? "내일 시작" : n + "일 뒤 시작", false];
    }
    const n = diff(t0, it.end);
    if (n < 0) return [-n + "일 지남", true];
    if (n === 0) return ["오늘까지", true];
    if (n === 1) return ["D-1", true];
    return ["D-" + n, false];
  }

  const inView = (i) => D.view === "all" || i.list === D.view;
  const viewName = () => (D.view === "all" ? "전체" : listOf(D.view).name);

  // 위 단추 · 맨 아래 상태 줄
  function renderHead() {
    const t0 = today(), mine = D.items.filter(inView);
    const left = mine.filter((i) => !i.done), done = mine.length - left.length;
    const due = left.filter((i) => i.end && i.end <= t0).length;
    const it = openId && itemOf(openId);
    $("#panel-todo").classList.toggle("is-in", !!it);   // 들어가 있으면 위 입력칸 자리까지 덮음
    $("#td-vname").textContent = viewName();
    $("#td-vn").textContent = left.length;
    $("#td-sub").textContent = !it ? "남은 " + left.length + "개" + (due ? " · 오늘까지 " + due + "개" : "")
      : it.subs.length ? "세부 할 일 " + it.subs.length + "개 중 " + it.subs.filter((x) => x.done).length + "개 완료" : "세부 할 일 없음";
    $("#td-keys").textContent = it ? "Enter 넣기 · Esc 돌아가기" : "Enter 넣기 · Space 완료 · Del 삭제";
  }

  function sorted(items) {
    const pinned = items.filter((x) => x.pin).sort((x, y) => x.pin - y.pin);   // 고정: 누른 순서대로 맨 위
    const a = items.filter((x) => !x.pin);
    if (D.by === "date") a.sort((x, y) => (x.end || "9999").localeCompare(y.end || "9999") || y.order - x.order);
    else a.sort((x, y) => y.order - x.order);   // 최근 추가가 맨 위
    return pinned.concat(a);
  }

  // ---------- 네모 ----------
  const cc = (it) => { const c = colorOf(it); return " cal-c" + (c ? " cal-c--" + c : ""); };
  const lateCls = (it) => (it.done || !it.end ? "" : it.end < today() ? " is-late" : it.end === today() ? " is-today" : "");
  // 네모 겉: 제목 + 남은 세부 할 일 수 · 남은 세부 할 일(들어가는 만큼) · 날짜와 완료 동그라미
  function cardHtml(it) {
    const left = it.subs.filter((x) => !x.done);
    return '<div class="td-hd"><h3>' + esc(it.title) + "</h3>" + (it.subs.length && !it.done ? "<b>" + left.length + "</b>" : "") + "</div>" +
      (it.done || !it.subs.length ? '<div class="td-ss"></div>'
        : left.length ? '<div class="td-ss">' + left.map((x) => '<div class="td-s"><button type="button" class="td-ck" data-s="' + esc(x.id) + '" aria-label="완료"></button><span>' + esc(x.t) + "</span></div>").join("") + "</div>"
          : '<div class="td-ss is-none">모두 끝냈어요</div>') +
      '<div class="td-ft"><span class="td-d' + lateCls(it) + '">' + esc(whenText(it)) + '</span><small></small>' +
      (it.pin ? '<span class="td-pinmk" title="고정">' + ICO.pin + "</span>" : "") +
      (it.star ? '<span class="td-star" title="중요">★</span>' : "") +
      '<button type="button" class="td-ck td-ck--b" aria-label="할 일 완료" title="' + (it.done ? "완료 풀기" : "완료") + '"></button></div>';
  }

  function renderItems(keepScroll) {
    if (openId) { renderFull(); return; }
    const sc = $("#td-scroll"), box = $("#td-items");
    const prevTop = sc.scrollTop;
    const typing = document.activeElement && document.activeElement.closest(".td-new");
    $("#td-full").hidden = true; $("#td-full").textContent = "";
    sc.classList.remove("is-under");
    box.textContent = "";
    box.classList.toggle("is-kbd", kbd);
    const mine = D.items.filter(inView);
    const done = mine.filter((i) => i.done).sort((a, b) => b.doneAt - a.doneAt);
    const todo = sorted(mine.filter((i) => !i.done));
    // 목록마다 한 묶음(제목 줄을 누르면 접힘) + 맨 아래 완료 묶음. 목록 하나만 볼 때는 제목 줄 없이
    D.lists.filter((l) => D.view === "all" || l.id === D.view).forEach((l) => {
      const its = todo.filter((i) => i.list === l.id), all = D.view === "all";
      const g = group(all && { cls: "cal-c" + (l.color ? " cal-c--" + l.color : ""), name: l.name, n: its.length }, all && D.fold.includes(l.id), its,
        (on) => { D.fold = D.fold.filter((x) => x !== l.id); if (on) D.fold.push(l.id); });
      g.dataset.list = l.id;
      g.querySelector(".td-grid").appendChild(newTile(l));
      box.appendChild(g);
    });
    if (done.length) {
      const g = group({ cls: "is-fin", name: "완료", n: done.length }, D.hide, done, (on) => { D.hide = on; });
      g.querySelector(".td-gt").id = "td-donebtn";
      box.appendChild(g);
    }
    if (typing && adding) { const a = box.querySelector(".td-new textarea"); if (a) a.focus({ preventScroll: true }); }
    popId = null;
    fitCards();
    sc.scrollTop = keepScroll === "top" ? 0 : prevTop;
  }
  // 묶음 하나: 제목 줄(누르면 접고 폄) + 네모들
  function group(head, fold, its, onFold) {
    const g = document.createElement("section");
    g.className = "td-grp" + (fold ? " is-fold" : "");
    g.innerHTML = (head ? '<button type="button" class="td-gt ' + head.cls + '" aria-expanded="' + !fold + '" title="' + (fold ? "펴기" : "접기") + '"><i></i><span>' + esc(head.name) + "</span><b>" + head.n + "</b>" + ICO.down + "</button>" : "") +
      '<div class="td-fold"><div><div class="td-grid"></div></div></div>';
    const grid = g.querySelector(".td-grid"), h = g.querySelector(".td-gt");
    its.forEach((it) => grid.appendChild(card(it)));
    let t = 0;
    g.setFold = (on) => {
      g.classList.add("is-mov");   // 움직이는 동안만 넘친 부분을 자름
      clearTimeout(t); t = setTimeout(() => {
        g.classList.remove("is-mov");
        if (on || drag || !g.isConnected || openId) return;   // 편 네모가 화면 아래에 있으면 보이게 올림(제목 줄은 남김)
        const sc = $("#td-scroll"), a = g.getBoundingClientRect(), b = sc.getBoundingClientRect(), n = Math.min(a.bottom - b.bottom, a.top - b.top);
        if (n > 0) sc.scrollBy({ top: n, behavior: still() ? "auto" : "smooth" });
      }, 300);
      g.classList.toggle("is-fold", on);
      h.setAttribute("aria-expanded", !on); h.title = on ? "펴기" : "접기";
      if (on && its.some((x) => x.id === selId)) selId = null;   // 안 보이는 네모에 키보드가 먹지 않게
      onFold(on); save();
    };
    if (h) h.addEventListener("click", () => g.setFold(!g.classList.contains("is-fold")));
    return g;
  }
  // 묶음 끝의 점선 네모: 누르면 그 자리에 적고 Enter, 이어서 또 적음
  function newTile(l) {
    const el = document.createElement("div"), on = adding && adding.list === l.id;
    if (!on) {
      el.className = "td-new";
      el.innerHTML = '<button type="button">' + ICO.plus + "<span>" + esc(l.name) + "에 추가</span></button>";
      el.firstElementChild.addEventListener("click", () => { adding = { list: l.id, t: "" }; renderItems(true); const a = $(".td-new textarea"); a.focus({ preventScroll: true }); el.scrollIntoView && a.parentNode.scrollIntoView({ block: "nearest" }); });
      return el;
    }
    el.className = "td-new is-on";
    el.innerHTML = '<textarea rows="3" maxlength="80" spellcheck="false" placeholder="할 일 입력" aria-label="' + esc(l.name) + '에 할 일 입력"></textarea><small></small>';
    const a = el.firstElementChild;
    const hint = () => { const p = a.value.trim() ? parseWhen(a.value.trim()) : null; el.lastElementChild.textContent = p && p.start ? (p.start === p.end ? mdw(p.end) + " 까지" : md(p.start) + " ~ " + md(p.end)) : "Enter 넣기"; };
    a.value = adding.t; hint();
    a.addEventListener("input", () => { if (/\n/.test(a.value)) a.value = a.value.replace(/\s*\n\s*/g, " "); adding.t = a.value; hint(); });
    a.addEventListener("keydown", (e) => {
      if (e.isComposing) return;
      if (e.key === "Enter") { e.preventDefault(); const v = a.value.trim(); if (!v) return; adding.t = ""; addItem(v, l, { start: "", end: "", cal: true }); const b = $(".td-new.is-on"); if (b) b.scrollIntoView({ block: "nearest" }); }
      else if (e.key === "Escape") { e.preventDefault(); adding = null; renderItems(true); }
    });
    a.addEventListener("blur", () => setTimeout(() => { if (a.isConnected && document.activeElement !== a && adding && !adding.t.trim()) { adding = null; el.replaceWith(newTile(l)); } }, 120));   // 비우고 나가면 도로 점선
    return el;
  }
  // 네모에 다 못 들어간 세부 할 일은 '+2개'로(넘친 줄은 옆 칸으로 밀려 안 보임)
  function fitCards() {
    const boxes = Array.from(document.querySelectorAll("#td-items .td-ss"));
    const n = boxes.map((b) => Array.from(b.children).filter((r) => r.offsetLeft > b.children[0].offsetLeft).length);
    boxes.forEach((b, i) => { b.parentNode.querySelector(".td-ft small").textContent = n[i] ? "+" + n[i] + "개" : ""; });
  }

  function card(it) {
    const el = document.createElement("div");
    el.className = "td-it" + cc(it) + (it.done ? " is-done" : "") + (it.pin ? " is-pin" : "") + (it.id === selId ? " is-sel" : "") + (it.id === popId ? " is-pop" : "");
    el.dataset.id = it.id;
    el.innerHTML = cardHtml(it);
    el.querySelector(".td-ck--b").addEventListener("click", () => toggleDone(it));
    el.querySelectorAll(".td-s .td-ck").forEach((b) => b.addEventListener("click", () => {
      const x = it.subs.find((y) => y.id === b.dataset.s);
      if (!x || x.done) return;
      x.done = true;
      b.parentNode.classList.add("is-done");
      save(); later();
    }));
    el.addEventListener("mousedown", (e) => startDrag(e, el, it));
    return el;
  }
  // 체크 표시를 잠깐 보여 준 다음 다시 그림
  let laterT = null;
  function later() {
    clearTimeout(laterT);
    renderHead();
    laterT = setTimeout(() => { if (!openId && !drag) renderItems(true); }, still() ? 0 : 320);
  }

  // ---------- 네모 속으로 들어가기 · 나오기 ----------
  const still = () => matchMedia("(prefers-reduced-motion: reduce)").matches || document.documentElement.classList.contains("no-anim");
  const cardEl = (id) => document.querySelector('.td-grp:not(.is-fold) .td-it[data-id="' + id + '"]');
  let zoom = null;   // 커지거나 줄어드는 중인 움직임
  // 네모 ↔ 화면 가득: 겉(td-ghost)은 흐려지고 속은 또렷해지면서 크기가 바뀜
  function zoomFull(el, it, out, done) {
    const full = $("#td-full"), sc = $("#td-scroll");
    const a = el.getBoundingClientRect(), b = full.getBoundingClientRect(), p = full.parentNode.getBoundingClientRect();
    const box = (r) => ({ left: r.left - p.left + "px", top: r.top - p.top + "px", width: r.width + "px", height: r.height + "px" });
    const inner = full.firstElementChild;
    const ghost = document.createElement("div");
    ghost.className = "td-ghost";
    ghost.style.cssText = "width:" + a.width + "px;height:" + a.height + "px";
    ghost.innerHTML = cardHtml(it);
    ghost.querySelector(".td-ft small").textContent = el.querySelector(".td-ft small").textContent;
    full.appendChild(ghost);
    inner.style.width = b.width + "px"; inner.style.height = b.height + "px";
    const opt = { duration: out ? 240 : 280, easing: "cubic-bezier(0.2, 0.8, 0.2, 1)", fill: "both" };
    const dir = (frames) => (out ? frames.slice().reverse().map((k) => ("offset" in k ? Object.assign({}, k, { offset: 1 - k.offset }) : k)) : frames);
    const fade = Object.assign({}, opt, { easing: "linear" });
    const anims = [
      full.animate(dir([box(a), box(b)]), opt),
      inner.animate(dir([{ opacity: 0, offset: 0 }, { opacity: 0, offset: 0.35 }, { opacity: 1, offset: 1 }]), fade),   // 겉 글자가 사라진 다음 속 글자가 나와 겹치지 않음
      ghost.animate(dir([{ opacity: 1, offset: 0 }, { opacity: 0, offset: 0.35 }, { opacity: 0, offset: 1 }]), fade),
      sc.animate(dir([{ opacity: 1 }, { opacity: 0 }]), opt),
    ];
    el.style.visibility = "hidden";
    const end = () => {
      if (zoom !== end) return;
      zoom = null;
      anims.forEach((x) => x.cancel());
      ghost.remove(); inner.style.width = inner.style.height = ""; el.style.visibility = "";
      done();
    };
    zoom = end;
    anims[0].onfinish = end;
    setTimeout(end, opt.duration + 120);
  }
  function openCard(it) {
    if (zoom) zoom();
    clearTimeout(laterT);
    const el = cardEl(it.id);
    openId = selId = it.id; kbd = false;
    renderHead(); renderFull();
    const inp = $("#td-subin");
    if (inp) inp.focus({ preventScroll: true });
    const under = () => $("#td-scroll").classList.toggle("is-under", !!openId);
    if (el && !still()) zoomFull(el, it, false, under); else under();
  }
  function closeCard() {
    if (zoom) zoom();
    const it = itemOf(openId), full = $("#td-full");
    if (!it) { openId = null; renderHead(); renderItems(true); return; }
    // 네모 화면을 밑에 먼저 그려 두고, 위에 덮인 화면이 그 네모 자리로 줄어듦
    const keep = full.firstElementChild;
    openId = null;
    if (document.activeElement && document.activeElement.closest("#panel-todo")) document.activeElement.blur();
    renderHead(); renderItems(true);
    const el = cardEl(it.id);
    if (!el || !keep || still()) return;
    el.scrollIntoView({ block: "nearest" });
    full.className = "td-full" + cc(it);
    full.appendChild(keep); full.hidden = false;
    zoomFull(el, it, true, () => { full.hidden = true; full.textContent = ""; });
  }

  function render(scrollTop) {
    if (!loaded) return;
    const sc = $("#td-scroll");   // 스크롤바 자리를 오른쪽 여백으로 빼서 목록 끝을 위 단추 끝과 맞춤
    if (sc.offsetWidth) sc.style.marginRight = -Math.min(sc.offsetWidth - sc.clientWidth, parseFloat(getComputedStyle($("#panel-todo")).paddingRight) || 0) + "px";
    renderHead();
    renderItems(scrollTop ? "top" : true);
    renderDock();
  }

  // ---------- 할 일 고치기 ----------
  function toggleDone(it) {
    it.done = !it.done;
    it.doneAt = it.done ? Date.now() : 0;
    save();
    if (openId) { if (it.done) closeCard(); else { renderHead(); renderItems(true); } return; }
    const el = cardEl(it.id);
    if (it.done && el) { el.classList.add("is-done"); later(); } else { renderHead(); renderItems(true); }
  }
  function act(it, a) {
    const t0 = today();
    if (a === "today") { it.start = t0; it.end = t0; }
    else if (a === "later") {
      if (!it.end) { it.start = it.end = addDays(t0, 1); }
      else {
        const n = diff(it.end, (it.end < t0 ? t0 : it.end)) + 1;
        it.start = addDays(it.start, n); it.end = addDays(it.end, n);
      }
    } else if (a === "star") it.star = !it.star;
    else if (a === "pin") it.pin = it.pin ? 0 : Date.now();   // 고정: 누른 순서대로 맨 위
    else if (a === "del") { remove(it); return; }
    save(); renderHead(); renderItems(true);
  }
  function remove(it) {
    D.items = D.items.filter((x) => x !== it);
    if (openId === it.id) openId = null;
    if (selId === it.id) selId = null;
    save(); renderHead(); renderItems(true);
  }

  // 들어간 화면: 제목 · 칩 한 줄(기간 · 캘린더 · 목록 · 고정 · 중요 · 삭제) · 세부 할 일 · 메모
  function renderFull() {
    const it = itemOf(openId), full = $("#td-full");
    if (!it) { openId = null; renderHead(); renderItems(true); return; }
    const old = full.querySelector(".td-page"), same = old && full.dataset.id === it.id, top = same ? old.scrollTop : 0;
    const was = same && $("#td-subin"), typed = was ? was.value : "", typing = was && document.activeElement === was;   // 적다 만 글은 다시 그려도 그대로
    const l = listOf(it.list), left = it.subs.filter((x) => !x.done);
    const line = (x) => '<div class="td-s' + (x.done ? " is-done" : "") + '" data-s="' + esc(x.id) + '"><button type="button" class="td-ck" aria-label="완료"></button>' +
      '<input type="text" maxlength="80" spellcheck="false" aria-label="세부 할 일" value="' + esc(x.t) + '" /><button type="button" class="td-sx" title="지우기" aria-label="지우기">' + ICO.x + "</button></div>";
    full.dataset.id = it.id;
    full.className = "td-full" + cc(it) + (it.done ? " is-done" : "");
    full.hidden = false;
    full.innerHTML = '<div class="td-page">' +
      '<div class="td-bar"><button type="button" class="td-back" title="돌아가기 (Esc)" aria-label="돌아가기">' + ICO.back + "</button>" +
      '<span class="td-chips__sp"></span>' +
      '<button type="button" class="td-ibtn td-ibtn--pin' + (it.pin ? " is-on" : "") + '" title="' + (it.pin ? "고정 풀기" : "맨 앞에 고정") + '">' + ICO.pin + "</button>" +
      '<button type="button" class="td-ibtn td-ibtn--star' + (it.star ? " is-on" : "") + '" title="중요">' + ICO.star + "</button>" +
      '<button type="button" class="td-ibtn td-ibtn--del" title="삭제">' + ICO.trash + "<span>한 번 더 누르면 삭제</span></button></div>" +
      '<div class="td-hd"><button type="button" class="td-ck td-ck--b" aria-label="할 일 완료" title="' + (it.done ? "완료 풀기" : "할 일 완료") + '"></button>' +
      '<input class="td-title" type="text" maxlength="80" spellcheck="false" aria-label="할 일 제목" value="' + esc(it.title) + '" />' + (it.subs.length ? "<b>" + left.length + "</b>" : "") + "</div>" +
      '<div class="td-chips">' +
      '<button type="button" class="td-chip td-chip--date' + (it.start ? "" : " is-empty") + '">' + ICO.cal + "<span>" + (it.start ? esc(it.start === it.end ? mdw(it.end) + " 까지" : mdw(it.start) + " ~ " + mdw(it.end)) : "기간 정하기") + "</span></button>" +
      (it.start ? '<button type="button" class="td-chip td-chip--cal' + (it.cal ? " is-on" : "") + '" role="switch" aria-checked="' + it.cal + '">캘린더 표시<i></i></button>' : "") +
      '<button type="button" class="td-chip td-chip--list"><i></i>' + esc(l.name) + ICO.down + "</button></div>" +
      '<div class="td-cd">' + left.map(line).join("") +
      (it.subs.length < SUB_MAX ? '<label class="td-s td-add"><i></i><input id="td-subin" type="text" maxlength="80" autocomplete="off" spellcheck="false" placeholder="세부 할 일 추가" aria-label="세부 할 일 추가" /><em>Enter</em></label>'
        : "<p>세부 할 일은 " + SUB_MAX + "개까지 넣을 수 있어요</p>") +
      it.subs.filter((x) => x.done).map(line).join("") + "</div>" +
      '<textarea class="td-cd td-memo" rows="2" maxlength="1000" placeholder="메모 추가…" aria-label="메모">' + esc(it.memo) + "</textarea></div>";
    const inn = full.firstElementChild, q = (sel) => inn.querySelector(sel);
    const again = () => { save(); renderHead(); renderFull(); };
    const add = q("#td-subin");
    if (add) {
      add.value = typed;
      add.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); addSub(); } });
      if (typing) add.focus({ preventScroll: true });
    }
    q(".td-back").addEventListener("click", closeCard);
    // 글 고치기: 쓰는 대로 저장, 비우고 나가면 원래 글로
    const edit = (inp, get, set) => {
      inp.addEventListener("input", () => { const v = inp.value.trim(); if (v) { set(v); save(); } });
      inp.addEventListener("blur", () => { if (!inp.value.trim()) inp.value = get(); });
      inp.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); if (add) add.focus(); else inp.blur(); } });
    };
    q(".td-ck--b").addEventListener("click", () => toggleDone(it));
    edit(q(".td-title"), () => it.title, (v) => { it.title = v; });
    q(".td-chip--date").addEventListener("click", (e) => { e.stopPropagation(); if (!$("#td-menu").hidden) { closeMenu(); return; } dateMenu(it, e.currentTarget); });
    const cal = q(".td-chip--cal");
    if (cal) cal.addEventListener("click", () => { it.cal = !it.cal; again(); });
    q(".td-chip--list").addEventListener("click", (e) => { e.stopPropagation(); if (!$("#td-menu").hidden) { closeMenu(); return; } listPick(it, e.currentTarget); });
    q(".td-ibtn--star").addEventListener("click", () => { it.star = !it.star; again(); });
    q(".td-ibtn--pin").addEventListener("click", () => act(it, "pin"));
    const del = q(".td-ibtn--del");
    del.addEventListener("click", () => { if (!del.classList.contains("is-armed")) { del.classList.add("is-armed"); return; } remove(it); });
    inn.querySelectorAll(".td-s[data-s]").forEach((r) => {
      const x = it.subs.find((y) => y.id === r.dataset.s);
      r.querySelector(".td-ck").addEventListener("click", () => { x.done = !x.done; again(); });
      r.querySelector(".td-sx").addEventListener("click", () => { it.subs = it.subs.filter((y) => y !== x); again(); });
      edit(r.querySelector("input"), () => x.t, (v) => { x.t = v; });
    });
    const memo = q(".td-memo");
    const fit = () => { memo.style.height = "auto"; memo.style.height = memo.scrollHeight + "px"; };
    memo.addEventListener("input", () => { it.memo = memo.value; save(); fit(); });
    fit();
    inn.scrollTop = top;
  }
  // 적은 자리에 그대로 들어가고, 입력 줄은 바로 아래로 내려가 이어 씀
  function addSub() {
    const inp = $("#td-subin"), it = itemOf(openId), v = inp.value.trim();
    if (!it || !v || it.subs.length >= SUB_MAX) return;
    it.subs.push({ id: newId(), t: v.slice(0, 80), done: false });
    inp.value = "";
    save(); renderHead(); renderFull();
    const next = $("#td-subin");
    if (next) next.parentNode.scrollIntoView({ block: "nearest" });
  }

  // ---------- 끌어서 순서 바꾸기(추가한 순일 때) · 누르면 들어가기 ----------
  let drag = null;
  function startDrag(e, el, it) {
    if (e.button !== 0 || e.target.closest("button, input, textarea, select")) return;
    kbd = false;
    $("#td-items").classList.remove("is-kbd");
    drag = { el, it, x0: e.clientX, y0: e.clientY, on: false };
  }
  document.addEventListener("mousemove", (e) => {
    if (!drag) return;
    if (!drag.on) {
      if (Math.hypot(e.clientX - drag.x0, e.clientY - drag.y0) < 5 || drag.it.done || drag.it.pin || (D.by !== "added" && D.view !== "all")) return;
      drag.on = true;
      drag.el.classList.add("is-drag");
      document.body.classList.add("is-tddrag");
    }
    // 다른 묶음에 올라서면 그 묶음으로(접혀 있으면 펴짐), 추가한 순이면 올라선 네모의 자리로(나머지는 한 칸씩 밀림)
    const g = e.target.closest ? e.target.closest(".td-grp[data-list]") : null;
    if (!g) return;
    if (g.classList.contains("is-fold")) g.setFold(false);
    if (g !== drag.el.closest(".td-grp")) { g.querySelector(".td-new").before(drag.el); return; }
    if (D.by !== "added") return;
    const cards = Array.from(g.querySelectorAll(".td-it:not(.is-pin)"));
    const over = cards.find((r) => { const b = r.getBoundingClientRect(); return r !== drag.el && e.clientX > b.left && e.clientX < b.right && e.clientY > b.top && e.clientY < b.bottom; });
    if (over) { if (cards.indexOf(over) > cards.indexOf(drag.el)) over.after(drag.el); else over.before(drag.el); }
  });
  document.addEventListener("mouseup", () => {
    if (!drag) return;
    const d = drag;
    drag = null;
    if (!d.on) { openCard(d.it); return; }
    document.body.classList.remove("is-tddrag");
    const g = d.el.closest(".td-grp");
    if (g) d.it.list = g.dataset.list;
    if (g && D.by === "added") {   // 그 묶음의 새 순서를 전체 순서에 끼워 넣음(다른 묶음의 자리는 그대로)
      const seq = Array.from(g.querySelectorAll(".td-it:not(.is-pin)")).map((r) => itemOf(r.dataset.id)).filter(Boolean);
      const all = D.items.slice().sort((x, y) => y.order - x.order).map((x) => (seq.includes(x) ? null : x));
      let n = 0;
      all.forEach((x, i) => { (x || seq[n++]).order = all.length - i; });
    }
    selId = d.it.id;
    save(); renderItems(true);
  });

  // ---------- 위 입력칸 ----------
  function target() { return listOf(D.cur); }
  function renderDock() {
    const tl = target();
    const to = $("#td-to");
    to.className = "td-to cal-c" + (tl.color ? " cal-c--" + tl.color : "");
    to.querySelector("span").textContent = tl.name;
    const inp = $("#td-in");
    const p = inp.value.trim() ? parseWhen(inp.value.trim()) : null;
    const s = p ? p.start : draft.start, e = p ? p.end : draft.end;
    const w = $("#td-when");
    w.hidden = !s;
    if (s) {
      const cal = p ? s !== e : draft.cal && s !== e;
      w.innerHTML = ICO.cal + esc(s === e ? mdw(e) + " 까지" : mdw(s) + " ~ " + mdw(e)) + (cal ? '<b>캘린더</b>' : "");
    }
    $("#td-dcal").classList.toggle("is-on", !!draft.start);
  }
  function addFromDock() {
    const inp = $("#td-in"), raw = inp.value.trim();
    if (!raw) return;
    const dr = draft;
    draft = { start: "", end: "", cal: true };
    inp.value = "";
    addItem(raw, target(), dr);
    inp.focus();
  }
  function addItem(raw, tl, dr) {
    const p = parseWhen(raw);
    const title = (p ? p.rest : raw).slice(0, 80);
    const s = p ? p.start : dr.start, e = p ? p.end : dr.end;
    const maxO = D.items.reduce((m, i) => Math.max(m, i.order), 0);
    const it = { id: newId(), list: tl.id, title, done: false, doneAt: 0, star: false, start: s || "", end: e || "",
      cal: !!s && s !== e && (p ? true : dr.cal), color: "", memo: "", subs: [], order: maxO + 1 };
    D.items.push(it);
    if (D.view !== "all") D.view = tl.id;
    unfold(it);
    selId = popId = it.id; kbd = false;
    save(); render();
    const r = cardEl(it.id);   // 날짜순으로 어디에 들어갔는지 보이게
    if (r) r.scrollIntoView({ block: "nearest" });
  }
  const unfold = (it) => { if (it.done) D.hide = false; else D.fold = D.fold.filter((x) => x !== it.list); };

  // ---------- 작은 창(목록 메뉴 · 넣을 목록 · 기간) ----------
  function closeMenu() { const m = $("#td-menu"); m.hidden = true; m.textContent = ""; delArm = null; $("#td-view").setAttribute("aria-expanded", "false"); }
  function placeMenu(anchor, right) {
    const m = $("#td-menu"), panel = $("#panel-todo");
    m.hidden = false;
    m.scrollTop = 0;
    const a = anchor.getBoundingClientRect(), p = panel.getBoundingClientRect();
    const w = m.offsetWidth, h = m.offsetHeight;
    const x = Math.min((right ? a.right - w : a.left) - p.left, p.width - w - 8);
    m.style.left = Math.max(8, x) + "px";
    let y = a.bottom - p.top + 6;
    if (y + h > p.height - 8) y = Math.max(8, a.top - p.top - h - 6);   // 아래가 모자라면 위로
    m.style.top = y + "px";
  }
  const pickItem = (l, on, n) => '<button type="button" role="menuitemradio" aria-checked="' + on + '" class="td-menu__item cal-c' + (l.color ? " cal-c--" + l.color : "") + '" data-id="' + l.id + '"><i></i><span>' + esc(l.name) + "</span>" + (n == null ? "" : "<b>" + n + "</b>") + "</button>";
  // 오른쪽 위: 볼 목록 · 새 목록 · 보기 방식
  function viewMenu() {
    const m = $("#td-menu"), btn = $("#td-view");
    const left = (id) => D.items.filter((i) => !i.done && (!id || i.list === id)).length;
    const plain = (k, v, name, on, n) => '<button type="button" role="menuitemradio" aria-checked="' + on + '" class="td-menu__item is-plain" data-' + k + '="' + v + '"><span>' + name + "</span>" + (n == null ? "" : "<b>" + n + "</b>") + "</button>";
    m.innerHTML = plain("id", "all", "전체", D.view === "all", left()) +
      D.lists.map((l) => '<div class="td-menu__row">' + pickItem(l, l.id === D.view, left(l.id)) +
        '<button type="button" class="td-menu__more" data-id="' + l.id + '" title="이름 · 색 바꾸기, 삭제" aria-label="' + esc(l.name) + ' 목록 고치기">' + ICO.more + "</button></div>").join("") +
      '<button type="button" class="td-menu__item is-plain is-new"><span>+ 새 목록</span></button><hr>' +
      plain("by", "date", "날짜순", D.by === "date") + plain("by", "added", "추가한 순", D.by === "added");
    m.querySelectorAll(".td-menu__item[data-id]").forEach((b) => b.addEventListener("click", () => {
      D.view = b.dataset.id;
      if (D.view !== "all") D.cur = D.view;
      selId = null;
      closeMenu(); save(); render(true);
    }));
    m.querySelectorAll(".td-menu__item[data-by]").forEach((b) => b.addEventListener("click", () => { D.by = b.dataset.by; closeMenu(); save(); render(true); }));
    m.querySelectorAll(".td-menu__more").forEach((b) => b.addEventListener("click", () => listMenu(listOf(b.dataset.id))));
    m.querySelector(".is-new").addEventListener("click", () => listMenu(null));
    placeMenu(btn, true);
    btn.setAttribute("aria-expanded", "true");
  }
  function listMenu(l) {
    const m = $("#td-menu");
    const isNew = !l;
    let color = l ? l.color : (COLORS.find((k) => !D.lists.some((x) => x.color === k)) || "");   // 새 목록은 아직 안 쓴 색
    m.innerHTML =
      '<div class="td-menu__hd">' + (isNew ? "새 목록" : "목록 고치기") + "</div>" +
      '<input class="td-menu__in" type="text" maxlength="20" placeholder="목록 이름 (예: 업무, 개인)" value="' + (l ? esc(l.name) : "") + '" />' +
      '<div class="td-menu__colors">' + COLORS.map((k) => '<button type="button" class="td-ed__color cal-c' + (k ? " cal-c--" + k : "") + (k === color ? " is-on" : "") + '" data-c="' + k + '" title="' + COLOR_NAME[k] + '"></button>').join("") + "</div>" +
      '<div class="td-menu__foot">' + (isNew || D.lists.length < 2 ? "" : '<button type="button" class="td-menu__del">목록 삭제</button>') +
      '<button type="button" class="td-menu__ok">' + (isNew ? "만들기" : "확인") + "</button></div>";
    const inp = m.querySelector(".td-menu__in");
    const ok = () => {
      const name = inp.value.trim().slice(0, 20);
      if (!name) { inp.focus(); return; }
      if (isNew) {
        if (D.lists.length >= 30) return;
        const nl = { id: newId(), name, color };
        D.lists.push(nl); D.cur = nl.id; if (D.view !== "all") D.view = nl.id; openId = null;
      } else { l.name = name; l.color = color; }
      closeMenu(); save(); render(true);
    };
    m.querySelectorAll(".td-ed__color").forEach((b) => b.addEventListener("click", () => {
      color = b.dataset.c;
      m.querySelectorAll(".td-ed__color").forEach((x) => x.classList.toggle("is-on", x === b));
    }));
    inp.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); ok(); } else if (e.key === "Escape") closeMenu(); });
    m.querySelector(".td-menu__ok").addEventListener("click", ok);
    const del = m.querySelector(".td-menu__del");
    if (del) del.addEventListener("click", () => {
      const n = D.items.filter((i) => i.list === l.id).length;
      if (n && delArm !== l.id) { delArm = l.id; del.textContent = "할 일 " + n + "개도 지워져요 · 한 번 더"; del.classList.add("is-armed"); return; }
      D.items = D.items.filter((i) => i.list !== l.id);
      D.lists = D.lists.filter((x) => x !== l);
      if (D.view === l.id) D.view = "all";
      if (D.cur === l.id) D.cur = D.lists[0].id;
      openId = null;
      closeMenu(); save(); render(true);
    });
    placeMenu($("#td-view"), true);
    inp.focus(); inp.select();
  }
  function toMenu() {
    const m = $("#td-menu");
    m.innerHTML = '<div class="td-menu__hd">넣을 목록</div>' + D.lists.map((l) => pickItem(l, l.id === D.cur)).join("");
    m.querySelectorAll(".td-menu__item").forEach((b) => b.addEventListener("click", () => {
      D.cur = b.dataset.id;
      closeMenu(); save(); renderDock(); $("#td-in").focus();
    }));
    placeMenu($("#td-to"));
  }
  function listPick(it, anchor) {
    const m = $("#td-menu");
    m.innerHTML = '<div class="td-menu__hd">목록 옮기기</div>' + D.lists.map((l) => pickItem(l, l.id === it.list)).join("");
    m.querySelectorAll(".td-menu__item").forEach((b) => b.addEventListener("click", () => {
      closeMenu();
      if (b.dataset.id === it.list) return;
      it.list = b.dataset.id; save(); renderHead(); renderItems(true);
    }));
    placeMenu(anchor);
  }
  // 날짜 정하기 — 누르면 바로 달력. 한 번 누르면 그날까지, 끌면 기간. 입력칸(draft) · 들어간 할 일(it) 둘 다
  function dateMenu(it, anchor) {
    const m = $("#td-menu"), t0 = today(), tg = it || draft;
    let s = tg.start, e = tg.end, from = "", flip = 0;
    const d0 = k2d(s || t0);
    let y = d0.getFullYear(), mo = d0.getMonth();
    m.innerHTML = '<div class="td-cal"><div class="td-cal__hd"><b></b><button type="button" data-go="-1" title="이전 달" aria-label="이전 달">' + ICO.back + '</button><button type="button" data-go="1" title="다음 달" aria-label="다음 달">' + ICO.next + "</button></div>" +
      '<div class="td-cal__g td-cal__w">' + Array.from(DAYS, (x) => "<i>" + x + "</i>").join("") + '</div><div class="td-cal__g td-cal__d"></div>' +
      '<div class="td-cal__ft">끌면 기간으로 정해져요' + (s ? '<button type="button">날짜 지우기</button>' : "") + "</div></div>";
    const box = m.firstElementChild, grid = box.querySelector(".td-cal__d");
    const live = () => box.isConnected;
    const paint = () => grid.querySelectorAll("button").forEach((b) => {
      const k = b.dataset.k, on = !!s && k >= s && k <= e;
      b.classList.toggle("is-end", on && (k === s || k === e));
      b.classList.toggle("is-in", on && s !== e);
      b.classList.toggle("is-s", on && k === s);
      b.classList.toggle("is-e", on && k === e);
    });
    const draw = () => {
      box.querySelector("b").textContent = y + "년 " + (mo + 1) + "월";
      const first = new Date(y, mo, 1), k0 = addDays(d2k(first), -first.getDay());
      grid.innerHTML = Array.from({ length: 42 }, (_, i) => {
        const k = addDays(k0, i), d = k2d(k);
        return '<button type="button" data-k="' + k + '" class="' + (i % 7 === 0 ? "is-sun" : i % 7 === 6 ? "is-sat" : "") + (d.getMonth() === mo ? "" : " is-out") + (k === t0 ? " is-today" : "") + '"><u>' + d.getDate() + "</u></button>";
      }).join("");
      paint();
      const at = y + "-" + mo;
      if (window.calHolidays) window.calHolidays(y, mo).then((h) => {
        if (!live() || at !== y + "-" + mo) return;
        grid.querySelectorAll("button:not(.is-out)").forEach((b) => { const n = h[+b.dataset.k.slice(8)]; if (n) { b.classList.add("is-sun"); b.title = n; } });
      });
    };
    const go = (n) => { const d = new Date(y, mo + n, 1); y = d.getFullYear(); mo = d.getMonth(); draw(); };
    const done = () => {
      const had = !!tg.start;
      tg.start = s; tg.end = e;
      closeMenu();
      if (!it) { renderDock(); $("#td-in").focus(); return; }
      if (!s) it.cal = false; else if (!had) it.cal = s !== e;   // 처음 정할 때는 새로 넣을 때와 같이
      save(); renderHead(); renderItems(true);
    };
    const pick = (a, b) => { s = a < b ? a : b; e = a < b ? b : a; paint(); };
    const stop = () => { clearInterval(flip); flip = 0; };
    const move = (ev) => {
      if (!live()) { up(); return; }
      const t = ev.target.closest ? ev.target : document.body, d = t.closest(".td-cal__d button"), g = t.closest("[data-go]");
      if (d && box.contains(d)) pick(from, d.dataset.k);
      // 끄는 채로 ‹ › 에 대고 있으면 달이 넘어가 여러 달에 걸쳐 고름
      if (!g) stop(); else if (!flip) { go(+g.dataset.go); flip = setInterval(() => { if (live()) go(+g.dataset.go); else stop(); }, 700); }
    };
    const up = () => {
      stop();
      document.removeEventListener("mousemove", move); document.removeEventListener("mouseup", up);
      if (live() && from) done();
    };
    grid.addEventListener("mousedown", (ev) => {
      const d = ev.target.closest("button");
      if (!d || ev.button) return;
      ev.preventDefault();
      from = d.dataset.k; pick(from, from);
      document.addEventListener("mousemove", move); document.addEventListener("mouseup", up);
    });
    grid.addEventListener("click", (ev) => { const d = ev.target.closest("button"); if (d && !ev.detail) { pick(d.dataset.k, d.dataset.k); done(); } });   // 키보드 Enter · Space
    grid.addEventListener("keydown", (ev) => {
      const n = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[ev.key], d = ev.target.closest("button");
      if (!n || !d) return;
      ev.preventDefault();
      const k = addDays(d.dataset.k, n), t = k2d(k);
      if (t.getMonth() !== mo || t.getFullYear() !== y) { y = t.getFullYear(); mo = t.getMonth(); draw(); }
      grid.querySelector('[data-k="' + k + '"]').focus();
    });
    box.querySelectorAll("[data-go]").forEach((b) => b.addEventListener("click", () => go(+b.dataset.go)));
    const clr = box.querySelector(".td-cal__ft button");
    if (clr) clr.addEventListener("click", () => { s = e = ""; done(); });
    draw();
    placeMenu(anchor || $("#td-dcal"), !anchor);
  }

  // ---------- 조작 연결 ----------
  function wire() {
    const inp = $("#td-in");
    inp.addEventListener("input", renderDock);
    inp.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); addFromDock(); }
      else if (e.key === "Escape") { inp.value = ""; draft = { start: "", end: "", cal: true }; renderDock(); }
    });
    $("#td-to").addEventListener("click", (e) => { e.stopPropagation(); if (!$("#td-menu").hidden) { closeMenu(); return; } toMenu(); });
    $("#td-dcal").addEventListener("click", (e) => { e.stopPropagation(); if (!$("#td-menu").hidden) { closeMenu(); return; } dateMenu(null); });
    $("#td-view").addEventListener("click", (e) => { e.stopPropagation(); if (!$("#td-menu").hidden) { closeMenu(); return; } viewMenu(); });
    new ResizeObserver(() => { if (visible() && !openId && !zoom) fitCards(); }).observe($("#td-scroll"));
    $("#td-menu").addEventListener("mousedown", (e) => e.stopPropagation());
    document.addEventListener("mousedown", (e) => {
      if (!$("#td-menu").hidden && !e.target.closest("#td-menu, #td-to, #td-dcal, #td-view, .td-chip")) closeMenu();
    });
    // 키보드: Ctrl+N 새 할 일 · Space 완료 · Del 삭제 · Ctrl+→ 하루 미루기 · 화살표 고르기 · Enter 들어가기 · Esc 나오기
    document.addEventListener("keydown", (e) => {
      if (!visible()) return;
      if ((e.ctrlKey || e.metaKey) && (e.key === "n" || e.key === "N")) { e.preventDefault(); const to = openId ? $("#td-subin") : inp; if (to) to.focus(); return; }
      if (e.key === "Escape") { if (!$("#td-menu").hidden) { closeMenu(); return; } if (openId && !e.isComposing && !e.defaultPrevented) { closeCard(); return; } }
      if (openId) return;
      if (e.target.closest && e.target.closest("input, textarea, select, button")) return;
      const it = selId && itemOf(selId);
      if (/^Arrow/.test(e.key) && !e.ctrlKey && !e.metaKey && !e.altKey) {
        const rows = Array.from(document.querySelectorAll("#td-items .td-grp:not(.is-fold) .td-it"));
        if (!rows.length) return;
        e.preventDefault();
        const at = rows.findIndex((r) => r.dataset.id === selId);
        let i = Math.max(0, at);
        if (at >= 0 && kbd) {
          if (e.key === "ArrowRight") i = Math.min(rows.length - 1, at + 1);
          else if (e.key === "ArrowLeft") i = Math.max(0, at - 1);
          else {   // 바로 위 · 아래 줄에서 가장 가까운 네모(묶음마다 줄의 개수가 다름)
            const at0 = rows[at].getBoundingClientRect(), dn = e.key === "ArrowDown";
            const far = rows.map((r, n) => ({ n, b: r.getBoundingClientRect() })).filter((r) => (dn ? r.b.top > at0.top + 4 : r.b.top < at0.top - 4))
              .sort((p, q) => (dn ? p.b.top - q.b.top : q.b.top - p.b.top) || Math.abs(p.b.left - at0.left) - Math.abs(q.b.left - at0.left))[0];
            if (far) i = far.n;
          }
        }
        selId = rows[i].dataset.id; kbd = true;
        $("#td-items").classList.add("is-kbd");
        rows.forEach((r) => r.classList.toggle("is-sel", r.dataset.id === selId));
        rows[i].scrollIntoView({ block: "nearest" });
        return;
      }
      if (!it) return;
      if (e.key === " ") { e.preventDefault(); toggleDone(it); }
      else if (e.key === "Delete") { e.preventDefault(); remove(it); }
      else if ((e.ctrlKey || e.metaKey) && e.key === "ArrowRight") { e.preventDefault(); act(it, "later"); }
      else if (e.key === "Enter") { e.preventDefault(); openCard(it); }
    });
    // 날짜가 바뀌면(자정) 남은 날 표시 다시
    let day = today();
    setInterval(() => { const t = today(); if (t !== day) { day = t; if (visible()) render(); if (Todo.onChange) Todo.onChange(); } }, 60000);
  }

  // ---------- 바깥(app.js)에서 쓰는 것 ----------
  const Todo = {
    onChange: null,
    async init(apiObj, isPreview) {
      api = apiObj; preview = !!isPreview;
      wire();
      await load();
      render(true);
      if (Todo.onChange) Todo.onChange();
    },
    // 들어가 있던 할 일은 다른 탭에 다녀와도 그대로, 보고 있을 때 '할 일'을 또 누르면 네모 화면으로
    show() {
      if (!loaded) return;
      if (shown && openId) { closeCard(); return; }
      shown = true;
      render();
    },
    hide() { shown = false; closeMenu(); },
    // 캘린더 그날(key)에 보이는 할 일(캘린더 표시를 켠 것) — app.js occ() 와 같은 모양
    occ(key) {
      const out = [];
      D.items.forEach((it) => {
        if (!it.cal || !it.start || key < it.start || key > it.end) return;
        out.push({ base: "todo", ev: { id: "todo:" + it.id, tid: it.id, title: it.title, color: colorOf(it), todo: true, done: it.done }, start: it.start, end: it.end });
      });
      return out;
    },
    // 캘린더에서 할 일 막대를 누르거나 검색에서 고르면: 그 할 일 속으로 바로 들어감
    openItem(id) {
      const it = itemOf(id);
      if (!it) return;
      if (zoom) zoom();
      if (D.view !== "all") D.view = it.list;
      unfold(it); save();
      openId = null; render();   // 나올 때 돌아갈 네모 화면
      openId = selId = it.id; kbd = false;
      render();
      $("#td-scroll").classList.add("is-under");
    },
    // 검색(search.js): 남은 일 먼저(마감 빠른 순), 완료한 일은 뒤에
    all() {
      return D.items.slice().sort((a, b) => a.done - b.done || (a.done ? b.doneAt - a.doneAt : (a.end || "9999").localeCompare(b.end || "9999") || b.order - a.order))
        .map((it) => ({ id: it.id, title: it.title, done: it.done, text: it.memo + "\n" + it.subs.map((s) => s.t).join("\n"),
          right: () => { const b = badge(it); return it.done ? "완료" : b ? b[0] : listOf(it.list).name; } }));
    },
    parseWhen,   // 시험용
  };
  window.Todo = Todo;
})();
