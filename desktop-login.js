// PC 곁두리 데스크 로그인 다리: 구글 로그인 → http://127.0.0.1:{port}/callback#… 로 계정과 갱신 토큰을 넘김
// (주소의 # 뒤는 서버로 안 가고, PC 프로그램 안의 작은 페이지만 읽음)
(function () {
  "use strict";
  const $ = (s) => document.querySelector(s);
  // 로그인 팝업이 막혀 페이지째 구글로 갔다 돌아와도 이어지게 이 탭에만 잠깐 기억
  const store = { get(k) { try { return sessionStorage.getItem(k) || ""; } catch (e) { return ""; } },
                  set(k, v) { try { sessionStorage.setItem(k, v); } catch (e) { /* 저장 안 돼도 팝업 로그인은 됨 */ } } };
  const q = new URLSearchParams(location.search);
  const port = q.get("port") || store.get("dl-port"), state = q.get("state") || store.get("dl-state");
  store.set("dl-port", port); store.set("dl-state", state);
  const okArgs = /^\d{2,5}$/.test(port) && +port >= 1024 && +port <= 65535 && /^[0-9a-f]{32}$/.test(state);
  history.replaceState(null, "", location.pathname);   // 주소창·방문기록에 state 남기지 않음

  const note = (t, err) => { $("#dl-note").textContent = t; $("#dl-note").classList.toggle("is-err", !!err); };
  const ERR = {
    "auth/popup-closed-by-user": "로그인 창이 닫혔어요. 다시 눌러 주세요",
    "auth/cancelled-popup-request": "로그인 창이 닫혔어요. 다시 눌러 주세요",
    "auth/unauthorized-domain": "이 주소는 아직 로그인이 허용되지 않았어요(Firebase 승인된 도메인)",
    "auth/network-request-failed": "인터넷 연결을 확인해 주세요",
  };
  const errText = (e) => ERR[e && e.code] || "로그인하지 못했어요 (" + ((e && (e.code || e.message)) || "알 수 없음") + ")";

  if (!okArgs) {
    note("곁두리 데스크 프로그램에서 [로그인]을 눌러 이 페이지를 열어 주세요", true);
    return;
  }
  if (!window.GFire) { note("로그인 도구를 불러오지 못했어요. 새로고침해 주세요", true); return; }

  let sent = false;
  function send() {
    const u = window.GFire.current();
    if (!u || !u.rt || sent) return;
    sent = true;
    store.set("dl-want", "");
    note("PC 프로그램으로 넘기는 중…");
    const h = new URLSearchParams({ state, rt: u.rt, uid: u.uid, email: u.email, name: u.name, photo: u.photo });
    location.replace("http://127.0.0.1:" + port + "/callback#" + h.toString());
  }
  async function login() {
    store.set("dl-want", "1");
    $("#dl-google").disabled = true;
    note("로그인 중…");
    try { await window.GFire.login(); } catch (e) { note(errText(e), true); }
    $("#dl-google").disabled = false;
  }
  let wantLogin = store.get("dl-want") === "1";   // 직접 로그인한 직후면 바로 넘김
  $("#dl-google").addEventListener("click", () => { wantLogin = true; login(); });
  $("#dl-go").addEventListener("click", send);
  $("#dl-other").addEventListener("click", async () => { await window.GFire.logout(); wantLogin = true; login(); });
  window.GFire.redirectResult().then((e) => { if (e) note(errText(e), true); });

  let first = true;
  window.GFire.onUser((u) => {
    if (!u) {
      $("#dl-who").hidden = true; $("#dl-start").hidden = false;
      if (!$("#dl-note").classList.contains("is-err")) note("로그인하면 이 PC의 일정이 계정에 이어져요");
      first = false;
      return;
    }
    if (wantLogin || (!first && !sent)) return send();
    first = false;
    // 이미 이 브라우저에 로그인돼 있음 → 이 계정으로 연결할지 물어봄
    $("#dl-start").hidden = true; $("#dl-who").hidden = false;
    const ava = $("#dl-ava");
    ava.textContent = (u.displayName || u.email || "곁").slice(0, 1);
    if (u.photoURL) {
      const img = new Image(); img.alt = ""; img.referrerPolicy = "no-referrer";
      img.onload = () => { ava.textContent = ""; ava.appendChild(img); };
      img.src = u.photoURL;
    }
    $("#dl-name").textContent = u.displayName || "내 계정";
    $("#dl-mail").textContent = u.email || "";
    note("이 브라우저에 로그인된 계정이에요");
  });
})();
