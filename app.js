/* Static viewer. Data files call MM.index / MM.latest / MM.notes / MM.month, so no server or build step is needed. */
const MM = { idx: [], lat: null, nts: [], days: {},
  index: x => (MM.idx = x), latest: x => (MM.lat = x), notes: x => (MM.nts = x), month: x => x.forEach(d => (MM.days[d.date] = d)) };
const $ = s => document.querySelector(s), main = $("#main");
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const stamp = Math.floor(Date.now() / 3e5);                       // re-check the data files every 5 minutes
const load = src => new Promise((ok, no) => {
  const s = document.createElement("script");
  s.src = `${src}?v=${stamp}`; s.onload = ok; s.onerror = () => no(new Error(src)); document.head.append(s);
});

const SEC = { XLK: "기술", XLC: "커뮤니케이션", XLY: "경기소비재", XLF: "금융", XLI: "산업재",
  XLB: "소재", XLE: "에너지", XLV: "헬스케어", XLP: "필수소비재", XLU: "유틸리티", XLRE: "부동산" };
const dt = (d, o) => new Date(d + "T00:00:00Z").toLocaleDateString("ko-KR", { timeZone: "UTC", ...o });
const long = d => `${dt(d, { day: "numeric", month: "long", year: "numeric" })} (${dt(d, { weekday: "short" })})`;
const M = "\u2212", sg = (v, s) => (v > 0 ? "+" : v < 0 ? M : "") + s;
const pct = v => { const s = Math.abs(v * 100).toFixed(1); return +s === 0 ? "0.0%" : sg(v, s + "%"); };
const chg = (v, u) => v == null ? "–" : u === "%" ? pct(v) : sg(Math.round(v), Math.abs(Math.round(v)) + (u === "bp" ? "bp" : ""));
const cls = (v, u) => v == null ? "mute" : (u === "%" ? Math.abs(v) < 5e-4 : Math.round(v) === 0) ? "" : v > 0 ? "up" : "down";
const cell = (v, u, c = "") => `<td class="${cls(v, u)} ${c}">${chg(v, u)}</td>`;
const level = (id, v) => v == null ? "–" : id.startsWith("UST") ? v.toFixed(2) + "%" : id === "FEAR_GREED" ? v.toFixed(0)
  : v.toLocaleString("en-US", { minimumFractionDigits: v < 10 ? 4 : v < 10000 ? 2 : 0, maximumFractionDigits: v < 10 ? 4 : v < 10000 ? 2 : 0 });
const bar = (v, max, ticks = []) => v == null ? "" : `<span class="bar" aria-hidden="true">${
  ticks.map(t => `<u style="left:${50 + t / max * 50}%"></u>`).join("")}<i class="${v >= 0 ? "p" : "n"}" style="width:${Math.min(Math.abs(v) / max, 1) * 50}%"></i></span>`;
