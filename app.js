/* Static viewer. Data files call MM.index / MM.latest / MM.notes / MM.hist / MM.month, so no server or build step is needed. */
const MM = { idx: [], lat: null, nts: [], days: {}, his: null, k: null, f: null, kr: x => (MM.k = x), kd: {}, krm: x => x.forEach(d => (MM.kd[d.d] = d)), flow: x => (MM.f = x),
  hist: x => (MM.his = x), index: x => (MM.idx = x), latest: x => (MM.lat = x), notes: x => (MM.nts = x), month: x => x.forEach(d => (MM.days[d.date] = d)) };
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

const how = (...t) => `<details class="how"><summary>읽는 법</summary>${t.map(x => `<p>${x}</p>`).join("")}</details>`;

/* ------------------------------------------------------------ charts: lines from data/history.js, up to the session shown */
function past(k, d, n = 252) {
  const H = MM.his; if (!H || !H[k]) return null;
  let e = H.d.indexOf(d); if (e < 0) return null;
  const b = Math.max(0, e - n + 1); return { d: H.d.slice(b, e + 1), v: H[k].slice(b, e + 1), st: H.st.slice(b, e + 1), rg: (H.rs || []).slice(b, e + 1).map(v => v == null ? 0 : v > 0 ? 1 : v < 0 ? 4 : 5), sc: (H.rg || []).slice(b, e + 1) };
}
function spark(k, d) {
  const s = past(k, d); if (!s) return "";
  const v = s.v.map((y, i) => [i, y]).filter(p => p[1] != null), y = v.map(p => p[1]), lo = Math.min(...y), hi = Math.max(...y), n = s.v.length - 1;
  const P = v.map(([i, y]) => `${(i / n * 116 + 2).toFixed(1)} ${(25 - (y - lo) / (hi - lo || 1) * 22).toFixed(1)}`);
  const [ex, ey] = P.at(-1).split(" ");
  return `<svg class="spark" width="124" height="28" viewBox="0 0 124 28" aria-hidden="true"><path d="M${P.join("L")}"/><circle cx="${ex}" cy="${ey}" r="3"/></svg>`;
}
const charts = {};                                                  // element id → drawing function, called again on resize
function lineChart(id, d, o) {
  const draw = () => {
    const box = $("#" + id), s = past(o.k, d);
    if (!box) return;
    if (!s) { box.innerHTML = '<p class="foot">그래프 데이터를 불러오지 못했습니다.</p>'; return; }
    const W = Math.round(box.clientWidth), H = o.h, strip = o.strip ? 16 : 0, m = { l: 2, r: o.dom ? 36 : 8, t: 8, b: 22 + strip };
    const y = s.v.filter(v => v != null), pad = (Math.max(...y) - Math.min(...y)) * .08, [lo, hi] = o.dom || [Math.min(...y) - pad, Math.max(...y) + pad];
    const n = s.v.length - 1, B = H - m.b, X = i => m.l + i / n * (W - m.l - m.r), Y = v => m.t + (hi - v) / (hi - lo) * (B - m.t);
    const band = (a, b, c) => `<rect class="${c}" x="${m.l}" y="${Y(b)}" width="${W - m.l - m.r}" height="${Y(a) - Y(b)}"/>`;
    let path = "", pen = 0; s.v.forEach((v, i) => { if (v == null) { pen = 0; return; } path += `${pen ? "L" : "M"}${X(i).toFixed(1)} ${Y(v).toFixed(1)}`; pen = 1; });
    const every = W > 620 ? 1 : W > 380 ? 2 : 3; let mon = ""; s.d.forEach((t, i) => {
      if (!i || t.slice(0, 7) === s.d[i - 1].slice(0, 7)) return;
      const mm = +t.slice(5, 7), x = X(i); if ((mm - 1) % every || x > W - m.r - 22) return;
      mon += `<text x="${x}" y="${H - 5}">${mm === 1 ? "’" + t.slice(2, 4) + "년 " : ""}${mm}월</text>`; });
    let st = ""; if (strip) for (let i = 0, b = 0, Z = s[o.strip]; i <= n; i++) if (i === n || Z[i + 1] !== Z[b]) {
      st += `<rect class="z${Z[b]}" x="${X(b)}" y="${B + 6}" width="${Math.max(1, X(Math.min(i + 1, n)) - X(b))}" height="${strip - 6}"/>`; b = i + 1; }
    const last = s.v.findLastIndex(v => v != null);
    box.innerHTML = `<svg width="${W}" height="${H}" role="img" aria-label="${o.label}">
      ${o.dom ? band(o.cut || .2, hi, "good") + band(lo, -(o.cut || .2), "bad") + `<path class="ax" d="M${m.l} ${Y(0)}H${W - m.r}"/>` + (o.ticks || [.5, 0, -.5]).map(v => `<text class="yl" x="${W - m.r + 5}" y="${Y(v) + 4}">${v ? sg(v, Math.abs(v)) : "0"}</text>`).join("") : ""}
      ${st}<path class="ln" d="${path}"/><circle class="end" cx="${X(last)}" cy="${Y(s.v[last])}" r="4.5"/>${mon}<path class="cross" d=""/></svg><div class="tip" hidden></div>`;
    const tip = box.querySelector(".tip"), cr = box.querySelector(".cross");
    box.onpointermove = box.onpointerdown = e => {
      const i = Math.max(0, Math.min(n, Math.round((e.clientX - box.getBoundingClientRect().left - m.l) / (W - m.l - m.r) * n)));
      if (s.v[i] == null) return;
      cr.setAttribute("d", `M${X(i)} ${m.t}V${B}`); tip.hidden = false; tip.innerHTML = `${dt(s.d[i], { year: "numeric", month: "long", day: "numeric" })}<br><b>${o.tip(s, i)}</b>`;
      tip.style.left = Math.max(0, Math.min(W - tip.offsetWidth, X(i) - tip.offsetWidth / 2)) + "px"; tip.style.top = "0px";
    };
    box.onpointerleave = () => { tip.hidden = true; cr.setAttribute("d", ""); };
  };
  charts[id] = draw;
  return `<div class="chart" id="${id}" style="min-height:${o.h}px"></div>`;
}
const redraw = () => Object.values(charts).forEach(f => f());
addEventListener("resize", () => { clearTimeout(redraw.t); redraw.t = setTimeout(redraw, 120); });

