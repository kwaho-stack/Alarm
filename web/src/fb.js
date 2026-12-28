// PC 로그인 페이지 — Firebase 구글 로그인만. esbuild 로 dist/fb.js 한 파일로 묶어 씀(인터넷 CDN 안 씀)
import { initializeApp } from "firebase/app";
import {
  getAuth, GoogleAuthProvider, signInWithPopup, signInWithRedirect, getRedirectResult, onAuthStateChanged, signOut,
} from "firebase/auth";

// 앱 설정값(공개용 식별자 — 비밀번호 아님)
const auth = getAuth(initializeApp({
  apiKey: "AIzaSyAVmekAxw5WCusZIYkSl52WI3IUNkbMyJk",
  authDomain: "gyeot-a4e18.firebaseapp.com",
  projectId: "gyeot-a4e18",
  appId: "1:46595019557:web:94f901f148fbb4727900cc",
}));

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
  // 지금 로그인한 계정과 갱신 토큰(PC 프로그램으로 넘길 것)
  current() {
    const u = auth.currentUser;
    return u ? { uid: u.uid, email: u.email || "", name: u.displayName || "", photo: u.photoURL || "", rt: u.refreshToken } : null;
  },
};
