"""
Market data + brief logic, shared by the website build.
Same calculations as the local update_monitor.py (Excel + Telegram): sector flow signal, z-scores,
correlation regimes, key takeaways (written in Korean here). No tokens in this file: secrets come from environment variables only.
"""
import io, os, time
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import requests

ET = ZoneInfo("America/New_York")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/130.0 Safari/537.36"}

# History header → (source, id, multiplier)
SERIES = {
    "SPX": ("yahoo", "^GSPC", 1), "NASDAQ": ("yahoo", "^IXIC", 1), "SOX": ("yahoo", "^SOX", 1),
    "SX5E": ("yahoo", "^STOXX50E", 1), "NIKKEI": ("yahoo", "^N225", 1), "TAIEX": ("yahoo", "^TWII", 1),
    "UST2Y": ("treasury", "2 Yr", 1), "UST5Y": ("treasury", "5 Yr", 1),
    "UST10Y": ("treasury", "10 Yr", 1), "UST30Y": ("treasury", "30 Yr", 1),
    "HY_OAS": ("fred", "BAMLH0A0HYM2", 100), "IG_OAS": ("fred", "BAMLC0A0CM", 100),      # % → bp
    "DXY": ("yahoo", "DX-Y.NYB", 1), "USDKRW": ("yahoo", "KRW=X", 1),
    "USDJPY": ("yahoo", "JPY=X", 1), "EURUSD": ("yahoo", "EURUSD=X", 1),
    "WTI": ("yahoo", "CL=F", 1), "GOLD": ("yahoo", "GC=F", 1),
    "SILVER": ("yahoo", "SI=F", 1), "COPPER": ("yahoo", "HG=F", 1),
    "FED_ASSETS": ("fred", "WALCL", 1e-3), "TGA": ("fred", "WDTGAL", 1e-3),             # $mn → $bn
    "RRP": ("fred", "RRPONTSYD", 1), "FEAR_GREED": ("cnn", "", 1),
}
SECTORS = {"XLK": "Technology", "XLC": "Comm. Services", "XLY": "Cons. Discretionary", "XLF": "Financials",
           "XLI": "Industrials", "XLB": "Materials", "XLE": "Energy", "XLV": "Health Care",
           "XLP": "Cons. Staples", "XLU": "Utilities", "XLRE": "Real Estate"}
DEFENSIVE = {"XLV", "XLP", "XLU", "XLRE"}
for t in [*SECTORS, "SPY", "RSP", "IWM"]:                       # ETF close + volume (volume → flow proxy)
    SERIES[t], SERIES[f"{t}_VOL"] = ("yahoo", t, 1), ("yahoo", f"{t}|vol", 1)

NAME = {"SPX": "S&P 500", "NASDAQ": "Nasdaq", "SOX": "SOX", "SX5E": "Euro Stoxx 50", "NIKKEI": "Nikkei",
        "TAIEX": "TAIEX", "UST2Y": "UST 2Y", "UST10Y": "UST 10Y", "UST30Y": "UST 30Y", "HY_OAS": "HY OAS",
        "DXY": "DXY", "USDKRW": "USD/KRW", "USDJPY": "USD/JPY", "EURUSD": "EUR/USD", "WTI": "WTI",
        "GOLD": "Gold", "SILVER": "Silver", "COPPER": "Copper"}
# Korean labels for the website and takeaways (the English ones above are only used in the Telegram images)
SEC_KO = {"XLK": "기술", "XLC": "커뮤니케이션", "XLY": "경기소비재", "XLF": "금융", "XLI": "산업재", "XLB": "소재",
          "XLE": "에너지", "XLV": "헬스케어", "XLP": "필수소비재", "XLU": "유틸리티", "XLRE": "부동산"}
