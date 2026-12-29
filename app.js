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
const level = (id, v) => v == null ? "–" : id.startsWith("UST") ? v.toFixed(2) + "%" : id.endsWith("OAS") || id === "FEAR_GREED" ? v.toFixed(0)
  : v.toLocaleString("en-US", { minimumFractionDigits: v < 10 ? 4 : v < 10000 ? 2 : 0, maximumFractionDigits: v < 10 ? 4 : v < 10000 ? 2 : 0 });
const bar = (v, max, ticks = []) => v == null ? "" : `<span class="bar" aria-hidden="true">${
  ticks.map(t => `<u style="left:${50 + t / max * 50}%"></u>`).join("")}<i class="${v >= 0 ? "p" : "n"}" style="width:${Math.min(Math.abs(v) / max, 1) * 50}%"></i></span>`;
const minus = s => esc(s).replace(/(^|[\s(])-(?=\d)/g, `$1${M}`);
const arrow = p => `<svg viewBox="0 0 14 14" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="${p ? "M9 2 4 7l5 5" : "m5 2 5 5-5 5"}"/></svg>`;

/* ------------------------------------------------------------ one session */
function sectors(day) {
  if (!day.sectors.length) return "";
  const any = day.sectors.some(s => s.f), max = Math.max(0.01, ...day.sectors.map(s => Math.abs(s.d1 || 0)));
  return `<section><h2>섹터 (수익률 순)</h2><table>
    <thead><tr><th scope="col">섹터</th><th scope="col" class="wide"></th><th scope="col">1D</th><th scope="col">SPY 대비</th><th scope="col">거래량</th><th scope="col">1M</th>${any ? '<th scope="col" class="flow"><span class="wide">자금 </span>흐름</th>' : ""}</tr></thead><tbody>${
    day.sectors.map((s, i) => `<tr class="${i % 2 ? "" : "b"}"><th scope="row">${esc(s.n)} <span class="mute wide">${s.t}</span></th>
      <td class="viz wide">${bar(s.d1, max)}</td>${cell(s.d1, "%")}${cell(s.xs, "%")}<td class="${s.f ? "big" : ""}">${s.rv == null ? "–" : s.rv.toFixed(1) + "×"}</td>${cell(s.m1, "%")}${
      any ? `<td class="flow ${s.f > 0 ? "up" : "down"}">${s.f ? `${s.f > 0 ? "▲" : "▼"}<span class="flt"> ${s.f > 0 ? "유입" : "유출"}</span>` : ""}</td>` : ""}</tr>`).join("")}</tbody></table>
    <p class="foot">거래량은 20일 평균 대비 배수입니다. ${any ? "" : "이날은 자금 흐름 신호가 없었습니다. "}SPY와 0.5%p 이상 차이가 나고 거래량이 1.3배 이상이면 유입(▲) 또는 유출(▼)로 표시합니다. 가격과 거래량으로 추정한 값이며 실제 펀드 자금 집계가 아닙니다.</p></section>`;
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
    <p class="foot">σ는 하루 변동이 평소(직전 60거래일)보다 얼마나 컸는지를 나타냅니다. ±2σ를 넘으면 이례적인 움직임입니다<span class="wide">(막대의 옅은 눈금)</span>. 금리와 스프레드의 변화는 bp, Fear &amp; Greed는 포인트입니다.${closed ? " 휴장은 그날 해당 시장이 열리지 않았다는 뜻입니다." : ""}</p></section>`;
}

const regimes = day => `<section><h2>20일 상관관계</h2><table><thead><tr><th scope="col">조합</th><th scope="col">현재</th><th scope="col">1주 전</th><th scope="col">1개월 전</th></tr></thead><tbody>${
  day.regimes.map((r, i) => `<tr class="${i % 2 ? "" : "b"}"><th scope="row">${esc({ "Stock–bond (SPX vs 10Y yield)": "S&P 500과 10년물 금리", "Equity–USD (SPX vs DXY)": "S&P 500과 달러지수", "Avg sector correlation": "섹터 간 평균" }[r.n] || r.n)}</th>${
    r.v.map(v => `<td>${v == null ? "–" : sg(v, Math.abs(v).toFixed(2))}</td>`).join("")}</tr>`).join("")}</tbody></table>
    <p class="foot">+1에 가까울수록 같은 방향, −1에 가까울수록 반대 방향으로 움직였다는 뜻입니다. S&amp;P 500과 금리의 상관이 플러스면 주가가 내릴 때 채권 가격이 올라 방어 역할을 했다는 의미입니다.</p></section>`;

async function showDay(d) {
  const i = MM.idx.findIndex(x => x.d === d);
  if (i < 0) return message("이 날짜의 브리프가 없습니다", `미국장이 휴장했거나 기록 범위를 벗어난 날짜입니다(${esc(d)}).`, "#/archive", "지난 기록 보기");
  if (!MM.days[d]) await load(`data/days/${d.slice(0, 7)}.js`);
  const day = MM.days[d], [lead, ...rest] = day.lines, prev = MM.idx[i + 1], next = MM.idx[i - 1];
  const step = (x, p) => `<a class="step" ${x ? `href="#/${x.d}" aria-label="${p ? "이전" : "다음"} 거래일, ${long(x.d)}"` : 'aria-disabled="true"'}>${arrow(p)}</a>`;
  const old = i === 0 && Date.now() - new Date(d + "T21:00:00Z") > 5 * 864e5;
  const note = MM.nts.filter(n => n.d === d);
  main.innerHTML = `<div class="session">${step(prev, 1)}${step(next, 0)}<span><time datetime="${d}">${long(d)}</time> 미국장 마감 기준</span></div>
    ${old ? '<p class="foot">아직 이후 거래일 데이터가 올라오지 않았습니다.</p>' : ""}
    <h1>${esc(lead[0])}</h1><p class="lead">${minus(lead[1])}</p>
    ${rest.length ? `<ul class="takeaways">${rest.map(([b, t]) => `<li><b>${minus(b)}</b><span>${minus(t[0].toUpperCase() + t.slice(1))}</span></li>`).join("")}</ul>` : ""}
    ${note.map(n => `<div class="ownnote"><h2>${esc(n.t || "내 노트")}</h2><div class="md">${n.html}</div></div>`).join("")}
    <div class="cols"><div>${sectors(day)}${regimes(day)}</div><div>${assets(day)}</div></div>
    ${day.live ? "" : '<p class="foot">이 날의 브리프는 사이트를 만들기 전 기록으로, 그 날짜까지의 가격 데이터만 사용해 같은 기준으로 소급 작성했습니다.</p>'}`;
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
    <table class="arch"><thead><tr><th scope="col">거래일</th><th scope="col">요약</th><th scope="col" class="n">S&amp;P 500</th><th scope="col" class="n">Fear &amp; Greed</th><th scope="col">자금 유입</th><th scope="col">자금 유출</th></tr></thead><tbody id="rows"></tbody></table></div>`;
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
      <td class="fl" data-l="유입">${names(x.i)}</td><td class="fl" data-l="유출">${names(x.o)}</td></tr>`).join("");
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
  $("#foot").textContent = "데이터: Yahoo Finance, 미 재무부, CNN Fear & Greed. 참고용이며 투자 권유가 아닙니다.";
  route();
});
