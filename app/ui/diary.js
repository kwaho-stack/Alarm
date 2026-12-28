/* 하루 돌보기(다이어리) — 하루에 두 장(마음 기록 · 하루를 돌아보며). 글은 쓰는 대로 저장(diary.py), 로그인하면 계정과 맞춤.
   비밀번호를 걸면 잠긴 동안에는 파이썬이 내용을 아예 넘기지 않는다. */
(function () {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const $$ = (s) => Array.from(document.querySelectorAll(s));
  const SAVE_MS = 500, RETRY_MS = 3000, LINES = 6, RELOCK_MS = 5 * 60 * 1000;
  const WD = "일월화수목금토";
  const RELOCK = [["now", "나가면 바로"], ["5", "5분 뒤"], ["quit", "프로그램 끌 때"]];
  const BOXES = [["sit", "상황", "무슨 일이 있었나요?"], ["emo", "감정", "어떤 마음이 들었나요?"], ["body", "신체 감각", "몸은 어떻게 느꼈나요?"],
    ["want", "욕구", "무엇을 바랐나요?"], ["worst", "최악의 상황", "가장 걱정되는 일은요?"], ["real", "현실적으로 보면", "실제로는 어떻게 될 것 같나요?\n일어난다면 어떻게 할 수 있을까요?"],
    ["fix", "해결 방법", "지금 할 수 있는 작은 일은 무엇일까요?"]];
  const STEPS = [["오늘 하루는 어땠나요?", "생각나는 대로 가볍게 적어요"], ["좋았던 일을 떠올려 봐요", "하나만 적어도 충분해요"],
    ["마음에 걸리는 일이 있었나요?", "없으면 그냥 넘어가도 괜찮아요"], ["가장 걱정되는 건 무엇인가요?", "적고 나서, 정말 그럴지 함께 살펴봐요"],
    ["이제 나를 다독여 줘요", "할 수 있는 일 하나와, 나에게 해 줄 한마디"]];
  const ORDER = [["w1", "w2", "score"], ["good", "thanks"], ["sit", "emo", "body", "want"], ["worst", "real", "prob"], ["fix", "pos"]];   // 단계마다 쓰는 순서
  const IC = {
    prev: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7"/></svg>',
    next: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5l7 7-7 7"/></svg>',
    lock: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="10.5" width="14" height="9.5" rx="2.6"/><path d="M8.5 10.5V8a3.5 3.5 0 017 0v2.5"/><path d="M12 14.3v2"/></svg>',
    open: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="10.5" width="14" height="9.5" rx="2.6"/><path d="M8.5 10.5V7.5a3.5 3.5 0 016.7-1.4"/><path d="M12 14.3v2"/></svg>',
  };
  let api = null, preview = false, account = false;
  let built = false, showing = false, away = 0;     // showing: 다이어리 탭이 보이는 중 · away: 창이 가려진 때
  let locked = true, pin = false, relock = "5", marks = new Set();
  let day = "", page = 1, seq = 0;
  let step = 1, edit = false;                       // 마음 기록: 0 한눈에 보기 · 1~5 단계 · edit: 한눈에 보기에서 한 단계만 고치는 중
  let vals = {};                                    // 지금 날의 내용
  let pend = null, timer = 0, saving = null;        // 아직 저장 안 한 칸 {day, patch}
  let typed = "", waitTill = 0, waitTimer = 0, busy = false, resetting = false;
  let dlg = null;                                   // 비밀번호 창 {mode, step, cur, first, pin, relock}
  let calY = 0, calM = 0;

  // ---------- 날짜 ----------
  const p2 = (n) => String(n).padStart(2, "0");
  const key = (d) => d.getFullYear() + "-" + p2(d.getMonth() + 1) + "-" + p2(d.getDate());
  const parse = (k) => { const a = k.split("-"); return new Date(+a[0], +a[1] - 1, +a[2]); };
  const today = () => key(new Date());
  const shift = (k, n) => { const d = parse(k); d.setDate(d.getDate() + n); return key(d); };

  // ---------- 미리보기(브라우저)용 저장소 ----------
  const mem = { days: {}, pin: "", relock: "5", open: false };
  const memState = () => ({ locked: !!mem.pin && !mem.open, pin: !!mem.pin, relock: mem.relock, wait: 0, marks: Object.keys(mem.days) });
  const MEM = {
    diary_state: memState,
    diary_day: (d) => mem.days[d] || {},
    diary_save: (d, p) => { mem.days[d] = Object.assign({}, mem.days[d], p); return Object.keys(mem.days); },
    diary_leave: (d, p) => { if (d && p) MEM.diary_save(d, p); return true; },
    diary_unlock: (v) => { const ok = v === mem.pin; if (ok) mem.open = true; return Object.assign(memState(), { ok }); },
    diary_check: (v) => Object.assign(memState(), { ok: v === mem.pin }),
    diary_lock: () => { mem.open = false; return memState(); },
    diary_set_pin: (v, r) => { mem.pin = v; mem.relock = r; mem.open = true; return Object.assign(memState(), { ok: true }); },
    diary_clear_pin: (v) => { const ok = v === mem.pin; if (ok) mem.pin = ""; return Object.assign(memState(), { ok }); },
    diary_relock: (r) => { mem.relock = r; return memState(); },
    diary_forgot: () => ({ ok: false, why: "none" }),
  };
  async function call(name, ...a) {
    if (preview) return MEM[name](...a);
    if (!api || !api[name]) return null;
    try { return await api[name](...a); } catch (e) { return null; }
  }

  // ---------- 화면 만들기 ----------
  const lab = (ic, t) => '<span class="dy-lab"><img src="data:image/svg+xml,' + encodeURIComponent(window.DY_EMOJI[ic]) + '" alt="" draggable="false" />' + t + "</span>";
  const slider = (k, name) => '<div class="dy-sl" data-k="' + k + '" role="slider" tabindex="0" aria-label="' + name + '" aria-valuemin="0" aria-valuemax="100">' +
    "<u></u><s></s><em>0</em><em>50</em><em>100</em></div><span class=\"dy-pc\" data-pc=\"" + k + '"></span>';
  const unit = (k) => (k === "score" ? "점" : "%");
  const line = (k, ph, max) => '<input class="dy-ln" data-k="' + k + '" type="text" maxlength="' + max + '" placeholder="' + ph + '" autocomplete="off" spellcheck="false" />';
  const text = (k, ic, t, ph) => '<label class="dy-cd">' + lab(ic, t) + line(k, ph, 60) + "</label>";
  const box = (b) => '<label class="dy-cd">' + lab(b[0], b[1]) + '<textarea class="dy-bx" data-k="' + b[0] + '" maxlength="1000" spellcheck="false" placeholder="' + b[2] + '"></textarea></label>';
  const bar = (k, t) => '<div class="dy-cd">' + lab(k, t) + '<div class="dy-r">' + slider(k, t) + "</div></div>";
  const list = (k, ic, t, ph) => '<div class="dy-cd dy-list">' + lab(ic, t) + '<div class="dy-lis dy-lis--' + k + '">' +
    Array.from({ length: LINES }, (_, i) => '<label class="dy-li"><i></i><input data-k="' + k + '" data-i="' + i + '" type="text" maxlength="100" autocomplete="off" spellcheck="false"' + (i ? "" : ' placeholder="' + ph + '"') + ' aria-label="' + t + " " + (i + 1) + '" /></label>').join("") + "</div></div>";

  // 한눈에 보기의 한 칸(누르면 그 단계로 가서 고침)
  const see = (k, ic, t) => '<button type="button" class="dy-see dy-see--' + k + '" data-f="' + k + '" title="눌러서 고치기">' + lab(ic, t) + '<span class="dy-v" data-v="' + k + '"></span></button>';

  function build() {
    if (built) return;
    built = true;
    $("#panel-diary").innerHTML =
      '<div class="dy-head" id="dy-head">' +
        '<button class="dy-date" id="dy-date" type="button" title="날짜 고르기"><b id="dy-md"></b><small id="dy-yw"></small></button>' +
        '<button class="dy-nv" id="dy-prev" type="button" title="하루 전" aria-label="하루 전">' + IC.prev + "</button>" +
        '<button class="dy-nv" id="dy-next" type="button" title="하루 뒤" aria-label="하루 뒤">' + IC.next + "</button>" +
        '<button class="dy-td" id="dy-today" type="button">오늘</button>' +
        '<span class="dy-sp"></span>' +
        '<div class="dy-seg" role="tablist"><button type="button" role="tab" data-p="1">마음 기록</button><button type="button" role="tab" data-p="2">하루를 돌아보며</button></div>' +
        '<button class="dy-lk" id="dy-lk" type="button" aria-label="하루 돌보기 비밀번호"></button>' +
      "</div>" +
      '<div class="dy-head" id="dy-lhead" hidden><span class="dy-date dy-date--t"><b>하루 돌보기</b></span></div>' +
      '<div class="dy-cal" id="dy-cal" hidden></div><div class="dy-menu" id="dy-menu" role="menu" hidden></div>' +
      '<div class="dy-book" id="dy-book">' +
        '<div class="dy-pg dy-steps" id="dy-p1"><div class="dy-flow" id="dy-flow" tabindex="-1"><div class="dy-sts">' + [
          '<div class="dy-g2">' + text("w1", "sun", "실제 날씨", "적어 보세요") + text("w2", "rain", "마음 날씨", "적어 보세요") + "</div>" + bar("score", "오늘의 점수"),
          '<div class="dy-g2">' + list("good", "good", "칭찬할 것", "작은 것도 좋아요") + list("thanks", "thanks", "감사할 것", "떠오르는 대로 적어요") + "</div>",
          '<div class="dy-g2">' + BOXES.slice(0, 4).map(box).join("") + "</div>",
          '<div class="dy-g2">' + BOXES.slice(4, 6).map(box).join("") + "</div>" + bar("prob", "최악의 상황 발생 확률"),
          box(BOXES[6]) + '<label class="dy-cd dy-r dy-pos">' + lab("pos", "긍정적 세뇌") + line("pos", "나에게 해 주고 싶은 한마디", 200) + "</label>",
        ].map((h, i) => '<section class="dy-st" id="dy-s' + (i + 1) + '"><h3>' + STEPS[i][0] + "</h3><p>" + STEPS[i][1] + '</p><div class="dy-bd">' + h + "</div></section>").join("") + "</div></div>" +
          '<div class="dy-foot"><button class="dy-go dy-go--w" id="dy-back" type="button">' + IC.prev + ' 이전</button><div class="dy-dots" id="dy-dots">' +
            STEPS.map((s, i) => '<button type="button" aria-label="' + (i + 1) + "단계 " + s[0] + '"><i></i></button>').join("") + '</div><button class="dy-go" id="dy-fwd" type="button"></button></div><i class="dy-at" id="dy-at" aria-hidden="true"></i></div>' +
        '<div class="dy-pg" id="dy-ov" hidden>' +
          '<div class="dy-cd dy-top">' + see("w1", "sun", "실제 날씨") + see("w2", "rain", "마음 날씨") + see("score", "score", "오늘의 점수") + "</div>" +
          '<div class="dy-mid"><div class="dy-cd dy-left">' + see("good", "good", "칭찬할 것") + see("thanks", "thanks", "감사할 것") + "</div>" +
            '<div class="dy-cd dy-main">' + BOXES.slice(0, 6).map((b) => see(b[0], b[0], b[1])).join("") +
              '<div class="dy-end"><button type="button" class="dy-see dy-see--prob" data-f="prob" title="눌러서 고치기">' + lab("prob", "최악의 상황 발생 확률") + '<u id="dy-ovbar"></u><span class="dy-v" data-v="prob"></span></button>' + see("fix", "fix", "해결 방법") + "</div></div></div>" +
          '<div class="dy-r dy-bot"><div class="dy-cd">' + see("pos", "pos", "긍정적 세뇌") + '</div><button class="dy-go" id="dy-go2" type="button">일기 ' + IC.next + "</button></div>" +
        "</div>" +
        '<div class="dy-pg" id="dy-p2" hidden><div class="dy-wrap"><div class="dy-paper"><h3>하루를 돌아보며</h3><p>사랑하는 사람을 다독이듯, 오늘의 나에게 써 주세요</p>' +
          '<textarea class="dy-tx" data-k="text" maxlength="20000" spellcheck="false" aria-label="일기"></textarea></div></div>' +
          '<div class="dy-foot"><button class="dy-go dy-go--w" id="dy-go1" type="button">' + IC.prev + ' 마음 기록</button><span id="dy-cnt"></span><button class="dy-go" id="dy-done" type="button">완료</button></div></div>' +
      "</div>" +
      '<div class="dy-pg dy-lock" id="dy-lock" hidden><span class="dy-lock__ic">' + IC.lock + '</span><h3>하루 돌보기가 잠겨 있어요</h3><p id="dy-lmsg" aria-live="polite"></p>' +
        '<div class="dy-pin" id="dy-lpin"><i></i><i></i><i></i><i></i></div><button class="dy-forgot" id="dy-forgot" type="button">비밀번호를 잊었어요</button></div>';
    const d = document.createElement("div");
    d.className = "dy-dim"; d.id = "dy-dim"; d.hidden = true;
    d.innerHTML = '<div class="dy-dg" role="dialog" aria-modal="true" aria-labelledby="dy-dt"><h4 id="dy-dt"></h4><p id="dy-dp" aria-live="polite"></p><div class="dy-pin" id="dy-dpin"><i></i><i></i><i></i><i></i></div>' +
      '<div id="dy-dre"><div class="dy-fl" id="dy-dfl">다시 잠그기</div><div class="dy-opt">' + RELOCK.map((r) => '<button type="button" data-r="' + r[0] + '">' + r[1] + "</button>").join("") + "</div></div>" +
      '<div class="dy-bt"><button type="button" id="dy-dno">취소</button><button type="button" class="is-main" id="dy-dyes">다음</button></div></div>';
    document.body.appendChild(d);
    wire();
  }

  // ---------- 그리기 ----------
  function paintDay() {
    const d = parse(day), md = (d.getMonth() + 1) + "월 " + d.getDate() + "일", w = WD[d.getDay()] + "요일";
    $("#dy-md").textContent = md;
    $("#dy-yw").textContent = d.getFullYear() + "년 " + w;
    $("#dy-next").disabled = day >= today();
    $("#dy-today").disabled = day === today();
  }
  function paintSlider(k) {
    const v = vals[k] >= 0 ? vals[k] : -1, el = $('.dy-sl[data-k="' + k + '"]'), pc = $('[data-pc="' + k + '"]');
    el.classList.toggle("is-no", v < 0);
    el.style.setProperty("--v", Math.max(0, v) + "%");
    el.setAttribute("aria-valuenow", Math.max(0, v));
    el.setAttribute("aria-valuetext", v < 0 ? "아직 정하지 않음" : v + unit(k));
    pc.classList.toggle("is-no", v < 0);
    pc.textContent = v < 0 ? "–" : v;
    if (v >= 0) { const s = document.createElement("small"); s.textContent = unit(k); pc.appendChild(s); }
  }
  const count = () => { $("#dy-cnt").textContent = $(".dy-tx").value.length.toLocaleString() + "자"; };
  const dotLine = (el) => el.parentElement.classList.toggle("is-on", !!el.value.trim());
  /** 내용을 칸에 채움. soft: 다른 PC 에서 바뀐 것을 받을 때 — 쓰고 있는 칸·아직 저장 안 한 칸은 그대로 */
  function fill(soft) {
    const mine = soft && pend && pend.day === day ? pend.patch : {};
    $$("#dy-book [data-k]").forEach((el) => {
      const k = el.dataset.k;
      if (k in mine) return;
      if (el.classList.contains("dy-sl")) { paintSlider(k); return; }
      const v = el.dataset.i !== undefined ? (vals[k] || [])[+el.dataset.i] || "" : vals[k] || "";
      if (el.value !== v && !(soft && el === document.activeElement)) el.value = v;
      if (el.dataset.i !== undefined) dotLine(el);
    });
    count(); overview();
  }
  // ---------- 마음 기록: 다섯 번에 나눠 쓰고, 다 쓰면 한눈에 보기 ----------
  const has = (k) => (k === "score" || k === "prob" ? vals[k] >= 0 : Array.isArray(vals[k]) ? vals[k].some((x) => x.trim()) : !!(vals[k] || "").trim());
  const reached = () => ORDER.reduce((n, ks, i) => (ks.some(has) ? i + 1 : n), 0);      // 어디까지 썼는지(0: 아직 안 씀)
  /** 한눈에 보여 줄 날: 끝까지 썼거나, 조금이라도 쓴 지난 날 */
  const finished = () => reached() > 0 && (!!vals.done || day < today());
  function overview() {
    $$("#dy-ov [data-v]").forEach((el) => {
      const k = el.dataset.v, v = vals[k];
      el.textContent = "";
      el.classList.toggle("is-no", !has(k));
      if (!has(k)) el.textContent = k === "score" || k === "prob" ? "–" : "아직 안 적었어요";
      else if (Array.isArray(v)) v.filter((x) => x.trim()).forEach((x) => { const i = document.createElement("i"); i.textContent = x; el.appendChild(i); });
      else if (typeof v === "number") { const s = document.createElement("small"); s.textContent = unit(k); el.append(String(v), s); }
      else el.textContent = v;
    });
    $("#dy-ovbar").style.setProperty("--v", Math.max(0, has("prob") ? vals.prob : 0) + "%");
  }
  function paintStep() {
    $("#dy-back").classList.toggle("is-gone", edit || step === 1);
    $("#dy-fwd").innerHTML = edit ? "다 고쳤어요" : (step === STEPS.length ? "일기 " : "다음 ") + IC.next;
    $$("#dy-dots button").forEach((b, i) => { b.classList.toggle("is-on", i + 1 === step); b.setAttribute("aria-current", i + 1 === step ? "step" : "false"); });
  }
  /** 그 칸에 커서(글 끝). 줄이 여럿이면 처음 빈 줄 */
  function focusOn(k, now) {
    const all = $$('#dy-p1 [data-k="' + k + '"]'), el = all.find((x) => x.dataset.i !== undefined && !x.value.trim()) || all[0];
    aim = el;
    el.focus({ preventScroll: true });                // 브라우저가 툭 끌어올리지 않게, 자리는 place 가 부드럽게 맞춤
    if (el.value) el.setSelectionRange(el.value.length, el.value.length);
    place(now);
  }
  // 다섯 단계가 위아래로 한 줄로 이어져 있고, 쓰는 칸이 가운데 오도록 올라감(지나간 칸은 위에서 흐려짐)
  let aim = null, ride = 0, roam = false, down = false;       // aim: 가운데 둘 칸 · roam: 휠로 직접 둘러보는 중 · down: 마우스를 누르고 있음
  function glide(to, now) {
    const fl = $("#dy-flow"), from = fl.scrollTop, y = Math.max(0, Math.min(fl.scrollHeight - fl.clientHeight, to)), t0 = performance.now();
    cancelAnimationFrame(ride); ride = 0;
    if (now || still() || Math.abs(y - from) < 1) { fl.scrollTop = y; return; }
    const tick = (t) => {
      const p = Math.min(1, Math.max(0, (t - t0) / 620));
      fl.scrollTop = from + (y - from) * (1 - Math.pow(1 - p, 3.4));
      ride = p < 1 ? requestAnimationFrame(tick) : 0;
    };
    ride = requestAnimationFrame(tick);
  }
  /** 오른쪽 끝 작은 네모: 어디쯤인지(맨 위 0 ~ 맨 아래 1) */
  function paintAt() {
    const fl = $("#dy-flow"), max = fl.scrollHeight - fl.clientHeight;
    $("#dy-at").style.setProperty("--p", max > 1 ? Math.min(1, fl.scrollTop / max) : 0);
  }
  function place(now) {
    const fl = $("#dy-flow"), h = fl.clientHeight;
    if (!step || !h) return;
    roam = false;
    const pad = (n) => Math.max(24, (h - $("#dy-s" + n).offsetHeight) / 2) + "px", tr = fl.firstElementChild;
    tr.style.paddingTop = pad(1); tr.style.paddingBottom = pad(STEPS.length);
    const sec = $("#dy-s" + step), el = aim && aim.dataset.k !== "w1" && aim.dataset.k !== "w2" ? aim.closest(".dy-cd") : sec;
    const r = el.getBoundingClientRect();
    glide(fl.scrollTop + r.top - fl.getBoundingClientRect().top - Math.max(40, (h - r.height) / 2), now);
    paintAt();
  }
  const stepOf = (k) => ORDER.findIndex((ks) => ks.includes(k)) + 1;
  function wireFlow() {
    const fl = $("#dy-flow");
    fl.addEventListener("focusin", (e) => {
      const k = e.target.dataset.k;
      if (!k || !step) return;
      aim = e.target;
      if (step !== stepOf(k)) { step = stepOf(k); paintStep(); }
      if (!down) place();
    });
    // 마우스로 눌러 들어간 칸은 손을 뗀 뒤에 옮김(누른 채 움직이면 글이 저절로 선택됨)
    fl.addEventListener("pointerdown", () => { down = true; });
    ["pointerup", "pointercancel"].forEach((n) => window.addEventListener(n, () => {
      if (!down) return;
      down = false;
      if (aim && aim === document.activeElement && !String(getSelection())) place();
    }));
    fl.addEventListener("wheel", () => { cancelAnimationFrame(ride); ride = 0; roam = true; }, { passive: true });
    fl.addEventListener("scroll", () => {
      paintAt();
      if (!roam) return;
      const b = fl.getBoundingClientRect(), mid = b.top + b.height / 2;
      let best = step, gap = Infinity;
      STEPS.forEach((_, i) => { const r = $("#dy-s" + (i + 1)).getBoundingClientRect(), g = Math.max(r.top - mid, mid - r.bottom, 0); if (g < gap) { gap = g; best = i + 1; } });
      if (best !== step) { step = best; paintStep(); }
    });
    new ResizeObserver(() => place(true)).observe(fl);
  }
  /** n 단계로(0 은 한눈에 보기). f: 커서를 둘 칸 */
  function goStep(n, f) {
    const old = step;
    if (n === 0) { edit = false; overview(); }
    step = n; aim = null;
    if (n) paintStep();
    if (page === 1 && !old !== !n) {
      slide(old ? $("#dy-p1") : $("#dy-ov"), n ? $("#dy-p1") : $("#dy-ov"), n ? 1 : -1, false, settle);
      if (!n) $("#dy-ov").scrollTop = 0;
    }
    if (f) focusOn(f, !old); else place(!old);
  }
  function finish() {
    if (reached() && !vals.done) change("done", true);
    turn(2);
    $(".dy-tx").focus({ preventScroll: true });
  }
  function forward() {
    if (edit) goStep(0);
    else if (step < STEPS.length) goStep(step + 1, ORDER[step][0]);
    else finish();
  }
  /** 엔터(여러 줄 칸은 탭): 다음 칸으로. 단계의 마지막 칸이면 다음 단계로 */
  function nextField(k) {
    step = stepOf(k);
    const ks = ORDER[step - 1], nk = ks[ks.indexOf(k) + 1];
    if (nk) focusOn(nk); else forward();
  }
  function paintLock() {
    const b = $("#dy-lk");
    b.innerHTML = pin ? IC.lock : IC.open;
    b.classList.toggle("is-on", pin);
    b.title = pin ? "비밀번호가 걸려 있어요" : "비밀번호 걸기";
  }
  function pinBoxes(box, n) { box.querySelectorAll("i").forEach((x, i) => { x.className = i < n ? "is-v" : i === n ? "is-c" : ""; }); }
  function view() {
    $("#dy-head").hidden = $("#dy-book").hidden = locked;
    $("#dy-lhead").hidden = $("#dy-lock").hidden = !locked;
    if (locked) { closePops(); typed = ""; pinBoxes($("#dy-lpin"), 0); if (!resetting) lockMsg(); }
  }
  function lockMsg(t, bad) {
    const m = $("#dy-lmsg");
    m.textContent = t || "비밀번호 네 자리를 눌러 주세요";
    m.classList.toggle("is-bad", !!bad);
  }
  function setState(st) {
    if (!st) return false;
    pin = !!st.pin; relock = st.relock || "5"; locked = !!st.locked;
    if (st.marks) marks = new Set(st.marks);
    if (st.wait > 0) startWait(st.wait);
    paintLock();
    return true;
  }
  function wipe() {        // 잠기면 화면에 남은 글을 지움
    vals = {}; marks = new Set();
    fill(false);
  }

  // ---------- 들어오고 나가기 ----------
  async function enter(keep) {
    const my = ++seq;
    let st = await call("diary_state");
    for (let i = 0; !st && i < 5 && my === seq; i++) { await new Promise((r) => setTimeout(r, 400)); st = await call("diary_state"); }
    if (my !== seq || !showing) return;
    if (!setState(st)) { locked = true; wipe(); view(); lockMsg("하루 돌보기를 열지 못했어요. 잠시 뒤 다시 들어와 주세요", true); return; }
    if (locked) { wipe(); view(); return; }
    if (keep && day) { await load(day, "same"); return; }
    const t = today(), back = day === t;
    if (!back) page = 1;
    day = t;
    await load(day, back ? "tab" : "");
  }
  /** how: "same" 보던 화면 그대로 · "tab" 다른 탭에 다녀옴(쓰던 단계는 그대로) · 없으면 처음부터 고름 */
  async function load(d, how) {
    const my = ++seq;
    const v = await call("diary_day", d);
    if (my !== seq || !showing) return;
    if (!v) { locked = true; wipe(); view(); return; }
    day = d; vals = v;
    paintDay(); fill(false);
    if (how !== "same") { const f = finished() ? 0 : Math.max(1, reached()); edit = false; step = how === "tab" && step && f ? step : f; }
    if (step) paintStep();
    if (how !== "same") aim = null;
    turn(page, true);
    if (how !== "same") $("#dy-ov").scrollTop = $(".dy-tx").scrollTop = 0;
    view(); place(true);
  }
  async function go(d) {
    closePops();
    if (d > today() || d === day || locked) return;
    await flush();
    page = 1;                  // 날짜를 옮기면 늘 마음 기록부터
    await load(d);
  }
  function leave() {
    seq++; clearTimeout(timer); closePops(); closeDlg();
    const p = pend; pend = null;
    const r = Promise.resolve(saving).then(() => call("diary_leave", p ? p.day : null, p ? p.patch : null));
    return r;
  }

  // ---------- 저장 ----------
  function change(k, v) {
    vals[k] = v;
    if (pend && pend.day !== day) flush();
    if (!pend) pend = { day, patch: {} };
    pend.patch[k] = v;
    clearTimeout(timer);
    timer = setTimeout(flush, SAVE_MS);
  }
  async function flush() {
    clearTimeout(timer);
    if (saving) await saving;
    if (!pend) return;
    const p = pend; pend = null;
    let done;
    saving = new Promise((r) => { done = r; });
    const m = await call("diary_save", p.day, p.patch);
    saving = null; done();
    if (m) marks = new Set(m);
    else {                      // 못 저장함 → 잠시 뒤 다시(그사이 더 쓴 칸이 우선)
      if (!pend) pend = p;
      else if (pend.day === p.day) pend.patch = Object.assign({}, p.patch, pend.patch);
      timer = setTimeout(flush, RETRY_MS);
    }
  }

  // ---------- 마음 기록 ↔ 일기: 내용이 살짝 옆으로 비키며 스르륵 바뀜(배경은 그대로) ----------
  let moves = [];
  const still = () => matchMedia("(prefers-reduced-motion: reduce)").matches || document.documentElement.classList.contains("no-anim");
  function slide(from, to, d, now, end) {
    moves.forEach((x) => x.cancel());
    moves = [];
    settle();
    if (now || from === to || still()) { end(); return; }
    from.hidden = to.hidden = false;
    const o = { duration: 360, easing: "cubic-bezier(.22,.7,.25,1)", fill: "both" };
    const gone = { opacity: 0, transform: "translateX(" + -3.5 * d + "%)" }, wait = { opacity: 0, transform: "translateX(" + 4.5 * d + "%)" }, rest = { opacity: 1, transform: "none" };
    from.style.pointerEvents = "none";
    moves = [from.animate([rest, Object.assign({ offset: 0.45 }, gone), gone], o), to.animate([wait, Object.assign({ offset: 0.2 }, wait), rest], o)];
    moves[1].onfinish = () => { moves.forEach((x) => x.cancel()); moves = []; end(); };
  }
  /** 지금 보일 것만 남김 */
  function settle() {
    $("#dy-p1").hidden = page !== 1 || !step; $("#dy-ov").hidden = page !== 1 || !!step; $("#dy-p2").hidden = page !== 2;
    $$("#dy-book .dy-pg").forEach((x) => { x.style.pointerEvents = ""; });
  }
  function turn(n, now) {
    const old = page, was = old === 2 ? $("#dy-p2") : step ? $("#dy-p1") : $("#dy-ov");
    page = n;
    $$(".dy-seg button").forEach((b) => { const on = +b.dataset.p === n; b.classList.toggle("is-on", on); b.setAttribute("aria-selected", on); });
    if (old !== n) { edit = false; if (finished()) { step = 0; overview(); } else if (n === 1) { if (!reached()) step = 1; paintStep(); } }
    slide(was, n === 2 ? $("#dy-p2") : step ? $("#dy-p1") : $("#dy-ov"), n > old ? 1 : -1, now || old === n, settle);
    if (n === 1 && old !== n) { aim = null; place(true); }
  }

  // ---------- 달력 ----------
  function drawCal() {
    const t = today(), first = new Date(calY, calM, 1), n = new Date(calY, calM + 1, 0).getDate();
    let h = '<div class="dy-cal__h"><button type="button" class="dy-nv" data-m="-1" aria-label="이전 달">' + IC.prev + "</button><b>" + calY + "년 " + (calM + 1) + '월</b><button type="button" class="dy-nv" data-m="1" aria-label="다음 달"' +
      (key(new Date(calY, calM + 1, 1)) > t ? " disabled" : "") + ">" + IC.next + '</button></div><div class="dy-cal__g">' + Array.from(WD, (w) => "<span>" + w + "</span>").join("") + "<span></span>".repeat(first.getDay());
    for (let i = 1; i <= n; i++) {
      const k = calY + "-" + p2(calM + 1) + "-" + p2(i);
      h += '<button type="button" data-d="' + k + '" class="' + (k === day ? "is-now" : "") + (marks.has(k) ? " is-dot" : "") + '"' + (k > t ? " disabled" : "") + ">" + i + "<q></q></button>";
    }
    $("#dy-cal").innerHTML = h + '</div><p><q></q>일기를 쓴 날</p>';
  }
  function closePops() { $("#dy-cal").hidden = true; $("#dy-menu").hidden = true; }

  // ---------- 비밀번호 ----------
  function startWait(sec) {
    waitTill = Date.now() + sec * 1000;
    clearInterval(waitTimer);
    const tick = () => {
      const left = Math.ceil((waitTill - Date.now()) / 1000);
      if (left <= 0) { clearInterval(waitTimer); waitTill = 0; say("비밀번호 네 자리를 눌러 주세요"); return; }
      say("다섯 번 틀렸어요. " + left + "초 뒤에 다시 눌러 주세요", true);
    };
    waitTimer = setInterval(tick, 500);
    setTimeout(tick, 0);
  }
  function say(t, bad) {
    if (dlg && dlg.step === "cur") { const p = $("#dy-dp"); p.textContent = t; p.classList.toggle("is-bad", !!bad); }
    if (locked && !resetting) lockMsg(t, bad);
  }
  function shake(box) { box.classList.remove("is-shake"); void box.offsetWidth; box.classList.add("is-shake"); }

  async function unlock(v) {
    busy = true;
    const st = await call("diary_unlock", v);
    busy = false; typed = "";
    if (!showing) return;
    if (st && st.ok) { resetting = false; setState(st); day = ""; await enter(false); return; }
    pinBoxes($("#dy-lpin"), 0); shake($("#dy-lpin"));
    if (st && st.wait > 0) startWait(st.wait); else lockMsg("비밀번호가 달라요. 다시 눌러 주세요", true);
  }
  async function forgot() {
    const r = await call("diary_forgot");
    if (!r) return;
    resetting = !!r.ok;
    if (r.ok) lockMsg("열린 브라우저에서 구글 로그인을 다시 하면 비밀번호가 없어져요");
    else if (r.why === "login") lockMsg("하루 돌보기를 쓰던 구글 계정으로 먼저 로그인한 뒤 다시 눌러 주세요", true);
    else lockMsg("로그인하지 않고 건 비밀번호라 다시 정할 수 없어요", true);
  }

  // 비밀번호 창. mode: set(걸기) · change(바꾸기) · clear(없애기) · relock(다시 잠그기만)
  function openDlg(mode) {
    closePops();
    if (document.activeElement) document.activeElement.blur();
    dlg = { mode, step: mode === "set" ? "new" : mode === "relock" ? "relock" : "cur", cur: null, first: "", pin: "", relock };
    $("#dy-dim").hidden = false;
    drawDlg();
  }
  function closeDlg() { dlg = null; const d = $("#dy-dim"); if (d) d.hidden = true; }
  function drawDlg(msg) {
    const s = dlg.step, set = dlg.mode === "set";
    $("#dy-dt").textContent = { set: "하루 돌보기 비밀번호", change: "비밀번호 바꾸기", clear: "비밀번호 없애기", relock: "다시 잠그기" }[dlg.mode];
    let t = msg;
    if (!t) {
      if (s === "cur") t = "지금 비밀번호 네 자리를 눌러 주세요";
      else if (s === "again") t = "확인을 위해 한 번 더 눌러 주세요";
      else if (s === "relock") t = "하루 돌보기에서 나간 뒤 언제 다시 물어볼지 골라 주세요";
      else if (!set) t = "새 비밀번호 네 자리를 눌러 주세요";
      else if (account) t = "하루 돌보기에 들어갈 때 물어봐요. 잊어버리면 구글 로그인으로 다시 정할 수 있어요.";
      else t = "하루 돌보기에 들어갈 때 물어봐요. 지금은 로그인하지 않아서, 잊어버리면 다시 정할 수 없어요.";
    }
    const p = $("#dy-dp");
    p.textContent = t;
    p.classList.toggle("is-bad", !!msg || (set && s === "new" && !account));
    $("#dy-dpin").hidden = s === "relock";
    pinBoxes($("#dy-dpin"), dlg.pin.length);
    $("#dy-dre").hidden = !(s === "relock" || (set && s === "new"));
    $("#dy-dfl").hidden = s === "relock";
    $$("#dy-dre [data-r]").forEach((b) => b.classList.toggle("is-on", b.dataset.r === dlg.relock));
    const y = $("#dy-dyes");
    y.textContent = s === "relock" ? "확인" : s === "again" ? (set ? "비밀번호 걸기" : "바꾸기") : dlg.mode === "clear" ? "없애기" : "다음";
    y.classList.toggle("is-red", dlg.mode === "clear");
    y.disabled = s !== "relock" && dlg.pin.length < 4;
    if (s === "cur" && waitTill) startWait((waitTill - Date.now()) / 1000);
  }
  async function dlgNext() {
    if (!dlg || busy) return;
    const d = dlg, v = d.pin;
    if (d.step === "relock") { if (setState(await call("diary_relock", d.relock))) closeDlg(); return; }
    if (v.length < 4) return;
    if (d.step === "cur") {
      busy = true;
      const st = await call(d.mode === "clear" ? "diary_clear_pin" : "diary_check", v);
      busy = false;
      if (dlg !== d) return;
      d.pin = "";
      if (!st || !st.ok) { drawDlg("비밀번호가 달라요. 다시 눌러 주세요"); shake($("#dy-dpin")); if (st && st.wait > 0) startWait(st.wait); return; }
      if (d.mode === "clear") { setState(st); closeDlg(); return; }
      d.cur = v; d.step = "new"; drawDlg();
    } else if (d.step === "new") { d.first = v; d.pin = ""; d.step = "again"; drawDlg(); }
    else if (v !== d.first) { d.pin = d.first = ""; d.step = "new"; drawDlg("앞에 누른 것과 달라요. 처음부터 다시 눌러 주세요"); shake($("#dy-dpin")); }
    else {
      busy = true;
      const st = await call("diary_set_pin", v, d.relock, d.cur);
      busy = false;
      if (st && st.ok) { setState(st); closeDlg(); } else if (dlg === d) drawDlg("비밀번호를 걸지 못했어요. 다시 해 주세요");
    }
  }
  /** 숫자 입력(한글 입력 상태에서도) → "0"~"9" · "del" · null */
  function digit(e) {
    if (e.ctrlKey || e.altKey || e.metaKey) return null;
    if (/^[0-9]$/.test(e.key)) return e.key;
    const m = /^(?:Digit|Numpad)([0-9])$/.exec(e.code || "");
    if (m && !e.shiftKey && (e.key === "Process" || e.isComposing)) return m[1];
    return e.key === "Backspace" ? "del" : null;
  }
  function onKey(e) {
    if (!showing) return;
    if (dlg) {
      if (e.key === "Escape") { e.preventDefault(); closeDlg(); return; }
      if (e.key === "Enter" && !(e.target.closest && e.target.closest("#dy-dim button"))) { e.preventDefault(); dlgNext(); return; }
      if (dlg.step === "relock" || busy) return;
      const k = digit(e);
      if (!k) return;
      e.preventDefault();
      if (dlg.step === "cur" && waitTill > Date.now()) return;
      dlg.pin = k === "del" ? dlg.pin.slice(0, -1) : (dlg.pin + k).slice(0, 4);
      pinBoxes($("#dy-dpin"), dlg.pin.length);
      $("#dy-dyes").disabled = dlg.pin.length < 4;
      return;
    }
    if (e.key === "Escape") { closePops(); return; }
    if (!locked || busy || document.querySelector(".settings:not([hidden])") || waitTill > Date.now()) return;
    const k = digit(e);
    if (!k) return;
    e.preventDefault();
    typed = k === "del" ? typed.slice(0, -1) : typed + k;
    pinBoxes($("#dy-lpin"), typed.length);
    if (typed.length === 4) unlock(typed);
  }

  // 칭찬할 것 · 감사할 것: ↑↓ 로 그 목록 안의 위아래 칸(첫 칸에서 ↑, 마지막 칸에서 ↓ 는 그대로)
  function hop(el, by) {
    const to = $('#dy-p1 input[data-k="' + el.dataset.k + '"][data-i="' + (+el.dataset.i + by) + '"]');
    if (!to) return;
    const at = Math.min(el.selectionStart, to.value.length);   // 커서는 같은 자리에(글이 짧으면 끝에)
    to.focus();
    to.setSelectionRange(at, at);
  }
  function wireUpDown() {
    let wait = null;   // 한글 마지막 글자를 짓는 중에 누름 → 글자가 다 지어지면 옮김
    const p1 = $("#dy-p1");
    p1.addEventListener("keydown", (e) => {
      const el = e.target, key = e.key === "Process" ? e.code : e.key, by = key === "ArrowDown" ? 1 : key === "ArrowUp" ? -1 : 0;
      wait = null;
      if (!by || el.dataset.i === undefined || e.shiftKey || e.ctrlKey || e.altKey || e.metaKey) return;
      if (e.isComposing || e.key === "Process") { wait = { el, by, t: Date.now() }; return; }
      e.preventDefault();
      hop(el, by);
    });
    // 글자를 지은 뒤 같은 키가 한 번 더 오는 입력기도 있음 → 조금 기다려, 그 키가 오면(wait 가 비워짐) 두 칸 가지 않게
    p1.addEventListener("compositionend", () => {
      const w = wait;
      if (!w || Date.now() - w.t > 150) return;   // 한자 고르기처럼 오래 짓던 것은 옮기지 않음
      setTimeout(() => { if (wait === w) { wait = null; if (document.activeElement === w.el) hop(w.el, w.by); } }, 30);
    });
  }

  // ---------- 조작 ----------
  function wire() {
    const book = $("#dy-book");
    book.addEventListener("input", (e) => {
      const el = e.target, k = el.dataset.k;
      if (!k) return;
      if (el.dataset.i !== undefined) {
        const a = $$('#dy-book input[data-k="' + k + '"]').map((x) => x.value);
        dotLine(el); change(k, a);
      } else { change(k, el.value); if (k === "text") count(); }
    });
    wireFlow();
    $("#dy-p1").addEventListener("keydown", (e) => {
      const el = e.target, k = el.dataset.k;
      if (e.key === "Escape" && edit) { goStep(0); return; }
      // 상황·감정·해결 방법 같은 여러 줄 칸은 탭으로 다음 칸, 엔터는 줄 바꿈. 나머지는 엔터로 다음 칸
      if (e.key !== (el.tagName === "TEXTAREA" ? "Tab" : "Enter") || e.isComposing || e.shiftKey || e.ctrlKey || e.altKey || !k) return;
      e.preventDefault();
      if (e.repeat) return;
      const nx = el.dataset.i !== undefined && el.value.trim() && $('#dy-p1 input[data-k="' + k + '"][data-i="' + (+el.dataset.i + 1) + '"]');
      if (nx) nx.focus(); else nextField(k);
    });
    wireUpDown();
    $("#dy-ov").addEventListener("click", (e) => {
      const b = e.target.closest("[data-f]");
      if (!b) return;
      edit = true;
      goStep(stepOf(b.dataset.f), b.dataset.f);
    });
    $("#dy-back").addEventListener("click", () => goStep(step - 1, ORDER[step - 2][0]));
    $("#dy-fwd").addEventListener("click", forward);
    $$("#dy-dots button").forEach((b, i) => b.addEventListener("click", () => goStep(i + 1, ORDER[i][0])));
    book.addEventListener("focusout", () => { if (pend) flush(); });
    $$(".dy-sl").forEach((el) => {
      const k = el.dataset.k;
      const set = (v) => { v = Math.max(0, Math.min(100, Math.round(v))); if (v !== vals[k]) { change(k, v); paintSlider(k); } };
      const at = (e) => { const r = el.getBoundingClientRect(); set((e.clientX - r.left) / r.width * 100); };
      el.addEventListener("pointerdown", (e) => { if (e.button) return; el.setPointerCapture(e.pointerId); el.classList.add("is-drag"); at(e); });
      el.addEventListener("pointermove", (e) => { if (el.classList.contains("is-drag")) at(e); });
      ["pointerup", "pointercancel"].forEach((n) => el.addEventListener(n, () => el.classList.remove("is-drag")));
      el.addEventListener("keydown", (e) => {
        const v = Math.max(0, vals[k] >= 0 ? vals[k] : 0);
        const to = { ArrowRight: v + 1, ArrowUp: v + 1, ArrowLeft: v - 1, ArrowDown: v - 1, PageUp: v + 10, PageDown: v - 10, Home: 0, End: 100 }[e.key];
        if (to !== undefined) { e.preventDefault(); set(to); }
        else if (e.key === "Delete" || e.key === "Backspace") { e.preventDefault(); change(k, -1); paintSlider(k); }   // 정한 값 지우기
      });
    });
    $("#dy-prev").addEventListener("click", () => go(shift(day, -1)));
    $("#dy-next").addEventListener("click", () => go(shift(day, 1)));
    $("#dy-today").addEventListener("click", () => go(today()));
    $$(".dy-seg button").forEach((b) => b.addEventListener("click", () => turn(+b.dataset.p)));
    $("#dy-go2").addEventListener("click", () => turn(2));
    $("#dy-go1").addEventListener("click", () => turn(1));
    $("#dy-done").addEventListener("click", () => turn(1));
    $("#dy-date").addEventListener("click", () => {
      const c = $("#dy-cal"), on = c.hidden;
      closePops();
      if (on) { const d = parse(day); calY = d.getFullYear(); calM = d.getMonth(); drawCal(); c.hidden = false; }
    });
    $("#dy-cal").addEventListener("click", (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      if (b.dataset.d) { go(b.dataset.d); closePops(); return; }
      const d = new Date(calY, calM + +b.dataset.m, 1);
      calY = d.getFullYear(); calM = d.getMonth(); drawCal();
    });
    $("#dy-lk").addEventListener("click", () => {
      if (!pin) { openDlg("set"); return; }
      const m = $("#dy-menu"), on = m.hidden;
      closePops();
      if (!on) return;
      m.innerHTML = '<button type="button" role="menuitem" data-a="lock">지금 잠그기</button><button type="button" role="menuitem" data-a="change">비밀번호 바꾸기</button><button type="button" role="menuitem" data-a="relock">다시 잠그기<small>' +
        RELOCK.find((r) => r[0] === relock)[1] + '</small></button><button type="button" role="menuitem" data-a="clear" class="is-red">비밀번호 없애기</button>';
      m.hidden = false;
    });
    $("#dy-menu").addEventListener("click", async (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      if (b.dataset.a !== "lock") { openDlg(b.dataset.a); return; }
      closePops();
      await flush();
      if (setState(await call("diary_lock")) && locked) { wipe(); view(); }
    });
    document.addEventListener("mousedown", (e) => {
      if (showing && !e.target.closest("#dy-cal, #dy-menu, #dy-date, #dy-lk")) closePops();
    });
    $("#dy-forgot").addEventListener("click", forgot);
    $("#dy-dno").addEventListener("click", closeDlg);
    $("#dy-dyes").addEventListener("click", dlgNext);
    $$("#dy-dre [data-r]").forEach((b) => b.addEventListener("click", () => { dlg.relock = b.dataset.r; $$("#dy-dre [data-r]").forEach((x) => x.classList.toggle("is-on", x === b)); }));
    document.addEventListener("keydown", onKey);
  }

  // 창이 가려지거나 트레이로 내려감 = 다이어리에서 나감
  function pause() {
    if (!showing || away) return;
    away = Date.now();
    leave();
    if (pin && relock === "now") { locked = true; wipe(); view(); }
  }
  function resume() {
    if (!showing || !away) return;
    if (pin && relock === "5" && Date.now() - away >= RELOCK_MS) { locked = true; wipe(); view(); }
    away = 0;
    enter(true);
  }

  window.Diary = {
    init(a, p) {
      api = a; preview = !!p;
      document.addEventListener("visibilitychange", () => { if (document.hidden) pause(); else resume(); });
      window.addEventListener("beforeunload", () => { if (showing) flush(); });
    },
    show() {
      build();
      if (showing) return;
      showing = true; away = 0; resetting = false;
      $("#dy-head").hidden = $("#dy-book").hidden = $("#dy-lock").hidden = true;   // 잠겼는지 알기 전에는 아무것도 안 보임
      $("#dy-lhead").hidden = false;
      enter(false);
    },
    hide() {
      if (!showing) return;
      leave();
      showing = false;
      wipe();
    },
    pause, resume,
    /** 계정 상태(로그인 · 비밀번호를 잊어 다시 로그인하는 중) */
    cloud(info) {
      account = !!info.account;
      const lg = info.login || {};
      if (!resetting || !showing) return;
      if (lg.state === "done") call("diary_state").then((st) => { if (st && !st.locked) { resetting = false; day = ""; enter(false); } });
      else if (lg.state === "error") { resetting = false; lockMsg(lg.error || "로그인하지 못했어요", true); }
    },
    /** 다른 PC 에서 바뀐 내용이 들어옴 */
    async reload() {
      if (!showing || away || locked || dlg) return;
      const my = seq, d = day;
      const st = await call("diary_state");
      if (my !== seq || !setState(st)) return;
      if (locked) { wipe(); view(); return; }
      const v = await call("diary_day", d);
      if (my !== seq || !v) return;
      vals = Object.assign({}, v, pend && pend.day === d ? pend.patch : {});
      fill(true);
    },
  };
})();
