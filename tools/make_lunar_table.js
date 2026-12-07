// 안드로이드 앱용 음력 표 만들기: node tools/make_lunar_table.js
// 데스크톱 캘린더와 똑같은 한국 음력(Intl dangi)으로 1990~2080년 음력 달 시작일을 뽑아 assets 에 저장
const fs = require("fs");
const path = require("path");
const F = new Intl.DateTimeFormat("ko-KR-u-ca-dangi", { year: "numeric", month: "numeric", day: "numeric" });
const out = [];
const d = new Date(1990, 0, 1), end = new Date(2081, 0, 1);
while (d < end) {
  const p = {};
  F.formatToParts(d).forEach((x) => { p[x.type] = x.value; });
  if (+p.day === 1) {
    const ms = String(p.month);
    const k = d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
    out.push([k, +(p.relatedYear || p.year), parseInt(ms.replace(/\D/g, ""), 10), /윤|bis/.test(ms) ? 1 : 0]);
  }
  d.setDate(d.getDate() + 1);
}
const dst = path.join(__dirname, "..", "android", "app", "src", "main", "assets", "lunar_months.json");
fs.writeFileSync(dst, JSON.stringify({
  note: "음력 달 시작일(양력) 표: [양력 시작일, 음력 해, 음력 달, 윤달 1/0] — 데스크톱과 같은 한국 음력(dangi), tools/make_lunar_table.js 로 다시 만듦",
  months: out,
}));
console.log(out.length + " months →", dst);