KO = {"SPX": "S&P 500", "NASDAQ": "나스닥", "SOX": "SOX 반도체", "SX5E": "유로스톡스 50", "NIKKEI": "닛케이", "TAIEX": "대만 TAIEX",
      "UST2Y": "미국채 2년", "UST5Y": "미국채 5년", "UST10Y": "미국채 10년", "UST30Y": "미국채 30년", "HY_OAS": "HY 스프레드",
      "IG_OAS": "IG 스프레드", "DXY": "달러지수 DXY", "USDKRW": "USD/KRW", "USDJPY": "USD/JPY", "EURUSD": "EUR/USD",
      "WTI": "WTI 원유", "GOLD": "금", "SILVER": "은", "COPPER": "구리", "FEAR_GREED": "Fear & Greed"}
ALERT = {"Equity–USD (SPX vs DXY)": "S&P 500과 달러", "Avg sector correlation": "섹터 간 평균"}
TIMEOUT, BUDGET = (5, 20), 60            # per request (connect, read) · hard cap for the whole fetch (s)
RELVOL, XS, ZOUT = 1.3, 0.005, 2.0       # flow signal: rel. volume ≥1.3× and ≥±0.5pp vs SPY · outlier |z| ≥ 2


# ================================================================ fetch
HTTP = requests.Session()                                       # keep-alive: no new TLS handshake per ticker
HTTP.mount("https://", requests.adapters.HTTPAdapter(pool_connections=8, pool_maxsize=24))


def get(url, timeout=TIMEOUT, **kw):
    r = HTTP.get(url, headers=UA, timeout=timeout, **kw)
    r.raise_for_status()
    return r


def _chart(t, start):
    """one ticker from Yahoo's chart API → (close, volume) by exchange-local trading date.
    Yahoo often leaves the latest finished daily bar's close empty (volume present) → filled from
    regularMarketPrice (official close) when that session is over, else from the last 60m bar."""
    p = {"period1": int(pd.Timestamp(start).timestamp()), "period2": int(pd.Timestamp.now().timestamp()) + 86400,
         "interval": "1d", "events": "history"}
    last = None
    for host in ("query1", "query2"):                           # second host = retry
        try:
            res = get(f"https://{host}.finance.yahoo.com/v8/finance/chart/{t}", params=p, timeout=(5, 15)).json()
            res = res["chart"]["result"][0]
            m, tz = res["meta"], res["meta"]["exchangeTimezoneName"]
            day = lambda ts: pd.to_datetime(ts, unit="s", utc=True).tz_convert(tz).tz_localize(None).normalize()
            idx, q = day(res["timestamp"]), res["indicators"]["quote"][0]
            close = pd.Series(q["close"], idx, dtype="float64")
            vol = pd.Series(q["volume"], idx, dtype="float64").dropna()
            close = close[~close.index.duplicated(keep="last")]
            holes = close.index[close.isna() & (close.index >= close.index[-1] - pd.Timedelta(days=20))]
            if len(holes):
                rm_day = day([m["regularMarketTime"]])[0]
                if rm_day in holes and m["currentTradingPeriod"]["regular"]["start"] > m["regularMarketTime"]:
                    close[rm_day] = m["regularMarketPrice"]     # session over → official close
                if close[holes].isna().any():
                    h = get(f"https://{host}.finance.yahoo.com/v8/finance/chart/{t}",
                            params={"range": "1mo", "interval": "60m"}, timeout=(5, 15)).json()["chart"]["result"][0]
                    hc = pd.Series(h["indicators"]["quote"][0]["close"], day(h["timestamp"]), dtype="float64").dropna()
                    hl = hc.groupby(level=0).last()
                    close = close.fillna(hl.reindex(close.index))
            return close.dropna(), vol[~vol.index.duplicated(keep="last")]
        except Exception as e:
            last = e
    raise last