const minus = s => esc(s).replace(/(^|[\s(])-(?=\d)/g, `$1${M}`);
const arrow = p => `<svg viewBox="0 0 14 14" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="${p ? "M9 2 4 7l5 5" : "m5 2 5 5-5 5"}"/></svg>`;

const plain = v => `<td>${v == null ? "–" : pct(v)}</td>`;
const eok = v => { const x = Math.abs(v) / 100, t = x < 10 ? x.toFixed(1) : Math.round(x).toLocaleString("en-US"); return +t === 0 ? "0" : sg(v, t); };   // $mn → 억 달러
const money = (v, c = "") => `<td class="${v == null ? "mute" : c && Math.abs(v) >= 5 ? (v > 0 ? "up" : "down") : ""} ${c}">${v == null ? "–" : eok(v)}</td>`;
const TREND = { 1: "강세", 2: "회복", 3: "둔화", 4: "약세" }, to = k => TREND[k] + (k === 2 ? "으로" : "로");
const state = x => !x.st ? '<td class="st">–</td>' : `<td class="st"><span class="badge s${x.st}">${TREND[x.st]}</span>${
  x.nx ? `<span class="move">${to(x.nx)} 바뀌는 중 <span class="nb">${x.run}/5일</span></span>` : x.pv ? `<span class="move mute">이전 ${TREND[x.pv]}</span>` : ""}</td>`;

/* ------------------------------------------------------------ sector map: x = 3M, y = 1M strength vs SPY */
let mapDay = null;
function drawMap() {
  const box = $("#map");
  if (!box || !mapDay) return;
  const W = Math.round(box.clientWidth), H = Math.round(Math.min(W, 430)), m = { l: 6, r: 6, t: 6, b: 40 };
  const S = mapDay.sectors.filter(s => s.m3 != null), all = S.flatMap(s => [[s.m3, s.m1], s.was || [s.m3, s.m1]]);
  const lx = Math.max(.02, ...all.map(p => Math.abs(p[0]))) * 1.2, ly = Math.max(.01, ...all.map(p => Math.abs(p[1]))) * 1.18;
  const X = v => m.l + (v / lx + 1) / 2 * (W - m.l - m.r), Y = v => m.t + (1 - v / ly) / 2 * (H - m.t - m.b);
  const x0 = X(0), y0 = Y(0), R = W - m.r, B = H - m.b, sz = W < 400 ? 12.5 : 13;
  const zone = [[1, x0, m.t, R - 10, m.t + 22, "end"], [2, m.l, m.t, m.l + 10, m.t + 22, "start"], [3, x0, y0, R - 10, B - 10, "end"], [4, m.l, y0, m.l + 10, B - 10, "start"]]
    .map(([k, x, y, tx, ty, an]) => `<rect class="z${k}" x="${x}" y="${y}" width="${k % 2 ? R - x0 : x0 - m.l}" height="${k < 3 ? y0 - m.t : B - y0}"/><text class="zt t${k}" x="${tx}" y="${ty}" text-anchor="${an}">${TREND[k]}</text>`).join("");
  const nice = l => [.01, .02, .05, .1, .2, .5].find(t => l / t < 2.6) || 1, tx = nice(lx), ty = nice(ly), tick = [];
  for (let k = -2; k <= 2; k++) {
    if (Math.abs(k * tx) < lx * .93) tick.push(`<text x="${X(k * tx)}" y="${B + 15}" text-anchor="middle">${k ? sg(k, Math.abs(k * tx * 100).toFixed(0) + "%") : "0%"}</text>`);
    if (k && Math.abs(k * ty) < ly * .8) tick.push(`<text x="${x0 + 5}" y="${Y(k * ty) + 4}">${sg(k, Math.abs(k * ty * 100).toFixed(0) + "%")}</text>`);
  }
  const dots = S.map(s => ({ s, x: X(s.m3), y: Y(s.m1), wx: s.was ? X(s.was[0]) : X(s.m3), wy: s.was ? Y(s.was[1]) : Y(s.m1) }));
  const cx = document.createElement("canvas").getContext("2d"); cx.font = `500 ${sz}px Archivo, "Pretendard KR", sans-serif`;
  const fixed = [[m.l, m.t, m.l + 48, m.t + 28], [R - 48, m.t, R, m.t + 28], [m.l, B - 28, m.l + 48, B], [R - 48, B - 28, R, B],
    ...[-2, -1, 1, 2].filter(k => Math.abs(k * ty) < ly * .8).map(k => [x0 + 3, Y(k * ty) - 7, x0 + 36, Y(k * ty) + 7])];
  const over = (a, b) => a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3], h = sz + 2;
  const near = (q, b) => Math.hypot(Math.max(b[0] - q.x, 0, q.x - b[2]), Math.max(b[1] - q.y, 0, q.y - b[3]));   // dot to label box
  dots.forEach(d => {                                              // possible spots, each with a cost that does not depend on the other labels
    const w = cx.measureText(d.s.n).width;
    d.c = [[10, 0, 0], [-10, 0, 2], [0, -15, 1], [0, 15, 1], [8, -12, 0], [8, 12, 0], [-8, -12, 2], [-8, 12, 2], [0, -30, 1], [0, 30, 1], [20, -26, 0], [20, 26, 0], [-20, -26, 2], [-20, 26, 2], [30, 0, 0], [-30, 0, 2]]
      .map(([dx, dy, an], i) => { const l = d.x + dx - w * an / 2; return [l, d.y + dy - h / 2, l + w, d.y + dy + h / 2, i]; })
      .map(b => ({ b, far: b[4] > 7, cost: b[4] * .1 + (b[4] > 7 ? 3 : 0) + (b[0] < m.l || b[2] > R || b[1] < m.t || b[3] > B ? 50 : 0) + fixed.filter(q => over(b, q)).length * 12
        + dots.filter(q => q !== d).reduce((t, q) => t + (near(q, b) < 6 ? 15 : near(q, b) < near(d, b) + 1 ? 6 : 0), 0) }));
  });
  let best = null, seed = 7;
  for (let n = 0; n < 150; n++) {                                  // try many orders, keep the arrangement with the fewest clashes
    const put = [], order = dots.map((d, i) => [(seed = seed * 16807 % 2147483647), i]).sort((p, q) => p[0] - q[0]);
    let sum = 0;
    for (const [, i] of order) {
      const pick = dots[i].c.map(o => ({ o, t: o.cost + put.filter(q => over(o.b, q.o.b)).length * 25 })).reduce((p, q) => q.t < p.t ? q : p);
      put.push({ i, o: pick.o }); sum += pick.t;
    }
    if (!best || sum < best.sum) best = { sum, put };
  }
  const label = best.put.map(({ i, o }) => { const d = dots[i], b = o.b, ex = Math.max(b[0], Math.min(b[2], d.x)), ey = Math.max(b[1] + 2, Math.min(b[3] - 2, d.y));
    return `${o.far ? `<path class="lead2" d="M${d.x} ${d.y}L${ex} ${ey}"/>` : ""}<text class="nm" x="${b[0]}" y="${b[3] - 3.5}" style="font-size:${sz}px">${esc(d.s.n)}</text>`; }).join("");
  box.innerHTML = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-label="섹터별 3개월과 1개월 상대 성과 지도. 같은 수치가 옆 표에 있습니다.">${zone}
    <path class="ax" d="M${x0} ${m.t}V${B}M${m.l} ${y0}H${R}"/>${tick.join("")}
    <text x="${R}" y="${H - 6}" text-anchor="end">가로: 3개월, 세로: 1개월 (SPY 대비)</text>
    ${dots.map(d => `<path class="tail" d="M${d.wx} ${d.wy}L${d.x} ${d.y}"/>`).join("")}
    ${label}${dots.map((d, i) => `<circle class="dot" data-i="${i}" cx="${d.x}" cy="${d.y}" r="5.5"/>`).join("")}</svg><div class="tip" hidden></div>`;
  const tip = box.querySelector(".tip"), cs = [...box.querySelectorAll(".dot")];
  const off = () => { tip.hidden = true; cs.forEach(c => c.classList.remove("on")); };
  box.onpointermove = box.onpointerdown = e => {                                         // nearest dot, no need to hit it exactly
    const r = box.getBoundingClientRect(), px = e.clientX - r.left, py = e.clientY - r.top;
    let k = -1, bd = 40;
    dots.forEach((d, i) => { const q = Math.hypot(d.x - px, d.y - py); if (q < bd) { bd = q; k = i; } });
    if (k < 0) return off();
    const d = dots[k]; cs.forEach((c, i) => c.classList.toggle("on", i === k));
    tip.innerHTML = `<b>${esc(d.s.n)}</b> ${TREND[d.s.st]}<br>1개월 ${pct(d.s.m1)}, 3개월 ${pct(d.s.m3)}${d.s.was ? `<br><span class="mute">1주 전 ${pct(d.s.was[1])}, ${pct(d.s.was[0])}</span>` : ""}`;
    tip.hidden = false;
    tip.style.left = Math.max(0, Math.min(W - tip.offsetWidth, d.x - tip.offsetWidth / 2)) + "px";
    tip.style.top = (d.y > tip.offsetHeight + 16 ? d.y - tip.offsetHeight - 12 : d.y + 14) + "px";
  };
  box.onpointerleave = off;
}
addEventListener("resize", () => { clearTimeout(drawMap.t); drawMap.t = setTimeout(drawMap, 120); });

/* ------------------------------------------------------------ one session */
const sectorMap = () => `<section><h2>섹터 지도</h2><div id="map"></div>
  <p class="foot">점은 현재 위치, 선은 지난 1주 동안 움직인 경로입니다. 위쪽은 최근 1개월, 오른쪽은 3개월 동안 SPY보다 강했다는 뜻입니다.</p></section>`;

function sectors(day) {
  const etc = day.funds || [];
  return `<section><h2>섹터 흐름과 ETF 자금</h2><table class="sec">
    <thead><tr><th scope="col">섹터</th><th scope="col" class="wide">1D</th><th scope="col">1W</th><th scope="col">1M</th><th scope="col">3M</th><th scope="col" class="wide">자금 1W</th><th scope="col">자금<span class="wide"> 1M</span></th><th scope="col" class="st">상태</th></tr></thead><tbody>${
    day.sectors.map((s, i) => `<tr class="${i % 2 ? "" : "b"}"><th scope="row">${esc(s.n)} <span class="mute wide">${s.t}</span></th>
      ${plain(s.d1).replace("<td", '<td class="wide"')}${plain(s.w1)}${cell(s.m1, "%", "key")}${plain(s.m3)}${money(s.f1w).replace('class="', 'class="wide ')}${money(s.f1m, "key")}${state(s)}</tr>`).join("")}${
    etc.length ? `<tr class="grp"><th scope="rowgroup" colspan="8">참고: ETF 자금</th></tr>` + etc.map((s, i) => `<tr class="${i % 2 ? "" : "b"}"><th scope="row">${esc(s.n)} <span class="mute">${s.t}</span></th>
      <td class="wide"></td><td></td><td></td><td></td>${money(s.f1w).replace('class="', 'class="wide ')}${money(s.f1m, "key")}<td></td></tr>`).join("") : ""}</tbody></table>
    <p class="foot">1W, 1M, 3M은 SPY 대비 수익률이고 1D는 섹터 자체 수익률입니다. 강세는 1M과 3M 모두 앞섬, 회복은 3M은 뒤처졌지만 1M은 앞섬, 둔화는 그 반대, 약세는 둘 다 뒤처진 상태입니다. 5거래일 연속 확인된 뒤에만 상태가 바뀝니다.</p>
    <p class="foot">자금은 1개월 순유입(억 달러)으로, State Street ETF의 발행 주식 수 변화에 순자산가치를 곱해 계산했습니다${day.fdate ? ` (${dt(day.fdate, { month: "long", day: "numeric" })}까지)` : ""}. 분기 말에는 리밸런싱으로 왜곡될 수 있습니다.</p></section>`;
}

const pairs = day => !(day.pairs || []).length ? "" : `<section><h2>자산 간 흐름</h2><table class="sec">
  <thead><tr><th scope="col">앞 / 뒤</th><th scope="col">1W</th><th scope="col">1M</th><th scope="col">3M</th><th scope="col" class="st">상태</th></tr></thead><tbody>${
  day.pairs.map((s, i) => `<tr class="${i % 2 ? "" : "b"}"><th scope="row">${esc(s.n)}</th>${plain(s.w1)}${cell(s.m1, "%", "key")}${plain(s.m3)}${state(s)}</tr>`).join("")}</tbody></table>
  <p class="foot">플러스면 앞에 적힌 쪽이 더 강했다는 뜻입니다.</p></section>`;

function liquidity(day) {
  if (!(day.liq || []).length) return "";
  const f = v => { const x = Math.round(v * 10); return x === 0 ? "0" : sg(x, Math.abs(x).toLocaleString("en-US")); };        // $bn → 억 달러
  return `<section><h2>연준 유동성 (억 달러)</h2><table>
    <thead><tr><th scope="col">항목</th><th scope="col">잔액</th><th scope="col">1W</th><th scope="col">1M</th><th scope="col">3M</th><th scope="col" class="wide">기준일</th></tr></thead><tbody>${
    day.liq.map((x, i) => { const k = x.m1 * x.good; return `<tr class="${i % 2 ? "" : "b"}"><th scope="row">${esc(x.n)}</th><td>${Math.round(x.v * 10).toLocaleString("en-US")}</td>
      <td>${x.w1 == null ? "–" : f(x.w1)}</td><td class="key ${x.m1 == null || Math.abs(k) < .5 ? "" : k > 0 ? "up" : "down"}">${x.m1 == null ? "–" : f(x.m1)}</td><td>${x.m3 == null ? "–" : f(x.m3)}</td>
      <td class="mute wide">${dt(x.d, { month: "numeric", day: "numeric" })}</td></tr>`; }).join("")}</tbody></table>
    <p class="foot">순유동성은 연준 자산에서 재무부 계좌와 역레포를 뺀 값입니다. 초록색은 위험자산에 우호적인 방향입니다. 연준 자산과 재무부 계좌는 매주 수요일 기준으로 발표됩니다.</p></section>`;
}

function assets(day) {
  const lv = MM.lat && MM.lat.date === day.date ? MM.lat.last : null;
  let g = "", i = 0;
  const closed = day.assets.some(a => a.d1 == null);
  return `<section><h2>주요 자산</h2><table>
    <thead><tr><th scope="col">자산</th>${lv ? '<th scope="col">종가</th>' : ""}<th scope="col">1D</th><th scope="col">1W</th><th scope="col">1M</th><th scope="col" class="wide">1Y</th><th scope="col" class="wide"></th><th scope="col">σ</th></tr></thead><tbody>${
    day.assets.map(a => {
      const head = a.g !== g ? `<tr class="grp"><th scope="rowgroup" colspan="8">${esc(a.g)}</th></tr>` : "";
      if (head) { g = a.g; i = 0; }
      return `${head}<tr class="${i++ % 2 ? "" : "b"}"><th scope="row">${esc(a.n)}</th>${lv ? `<td>${level(a.id, lv[a.id])}</td>` : ""}
        ${a.d1 == null ? '<td class="mute">휴장</td>' : cell(a.d1, a.u)}${cell(a.w1, a.u)}${cell(a.m1, a.u)}${cell(a.y1, a.u, "wide")}
        <td class="viz wide">${bar(a.z, 3, [-2, 2])}</td><td class="${a.z != null && +Math.abs(a.z).toFixed(1) >= 2 ? "big" : ""}">${a.z == null ? "–" : sg(+a.z.toFixed(1), Math.abs(a.z).toFixed(1))}</td></tr>`;
    }).join("")}</tbody></table>
    <p class="foot">σ는 하루 변동이 평소(직전 60거래일)보다 얼마나 컸는지를 나타냅니다. ±2σ를 넘으면 이례적인 움직임입니다<span class="wide">(막대의 옅은 눈금)</span>. 금리의 변화는 bp, Fear &amp; Greed는 포인트입니다.${closed ? " 휴장은 그날 해당 시장이 열리지 않았다는 뜻입니다." : ""}</p></section>`;
}

const regimes = day => `<section><h2>20일 상관관계</h2><table><thead><tr><th scope="col">조합</th><th scope="col">현재</th><th scope="col">1주 전</th><th scope="col">1개월 전</th></tr></thead><tbody>${
  day.regimes.map((r, i) => `<tr class="${i % 2 ? "" : "b"}"><th scope="row">${esc(r.n)}</th>${
    r.v.map(v => `<td>${v == null ? "–" : sg(v, Math.abs(v).toFixed(2))}</td>`).join("")}</tr>`).join("")}</tbody></table>
    <p class="foot">+1에 가까울수록 같은 방향, −1에 가까울수록 반대 방향으로 움직였다는 뜻입니다. S&amp;P 500과 금리의 상관이 플러스면 주가가 내릴 때 채권 가격이 올라 방어 역할을 했다는 의미입니다.</p></section>`;

async function showDay(d) {
  const i = MM.idx.findIndex(x => x.d === d);
  if (i < 0) return message("이 날짜의 브리프가 없습니다", `미국장이 휴장했거나 기록 범위를 벗어난 날짜입니다(${esc(d)}).`, "#/archive", "지난 기록 보기");
  if (!MM.days[d]) await load(`data/days/${d.slice(0, 7)}.js`);
  const day = MM.days[d], lead = day.head || day.lines[0], rest = day.head ? day.lines : day.lines.slice(1), prev = MM.idx[i + 1], next = MM.idx[i - 1];
  const step = (x, p) => `<a class="step" ${x ? `href="#/${x.d}" aria-label="${p ? "이전" : "다음"} 거래일, ${long(x.d)}"` : 'aria-disabled="true"'}>${arrow(p)}</a>`;
  const old = i === 0 && Date.now() - new Date(d + "T21:00:00Z") > 5 * 864e5;
  const at = i === 0 && MM.lat && MM.lat.date === d && MM.lat.at ? new Date(MM.lat.at + "+09:00") : null, live = MM.idx.filter(x => x.live).at(-1);
  const note = MM.nts.filter(n => n.d === d);
  main.innerHTML = `<div class="session">${step(prev, 1)}${step(next, 0)}<span><time datetime="${d}">${long(d)}</time> 미국장 마감 기준${at ? `<span class="at">${at.toLocaleString("ko-KR", { timeZone: "Asia/Seoul", month: "long", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false })} 업데이트</span>` : ""}</span></div>
    ${old ? '<p class="foot">아직 이후 거래일 데이터가 올라오지 않았습니다.</p>' : ""}
    <h1>${esc(lead[0])}</h1><p class="lead">${minus(lead[1])}</p>
    ${rest.length ? `<ul class="takeaways">${rest.map(([b, t]) => `<li><b>${minus(b)}</b>${[].concat(t).map(x => `<span>${minus(x)}</span>`).join("")}</li>`).join("")}</ul>` : ""}
    ${note.map(n => `<div class="ownnote"><h2>${esc(n.t || "내 노트")}</h2><div class="md">${n.html}</div></div>`).join("")}
    ${day.pairs ? `<div class="cols top2"><div>${sectorMap()}</div><div>${sectors(day)}</div></div>` : ""}
    <div class="cols"><div>${pairs(day)}${liquidity(day)}${regimes(day)}</div><div>${assets(day)}</div></div>
    ${live && d >= live.d ? "" : '<p class="foot">이 날의 브리프는 사이트를 만들기 전 기록으로, 그 날짜까지의 가격 데이터만 사용해 같은 기준으로 소급 작성했습니다.</p>'}`;
  mapDay = day; drawMap(); if (document.fonts) document.fonts.ready.then(drawMap);
  document.title = `${lead[0]}, ${dt(d, { day: "numeric", month: "long", year: "numeric" })} | Daily Market Monitor`;
}

/* ------------------------------------------------------------ archive */
let q = "", mon = "";
function showArchive() {
  const months = [...new Set(MM.idx.map(x => x.d.slice(0, 7)))], live = MM.idx.filter(x => x.live).at(-1);
  main.innerHTML = `<div class="page"><h1>지난 기록</h1><p>${live ? `${long(live.d)}부터 매일 아침 자동으로 작성됩니다. 그 이전은` : "사이트를 만들기 전 기록은"} 과거 가격 데이터로 같은 기준에 따라 소급 작성했습니다.</p>
    <div class="filters"><label>섹터, 제목, 날짜로 찾기<input id="q" type="search" placeholder="예: 에너지 유출, 급락, 2026-11" value="${esc(q)}"></label>
    <label>월<select id="mon"><option value="">전체 기간</option>${months.map(m => `<option value="${m}" ${m === mon ? "selected" : ""}>${dt(m + "-01", { month: "long", year: "numeric" })}</option>`).join("")}</select></label></div>
    <p class="count" id="count" role="status"></p>
    <table class="arch"><thead><tr><th scope="col">거래일</th><th scope="col">요약</th><th scope="col" class="n">S&amp;P 500</th><th scope="col" class="n">Fear &amp; Greed</th><th scope="col">ETF 유입 (1개월)</th><th scope="col">ETF 유출 (1개월)</th></tr></thead><tbody id="rows"></tbody></table></div>`;
  const noted = new Set(MM.nts.map(n => n.d)), names = a => a.map(t => SEC[t] || t).join(", ");
  const draw = () => {
    const w = q.trim().toLowerCase().split(/\s+/).filter(Boolean), dir = w.find(k => k === "유입" || k === "유출");
    const text = x => {                                            // "에너지 유출" looks only at sectors with an outflow
      const s = dir ? (dir === "유입" ? x.i : x.o) : [...x.i, ...x.o];
      return [x.d, long(x.d), dir ? (s.length ? dir : "") : [x.h, ...x.t].join(" "), ...s, names(s), noted.has(x.d) ? "노트" : ""].join(" ").toLowerCase();
    };
    const hit = MM.idx.filter(x => (!mon || x.d.startsWith(mon)) && (t => w.every(k => t.includes(k)))(text(x)));
    $("#count").textContent = hit.length ? `${hit.length}거래일` : "맞는 거래일이 없습니다. 섹터 이름으로 찾거나 월 선택을 해제해 보세요.";
    $("#rows").innerHTML = hit.map((x, i) => `<tr class="${i % 2 ? "" : "b"}"><td class="date">${dt(x.d, { weekday: "short", day: "numeric", month: "numeric", year: "2-digit" })}</td>
      <td class="head"><a href="#/${x.d}">${esc(x.h)}</a>${x.t.length ? `<span>, ${minus(x.t.join(", "))}</span>` : ""}${noted.has(x.d) ? " <b>(노트)</b>" : ""}</td>
      <td class="n ${cls(x.spx, "%")}">${chg(x.spx, "%")}</td><td class="n fg">${x.fg ?? "–"}</td>
      <td class="fl" data-l="ETF 유입">${names(x.i)}</td><td class="fl" data-l="ETF 유출">${names(x.o)}</td></tr>`).join("");
  };
  $("#q").oninput = e => { q = e.target.value; draw(); };
  $("#mon").onchange = e => { mon = e.target.value; draw(); };
  draw();
  document.title = "지난 기록 | Daily Market Monitor";
}

/* ------------------------------------------------------------ notes */
function repo() {                                                  // https://user.github.io/repo/ → user/repo
  const u = location.hostname.match(/^(.+)\.github\.io$/);
  return u && `${u[1]}/${location.pathname.split("/")[1] || location.hostname}`;
}
function showNotes() {
  let mine = false;
  try { if (new URLSearchParams(location.search).has("write")) localStorage.setItem("mm-write", "1"); mine = localStorage.getItem("mm-write") === "1"; } catch {}
  const d = MM.idx[0] ? MM.idx[0].d : new Date().toISOString().slice(0, 10), has = new Set(MM.idx.map(x => x.d));
  main.innerHTML = `<div class="page"><h1>노트</h1><p>직접 쓴 시장 코멘트입니다.</p>
    ${mine && repo() ? `<a class="write" href="https://github.com/${repo()}/new/main/notes?filename=${d}.md">${long(d)} 노트 쓰기</a>` : ""}
    ${MM.nts.length ? MM.nts.map(n => `<article class="note"><time datetime="${n.d}">${has.has(n.d) ? `<a href="#/${n.d}">${long(n.d)}</a>` : long(n.d)}</time>${n.t ? `<h2>${esc(n.t)}</h2>` : ""}<div class="md">${n.html}</div></article>`).join("")
      : '<p style="margin-top:26px">아직 작성한 노트가 없습니다.</p>'}</div>`;
  document.title = "노트 | Daily Market Monitor";
}

const message = (h, t, href, a) => { main.innerHTML = `<div class="page"><h1>${h}</h1><p>${t} <a href="${href}">${a}</a></p></div>`; };

/* ------------------------------------------------------------ routing */
let first = true;
async function route() {
  const p = location.hash.replace(/^#\/?/, "");
  if (p === "main") return;
  const tab = p === "archive" || p === "notes" ? p : p && MM.idx[0] && p !== MM.idx[0].d ? "archive" : "today";
  document.querySelectorAll("[data-nav]").forEach(a => a.dataset.nav === tab ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  try {
    if (p === "archive") showArchive(); else if (p === "notes") showNotes();
    else if (!MM.idx.length) message("아직 기록이 없습니다", "다음 자동 업데이트 후 첫 브리프가 올라옵니다.", "#/notes", "노트 보기");
    else await showDay(p || MM.idx[0].d);
  } catch (e) { message("데이터를 불러오지 못했습니다", "인터넷 연결을 확인한 뒤 새로고침해 주세요.", "#/archive", "지난 기록 보기"); }
  if (!first) { scrollTo(0, 0); main.focus({ preventScroll: true }); }
  first = false;
}
addEventListener("hashchange", route);
addEventListener("keydown", e => {                                 // ← / → step through sessions
  if (e.target.matches("input, select") || e.altKey || e.ctrlKey || e.metaKey) return;
  const a = document.querySelectorAll(".step")[e.key === "ArrowLeft" ? 0 : e.key === "ArrowRight" ? 1 : 9];
  if (a && a.hasAttribute("href")) location.hash = a.getAttribute("href");
});
Promise.allSettled(["index", "latest", "notes"].map(f => load(`data/${f}.js`))).then(() => {
  $("#foot").textContent = "데이터: Yahoo Finance, 미 재무부, State Street, 연방준비제도(FRED), CNN Fear & Greed. 참고용이며 투자 권유가 아닙니다.";
  route();
});