/* ------------------------------------------------------------ market regime (slope of the QQQ 60-day EMA) */
function regime(day) {
  const G = day.regime; if (!G || G.g20 == null) return "";
  const N = { 1: ["상승추세", "s1"], 0: ["횡보장", "s0"], "-1": ["하락추세", "s4"] }, pt = v => v ? sg(v, Math.abs(v)) : "0", slope = v => sg(v, Math.abs(v).toFixed(2) + "%");
  const row = (i, n, now, t) => `<tr class="${i % 2 ? "" : "b"}"><th scope="row">${n}</th><td class="key">${now}</td><td class="txt mute">${t}</td></tr>`;
  const s = past("ndx", day.date), Z = { 1: "상승추세", 5: "횡보장", 4: "하락추세" }, top = s ? Math.max(.25, ...s.sc.map(v => Math.abs(v || 0))) * 1.12 : .3;
  const leg = f => `<p class="key4">${[["c1", "상승"], ["c5", "횡보"], ["c4", "하락"]].map(([c, n], i) => `<span><i style="background:var(--${c})"></i>${f(n, i)}</span>`).join("")}</p>`;
  return `<section><h2>NASDAQ Regime</h2>
    <p class="verdict"><span class="badge ${N[G.st][1]}">${N[G.st][0]}${G.hint === 4 ? " 초기" : ""}</span>${G.days}거래일째${G.prev == null ? "" : `, 직전은 ${N[G.prev][0]}`}. ${G.hint ? `<b>${["", "상승 전환 조짐이 있습니다.", "하락 전환 조짐이 있습니다.", "하락세가 둔해지고 있습니다.", "20일선은 오르지만 60일선은 아직 확인 전입니다."][G.hint]}</b> ` : ""}<span class="mute">${{
      1: G.hint === 4 ? "20일선이 다시 내려가면 횡보장" : "60일선 기울기가 +0.05% 아래로 내려오면 횡보장", 0: "60일선 기울기가 +0.10%를 넘거나 20일선 기울기가 +0.25%를 넘으면 상승추세, 60일선이 −0.10% 아래면 하락추세", "-1": "60일선 기울기가 0 위로 올라오면 횡보장" }[G.st]}</span></p>
    <div class="cols"><div><h3>QQQ &amp; Regime, Past Year${s ? ` <span class="mute">${pct(s.v[s.v.length - 1] / s.v[0] - 1)}</span>` : ""}</h3>${lineChart("c-ndx", day.date, { k: "ndx", h: 230, strip: "rg", label: "최근 1년 QQQ 흐름과 국면", tip: (s, i) => `${pct(s.v[i] / s.v[0] - 1)}${s.sc[i] == null ? "" : `, ${Z[s.rg[i]]}`}` })}
      ${leg(n => ({ 상승: "상승추세", 횡보: "횡보장", 하락: "하락추세" })[n])}</div>
    <div><h3>60-Day EMA Slope <span class="mute">하루 변화율, %</span></h3>${lineChart("c-slope", day.date, { k: "rg", h: 190, dom: [-top, top], cut: .1, ticks: [.1, 0, -.1], label: "최근 1년 60일선 기울기", tip: (s, i) => `하루 ${slope(s.v[i])}, ${Z[s.rg[i]]}` })}
      <h3 class="odds">Dips That Kept Falling <span class="mute">눌림목 뒤 20거래일 안에 7% 넘게 더 빠진 비율</span></h3><table class="sec knife"><tbody>${[1, 0, -1].map((k, i) => `<tr class="${k === G.st ? "b now" : ""}"><th scope="row">${N[k][0]}</th><td class="kb"><i style="width:${G.knife[i][0] * 1.6}%;background:var(--${["c1", "c5", "c4"][i]})"></i></td><td class="key">${G.knife[i][0]}%</td><td class="mute wide">${G.knife[i][1]}번 중</td></tr>`).join("")}</tbody></table></div></div>
    <h3 class="odds">Details <span class="mute">20일선만 판단에 쓰고 나머지는 참고입니다</span></h3><table class="sec ref"><tbody>
      ${row(0, "20일선 기울기", `${slope(G.g20)}`, "+0.25% 넘으면 상승 초기")}${G.y3 == null ? "" : row(1, "10Y 금리, 3개월", `${sg(G.y3, Math.round(Math.abs(G.y3) * 100))}bp`, G.y3 < 0 ? "내리는 중. 저점을 덜 깨던 환경" : "오르는 중. 저점을 더 깨던 환경")}${row(2, "가격 / 60일선", pct(G.px), G.px > 0 ? "60일선보다 위" : "60일선보다 아래")}
      ${G.fgv == null ? "" : row(3, "공포탐욕", G.fgv.toFixed(1), "50 초과 탐욕, 20 미만 공포")}${G.vxv == null ? "" : row(4, "VIX", G.vxv.toFixed(2), "13 미만 안정, 22 초과 불안")}
      ${row(5, "매매일지 점수", pt(G.sum), `이평선 ${pt(G.ma)}, 공포탐욕 ${pt(G.fg)}, VIX ${pt(G.vx)}`)}</tbody></table>
    ${how("QQQ 60일 지수이동평균의 기울기(최근 3거래일, 하루 평균)로 판단합니다. +0.10%를 넘으면 상승추세로 들어가 +0.05% 아래에서 끝나고, −0.10% 아래면 하락추세로 들어가 0 위로 올라와야 끝납니다. 횡보장에서 20일선이 하루 0.25% 넘게 오르면 60일선을 기다리지 않고 상승추세 초기로 봅니다. 절반쯤 왔을 때 전환 조짐을 먼저 표시합니다.",
      "하락추세에서는 떨어지는 칼날을 피하고, 횡보장에서는 눌림목을 찾고, 상승추세에서는 따라가기 위한 구분입니다. 2001년 이후 하락추세가 끝났다고 표시한 뒤 60거래일 안에 저점을 2% 넘게 다시 깬 경우는 19%였습니다. 그 전 3개월 동안 10년물 금리가 내렸으면 12%, 올랐으면 32%였습니다.",
      "눌림목은 종가가 20일 평균보다 표준편차 1배 넘게 내려온 첫날입니다. 하락추세의 눌림목은 깊게 빠지는 경우가 많다는 뜻이지, 모두 손실로 끝났다는 뜻은 아닙니다. 횡보장 눌림목의 평균 수익은 0%에 가까웠습니다. 과거 기록이며 앞으로의 확률이 아닙니다.")}</section>`;
}