def yahoo(ids, start, deadline=35):
    """all tickers in parallel (~1-2s). Keeps whatever arrived by the deadline instead of all-or-nothing;
    failed tickers retried via yfinance only if there is time left."""
    t0, tick = time.perf_counter(), sorted({i.split("|")[0] for i in ids})
    out, bad = {}, []
    ex = ThreadPoolExecutor(16)
    futs = {ex.submit(_chart, t, start): t for t in tick}
    done, late = wait(futs, timeout=deadline)
    ex.shutdown(wait=False, cancel_futures=True)
    for fu in done:
        try:
            out[futs[fu]], out[f"{futs[fu]}|vol"] = fu.result()
        except Exception:
            bad.append(futs[fu])
    bad += [futs[fu] for fu in late]
    if bad:
        try:
            import yfinance as yf
            df = yf.download(bad, start=f"{start:%Y-%m-%d}", auto_adjust=False, group_by="ticker",
                             progress=False, threads=True, timeout=15)
            for t in set(bad) & set(df.columns.get_level_values(0)):
                if df[t]["Close"].notna().any():
                    out[t], out[f"{t}|vol"] = df[t]["Close"].dropna(), df[t]["Volume"].dropna()
        except Exception:
            pass
    if not out:
        raise RuntimeError("Yahoo returned no data")
    miss = sorted(set(tick) - set(out))
    if miss:
        YAHOO_MISS[:] = miss
    return out


YAHOO_MISS = []


def fred(sid, start):
    """one series per call — fetch() runs all FRED series in parallel. API if a key exists; else CSV."""
    key = os.environ.get("FRED_API_KEY")
    if key:
        obs = get("https://api.stlouisfed.org/fred/series/observations",
                  params={"series_id": sid, "api_key": key, "file_type": "json",
                          "observation_start": f"{start:%Y-%m-%d}"}).json()["observations"]
        s = pd.Series({o["date"]: o["value"] for o in obs})
    else:
        df = pd.read_csv(io.StringIO(get("https://fred.stlouisfed.org/graph/fredgraph.csv",
                                         params={"id": sid, "cosd": f"{start:%Y-%m-%d}"}).text))
        s = pd.Series(df.iloc[:, 1].values, index=df.iloc[:, 0])
    return {sid: pd.to_numeric(s, errors="coerce").set_axis(pd.to_datetime(s.index)).dropna()}


def treasury(ids, start):
    frames = [pd.read_csv(io.StringIO(get(
        "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/"
        f"{y}/all?type=daily_treasury_yield_curve&field_tdr_date_value={y}&page&_format=csv").text))
        for y in range(start.year, datetime.now().year + 1)]
    df = pd.concat(frames).set_index("Date")
    df.index = pd.to_datetime(df.index, format="%m/%d/%Y")
    return {c: df[c].dropna() for c in ids}


def cnn(start):
    j = get(f"https://production.dataviz.cnn.io/index/fearandgreed/graphdata/{start:%Y-%m-%d}").json()
    snap = pd.Timestamp(j["fear_and_greed"]["timestamp"]).tz_convert(ET).tz_localize(None).normalize()
    s = pd.Series({pd.Timestamp(p["x"], unit="ms").normalize(): p["y"] for p in j["fear_and_greed_historical"]["data"]})
    s = s[(s.index <= snap) & (s.index.dayofweek < 5)]
    s[snap] = j["fear_and_greed"]["score"]
    return {"": s}


