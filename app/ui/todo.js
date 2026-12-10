/* 할 일 — 목록 탭(업무·개인 …) + 아래 고정 입력칸(넣으면 바로 위에 생김).
   기간을 정한 할 일은 캘린더에 체크 상자 막대로 보임(app.js 가 Todo.occ 로 가져감).
   데스크톱은 %LOCALAPPDATA%\OTAlarm\todos.json, 미리보기(브라우저)는 브라우저 저장소. */
(function () {
  "use strict";

  const $ = (s) => document.querySelector(s);
  const pad = (n) => String(n).padStart(2, "0");
  const DAYS = "일월화수목금토";
  const COLORS = ["", "green", "amber", "blue", "red", "pink", "teal"];
  const COLOR_NAME = { "": "보라", green: "초록", amber: "주황", blue: "파랑", red: "연한 빨강", pink: "분홍", teal: "청록" };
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
  let D = { lists: [{ id: "work", name: "업무", color: "" }], items: [], cur: "work", sort: "added" };
  let openId = null;      // 펼쳐서 고치는 중인 할 일
  let selId = null;       // 고른 할 일(키보드 Space·Del·Ctrl+→)
  let showDone = false;   // 완료한 일 펼침
  let freshId = null, freshT = null;   // 방금 넣은 할 일(잠깐 보라색)
  let draft = { start: "", end: "", cal: true, list: null };   // 입력칸 📅 · 목록 고르기
  let delArm = null;      // 목록 삭제: 한 번 더 누르면

  function norm(r) {
    const lists = (r.lists || []).filter((l) => l && l.id && l.name).map((l) => ({ id: String(l.id), name: String(l.name), color: COLORS.includes(l.color) ? l.color : "" }));
    if (!lists.length) lists.push({ id: "work", name: "업무", color: "" });
    const ids = lists.map((l) => l.id);
    const items = (r.items || []).filter((i) => i && i.id && i.title).map((i) => ({
      id: String(i.id), list: ids.includes(i.list) ? i.list : lists[0].id, title: String(i.title),
      done: !!i.done, doneAt: +i.doneAt || 0, star: !!i.star, start: i.start || "", end: i.end || i.start || "",
      cal: !!i.cal && !!i.start, color: COLORS.includes(i.color) ? i.color : "", memo: i.memo || "",
      subs: Array.isArray(i.subs) ? i.subs.filter((s) => s && s.t).map((s) => ({ id: s.id || newId(), t: String(s.t), done: !!s.done })) : [],
      order: +i.order || 0,
    }));
    return { lists, items, cur: ids.includes(r.cur) ? r.cur : lists[0].id, sort: r.sort === "due" ? "due" : "added" };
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
  const colorOf = (it) => it.color || listOf(it.list).color || "";
  const visible = () => !$("#panel-todo").hidden;

  // ---------- 그리기 ----------
  const ICO = {
    cal: '<svg viewBox="0 0 24 24"><rect x="3.5" y="5" width="17" height="15" rx="3"/><path d="M3.5 10h17M8 3v4M16 3v4"/></svg>',
    sub: '<svg viewBox="0 0 24 24"><path d="M9 11l3 3 8-8"/><path d="M20 12v7a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h9"/></svg>',
    memo: '<svg viewBox="0 0 24 24"><path d="M5 4h14v16l-4-3H5z"/></svg>',
    sun: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6l1.4 1.4M17 17l1.4 1.4M5.6 18.4L7 17M17 7l1.4-1.4"/></svg>',
    next: '<svg viewBox="0 0 24 24"><path d="M5 12h12M13 7l5 5-5 5"/></svg>',
    star: '<svg viewBox="0 0 24 24"><path d="M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8-5.2-2.7-5.2 2.7 1-5.8-4.3-4.1 5.9-.9z"/></svg>',
    trash: '<svg viewBox="0 0 24 24"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3"/></svg>',
    x: '<svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg>',
    more: '<svg viewBox="0 0 24 24"><circle cx="5" cy="12" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="19" cy="12" r="1.6"/></svg>',
  };

  function whenText(start, end, cal) {
    if (!start) return "";
    if (start === end) return mdw(end) + " 까지";
    return mdw(start) + " ~ " + mdw(end) + (cal ? " · 캘린더" : "");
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

  function renderHead() {
    const t0 = today();
    const left = D.items.filter((i) => !i.done);
    const now = left.filter((i) => i.start && i.start <= t0).length;
    $("#td-sub").textContent = "남은 할 일 " + left.length + "개" + (now ? " · 오늘 " + now + "개" : "");
    $("#td-sort span").textContent = D.sort === "due" ? "마감 순" : "추가한 순";
  }

  function renderLists() {
    const box = $("#td-lists");
    box.textContent = "";
    D.lists.forEach((l) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "td-lc cal-c" + (l.color ? " cal-c--" + l.color : "") + (l.id === D.cur ? " is-on" : "");
      const n = D.items.filter((i) => i.list === l.id && !i.done).length;
      b.innerHTML = '<i></i><span>' + esc(l.name) + '</span><b>' + n + '</b>' + (l.id === D.cur ? '<em class="td-lc__more" title="목록 이름·색 바꾸기">' + ICO.more + '</em>' : "");
      b.addEventListener("click", (e) => {
        if (l.id === D.cur) { listMenu(l, b); return; }
        D.cur = l.id; openId = null; selId = null; showDone = false; draft.list = null;
        save(); render(true);
      });
      b.addEventListener("dblclick", () => listMenu(l, b, true));
      box.appendChild(b);
    });
    const add = document.createElement("button");
    add.type = "button";
    add.className = "td-lc td-lc--new";
    add.textContent = "+ 새 목록";
    add.addEventListener("click", () => listMenu(null, add, true));
    box.appendChild(add);
  }

  function sorted(items) {
    const a = items.slice();
    if (D.sort === "due") a.sort((x, y) => (x.end || "9999") .localeCompare(y.end || "9999") || x.order - y.order);
    else a.sort((x, y) => x.order - y.order);
    return a;
  }

  function rowHtml(it) {
    const c = colorOf(it);
    const meta = [];
    if (it.start) {
      const t0 = today();
      const cls = !it.done && it.end < t0 ? "is-late" : !it.done && it.end === t0 ? "is-today" : "";
      const ico = it.cal && it.start !== it.end ? '<i class="td-bar"></i>' : ICO.cal;
      meta.push('<span class="' + cls + '">' + ico + esc(whenText(it.start, it.end, it.cal)) + "</span>");
    }
    const bd = badge(it);
    if (bd) meta.push('<span class="td-dd' + (bd[1] ? " is-hot" : "") + '">' + bd[0] + "</span>");
    if (it.subs.length) meta.push("<span>" + ICO.sub + it.subs.filter((s) => s.done).length + "/" + it.subs.length + "</span>");
    if (it.memo.trim()) meta.push("<span>" + ICO.memo + "메모</span>");
    return '<button class="td-ck" type="button" aria-label="완료"></button>' +
      '<div class="td-tx"><div class="td-t">' + esc(it.title) + "</div>" + (meta.length ? '<div class="td-m">' + meta.join("") + "</div>" : "") + "</div>" +
      (it.star ? '<span class="td-star" title="중요">★</span>' : "") +
      '<div class="td-acts">' +
      '<button type="button" data-a="today" title="오늘 하기">' + ICO.sun + "</button>" +
      '<button type="button" data-a="later" title="하루 미루기 (Ctrl+→)">' + ICO.next + "</button>" +
      '<button type="button" data-a="star" title="중요' + (it.star ? " 해제" : "") + '"' + (it.star ? ' class="is-on"' : "") + ">" + ICO.star + "</button>" +
      '<button type="button" data-a="del" title="삭제 (Del)">' + ICO.trash + "</button></div>";
  }

  function renderItems(keepScroll) {
    const sc = $("#td-scroll"), box = $("#td-items");
    const atBottom = sc.scrollHeight - sc.scrollTop - sc.clientHeight < 4;
    const prevTop = sc.scrollTop;
    box.textContent = "";
    const mine = D.items.filter((i) => i.list === D.cur);
    const done = mine.filter((i) => i.done).sort((a, b) => a.doneAt - b.doneAt);
    const todo = sorted(mine.filter((i) => !i.done));
    if (done.length) {
      const t = document.createElement("button");
      t.type = "button";
      t.className = "td-donebar" + (showDone ? " is-open" : "");
      t.innerHTML = '<svg viewBox="0 0 24 24"><path d="M9 6l6 6-6 6"/></svg>완료 ' + done.length + "개<i></i>";
      t.addEventListener("click", () => { showDone = !showDone; renderItems(true); });
      box.appendChild(t);
      if (showDone) done.forEach((it) => box.appendChild(row(it)));
    }
    todo.forEach((it) => box.appendChild(row(it)));
    if (!mine.length) {
      const e = document.createElement("div");
      e.className = "td-empty";
      e.innerHTML = "<b>" + esc(listOf(D.cur).name) + "</b> 목록이 비어 있어요<br>아래 입력칸에 할 일을 적고 Enter";
      box.appendChild(e);
    }
    if (keepScroll === "bottom" || (!keepScroll && atBottom)) sc.scrollTop = sc.scrollHeight;
    else sc.scrollTop = prevTop;
  }

  function row(it) {
    const wrap = document.createDocumentFragment();
    const el = document.createElement("div");
    const c = colorOf(it);
    el.className = "td-it cal-c" + (c ? " cal-c--" + c : "") + (it.color ? " has-color" : "") + (it.done ? " is-done" : "") +
      (it.id === openId ? " is-open" : "") + (it.id === selId ? " is-sel" : "") + (it.id === freshId ? " is-fresh" : "");
    el.dataset.id = it.id;
    el.innerHTML = rowHtml(it);
    el.querySelector(".td-ck").addEventListener("click", (e) => { e.stopPropagation(); toggleDone(it); });
    el.querySelectorAll(".td-acts button").forEach((b) => b.addEventListener("click", (e) => { e.stopPropagation(); act(it, b.dataset.a); }));
    el.addEventListener("mousedown", (e) => startDrag(e, el, it));
    wrap.appendChild(el);
    if (it.id === openId) wrap.appendChild(editor(it));
    return wrap;
  }

  function render(scrollBottom) {
    if (!loaded) return;
    renderHead();
    renderLists();
    renderItems(scrollBottom ? "bottom" : false);
    renderDock();
  }

  // ---------- 할 일 고치기 ----------
  function toggleDone(it) {
    it.done = !it.done;
    it.doneAt = it.done ? Date.now() : 0;
    if (it.done && openId === it.id) openId = null;
    save(); renderHead(); renderLists(); renderItems(true);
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
    else if (a === "del") { remove(it); return; }
    save(); renderHead(); renderItems(true);
  }
  function remove(it) {
    D.items = D.items.filter((x) => x !== it);
    if (openId === it.id) openId = null;
    if (selId === it.id) selId = null;
    save(); renderHead(); renderLists(); renderItems(true);
  }

  function editor(it) {
    const ed = document.createElement("div");
    const c = colorOf(it);
    ed.className = "td-ed cal-c" + (c ? " cal-c--" + c : "");
    ed.innerHTML =
      '<input class="td-ed__title" type="text" maxlength="80" value="' + esc(it.title) + '" />' +
      '<div class="td-ed__row"><span class="td-ed__lab">기간</span>' +
      '<input type="date" class="td-ed__date" data-k="start" value="' + it.start + '" /><span class="td-ed__til">~</span>' +
      '<input type="date" class="td-ed__date" data-k="end" value="' + it.end + '" />' +
      (it.start ? '<button type="button" class="td-ed__clear">날짜 지우기</button>' : "") + "</div>" +
      '<div class="td-ed__row"><span class="td-ed__lab">캘린더</span><label class="td-ed__tog' + (it.start ? "" : " is-off") + '"><input type="checkbox"' + (it.cal ? " checked" : "") + (it.start ? "" : " disabled") + ' /><i></i></label>' +
      '<span class="td-ed__hint">' + (it.start ? "캘린더에 기간 막대로 표시" : "기간을 정하면 캘린더에 표시할 수 있어요") + "</span></div>" +
      '<div class="td-ed__row"><span class="td-ed__lab">색</span><span class="td-ed__colors">' +
      COLORS.map((k) => '<button type="button" class="td-ed__color cal-c' + (k ? " cal-c--" + k : "") + (k === c ? " is-on" : "") + '" data-c="' + k + '" title="' + COLOR_NAME[k] + '"></button>').join("") +
      "</span></div>" +
      '<div class="td-ed__subs"><div class="td-ed__subhd">세부 할 일' + (it.subs.length ? " <b>" + it.subs.filter((s) => s.done).length + "/" + it.subs.length + "</b>" : "") + "</div>" +
      it.subs.map((s) => '<div class="td-ed__sub' + (s.done ? " is-done" : "") + '" data-s="' + s.id + '"><button type="button" class="td-ck td-ck--s" aria-label="완료"></button><span>' + esc(s.t) + '</span><button type="button" class="td-ed__sx" title="지우기">' + ICO.x + "</button></div>").join("") +
      '<input class="td-ed__subin" type="text" maxlength="80" placeholder="+ 세부 할 일 추가 (Enter)" /></div>' +
      '<textarea class="td-ed__memo" rows="2" maxlength="1000" placeholder="메모">' + esc(it.memo) + "</textarea>" +
      '<div class="td-ed__foot"><span>목록</span><select class="td-ed__list">' + D.lists.map((l) => '<option value="' + l.id + '"' + (l.id === it.list ? " selected" : "") + ">" + esc(l.name) + "</option>").join("") + "</select>" +
      '<button type="button" class="td-ed__del">삭제</button><button type="button" class="td-ed__ok">닫기</button></div>';
    const q = (s) => ed.querySelector(s);
    const title = q(".td-ed__title");
    title.addEventListener("input", () => { const v = title.value.trim(); if (v) { it.title = v; saveSoft(it); } });
    title.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); closeEditor(); } });
    ed.querySelectorAll(".td-ed__date").forEach((inp) => inp.addEventListener("change", () => {
      let s = q('[data-k="start"]').value, e = q('[data-k="end"]').value;
      if (inp.dataset.k === "start" && s && (!e || e < s)) e = s;     // 시작을 끝 뒤로 → 끝도 같이
      if (inp.dataset.k === "end" && e && (!s || s > e)) s = e;       // 끝을 시작 앞으로 → 시작도 같이
      if (!s) s = e;
      if (!e) e = s;
      const was = !!it.start;
      it.start = s; it.end = e;
      if (!s) it.cal = false; else if (!was) it.cal = s !== e;
      save(); renderHead(); renderItems(true);
    }));
    const clr = q(".td-ed__clear");
    if (clr) clr.addEventListener("click", () => { it.start = it.end = ""; it.cal = false; save(); renderHead(); renderItems(true); });
    q(".td-ed__tog input").addEventListener("change", (e) => { it.cal = e.target.checked && !!it.start; save(); renderItems(true); });
    ed.querySelectorAll(".td-ed__color").forEach((b) => b.addEventListener("click", () => {
      it.color = b.dataset.c === (listOf(it.list).color || "") ? "" : b.dataset.c;   // 목록 색과 같으면 목록 색 따라감
      save(); renderItems(true);
    }));
    ed.querySelectorAll(".td-ed__sub").forEach((r) => {
      const s = it.subs.find((x) => x.id === r.dataset.s);
      r.querySelector(".td-ck").addEventListener("click", () => { s.done = !s.done; save(); renderItems(true); });
      r.querySelector(".td-ed__sx").addEventListener("click", () => { it.subs = it.subs.filter((x) => x !== s); save(); renderItems(true); });
    });
    const sin = q(".td-ed__subin");
    sin.addEventListener("keydown", (e) => {
      if (e.key !== "Enter" || e.isComposing) return;
      e.preventDefault();
      const v = sin.value.trim();
      if (!v || it.subs.length >= 30) return;
      it.subs.push({ id: newId(), t: v.slice(0, 80), done: false });
      save(); renderItems(true);
      const n = document.querySelector(".td-ed__subin"); if (n) n.focus();
    });
    const memo = q(".td-ed__memo");
    memo.addEventListener("input", () => { it.memo = memo.value; saveSoft(it); });
    q(".td-ed__list").addEventListener("change", (e) => { it.list = e.target.value; openId = null; save(); renderLists(); renderItems(true); });
    let armed = false;
    q(".td-ed__del").addEventListener("click", (e) => {
      if (!armed) { armed = true; e.target.textContent = "한 번 더 누르면 삭제"; e.target.classList.add("is-armed"); return; }
      remove(it);
    });
    q(".td-ed__ok").addEventListener("click", closeEditor);
    ed.addEventListener("mousedown", (e) => e.stopPropagation());
    return ed;
  }
  // 글자 고칠 때는 목록을 다시 그리지 않음(입력 중 커서 유지) — 저장만, 줄 글씨만 바꿈
  function saveSoft(it) {
    save();
    const t = document.querySelector('.td-it[data-id="' + it.id + '"]');
    const tt = t && t.querySelector(".td-t");
    if (tt) tt.textContent = it.title;
  }
  function closeEditor() { openId = null; renderItems(true); }

  // ---------- 끌어서 순서 바꾸기(추가한 순일 때) · 누르면 펼치기 ----------
  let drag = null;
  function startDrag(e, el, it) {
    if (e.button !== 0 || e.target.closest("button, input, textarea, select")) return;
    drag = { el, it, y0: e.clientY, on: false };
  }
  document.addEventListener("mousemove", (e) => {
    if (!drag) return;
    if (!drag.on) {
      if (Math.abs(e.clientY - drag.y0) < 5 || drag.it.done || D.sort !== "added") return;
      drag.on = true;
      if (openId) { openId = null; const ed = document.querySelector(".td-ed"); if (ed) ed.remove(); }
      drag.el.classList.add("is-drag");
      document.body.classList.add("is-tddrag");
    }
    const rows = Array.from(document.querySelectorAll("#td-items .td-it:not(.is-done)"));
    for (const r of rows) {
      if (r === drag.el) continue;
      const b = r.getBoundingClientRect();
      if (e.clientY > b.top && e.clientY < b.bottom) {
        const after = e.clientY > b.top + b.height / 2;
        if (after && r.nextSibling !== drag.el) r.after(drag.el);
        else if (!after && r.previousSibling !== drag.el) r.before(drag.el);
        break;
      }
    }
  });
  document.addEventListener("mouseup", () => {
    if (!drag) return;
    const d = drag;
    drag = null;
    if (!d.on) {   // 그냥 누름 → 펼치기/접기
      selId = d.it.id;
      openId = openId === d.it.id ? null : d.it.id;
      renderItems(true);
      if (openId) { const ed = document.querySelector(".td-ed"); if (ed) ed.scrollIntoView({ block: "nearest" }); }
      return;
    }
    document.body.classList.remove("is-tddrag");
    Array.from(document.querySelectorAll("#td-items .td-it:not(.is-done)")).forEach((r, i) => { const it = itemOf(r.dataset.id); if (it) it.order = i + 1; });
    selId = d.it.id;
    save(); renderItems(true);
  });

  // ---------- 아래 입력칸 ----------
  function target() { return listOf(draft.list || D.cur); }
  function renderDock() {
    const tl = target();
    const to = $("#td-to");
    to.className = "td-dock__to cal-c" + (tl.color ? " cal-c--" + tl.color : "");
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
    const inp = $("#td-in");
    const raw = inp.value.trim();
    if (!raw) return;
    const p = parseWhen(raw);
    const title = (p ? p.rest : raw).slice(0, 80);
    const s = p ? p.start : draft.start, e = p ? p.end : draft.end;
    const tl = target();
    const maxO = D.items.reduce((m, i) => Math.max(m, i.order), 0);
    const it = { id: newId(), list: tl.id, title, done: false, doneAt: 0, star: false, start: s || "", end: e || "",
      cal: !!s && s !== e && (p ? true : draft.cal), color: "", memo: "", subs: [], order: maxO + 1 };
    D.items.push(it);
    D.cur = tl.id;
    draft = { start: "", end: "", cal: true, list: null };
    inp.value = "";
    freshId = it.id; selId = it.id; openId = null;
    clearTimeout(freshT);
    freshT = setTimeout(() => { freshId = null; const r = document.querySelector('.td-it[data-id="' + it.id + '"]'); if (r) r.classList.remove("is-fresh"); }, 2200);
    save(); render(true);
  }

  // ---------- 작은 창(목록 메뉴 · 넣을 목록 · 기간) ----------
  function closeMenu() { const m = $("#td-menu"); m.hidden = true; m.textContent = ""; delArm = null; }
  function placeMenu(anchor, up) {
    const m = $("#td-menu"), panel = $("#panel-todo");
    m.hidden = false;
    const a = anchor.getBoundingClientRect(), p = panel.getBoundingClientRect();
    const w = m.offsetWidth, h = m.offsetHeight;
    let x = Math.min(a.left - p.left, p.width - w - 8);
    m.style.left = Math.max(8, x) + "px";
    m.style.top = (up ? a.top - p.top - h - 8 : a.bottom - p.top + 6) + "px";
  }
  function listMenu(l, anchor, focusName) {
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
        D.lists.push(nl); D.cur = nl.id; openId = null; showDone = false; draft.list = null;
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
      D.cur = D.lists[0].id; openId = null; draft.list = null;
      closeMenu(); save(); render(true);
    });
    placeMenu(anchor, false);
    if (focusName || isNew) { inp.focus(); inp.select(); }
  }
  function toMenu() {
    const m = $("#td-menu");
    m.innerHTML = '<div class="td-menu__hd">넣을 목록</div>' + D.lists.map((l) =>
      '<button type="button" class="td-menu__item cal-c' + (l.color ? " cal-c--" + l.color : "") + (l.id === target().id ? " is-on" : "") + '" data-id="' + l.id + '"><i></i>' + esc(l.name) + "</button>").join("");
    m.querySelectorAll(".td-menu__item").forEach((b) => b.addEventListener("click", () => {
      draft.list = b.dataset.id === D.cur ? null : b.dataset.id;
      closeMenu(); renderDock(); $("#td-in").focus();
    }));
    placeMenu($("#td-to"), true);
  }
  function dateMenu() {
    const m = $("#td-menu");
    const t0 = today();
    m.innerHTML = '<div class="td-menu__hd">기간 정하기</div>' +
      '<div class="td-menu__quick"><button type="button" data-q="0">오늘</button><button type="button" data-q="1">내일</button><button type="button" data-q="fri">이번 주 금요일</button><button type="button" data-q="next">다음 주 월요일</button></div>' +
      '<div class="td-menu__dates"><input type="date" data-k="start" value="' + (draft.start || "") + '" /><span>~</span><input type="date" data-k="end" value="' + (draft.end || "") + '" /></div>' +
      '<label class="td-menu__chk"><input type="checkbox"' + (draft.cal ? " checked" : "") + " />기간이면 캘린더에 표시</label>" +
      '<div class="td-menu__foot"><button type="button" class="td-menu__del td-menu__clear">지우기</button><button type="button" class="td-menu__ok">확인</button></div>';
    const sI = m.querySelector('[data-k="start"]'), eI = m.querySelector('[data-k="end"]');
    m.querySelectorAll(".td-menu__quick button").forEach((b) => b.addEventListener("click", () => {
      const q = b.dataset.q;
      const k = q === "fri" ? weekday("이번주", "금", t0) : q === "next" ? weekday("다음주", "월", t0) : addDays(t0, +q);
      draft.start = draft.end = k;
      closeMenu(); renderDock(); $("#td-in").focus();
    }));
    sI.addEventListener("change", () => { if (sI.value && (!eI.value || eI.value < sI.value)) eI.value = sI.value; });
    eI.addEventListener("change", () => { if (eI.value && (!sI.value || sI.value > eI.value)) sI.value = eI.value; });
    m.querySelector(".td-menu__ok").addEventListener("click", () => {
      draft.start = sI.value || eI.value || ""; draft.end = eI.value || sI.value || "";
      draft.cal = m.querySelector(".td-menu__chk input").checked;
      closeMenu(); renderDock(); $("#td-in").focus();
    });
    m.querySelector(".td-menu__clear").addEventListener("click", () => { draft.start = draft.end = ""; closeMenu(); renderDock(); $("#td-in").focus(); });
    placeMenu($("#td-dcal"), true);
  }

  // ---------- 조작 연결 ----------
  function wire() {
    const inp = $("#td-in");
    inp.addEventListener("input", renderDock);
    inp.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); addFromDock(); }
      else if (e.key === "Escape") { inp.value = ""; draft = { start: "", end: "", cal: true, list: null }; renderDock(); }
    });
    $("#td-to").addEventListener("click", (e) => { e.stopPropagation(); if (!$("#td-menu").hidden) { closeMenu(); return; } toMenu(); });
    $("#td-dcal").addEventListener("click", (e) => { e.stopPropagation(); if (!$("#td-menu").hidden) { closeMenu(); return; } dateMenu(); });
    $("#td-sort").addEventListener("click", () => { D.sort = D.sort === "due" ? "added" : "due"; save(); renderHead(); renderItems("bottom"); });
    $("#td-menu").addEventListener("mousedown", (e) => e.stopPropagation());
    document.addEventListener("mousedown", (e) => {
      if ($("#td-menu").hidden) return;
      if (e.target.closest("#td-menu, #td-to, #td-dcal, .td-lc")) return;
      closeMenu();
    });
    // 키보드: Ctrl+N 새 할 일 · Space 완료 · Del 삭제 · Ctrl+→ 하루 미루기 · ↑↓ 고르기 · Esc 닫기
    document.addEventListener("keydown", (e) => {
      if (!visible()) return;
      if ((e.ctrlKey || e.metaKey) && (e.key === "n" || e.key === "N")) { e.preventDefault(); inp.focus(); return; }
      if (e.key === "Escape") { if (!$("#td-menu").hidden) { closeMenu(); return; } if (openId) { closeEditor(); return; } }
      if (e.target.closest && e.target.closest("input, textarea, select, button")) return;
      const it = selId && itemOf(selId);
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        const rows = Array.from(document.querySelectorAll("#td-items .td-it"));
        if (!rows.length) return;
        e.preventDefault();
        let i = rows.findIndex((r) => r.dataset.id === selId);
        i = i < 0 ? (e.key === "ArrowDown" ? 0 : rows.length - 1) : Math.max(0, Math.min(rows.length - 1, i + (e.key === "ArrowDown" ? 1 : -1)));
        selId = rows[i].dataset.id;
        rows.forEach((r) => r.classList.toggle("is-sel", r.dataset.id === selId));
        rows[i].scrollIntoView({ block: "nearest" });
        return;
      }
      if (!it) return;
      if (e.key === " ") { e.preventDefault(); toggleDone(it); }
      else if (e.key === "Delete") { e.preventDefault(); remove(it); }
      else if ((e.ctrlKey || e.metaKey) && e.key === "ArrowRight") { e.preventDefault(); act(it, "later"); }
      else if (e.key === "Enter") { e.preventDefault(); openId = openId === it.id ? null : it.id; renderItems(true); }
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
    show() { if (loaded) render(true); },
    hide() { closeMenu(); },
    // 캘린더 그날(key)에 보이는 할 일(캘린더 표시를 켠 것) — app.js occ() 와 같은 모양
    occ(key) {
      const out = [];
      D.items.forEach((it) => {
        if (!it.cal || !it.start || key < it.start || key > it.end) return;
        out.push({ base: "todo", ev: { id: "todo:" + it.id, tid: it.id, title: it.title, color: colorOf(it), todo: true, done: it.done }, start: it.start, end: it.end });
      });
      return out;
    },
    // 캘린더에서 할 일 막대를 누르면: 그 목록을 열고 그 할 일을 펼침
    openItem(id) {
      const it = itemOf(id);
      if (!it) return;
      D.cur = it.list; openId = it.id; selId = it.id;
      if (it.done) showDone = true;
      render();
      const r = document.querySelector('.td-it[data-id="' + id + '"]');
      if (r) r.scrollIntoView({ block: "center" });
    },
    parseWhen,   // 시험용
  };
  window.Todo = Todo;
})();