/* ------------------------------------------------------------ the big flow */
function flow(day) {
  const R = day.risk; if (!R) return "";
  const say = { 1: "주식, 반도체, 회사채처럼 위험한 자산이 1개월과 3개월 모두 앞서고 있습니다.", 2: "3개월로 보면 안전자산이 앞섰지만, 최근 1개월은 위험자산으로 돈이 돌아오고 있습니다.",
    3: "3개월로 보면 위험자산이 앞섰지만, 최근 1개월은 안전자산으로 돌아서고 있습니다.", 4: "국채, 금, 방어주처럼 안전한 자산이 1개월과 3개월 모두 앞서고 있습니다." };
  return `<section><h2>Big Flow: Risk-On or Risk-Off</h2>
    <p class="verdict"><span class="badge s${R.st}">위험선호 ${TREND[R.st]}</span>${say[R.st]}${R.nx ? ` <span class="mute">${to(R.nx)} 바뀌는 중 (${R.run}/5일)</span>` : ""}</p>
    <div class="cols"><div><h3>Risk Appetite, Past Year</h3>${lineChart("c-risk", day.date, { k: "risk", h: 230, strip: "st", label: "최근 1년 위험선호 흐름. 올라가면 위험자산이 앞선 기간입니다.", tip: (s, i) => s.st[i] ? "위험선호 " + TREND[s.st[i]] : "" })}
      <p class="key4">${[1, 2, 3, 4].map(k => `<span><i class="s${k}"></i>${TREND[k]}</span>`).join("")}</p></div>
    <div><h3>Risk Gauges</h3><table class="sec"><thead><tr><th scope="col">앞 / 뒤</th><th scope="col" class="sp">1년</th><th scope="col">1M</th><th scope="col">3M</th><th scope="col" class="st">상태</th></tr></thead><tbody>${
      R.parts.map((x, i) => `<tr class="${i % 2 ? "" : "b"}"><th scope="row">${esc(x.n)}</th><td class="sp">${spark(x.id, day.date)}</td>${cell(x.m1, "%", "key")}${plain(x.m3)}${state(x)}</tr>`).join("")}</tbody></table>
      <p class="foot">플러스면 앞에 적힌 위험자산이 더 올랐다는 뜻입니다.</p></div></div>
    ${how("네 비율을 변동성이 같아지도록 맞춘 뒤 평균한 선입니다. 선이 올라가면 위험자산이, 내려가면 안전자산이 앞선 기간입니다. 선 아래 색띠는 그날의 상태입니다.",
      "2004~2014년과 2015~2026년 두 기간 모두에서 상승장과 하락장을 구분한 비율만 남겼습니다. 소형주, 동일가중, 유럽, 일본, 구리/금은 기간에 따라 결과가 달라져 뺐습니다. 지금 상태를 설명하는 지표이며 앞으로의 수익을 예측하지는 않습니다.")}</section>`;
}

/* ------------------------------------------------------------ what protects when stocks fall */
function hedge(day) {
  const R = day.risk; if (!R || !R.hedge) return "";
  const N = { bond: ["Bonds", "주가가 내릴 때 금리도 내려 채권 가격이 오르면 플러스"], usd: ["Dollar", "주가가 내릴 때 달러가 오르면 플러스"], gld: ["Gold", "주가가 내릴 때 금이 오르면 플러스"] };
  const S = { 1: ["막아줌", "s1"], 0: ["중립", "s0"], "-1": ["같이 빠짐", "s4"] }, f = v => v == null ? "–" : sg(v, Math.abs(v).toFixed(2));
  return `<section><h2>Hedges When Stocks Fall</h2><div class="three">${Object.keys(N).map(k => {
    const s = past(k, day.date), x = R.hedge[k], ago = n => s && s.v.length > n ? s.v.at(-1 - n) : null;
    return `<div><h3>${N[k][0]} <span class="badge ${S[x.st][1]}">${S[x.st][0]}</span></h3>${lineChart("c-" + k, day.date, { k, h: 170, dom: [-.85, .85], label: `${N[k][0]}의 최근 1년 방어력`, tip: (s, i) => f(s.v[i]) })}
      <p class="then"><span>지금 <b>${f(x.v)}</b></span><span>3개월 전 ${f(ago(63))}</span><span>1년 전 ${f(ago(251))}</span></p><p class="foot">${N[k][1]}</p></div>`; }).join("")}</div>
    ${how("S&amp;P 500과 최근 60거래일 동안 얼마나 반대로 움직였는지를 나타내는 상관계수입니다. +0.2 이상(초록)이면 막아줌, −0.2 이하(빨강)면 같이 빠짐으로 봅니다.",
      "2004~2014년, 2015~2021년, 2022~2026년 세 기간 모두에서, 초록일 때가 빨강일 때보다 이후 20거래일의 주가 하락일 성과가 좋았습니다. 다만 채권은 2022년 이후 초록일 때도 하락일 평균 수익이 플러스가 아니었습니다.")}</section>`;
}

/* ------------------------------------------------------------ theme money */
let allThemes = false;
function themes(day) {
  const T = day.themes || [], TOP = 8;
  if (!T.length) return "";
  const sigCell = t => t.day ? `<span class="badge sig">${t.day === 1 ? "첫날" : t.day + "일째"}</span>${t.hot ? '<span class="badge s4 hot">과열</span>' : ""}` : "";
  return `<section class="themes${allThemes ? " all" : ""}"><h2>Theme Money</h2><table class="sec">
    <thead><tr><th scope="col">테마</th><th scope="col">몰림</th><th scope="col" class="wide"></th><th scope="col">1D</th><th scope="col" class="wide">1W</th><th scope="col">1M</th><th scope="col">종목</th><th scope="col" class="st">신호</th><th scope="col" class="st wide">흐름</th><th scope="col" class="st wide">돈이 몰린 종목</th></tr></thead><tbody>${
    T.map((t, i) => `<tr class="${i % 2 ? "" : "b"}${i >= TOP && !t.day ? " more" : ""}"><th scope="row">${esc(t.n)}${t.day ? `<span class="lead1">${t.top.join(", ")}</span>` : ""}</th>
      <td class="${t.day ? "key" : ""}">${t.x.toFixed(1)}배</td><td class="viz wide"><span class="mbar" aria-hidden="true"><i class="${t.day ? "on" : ""}" style="width:${Math.min(t.x / 5, 1) * 100}%"></i><u></u></span></td>
      ${cell(t.d1, "%")}${plain(t.w1).replace("<td", '<td class="wide"')}${plain(t.m1)}<td>${t.k}/${t.of}</td><td class="st">${sigCell(t)}</td>
      <td class="st wide">${t.st ? `<span class="badge s${t.st}">${TREND[t.st]}</span>` : ""}</td><td class="st wide mute">${t.top.join(", ")}</td></tr>`).join("")}</tbody></table>
    ${T.some((t, i) => i >= TOP && !t.day) ? `<button class="morebtn" type="button">${allThemes ? "접기" : `전체 ${T.length}개 테마 보기`}</button>` : ""}
    ${how("몰림은 종목별 거래대금을 직전 20일 중간값과 비교해 평균한 뒤, 그날 시장 전체의 증감을 뺀 배수입니다. 1.0배가 평소 수준이고, 막대의 세로선이 신호 기준인 1.5배입니다. 종목은 평소보다 거래대금이 늘면서 SPY보다 오른 종목 수입니다.",
      "1.5배 이상 몰리고, SPY보다 1%p 넘게 오르고, 절반 이상의 종목이 동참하면 신호가 켜집니다. 며칠째인지는 최근 5거래일 중 신호가 켜진 날 수입니다. 과열은 5일 상승폭이 평소 변동의 3배를 넘은 상태입니다. 1D, 1W, 1M은 SPY 대비입니다.")}</section>`;
}
document.addEventListener("click", e => {
  if (!e.target.matches(".morebtn")) return;
  allThemes = !allThemes;
  e.target.closest(".themes").classList.toggle("all", allThemes);
  e.target.textContent = allThemes ? "접기" : `전체 ${e.target.closest(".themes").querySelectorAll("tbody tr").length}개 테마 보기`;
});