def fetch(st):
    """every request in parallel, hard-capped at BUDGET seconds — a slow/dead source is skipped, not waited on"""
    ids = {}
    for src, sid, _ in SERIES.values():
        ids.setdefault(src, []).append(sid)
    jobs = {"yahoo": lambda: yahoo(ids["yahoo"], st["yahoo"]),
            "treasury": lambda: treasury(ids["treasury"], st["treasury"]),
            "cnn": lambda: cnn(st["cnn"])}
    if os.environ.get("FRED_API_KEY"):   # keyless CSV never worked → skip
        for sid in ids["fred"]:
            jobs[f"fred {sid}"] = lambda sid=sid: fred(sid, st["fred"])

    t0, took, raw, errors = time.perf_counter(), {}, {}, []

    def run(name, job):
        try:
            return job()
        finally:
            took[name] = time.perf_counter() - t0
    ex = ThreadPoolExecutor(len(jobs))
    futs = {ex.submit(run, n, j): n for n, j in jobs.items()}
    done, late = wait(futs, timeout=BUDGET)
    failed = {}
    for fu in done:
        try:
            raw.update(fu.result())
        except Exception as e:
            failed[futs[fu]] = str(e)[:60]
    failed.update({futs[fu]: f"no reply within {BUDGET}s" for fu in late})
    ex.shutdown(wait=False, cancel_futures=True)
    if YAHOO_MISS:
        errors.append(f"yahoo: no data for {', '.join(YAHOO_MISS)} (previous values kept)")
    fred_bad = [n.split()[1] for n in failed if n.startswith("fred")]
    errors += [f"{n}: {e}" for n, e in failed.items() if not n.startswith("fred")]
    if fred_bad:                                                # one line, not one per series
        errors.append(f"FRED {len(fred_bad)}/{len(ids['fred'])} failed ({failed[f'fred {fred_bad[0]}'].splitlines()[0]})")
    src_t = {}
    for n, t in took.items():
        src_t[n.split()[0]] = max(src_t.get(n.split()[0], 0), t)
    for fu in late:
        src_t[futs[fu].split()[0]] = BUDGET
    return raw, errors, src_t, bool(late)


# ================================================================ brief
def chg(s, col):
    """daily change on own trading days: bp for yields, bp/pts for spreads & F&G, % otherwise"""
    s = s.dropna()
    if col.startswith("UST"):
        return s.diff() * 100
    return s.diff() if col in ("HY_OAS", "FEAR_GREED") else s.pct_change(fill_method=None)


def z(c):
    sd = c.iloc[-61:-1].std()                                   # vs prior 60 daily changes
    return c.iloc[-1] / sd if sd else float("nan")


def pc(x):
    return "n/a" if pd.isna(x) else "0.0%" if abs(x) < 5e-4 else f"{x:+.1%}"


def corr20(a, b, end=0):
    j = pd.concat([a, b], axis=1).dropna()
    j = j.iloc[:len(j) - end] if end else j
    return j.iloc[-20:].corr().iloc[0, 1]


