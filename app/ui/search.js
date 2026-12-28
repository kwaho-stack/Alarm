/* 왼쪽 위 검색칸 — 일정 · 할 일 · 메모를 한 번에 찾음(이 PC 에 불러 둔 것에서 바로, 서버에 묻지 않음).
   다이어리는 잠가 두고 쓰는 글이라 찾지 않고, 파일은 맨 아래 줄에서 '파일 찾기' 탭으로 넘김.
   찾을 것은 Find.init 에 묶음으로 넘겨받음: { name, all(): [{ id, title, text, right, … }], open(항목), sort?(찾은 것) }
     title = 보이는 이름 · text = 함께 찾을 내용 · right(낱말들) = 오른쪽 작은 글씨 · 순서는 all() 이 준 그대로 */
(function () {
  "use strict";

  const $ = (s) => document.querySelector(s);
  const ESC_MAP = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" };
  const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ESC_MAP[c]);
  const FEW = 4, MANY = 50;            // 묶음마다 처음 보이는 수 · '더 보기'로 펼친 수

  let groups = [], ready = null, toFiles = null;
  let words = [], rows = [], sel = 0, more = "", go = false, seq = 0;

  // ---------- 찾기 ----------
  const low = (t) => String(t || "").normalize("NFC").toLowerCase();
  const split = (q) => Array.from(new Set(low(q).split(/\s+/).filter(Boolean)));
  // 낱말이 모두 들어 있으면(이름에 있든 내용에 있든) 맞음
  const match = (x, ws) => { const t = low(x.title) + "\n" + low(x.text); return ws.every((w) => t.includes(w)); };
  function mark(text, ws) {
    const t = String(text).normalize("NFC");
    if (!ws.length) return esc(t);
    const re = new RegExp("(" + ws.slice().sort((a, b) => b.length - a.length).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|") + ")", "gi");
    return t.split(re).map((s, i) => (i % 2 ? "<b>" + esc(s) + "</b>" : esc(s))).join("");
  }
  // 긴 글에서 찾은 낱말 둘레만 한 줄로(이름에만 있으면 글 처음부터)
  function snippet(text, ws) {
    const t = String(text || "").normalize("NFC").replace(/\s+/g, " ").trim(), l = t.toLowerCase();
    const at = ws.map((w) => l.indexOf(w)).filter((i) => i >= 0);
    const a = at.length ? Math.max(0, Math.min(...at) - 6) : 0;
    return (a ? "…" : "") + t.slice(a, a + 40);
  }

  // ---------- 그리기 ----------
  function draw() {
    const box = $("#sq-pop"), q = $("#sq-in").value.trim();
    words = split(q);
    rows = [];
    let html = "";
    groups.forEach((g) => {
      let hit = g.all().filter((x) => match(x, words));
      if (g.sort) hit = g.sort(hit);
      if (!hit.length) return;
      const n = more === g.name ? MANY : FEW;
      html += `<h4>${esc(g.name)}</h4>`;
      hit.slice(0, n).forEach((x) => {
        html += row(mark(x.title, words), mark(x.right ? x.right(words) : "", words), x.done);
        rows.push(() => g.open(x));
      });
      if (hit.length > n && n === FEW) {
        html += row(`${esc(g.name)} ${hit.length - n}개 더 보기`, "", false, "sq-more");
        rows.push(() => { more = g.name; draw(); return true; });
      } else if (hit.length > n) html += `<p class="sq-none">외 ${hit.length - n}개 — 낱말을 더 적어 보세요</p>`;
    });
    if (!rows.length) html = `<p class="sq-none">‘${esc(q)}’에 맞는 일정·할 일·메모가 없어요</p>`;
    html += "<hr>" + row(`파일 찾기에서 ‘<b>${esc(q)}</b>’ 찾기`, "");
    rows.push(() => toFiles(q));
    sel = Math.min(sel, rows.length - 1);
    box.innerHTML = html;
    box.hidden = false;
    $("#sq-in").setAttribute("aria-expanded", "true");
    move(0);
  }
  const row = (name, right, done, cls) => `<div class="sq-r${done ? " is-done" : ""}${cls ? " " + cls : ""}" role="option" id="sq-r${rows.length}" data-i="${rows.length}"><span>${name}</span><span>${right}</span></div>`;
  function move(d) {
    sel = Math.max(0, Math.min(rows.length - 1, sel + d));
    document.querySelectorAll("#sq-pop .sq-r").forEach((r) => {
      const on = +r.dataset.i === sel;
      r.classList.toggle("is-sel", on);
      r.setAttribute("aria-selected", on);
      if (on && d) r.scrollIntoView({ block: "nearest" });
    });
    $("#sq-in").setAttribute("aria-activedescendant", "sq-r" + sel);
  }

  // ---------- 조작 ----------
  async function update() {
    const my = ++seq;
    if (!$("#sq-in").value.trim()) { close(); return; }
    if (ready) await ready();            // 일정은 캘린더를 처음 열 때 불러오므로 여기서도 기다림
    if (my === seq && $("#sq-in").value.trim()) draw();
  }
  function close() {
    seq++;
    more = ""; sel = 0; go = false;
    $("#sq-pop").hidden = true;
    $("#sq-in").setAttribute("aria-expanded", "false");
    $("#sq-in").removeAttribute("aria-activedescendant");
  }
  function run(i) {
    const f = rows[i];
    if ($("#sq-pop").hidden || !f) return;
    if (f() === true) return;            // '더 보기'는 그대로 열어 둠
    clear();
  }
  function clear() { const inp = $("#sq-in"); inp.value = ""; close(); inp.blur(); }

  function wire() {
    const inp = $("#sq-in"), pop = $("#sq-pop");
    inp.addEventListener("input", () => { more = ""; sel = 0; update(); });
    inp.addEventListener("focus", update);
    inp.addEventListener("blur", close);
    inp.addEventListener("keydown", (e) => {
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); clear(); }
      else if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); if (!pop.hidden) move(e.key === "ArrowDown" ? 1 : -1); }
      else if (e.key === "Enter") {
        if (e.isComposing) { go = true; return; }   // 한글 마지막 글자를 짓는 중 → 다 지어지면 열기
        e.preventDefault();
        run(sel);
      }
    });
    inp.addEventListener("compositionend", () => {
      if (!go) return;
      go = false;
      setTimeout(async () => { await update(); run(sel); }, 0);
    });
    // 결과를 눌러도 검색칸이 닫히지 않게(닫히면 누르기 전에 사라짐)
    pop.addEventListener("mousedown", (e) => e.preventDefault());
    pop.addEventListener("mousemove", (e) => { const r = e.target.closest(".sq-r"); if (r && +r.dataset.i !== sel) { sel = +r.dataset.i; move(0); } });
    pop.addEventListener("click", (e) => { const r = e.target.closest(".sq-r"); if (r) run(+r.dataset.i); });
    $("#sq-go").addEventListener("mousedown", (e) => { e.preventDefault(); inp.focus(); });
  }

  window.Find = {
    snippet,
    init(o) { groups = o.groups; ready = o.ready; toFiles = o.files; wire(); },
  };
})();