/* ------------------------------------------------------------ one session */
function sectors(day) {
  const etc = day.funds || [], max = Math.max(1, ...day.sectors.map(s => Math.abs(s.f1m || 0)));
  return `<section><h2>Sector Trends &amp; ETF Flows</h2><table class="sec">
    <thead><tr><th scope="col">섹터</th><th scope="col" class="wide">1D</th><th scope="col">1W</th><th scope="col">1M</th><th scope="col">3M</th><th scope="col" class="st">상태</th><th scope="col" class="wide">자금 1W</th><th scope="col">자금<span class="wide"> 1M (억 달러)</span></th><th scope="col" class="wide"></th></tr></thead><tbody>${
    day.sectors.map((s, i) => `<tr class="${i % 2 ? "" : "b"}"><th scope="row">${esc(s.n)} <span class="mute wide">${s.t}</span></th>
      ${plain(s.d1).replace("<td", '<td class="wide"')}${plain(s.w1)}${cell(s.m1, "%", "key")}${plain(s.m3)}${state(s)}${money(s.f1w).replace('class="', 'class="wide ')}${money(s.f1m, "key")}<td class="viz wide">${bar(s.f1m, max)}</td></tr>`).join("")}${
    etc.length ? `<tr class="grp"><th scope="rowgroup" colspan="9">Other ETFs</th></tr>` + etc.map((s, i) => `<tr class="${i % 2 ? "" : "b"}"><th scope="row">${esc(s.n)} <span class="mute">${s.t}</span></th>
      <td class="wide"></td><td></td><td></td><td></td><td></td>${money(s.f1w).replace('class="', 'class="wide ')}${money(s.f1m, "key")}<td class="wide"></td></tr>`).join("") : ""}</tbody></table>
    ${how("1W, 1M, 3M은 SPY 대비 수익률이고 1D는 섹터 자체 수익률입니다. 강세는 1M과 3M 모두 앞섬, 회복은 3M은 뒤처졌지만 1M은 앞섬, 둔화는 그 반대, 약세는 둘 다 뒤처진 상태입니다. 5거래일 연속 확인된 뒤에만 상태가 바뀝니다.",
      `자금은 순유입(억 달러)으로, State Street ETF의 발행 주식 수 변화에 순자산가치를 곱해 계산했습니다${day.fdate ? ` (${dt(day.fdate, { month: "long", day: "numeric" })}까지)` : ""}. 분기 말에는 리밸런싱으로 왜곡될 수 있습니다.`)}</section>`;
}

function liquidity(day) {
  if (!(day.liq || []).length) return "";
  const f = v => { const x = Math.round(v * 10); return x === 0 ? "0" : sg(x, Math.abs(x).toLocaleString("en-US")); };        // $bn → 억 달러
  return `<section><h2>Fed Liquidity</h2><table>
    <thead><tr><th scope="col">억 달러</th><th scope="col">잔액</th><th scope="col">1W</th><th scope="col">1M</th><th scope="col">3M</th><th scope="col" class="wide">기준일</th></tr></thead><tbody>${
    day.liq.map((x, i) => { const k = x.m1 * x.good; return `<tr class="${i % 2 ? "" : "b"}"><th scope="row">${esc(x.n)}</th><td>${Math.round(x.v * 10).toLocaleString("en-US")}</td>
      <td>${x.w1 == null ? "–" : f(x.w1)}</td><td class="key ${x.m1 == null || Math.abs(k) < .5 ? "" : k > 0 ? "up" : "down"}">${x.m1 == null ? "–" : f(x.m1)}</td><td>${x.m3 == null ? "–" : f(x.m3)}</td>
      <td class="mute wide">${dt(x.d, { month: "numeric", day: "numeric" })}</td></tr>`; }).join("")}</tbody></table>
    ${how("순유동성은 연준 자산에서 재무부 계좌와 역레포를 뺀 값입니다. 초록색은 위험자산에 우호적인 방향입니다. 연준 자산과 재무부 계좌는 매주 수요일 기준으로 발표됩니다.")}</section>`;
}

function assetTable(rows, lv) {
  let g = "", i = 0; return `<table>
    <thead><tr><th scope="col">Asset</th>${lv ? '<th scope="col">Last</th>' : ""}<th scope="col">1D</th><th scope="col">1W</th><th scope="col">1M</th><th scope="col" class="wide">1Y</th><th scope="col">σ</th></tr></thead><tbody>${
    rows.map(a => {
      const head = a.g !== g ? `<tr class="grp"><th scope="rowgroup" colspan="7">${esc(a.g)}</th></tr>` : "";
      if (head) { g = a.g; i = 0; }
      return `${head}<tr class="${i++ % 2 ? "" : "b"}"><th scope="row">${esc(a.n)}</th>${lv ? `<td>${level(a.id, lv[a.id])}</td>` : ""}
        ${a.d1 == null ? '<td class="mute">Closed</td>' : cell(a.d1, a.u)}${cell(a.w1, a.u)}${cell(a.m1, a.u)}${cell(a.y1, a.u, "wide")}
        <td class="${a.z != null && +Math.abs(a.z).toFixed(1) >= 2 ? "big" : ""}">${a.z == null ? "–" : sg(+a.z.toFixed(1), Math.abs(a.z).toFixed(1))}</td></tr>`;
    }).join("")}</tbody></table>`;
}
function assets(day) {
  const lv = MM.lat && MM.lat.date === day.date ? MM.lat.last : null, closed = day.assets.some(a => a.d1 == null);
  const half = gs => assetTable(day.assets.filter(a => gs.includes(a.g)), lv);
  return `<section class="first"><h2>Main Assets</h2><div class="cols"><div>${half(["Equities", "Commodities"])}</div><div>${half(["US Treasuries", "FX", "Sentiment"])}</div></div>
    ${how(`σ는 하루 변동이 평소(직전 60거래일)보다 얼마나 컸는지를 나타냅니다. ±2σ를 넘으면 이례적인 움직임입니다. 금리의 변화는 bp, Fear &amp; Greed는 포인트입니다.${closed ? " Closed는 그날 해당 시장이 열리지 않았다는 뜻입니다." : ""}`)}</section>`;
}