def brief(df):
    """df: History columns by date (floats) → (last US session, takeaways, sectors, cross-asset, regimes)"""
    us = df["SPX"].dropna().index
    s0, df = us[-1], df[df.index <= us[-1]]                      # last US session

    # cross-asset: 1D change and z-score (stale series = market closed that day → skipped)
    xa = []
    for col, name in NAME.items():
        s = df[col].dropna()
        if len(s) > 60 and s.index[-1] == s0:
            c = chg(s, col)
            xa.append(dict(col=col, name=name, last=s.iloc[-1], d=c.iloc[-1], z=z(c)))
    xa = pd.DataFrame(xa).set_index("col")
    g = lambda c, k="d": xa.loc[c, k] if c in xa.index else float("nan")

    # sectors: 1D, vs SPY, relative volume, 1M, flow signal
    R = df[[*SECTORS, "SPY", "RSP", "IWM"]].loc[us].pct_change(fill_method=None)   # a gap = n/a, not 0%
    sec = []
    if R["SPY"].count() > 60:
        for t, name in SECTORS.items():
            c, v = df[t].dropna(), df[f"{t}_VOL"].dropna()
            rv = v.iloc[-1] / v.iloc[-21:-1].mean() if len(v) > 21 and v.index[-1] == s0 else float("nan")
            r1, xs = R[t].iloc[-1], R[t].iloc[-1] - R["SPY"].iloc[-1]
            m1 = c.iloc[-1] / c[c.index <= s0 - pd.DateOffset(months=1)].iloc[-1] - 1
            flow = "▲ Inflow" if rv >= RELVOL and xs >= XS else "▼ Outflow" if rv >= RELVOL and xs <= -XS else ""
            sec.append(dict(t=t, name=name, r1=r1, xs=xs, rv=rv, m1=m1, flow=flow))
    sec = pd.DataFrame(sec).sort_values("r1", ascending=False) if sec else pd.DataFrame()

    # correlation regimes — slow-moving, so reported only when the regime changes
    chgs = {c: chg(df[c], c).reindex(us) for c in ("SPX", "UST10Y", "DXY")}
    reg_sb = lambda x: "채권이 주식 하락을 방어" if x > 0.3 else "주식·채권 동반 움직임" if x < -0.3 else "뚜렷한 관계 없음"
    regime = [("Stock–bond (SPX vs 10Y yield)", [corr20(chgs["SPX"], chgs["UST10Y"], e) for e in (0, 5, 21)]),
              ("Equity–USD (SPX vs DXY)", [corr20(chgs["SPX"], chgs["DXY"], e) for e in (0, 5, 21)])]
    if len(sec):
        avg = lambda e: (lambda m: (m.sum().sum() - len(m)) / (len(m) ** 2 - len(m)))(
            R[list(SECTORS)].iloc[:len(R) - e].iloc[-20:].corr())
        regime.append(("Avg sector correlation", [avg(e) for e in (0, 5, 21)]))

    # ---- takeaways: ≤5, (headline, one or two short sentences) — same rules as the local script, in Korean
    words = lambda ts: ", ".join(SEC_KO[t] for t in ts)
    bp = lambda x: "0bp" if round(x) == 0 else f"{x:+.0f}bp"
    cands = []
    sz, spx, fg = g("SPX", "z"), g("SPX"), df["FEAR_GREED"].dropna()
    tone = ("급락" if sz <= -2 else "위험회피 장세" if sz <= -0.75 else "큰 방향성 없는 하루" if sz < 0.75
            else "위험선호 장세" if sz < 2 else "강한 랠리")
    tech = g("NASDAQ") - spx
    rest = [f"S&P 500 {pc(spx)}, 평소 하루 변동폭의 {abs(sz):.1f}배"
            + (f". 기술주는 시장보다 {'강세' if tech > 0 else '약세'}" if abs(tech) >= 0.005 else "")]
    dd = df["SPX"].dropna().iloc[-1] / df["SPX"].dropna().iloc[-252:].max() - 1
    if dd <= -0.05:
        rest.append(f"지수는 52주 고점보다 {abs(dd):.0%} 낮은 수준" + ("으로 조정 국면" if dd <= -0.1 else ""))
    if len(fg) > 1 and (fg.iloc[-1] < 25 or fg.iloc[-1] > 75):
        rest.append(f"투자심리는 {'극단적 공포' if fg.iloc[-1] < 25 else '극단적 탐욕'}(Fear & Greed {fg.iloc[-1]:.0f})")
    elif len(fg) > 1 and abs(fg.iloc[-1] - fg.iloc[-2]) >= 10:
        rest.append(f"투자심리가 크게 {'개선' if fg.iloc[-1] > fg.iloc[-2] else '악화'}(Fear & Greed {fg.iloc[-2]:.0f} → {fg.iloc[-1]:.0f})")
    cands.append((tone, ". ".join(rest) + "."))
    if len(sec):
        tilt = sec[sec.t.isin(DEFENSIVE)].r1.mean() - sec[~sec.t.isin(DEFENSIVE)].r1.mean()
        fin, fout = sec[sec.flow.str.contains("In")].t.tolist(), sec[sec.flow.str.contains("Out")].t.tolist()
        flows = ". ".join(x for x in [fin and f"거래량이 실린 유입: {words(fin)}", fout and f"유출: {words(fout)}"] if x)
        if abs(tilt) > XS:
            a, b = ("경기방어주", "경기민감주") if tilt > 0 else ("경기민감주", "경기방어주")
            cands.append((f"{a} 우위", f"{a}가 {b}보다 {abs(tilt) * 100:.1f}%p 더 좋은 성과" + (f". {flows}" if flows else "") + "."))
        elif flows:
            cands.append(("섹터 자금 흐름", flows + ". 방어주와 민감주 사이의 쏠림은 크지 않음."))
    d2, d10 = g("UST2Y"), g("UST10Y")
    if pd.notna(d2) and pd.notna(d10):
        lvl, slope = (d2 + d10) / 2, d10 - d2
        shape = ("금리 변동 미미" if abs(lvl) < 1 and abs(slope) < 2 else
                 f"금리 전반적으로 {'하락' if lvl < 0 else '상승'}" if abs(slope) < 2 else
                 ("불" if lvl < 0 else "베어") + (" 스티프닝" if slope > 0 else " 플래트닝"))
        sb = ("" if round(d10) == 0 or abs(spx) < 0.001 else ". 주가 하락을 채권이 방어" if spx < 0 and d10 < 0 else ". 주식과 채권이 함께 약세"
              if spx < 0 else ". 주가와 금리가 함께 상승" if d10 > 0 else ". 주식과 채권이 함께 강세")
        hy = g("HY_OAS")
        cands.append((shape, f"2년물 {bp(d2)}, 10년물 {bp(d10)}{sb}"
                      + (f". HY 스프레드 {abs(hy):.0f}bp {'확대' if hy > 0 else '축소'}" if pd.notna(hy) and abs(hy) >= 5 else "") + "."))
    alerts = []
    if pd.notna(regime[0][1][0]) and reg_sb(regime[0][1][0]) != reg_sb(regime[0][1][1]):
        alerts.append(f"주식과 채권의 관계가 1주 새 '{reg_sb(regime[0][1][0])}' 쪽으로 전환(S&P 500·10년물 금리 상관 "
                      f"{regime[0][1][1]:+.2f} → {regime[0][1][0]:+.2f})")
    for name, (now, _, m1) in regime[1:]:
        if pd.notna(now) and pd.notna(m1) and abs(now - m1) >= 0.25:
            alerts.append(f"{ALERT[name]} 상관이 1개월 새 {m1:+.2f} → {now:+.2f}")
    if alerts:
        cands.append(("상관관계 변화", ". ".join(alerts) + "."))
    xo = xa.drop(index=["SPX", "NASDAQ", "SOX"], errors="ignore")
    xo = xo[xo.z.abs() >= 1.5].reindex(xo.z.abs().sort_values(ascending=False).index).dropna().head(2)
    if len(xo):
        top, k = xo.iloc[0], xo.index
        cands.append((f"{KO[k[0]]} {bp(top.d) if k[0].startswith('UST') or k[0] == 'HY_OAS' else pc(top['d'])}",
                      f"평소 변동성에 비해 가장 크게 움직인 자산({top['z']:+.1f}σ)"
                      + (f". 그다음은 {KO[k[1]]}({xo.iloc[1]['z']:+.1f}σ)" if len(xo) > 1 else "") + "."))
    if len(sec):
        gap = R["RSP"].iloc[-1] - R["SPY"].iloc[-1]
        if abs(gap) >= 0.005:
            cands.append(("초대형주 쏠림" if gap < 0 else "지수보다 고른 흐름",
                          f"동일가중 S&P 500이 시가총액가중보다 {abs(gap) * 100:.1f}%p {'부진' if gap < 0 else '양호'}. "
                          f"소형주(IWM) {pc(R['IWM'].iloc[-1])}."))
    lines = cands[:5]
    return s0, lines, sec, xa, regime


