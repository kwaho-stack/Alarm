// 곁두리 캘린더 — Firebase(로그인 + Firestore) 연결. esbuild 로 dist/fb.js 한 파일로 묶어 씀(인터넷 CDN 안 씀)
import { initializeApp } from "firebase/app";
import {
  getAuth, GoogleAuthProvider, signInWithPopup, signInWithRedirect, getRedirectResult, onAuthStateChanged, signOut,
  initializeAuth, inMemoryPersistence, browserPopupRedirectResolver,
} from "firebase/auth";
import {
  initializeFirestore, persistentLocalCache, persistentMultipleTabManager, collection, doc, onSnapshot, writeBatch, serverTimestamp,
  query, where,
} from "firebase/firestore";

// 웹 앱 설정값(공개용 식별자 — 비밀번호 아님. 보안은 Firestore 규칙이 지킴)
const config = {
  apiKey: "AIzaSyAVmekAxw5WCusZIYkSl52WI3IUNkbMyJk",
  authDomain: "gyeot-a4e18.firebaseapp.com",
  projectId: "gyeot-a4e18",
  storageBucket: "gyeot-a4e18.firebasestorage.app",
  messagingSenderId: "46595019557",
  appId: "1:46595019557:web:94f901f148fbb4727900cc",
};

const app = initializeApp(config);
let gimAuth = null;   // 가져오기 전용(메모리에만 — 창을 닫으면 사라짐)
const gimportAuth = () => (gimAuth = gimAuth || initializeAuth(initializeApp(config, "gimport"),
  { persistence: inMemoryPersistence, popupRedirectResolver: browserPopupRedirectResolver }));
const auth = getAuth(app);
let db;
try {
  // 핸드폰이 잠깐 끊겨도 보고·고칠 수 있게 기기 안에 사본(오프라인 저장)
  db = initializeFirestore(app, { localCache: persistentLocalCache({ tabManager: persistentMultipleTabManager() }) });
} catch (e) {
  db = initializeFirestore(app, {});
}

// 저장 구조: users/{uid}/events/{일정 id} = { base(시작일), title, color, time, repeat, days, end, alarm, before, deleted, updatedAt }
//           users/{uid}/lunar/{일정 id}  = { title, color, lm, ld, yearly, ly, deleted, updatedAt }
// 지운 일정은 deleted: true 로 남김(PC 앱이 '지워짐'도 받아 가도록)
window.GFire = {
  onUser(cb) { return onAuthStateChanged(auth, cb); },
  async redirectResult() { try { await getRedirectResult(auth); } catch (e) { return e; } return null; },
  async login() {
    const p = new GoogleAuthProvider();
    p.setCustomParameters({ prompt: "select_account" });
    try {
      await signInWithPopup(auth, p);
    } catch (e) {
      if (e && (e.code === "auth/popup-blocked" || e.code === "auth/operation-not-supported-in-this-environment")) await signInWithRedirect(auth, p);
      else throw e;
    }
  },
  logout() { return signOut(auth); },
  // 구글 캘린더 가져오기용: 구글 허락 창 → 잠깐 쓸 열쇠(access token). 지금 로그인과 따로(다른 구글 계정도 됨, 기기에 안 남김)
  async calendarToken(scope) {
    const a2 = gimportAuth();
    const p = new GoogleAuthProvider();
    p.addScope(scope);
    p.setCustomParameters({ prompt: "select_account" });
    const r = await signInWithPopup(a2, p);
    const cred = GoogleAuthProvider.credentialFromResult(r);
    signOut(a2).catch(() => {});
    if (!cred || !cred.accessToken) throw new Error("no-token");
    return cred.accessToken;
  },
  // PC 곁두리 데스크 연결용(desktop-login.html): 지금 로그인한 계정과 갱신 토큰
  current() {
    const u = auth.currentUser;
    return u ? { uid: u.uid, email: u.email || "", name: u.displayName || "", photo: u.photoURL || "", rt: u.refreshToken } : null;
  },
  // 일정·음력 일정이 바뀔 때마다 onData(events[], lunar[]), 상태는 onState({ pending, cache, error })
  watch(uid, onData, onState) {
    const st = { ev: null, lun: null, pend: { ev: false, lun: false }, cache: false };
    const emit = () => {
      if (st.ev && st.lun) onData(st.ev, st.lun);
      onState({ pending: st.pend.ev || st.pend.lun, cache: st.cache, error: null });
    };
    // 지운 일정(deleted 표시만 남은 문서)은 읽지 않음 → 열 때 읽는 양이 쌓이지 않게. 지우면 목록에서 빠지는 것으로 알게 됨
    const live = (name) => query(collection(db, "users", uid, name), where("deleted", "==", false));
    const sub = (name, key) => onSnapshot(live(name), { includeMetadataChanges: true }, (s) => {
      st[key] = s.docs.map((d) => d.data());
      st.pend[key] = s.metadata.hasPendingWrites;
      st.cache = s.metadata.fromCache;
      emit();
    }, (err) => onState({ pending: false, cache: true, error: err }));
    const a = sub("events", "ev"), b = sub("lunar", "lun");
    return () => { a(); b(); };
  },
  // ops: [{ col: "events"|"lunar", id, data | null(지움) }] — 오프라인이면 기기에 쌓였다가 연결되면 올라감
  write(uid, ops) {
    const jobs = [];
    for (let i = 0; i < ops.length; i += 400) {
      const batch = writeBatch(db);
      ops.slice(i, i + 400).forEach((o) => {
        const ref = doc(db, "users", uid, o.col, o.id);
        batch.set(ref, o.data ? Object.assign({}, o.data, { id: o.id, deleted: false, updatedAt: serverTimestamp() })
          : { id: o.id, deleted: true, updatedAt: serverTimestamp() });
      });
      jobs.push(batch.commit());
    }
    return Promise.all(jobs);
  },
};
window.dispatchEvent(new Event("gfire-ready"));