async function showDay(d) {
  const i = MM.idx.findIndex(x => x.d === d);
  if (i < 0) return message("이 날짜의 브리프가 없습니다", `미국장이 휴장했거나 기록 범위를 벗어난 날짜입니다(${esc(d)}).`, "#/archive", "지난 기록 보기");
  if (!MM.days[d]) await load(`data/days/${d.slice(0, 7)}.js`);
  Object.keys(charts).forEach(k => delete charts[k]);
  const day = MM.days[d], lead = day.head || day.lines[0], rest = day.head ? day.lines : day.lines.slice(1), prev = MM.idx[i + 1], next = MM.idx[i - 1];
  const step = (x, p) => `<a class="step" ${x ? `href="#/${x.d}" aria-label="${p ? "이전" : "다음"} 거래일, ${long(x.d)}"` : 'aria-disabled="true"'}>${arrow(p)}</a>`;
  const old = i === 0 && Date.now() - new Date(d + "T21:00:00Z") > 5 * 864e5;
  const at = i === 0 && MM.lat && MM.lat.date === d && MM.lat.at ? new Date(MM.lat.at + "+09:00") : null, live = MM.idx.filter(x => x.live).at(-1);
  const note = MM.nts.filter(n => n.d === d);
  main.innerHTML = `<div class="session">${step(prev, 1)}${step(next, 0)}<span><time datetime="${d}">${long(d)}</time> 미국장 마감 기준${at ? `<span class="at">${at.toLocaleString("ko-KR", { timeZone: "Asia/Seoul", month: "long", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false })} 업데이트</span>` : ""}</span></div>
    ${old ? '<p class="foot">아직 이후 거래일 데이터가 올라오지 않았습니다.</p>' : ""}
    <h1>${esc(lead[0])}</h1><p class="lead">${minus(lead[1])}</p>
    ${assets(day)}
    ${rest.length ? `<h2 class="sum2">Key Summary</h2><dl class="brief">${rest.map(([b, t]) => `<div><dt>${minus(b)}</dt><dd>${minus([].concat(t).join(". "))}</dd></div>`).join("")}</dl>` : ""}
    ${note.map(n => `<div class="ownnote"><h2>${esc(n.t || "내 노트")}</h2><div class="md">${n.html}</div></div>`).join("")}
    <div class="parts">${regime(day)}${flow(day)}${sectors(day)}${themes(day)}${hedge(day)}${liquidity(day)}</div>
    ${live && d >= live.d ? "" : '<p class="foot">이 날의 브리프는 사이트를 만들기 전 기록으로, 그 날짜까지의 가격 데이터만 사용해 같은 기준으로 소급 작성했습니다.</p>'}`;
  redraw();
  document.title = `${lead[0]}, ${dt(d, { day: "numeric", month: "long", year: "numeric" })} | Daily Market Monitor`;
}