# ================================================================ Telegram snapshot (image of the Brief tables)
def snapshot(s0, sec, xa, regime):
    """two phone-friendly PNGs: [sectors, cross-asset movers + correlation regimes]"""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    K, Gy, G, Rd, Ln = "#1F2933", "#7B8794", "#1E7B45", "#B42318", "#D9DEE3"
    sgn = lambda v: Gy if pd.isna(v) else G if v > 0 else Rd if v < 0 else K
    pct = lambda v: "" if pd.isna(v) else pc(v)
    RH, FS = 4.4, 13                                             # row height (units, 10 = 1 inch) · font size

    def table(ax, y, title, cols, rows, width):
        """cols: [(header, x, align)] · rows: [[(text, colour, bold), ...]]"""
        ax.text(3, y, title, fontsize=FS + 3, fontweight="bold", color=K, va="center")
        y += 5
        for h, x, ha in cols:
            ax.text(x, y, h, fontsize=FS - 2, fontweight="bold", color=Gy, va="center", ha=ha)
        for row in rows:
            ax.plot([3, width - 3], [y + RH / 2] * 2, color=Ln, lw=0.8)
            y += RH
            for (txt, c, b), (_, x, ha) in zip(row, cols):
                ax.text(x, y, txt, fontsize=FS, color=c, fontweight="bold" if b else "normal", va="center", ha=ha)
        ax.plot([3, width - 3], [y + RH / 2] * 2, color=Ln, lw=0.8)
        return y + RH

    def page(width, height, draw):
        fig = plt.figure(figsize=(width / 10, height / 10), dpi=170, facecolor="white")
        ax = fig.add_axes([0, 0, 1, 1])
        ax.set_xlim(0, width), ax.set_ylim(height, 0), ax.axis("off")
        ax.text(3, 4, f"US session {s0:%a %d %b %Y}", fontsize=FS - 2, color=Gy, va="center")
        draw(ax)
        buf = io.BytesIO()
        fig.savefig(buf, format="png", facecolor="white")
        plt.close(fig)
        return buf.getvalue()

    out = []
    if len(sec):
        srows = [[(f"{x.name} ({x.t})", K, False), (pct(x.r1), sgn(x.r1), False), (pct(x.xs), sgn(x.xs), False),
                  ("" if pd.isna(x.rv) else f"{x.rv:.1f}×", K, bool(x.flow)), (pct(x.m1), sgn(x.m1), False),
                  (x.flow, G if "In" in x.flow else Rd, True)] for x in sec.itertuples()]
        cols = [("Sector", 3, "left"), ("1D", 46, "right"), ("vs SPY", 57, "right"), ("Rel Vol", 67, "right"),
                ("1M", 78, "right"), ("Flow", 81, "left")]

        def draw_sec(ax):
            y = table(ax, 11, "Sectors (ranked by 1D)", cols, srows, 100)
            ax.text(3, y, f"Flow = rel. volume ≥ {RELVOL}× 20D avg & ≥ ±{XS:.1%} vs SPY (price-volume proxy)",
                    fontsize=FS - 4, color=Gy, va="center")
        out.append(page(100, 22 + RH * (len(srows) + 1) + 3, draw_sec))

    mrows = []
    for c, x in xa.reindex(xa.z.abs().sort_values(ascending=False).index).head(8).iterrows():
        bp = c.startswith("UST") or c == "HY_OAS"
        mrows.append([(x["name"], K, False),
                      (f"{x['last']:.2f}%" if c.startswith("UST") else f"{x['last']:,.2f}", K, False),
                      (f"{x['d']:+.0f} bp" if bp else pct(x["d"]), sgn(x["d"]), False),
                      (f"{x['z']:+.1f}", sgn(x["z"]), abs(x["z"]) >= ZOUT)])
    grows = [[(n, K, False)] + [("" if pd.isna(v) else f"{v:+.2f}", K, False) for v in vals] for n, vals in regime]

    def draw_x(ax):
        y = table(ax, 11, "Biggest moves vs own volatility",
                  [("Asset", 3, "left"), ("Last", 47, "right"), ("1D", 61, "right"), ("z (σ)", 73, "right")], mrows, 76)
        table(ax, y + 5, "Correlation regimes (20D)",
              [("Pair", 3, "left"), ("Now", 47, "right"), ("1W ago", 61, "right"), ("1M ago", 73, "right")], grows, 76)
    out.append(page(76, 11 + 5 + RH * (len(mrows) + 1) + 5 + 5 + RH * (len(grows) + 1) + 5, draw_x))
    return out