/* ------------------------------------------------------------ archive */
const AR = { us: { q: "", mon: "" }, kr: { q: "", mon: "" } };
async function showArchive(mk) {
  const kr = mk === "kr", st = AR[mk]; if (kr) await krIndex();
  const idx = kr ? MM.k.idx : MM.idx, months = [...new Set(idx.map(x => x.d.slice(0, 7)))];
  const live = kr ? (idx.some(x => x.d >= MM.k.live) ? MM.k.live : null) : (MM.idx.filter(x => x.live).at(-1) || {}).d;
  const noted = new Set(MM.nts.map(n => n.d)), names = a => a.map(t => SEC[t] || t).join(", ");
  const cols = kr ? ["KOSPI", "KOSDAQ", "돈이 몰린 테마", "1개월 강한 테마"] : ["S&amp;P 500", "Fear &amp; Greed", "ETF 유입 (1개월)", "ETF 유출 (1개월)"];
  main.innerHTML = `<div class="page"><h1>지난 기록</h1>
    <nav class="seg" aria-label="시장">${[["us", "미국주식", "#/archive"], ["kr", "국내주식", "#/archive/kr"]].map(([k, n, h]) => `<a href="${h}" ${k === mk ? 'aria-current="page"' : ""}>${n}</a>`).join("")}</nav>
    <p>${live ? `${long(live)}부터 매일 아침 자동으로 작성됩니다. 그 이전은` : "자동 작성을 시작하기 전 기록은"} 과거 가격 데이터로 같은 기준에 따라 소급 작성했습니다.${kr ? " 국내 테마와 종목은 지금 목록을 과거에도 그대로 적용했습니다." : ""}</p>
    <div class="filters"><label>${kr ? "테마, 제목, 날짜로 찾기" : "섹터, 제목, 날짜로 찾기"}<input id="q" type="search" placeholder="${kr ? "예: 사이버보안, 방산, 급락, 2026-11" : "예: 양자컴퓨터, 에너지 유출, 급락, 2026-11"}" value="${esc(st.q)}"></label>
    <label>월<select id="mon"><option value="">전체 기간</option>${months.map(m => `<option value="${m}" ${m === st.mon ? "selected" : ""}>${dt(m + "-01", { month: "long", year: "numeric" })}</option>`).join("")}</select></label></div>
    <p class="count" id="count" role="status"></p>
    <table class="arch ${mk}"><thead><tr><th scope="col">거래일</th><th scope="col">요약</th><th scope="col" class="n">${cols[0]}</th><th scope="col" class="n">${cols[1]}</th><th scope="col">${cols[2]}</th><th scope="col">${cols[3]}</th></tr></thead><tbody id="rows"></tbody></table></div>`;
  const draw = () => {
    const w = st.q.trim().toLowerCase().split(/\s+/).filter(Boolean), dir = kr ? null : w.find(k => k === "유입" || k === "유출");
    const text = x => {                                            // US: "에너지 유출" looks only at sectors with an outflow
      const s = kr ? [...x.f, ...x.s] : dir ? (dir === "유입" ? x.i : x.o) : [...x.i, ...x.o];
      return [x.d, long(x.d), dir ? (s.length ? dir : "") : [x.h, ...x.t].join(" "), ...s, kr ? "" : names(s), noted.has(x.d) ? "노트" : ""].join(" ").toLowerCase();
    };
    const hit = idx.filter(x => (!st.mon || x.d.startsWith(st.mon)) && (t => w.every(k => t.includes(k)))(text(x)));
    $("#count").textContent = hit.length ? `${hit.length}거래일` : `맞는 거래일이 없습니다. ${kr ? "테마" : "섹터"} 이름으로 찾거나 월 선택을 해제해 보세요.`;
    $("#rows").innerHTML = hit.map((x, i) => `<tr class="${i % 2 ? "" : "b"}"><td class="date">${dt(x.d, { weekday: "short", day: "numeric", month: "numeric", year: "2-digit" })}</td>
      <td class="head"><a href="#/${kr ? "kr/" : ""}${x.d}">${esc(x.h)}</a>${x.t.length ? `<span>, ${minus(x.t.join(", "))}</span>` : ""}${!kr && noted.has(x.d) ? " <b>(노트)</b>" : ""}</td>
      ${kr ? `<td class="n ${cls(x.k, "%")}">${chg(x.k, "%")}</td><td class="n ${cls(x.q, "%")}">${chg(x.q, "%")}</td><td class="fl" data-l="몰린 테마">${esc(x.f.join(", "))}</td><td class="fl" data-l="1개월 강세">${esc(x.s.join(", "))}</td>`
        : `<td class="n ${cls(x.spx, "%")}">${chg(x.spx, "%")}</td><td class="n fg">${x.fg ?? "–"}</td><td class="fl" data-l="ETF 유입">${names(x.i)}</td><td class="fl" data-l="ETF 유출">${names(x.o)}</td>`}</tr>`).join("");
  };
  $("#q").oninput = e => { st.q = e.target.value; draw(); };
  $("#mon").onchange = e => { st.mon = e.target.value; draw(); };
  draw();
  document.title = `지난 기록, ${kr ? "국내주식" : "미국주식"} | Daily Market Monitor`;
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

/* ------------------------------------------------------------ Korean market (data/kr.js); investor flows exist only on the owner's PC */
const onPC = location.protocol === "file:" || /^(localhost|127\.0\.0\.1)$/.test(location.hostname);
const KR = { p: 5, open: new Set(), allT: false, allE: false, d: null }, WHO = { f: 0, i: 1, p: 2, n: 3 };   // n: securities firms (ETF market makers)
const won = v => { const x = Math.abs(v), t = x < 10 ? x.toFixed(1) : Math.round(x).toLocaleString("en-US"); return +t === 0 ? "0" : sg(v, t); };   // 억 원
function net(x, d, k, n = KR.p) {                                   // net buying over the n sessions up to d; null when a session is missing
  if (!x) return null;
  const days = Object.keys(x).filter(y => y <= d).sort().slice(-n);
  return days.length < n || days.at(-1) !== d ? null : days.reduce((s, y) => s + x[y][k], 0);
}
const inst = (c, d, k, n) => { const v = MM.f && net(MM.f.s[c], d, WHO[k], n); return v == null ? null : v / 100; };          // ₩mn → 억
const sumOf = (cs, d, k) => { const v = cs.map(c => inst(c, d, k)).filter(x => x != null); return v.length && v.length >= .8 * cs.length ? v.reduce((a, b) => a + b, 0) : null; };
const wcell = (v, c = "") => `<td class="${v == null ? "mute" : Math.abs(v) < .05 ? "" : v > 0 ? "up" : "down"} ${c}">${v == null ? "–" : won(v)}</td>`;
const xbar = (x, on) => `<span class="mbar" aria-hidden="true"><i class="${on ? "on" : ""}" style="width:${Math.min(x / 5, 1) * 100}%"></i><u></u></span>`;
const pick = () => `<span class="pick" role="group" aria-label="수급 기간">${[1, 5, 20].map(n => `<button type="button" data-p="${n}" aria-pressed="${n === KR.p}">${n}일</button>`).join("")}</span>`;

function krFlows(D) {
  if (!onPC) return "";
  if (!MM.f) return `<section><h2>Investor Flows</h2><p class="foot">Market Monitor 폴더의 kiwoom_setup.bat을 한 번 실행하면 외국인, 기관, 개인 수급이 여기에 나옵니다. 이 PC에서만 보입니다.</p></section>`;
  const d = D.d, has = MM.f.m.KOSPI && net(MM.f.m.KOSPI, d, 0, 1) != null, N = MM.k.names;
  const days = Object.keys(MM.f.m.KOSPI || {}).filter(y => y <= d).sort().slice(-20);
  const mini = x => { const v = days.map(y => x[y] ? x[y][0] : 0), m = Math.max(1, ...v.map(Math.abs)); return `<svg class="mini" width="164" height="36" viewBox="0 0 164 36" role="img" aria-label="외국인 최근 ${days.length}거래일 순매수">${
    v.map((y, i) => { const h = Math.max(1, Math.abs(y) / m * 17); return `<rect class="${y >= 0 ? "u" : "n"}" x="${i * 8 + 2}" y="${y >= 0 ? 18 - h : 18}" width="6" height="${h}"/>`; }).join("")}<path d="M0 18H164"/></svg>`; };
  const S = Object.keys(N).map(c => ({ c, f: inst(c, d, "f"), i: inst(c, d, "i"), p: inst(c, d, "p") })).filter(x => x.f != null).sort((a, b) => b.f + b.i - a.f - a.i);
  const list = (t, r) => `<div><h3>${t}</h3><table class="sec"><thead><tr><th scope="col">종목</th><th scope="col">외국인</th><th scope="col">기관</th><th scope="col">개인</th><th scope="col">1D</th></tr></thead><tbody>${
    r.map((x, i) => `<tr class="${i % 2 ? "" : "b"}"><th scope="row">${esc(N[x.c])}</th>${wcell(x.f)}${wcell(x.i)}${wcell(x.p)}${D.s[x.c] ? plain(D.s[x.c][1]) : "<td>–</td>"}</tr>`).join("")}</tbody></table></div>`;
  return `<section><h2>Investor Flows ${pick()}</h2><table class="sec"><thead><tr><th scope="col">억 원, ${KR.p}일 순매수</th><th scope="col">외국인</th><th scope="col">기관</th><th scope="col">개인</th><th scope="col" class="wide">외국인, 최근 20일</th></tr></thead><tbody>${
    ["KOSPI", "KOSDAQ"].map((k, i) => { const x = MM.f.m[k] || {}; return `<tr class="${i % 2 ? "" : "b"}"><th scope="row">${k}</th>${[0, 1, 2].map(c => wcell(net(x, d, c), c ? "" : "key")).join("")}<td class="wide sp">${mini(x)}</td></tr>`; }).join("")}</tbody></table>
    ${S.length ? `<div class="cols krtop">${list("외국인+기관 순매수 상위", S.slice(0, 7))}${list("외국인+기관 순매도 상위", S.slice(-7).reverse())}</div>` : ""}
    <p class="foot">${has ? "" : `${dt(d, { month: "long", day: "numeric" })} 수급은 아직 받지 못했습니다. `}키움증권 자료, ${dt(MM.f.d, { month: "long", day: "numeric" })}까지. 한국거래소 정규장 기준이며 이 PC에서만 보입니다. 상위 종목은 아래 테마에 들어 있는 ${Object.keys(N).length}개 안에서 고릅니다.</p></section>`;
}

function krThemes(D) {
  const T = D.t, K = MM.k, TOP = 10, F = onPC && MM.f, fh = F ? `<th scope="col">외국인 ${KR.p}일</th><th scope="col">기관 ${KR.p}일</th>` : '<th scope="col" class="st wide xw">돈이 몰린 종목</th>';
  const rows = T.map((t, i) => {
    const open = KR.open.has(t.n), cs = (K.themes[t.n] || []).filter(c => D.s[c]).sort((a, b) => (D.s[b][0] || 0) - (D.s[a][0] || 0)), more = i >= TOP && !t.day && !KR.allT ? " more" : "";
    return `<tr class="${i % 2 ? "" : "b"}${more}"><th scope="row"><button type="button" class="xp" data-t="${esc(t.n)}" aria-expanded="${open}"><i aria-hidden="true"></i>${esc(t.n)}</button></th>
      <td class="${t.day ? "key" : ""}">${t.x.toFixed(1)}배</td><td class="viz wide">${xbar(t.x, t.day)}</td>${cell(t.d1, "%")}${plain(t.w1).replace("<td", '<td class="wide"')}${plain(t.m1)}<td>${t.k}/${t.of}</td>
      <td class="st">${t.day ? `<span class="badge sig">${t.day === 1 ? "첫날" : t.day + "일째"}</span>${t.hot ? '<span class="badge s4 hot">과열</span>' : ""}` : ""}</td>${state(t).replace('class="st"', 'class="st wide"')}
      ${F ? wcell(sumOf(K.themes[t.n] || [], D.d, "f")) + wcell(sumOf(K.themes[t.n] || [], D.d, "i")) : `<td class="st wide xw mute">${t.top.map(esc).join(", ")}</td>`}</tr>${
      open ? cs.map(c => { const s = D.s[c]; return `<tr class="sub${more}"><th scope="row">${esc(K.names[c])}</th><td>${s[0] == null ? "–" : s[0].toFixed(1) + "배"}</td><td class="viz wide">${s[0] == null ? "" : xbar(s[0], s[0] >= 1.5)}</td>${cell(s[1], "%")}${plain(s[2]).replace("<td", '<td class="wide"')}${plain(s[3])}<td></td><td></td><td class="wide"></td>${
        F ? wcell(inst(c, D.d, "f")) + wcell(inst(c, D.d, "i")) : '<td class="wide xw"></td>'}</tr>`; }).join("") : ""}`; }).join("");
  return `<section><h2>Theme Money ${F ? pick() : ""}</h2><div class="scroll"><table class="sec krt"><thead><tr><th scope="col">테마 <span class="mute">(누르면 종목)</span></th><th scope="col">몰림</th><th scope="col" class="wide"></th><th scope="col">1D</th><th scope="col" class="wide">1W</th><th scope="col">1M</th><th scope="col">종목</th><th scope="col" class="st">신호</th><th scope="col" class="st wide">흐름</th>${fh}</tr></thead><tbody>
    <tr class="ref"><th scope="row">KOSPI</th><td></td><td class="wide"></td>${cell(D.b[0], "%")}${plain(D.b[1]).replace("<td", '<td class="wide"')}${plain(D.b[2])}<td></td><td></td><td class="wide"></td>${F ? "<td></td><td></td>" : '<td class="wide xw"></td>'}</tr>${rows}</tbody></table></div>
    ${T.some((t, i) => i >= TOP && !t.day) ? `<button class="krmore" type="button" data-m="allT">${KR.allT ? "접기" : `전체 ${T.length}개 테마 보기`}</button>` : ""}
    ${how("몰림은 종목별 거래대금을 직전 20일 중간값과 비교해 평균한 뒤, 그날 시장 전체의 증감을 뺀 배수입니다. 1.0배가 평소 수준이고 막대의 세로선이 1.5배입니다. 1D, 1W, 1M은 종목을 같은 비중으로 담았을 때의 수익률이며, 미국 탭과 달리 지수를 빼지 않은 값입니다. 종목은 평소보다 거래대금이 늘면서 KOSPI보다 오른 종목 수입니다.",
      "1.5배 이상 몰리고, KOSPI보다 1%p 넘게 오르고, 절반 이상의 종목이 동참하면 신호가 켜집니다. 흐름은 KOSPI 대비 성과입니다. 강세는 1개월과 3개월 모두 앞섬, 회복은 3개월은 뒤처졌지만 1개월은 앞섬, 둔화는 그 반대, 약세는 둘 다 뒤처진 상태이고, 5거래일 연속 확인된 뒤에 바뀝니다. 하루 거래대금이 보통 20억 원에 못 미치는 종목은 몰림 계산에서 빼고 –로 표시합니다.",
      "매수 신호가 아닙니다. 2021년 이후 2,651번의 신호를 다음 날 시가에 샀다면, KOSPI 대비 성과가 그 테마의 평소보다 1거래일 뒤 0.2%p 낮고 10거래일 뒤 0.1%p 높아 사실상 차이가 없었습니다. 과열이 붙은 179번은 10거래일 뒤 0.9%p 낮았습니다. 지금 돈이 어디에 몰렸는지를 보는 용도입니다.")}</section>`;
}

function krEtfs(D) {
  const K = MM.k, TOP = 12, F = onPC && MM.f;
  return `<section><h2>ETF Money ${F ? pick() : ""}</h2><div class="scroll"><table class="sec kre"><thead><tr><th scope="col">ETF</th><th scope="col">몰림</th><th scope="col" class="wide"></th><th scope="col">1D</th><th scope="col" class="wide">1W</th><th scope="col">1M</th><th scope="col">거래대금<span class="wide"> (억 원)</span></th>${
    F ? `<th scope="col">개인 ${KR.p}일</th><th scope="col">외국인</th><th scope="col">기관</th><th scope="col">금융투자</th>` : ""}</tr></thead><tbody>${
    D.e.slice(0, KR.allE ? 99 : TOP).map(([c, x, d1, w1, m1, tv], i) => { const I = F ? inst(c, D.d, "i") : null, n = F ? inst(c, D.d, "n") : null; return `<tr class="${i % 2 ? "" : "b"}"><th scope="row">${esc(K.etfs[c])}</th><td class="${x >= 1.5 ? "key" : ""}">${x.toFixed(1)}배</td><td class="viz wide">${xbar(x, x >= 1.5)}</td>
      ${cell(d1, "%")}${plain(w1).replace("<td", '<td class="wide"')}${plain(m1)}<td>${Math.round(tv).toLocaleString("en-US")}</td>${F ? wcell(inst(c, D.d, "p"), "key") + wcell(inst(c, D.d, "f")) + wcell(I == null ? null : I - n) + wcell(n) : ""}</tr>`; }).join("")}</tbody></table></div>
    ${D.e.length > TOP ? `<button class="krmore" type="button" data-m="allE">${KR.allE ? "접기" : `전체 ${D.e.length}개 ETF 보기`}</button>` : ""}
    ${how("몰림은 거래대금을 직전 20일 중간값과 비교한 뒤, 그날 ETF 전체의 증감을 뺀 배수입니다. 거래가 늘었다는 뜻이며, ETF로 돈이 들어왔는지(설정)와는 다릅니다.",
      F ? "ETF에서 금융투자(증권사)는 호가를 대는 LP 물량이 섞여 있어 기관에서 떼어 따로 보여줍니다. 방향은 개인과 외국인을 먼저 보세요." : "레버리지와 인버스 ETF는 하루 수익률의 2배나 반대로 움직여, 1주 이상 수익률이 지수의 배수와 다를 수 있습니다.")}</section>`;
}

function drawKr() {
  const K = MM.k, j = K.idx.findIndex(x => x.d === KR.d), D = MM.kd[KR.d], newest = j === 0, lv = newest ? K.last : null, at = newest && K.at ? new Date(K.at + "+09:00") : null;
  const step = (x, p) => `<a class="step" ${x ? `href="#/kr/${x.d}" aria-label="${p ? "이전" : "다음"} 거래일, ${long(x.d)}"` : 'aria-disabled="true"'}>${arrow(p)}</a>`;
  main.innerHTML = `<div class="session">${step(K.idx[j + 1], 1)}${step(K.idx[j - 1], 0)}<span><time datetime="${D.d}">${long(D.d)}</time> 국내장 마감 기준${at ? `<span class="at">${at.toLocaleString("ko-KR", { timeZone: "Asia/Seoul", month: "long", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false })} 업데이트</span>` : ""}</span></div>
    <h1>${esc(D.head[0])}</h1><p class="lead">${minus(D.head[1])}</p>
    <section class="first krf"><h2>Main Assets</h2><div class="cols"><div>${assetTable(D.a.filter(a => a.g !== "Large Caps"), lv)}</div><div>${assetTable(D.a.filter(a => a.g === "Large Caps"), lv)}</div></div>
      ${how("σ는 하루 변동이 평소(직전 60거래일)보다 얼마나 컸는지를 나타냅니다. ±2σ를 넘으면 이례적인 움직임입니다. 1W는 5거래일, 1M은 21거래일 전과 비교합니다. USD/KRW는 서울 외환시장 마감(오후 3시 30분) 무렵의 값이라 공식 종가와 조금 다를 수 있습니다.")}</section>
    <h2 class="sum2">Key Summary</h2><dl class="brief">${D.lines.map(([b, t]) => `<div><dt>${esc(b)}</dt><dd>${minus(t)}</dd></div>`).join("")}</dl>
    <div class="parts">${krFlows(D)}${D.t.length ? krThemes(D) + krEtfs(D) : '<section><h2>Theme Money</h2><p class="foot">이 날은 받은 거래량 자료에 오류가 있어 테마와 ETF 표를 만들지 않았습니다.</p></section>'}</div>
    <p class="foot">${D.d < K.live ? "이 날의 기록은 국내주식 탭을 만들기 전이라, 지금의 테마와 종목 목록을 그 날짜까지의 가격에 적용해 소급 작성했습니다. " : ""}가격과 거래대금은 한국거래소 정규장 기준이며 넥스트레이드(NXT) 거래는 들어 있지 않습니다.</p>`;
}
const krIndex = async () => { if (!MM.k) await load("data/kr.js"); };
async function showKr(d) {
  await krIndex();
  if (onPC && !MM.f) await load("data/private/flow.js").catch(() => 0);
  KR.d = d || MM.k.idx[0].d;
  if (!MM.k.idx.some(x => x.d === KR.d)) return message("이 날짜의 국내 기록이 없습니다", `국내장이 휴장했거나 기록 범위를 벗어난 날짜입니다(${esc(KR.d)}).`, "#/archive/kr", "지난 기록 보기");
  if (!MM.kd[KR.d]) await load(`data/kr/${KR.d.slice(0, 7)}.js`);
  Object.keys(charts).forEach(k => delete charts[k]);
  drawKr();
  document.title = `국내주식, ${dt(KR.d, { day: "numeric", month: "long", year: "numeric" })} | Daily Market Monitor`;
}
document.addEventListener("click", e => {
  const b = e.target.closest(".pick button, .xp, .krmore"); if (!b) return;
  const key = b.dataset.p ? `.pick [data-p="${b.dataset.p}"]` : b.dataset.t ? `.xp[data-t="${b.dataset.t}"]` : `[data-m="${b.dataset.m}"]`, i = [...document.querySelectorAll(key)].indexOf(b), y = b.getBoundingClientRect().top;
  if (b.dataset.p) KR.p = +b.dataset.p; else if (b.dataset.t) KR.open.has(b.dataset.t) ? KR.open.delete(b.dataset.t) : KR.open.add(b.dataset.t); else KR[b.dataset.m] = !KR[b.dataset.m];
  drawKr();
  const a = document.querySelectorAll(key)[i]; if (a) { a.focus({ preventScroll: true }); scrollBy(0, a.getBoundingClientRect().top - y); }   // the pressed button stays where it was
});

const message = (h, t, href, a) => { main.innerHTML = `<div class="page"><h1>${h}</h1><p>${t} <a href="${href}">${a}</a></p></div>`; };

/* ------------------------------------------------------------ routing */
let first = true;
async function route() {
  const p = location.hash.replace(/^#\/?/, "");
  if (p === "main") return;
  const kr = p === "kr" || p.startsWith("kr/"), arc = p === "archive" || p === "archive/kr"; if (kr) await krIndex().catch(() => 0);
  const tab = kr ? (MM.k && p.length > 3 && p.slice(3) !== MM.k.idx[0].d ? "archive" : "kr") : arc ? "archive" : p === "notes" ? p : p && MM.idx[0] && p !== MM.idx[0].d ? "archive" : "today";
  document.querySelectorAll("[data-nav]").forEach(a => a.dataset.nav === tab ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  try {
    if (kr) await showKr(p.slice(3)); else if (arc) await showArchive(p === "archive" ? "us" : "kr"); else if (p === "notes") showNotes();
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
Promise.allSettled(["index", "latest", "notes", "history"].map(f => load(`data/${f}.js`))).then(() => {
  $("#foot").textContent = "데이터: Yahoo Finance(미국·국내 시세), 미 재무부, ECB 기준 환율(USD/CNY), State Street, 연방준비제도(FRED), CNN Fear & Greed. 참고용이며 투자 권유가 아닙니다.";
  route();
});
