"""
Market data + brief logic, shared by the website build.
Same calculations as update_monitor.py (Excel + Telegram on the PC): 1W/1M/3M trends of sectors and cross-asset
pairs, ETF net flows, Fed liquidity, z-scores, correlations. Takeaways are written in Korean here.
Change a rule in one file → change it in the other. No tokens in this file: secrets come from environment variables only.
"""
import io, math, os, time
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime
from threading import Event
from zoneinfo import ZoneInfo

import pandas as pd
import requests
from openpyxl import load_workbook

ET = ZoneInfo("America/New_York")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/130.0 Safari/537.36"}

# History header → (source, id, multiplier)
SERIES = {
    "SPX": ("yahoo", "^GSPC", 1), "NASDAQ": ("yahoo", "^IXIC", 1), "SOX": ("yahoo", "^SOX", 1),
    "SX5E": ("yahoo", "^STOXX50E", 1), "NIKKEI": ("yahoo", "^N225", 1), "TAIEX": ("yahoo", "^TWII", 1),
    "UST2Y": ("treasury", "2 Yr", 1), "UST5Y": ("treasury", "5 Yr", 1),
    "UST10Y": ("treasury", "10 Yr", 1), "UST30Y": ("treasury", "30 Yr", 1),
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
for t in [*SECTORS, "SPY", "RSP", "IWM"]:
    SERIES[t] = ("yahoo", t, 1)
FUNDS = [*SECTORS, "SPY", "GLD"]                                # State Street ETFs → daily net flow and fund size ($mn)
for t in FUNDS:
    SERIES[f"{t}_FLOW"], SERIES[f"{t}_AUM"] = ("ssga", f"{t}|flow", 1), ("ssga", f"{t}|aum", 1)
SSGA = ["https://www.ssga.com/us/en/intermediary/library-content/products/fund-data/etfs/us/navhist-us-en-{}.xlsx",
        "https://www.ssga.com/library-content/products/fund-data/etfs/us/navhist-us-en-{}.xlsx"]

NAME = {"SPX": "S&P 500", "NASDAQ": "Nasdaq", "SOX": "SOX", "SX5E": "Euro Stoxx 50", "NIKKEI": "Nikkei",
        "TAIEX": "TAIEX", "UST2Y": "UST 2Y", "UST10Y": "UST 10Y", "UST30Y": "UST 30Y", 
        "DXY": "DXY", "USDKRW": "USD/KRW", "USDJPY": "USD/JPY", "EURUSD": "EUR/USD", "WTI": "WTI",
        "GOLD": "Gold", "SILVER": "Silver", "COPPER": "Copper"}
# Korean labels for the website and takeaways
SEC_KO = {"XLK": "기술", "XLC": "커뮤니케이션", "XLY": "경기소비재", "XLF": "금융", "XLI": "산업재", "XLB": "소재",
          "XLE": "에너지", "XLV": "헬스케어", "XLP": "필수소비재", "XLU": "유틸리티", "XLRE": "부동산"}
KO = {"SPX": "S&P 500", "NASDAQ": "나스닥", "SOX": "SOX 반도체", "SX5E": "유로스톡스 50", "NIKKEI": "닛케이", "TAIEX": "대만 TAIEX",
      "UST2Y": "미국채 2년", "UST5Y": "미국채 5년", "UST10Y": "미국채 10년", "UST30Y": "미국채 30년", 
      "DXY": "달러지수 DXY", "USDKRW": "USD/KRW", "USDJPY": "USD/JPY", "EURUSD": "EUR/USD",
      "WTI": "WTI 원유", "GOLD": "금", "SILVER": "은", "COPPER": "구리", "FEAR_GREED": "Fear & Greed"}
TIMEOUT, BUDGET = (5, 20), 90            # per request (connect, read) · hard cap for the whole fetch (s)
ZOUT, CONFIRM = 2.0, 5                   # outlier |z| ≥ 2 · a trend label changes only after 5 sessions in a row
W1, M1, M3 = 5, 21, 63                  # 1W / 1M / 3M in trading sessions
TREND = {1: "강세", 2: "회복", 3: "둔화", 4: "약세"}   # (3M, 1M) signs: ++  −+  +−  −−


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


def ssga(t, start):
    """State Street's NAV-history file (date, NAV, shares outstanding, net assets; full history in every download)
    net flow = (shares − previous shares) × NAV, in $mn. Share splits are taken out, they are not flows."""
    for i, u in enumerate(SSGA):
        try:
            b = get(u.format(t.lower()), timeout=(4, 15)).content
            if b[:2] != b"PK":
                raise RuntimeError("no Excel file returned")
            break
        except Exception:
            if i == len(SSGA) - 1:
                raise
    ws = load_workbook(io.BytesIO(b), read_only=True, data_only=True).worksheets[0]
    ws.reset_dimensions()
    num = lambda v: pd.to_numeric(str(v).replace(",", "").replace("$", ""), errors="coerce")
    hdr, rows, stop = None, [], pd.Timestamp(start) - pd.Timedelta(days=10)
    for v in ws.iter_rows(values_only=True):
        if hdr is None:
            names = [str(x).strip().lower() for x in v]
            if "date" in names:
                hdr = [names.index("date"), next(k for k, n in enumerate(names) if n.startswith("nav")),
                       next(k for k, n in enumerate(names) if n.startswith("shares"))]
            continue
        if len(v) <= max(hdr) or v[hdr[0]] is None:
            continue
        d = v[hdr[0]] if isinstance(v[hdr[0]], datetime) else pd.to_datetime(str(v[hdr[0]]), format="%d-%b-%Y", errors="coerce")
        if pd.isna(d):
            continue
        rows.append((pd.Timestamp(d), num(v[hdr[1]]), num(v[hdr[2]])))
        if d < stop and rows[0][0] > rows[-1][0]:               # newest first → older rows not needed
            break
    df = pd.DataFrame(rows, columns=["d", "nav", "sh"]).dropna().drop_duplicates("d").set_index("d").sort_index()
    df = df[(df.nav > 0) & (df.sh > 0)]
    if len(df) < 2:
        raise RuntimeError("file layout not recognised")
    if df.sh.median() < 1e5:                                    # quoted in millions
        df["sh"] *= 1e6
    jump = df.nav.shift() / df.nav                              # NAV ÷2 overnight = 2:1 split
    k = [min((x for n in (1.5, 2, 3, 4, 5, 8, 10) for x in (n, 1 / n)), key=lambda x: abs(math.log(x / j)))
         if j > 1.4 or j < 0.7 else 1 for j in jump.fillna(1)]
    return {f"{t}|flow": ((df.sh - df.sh.shift() * k) * df.nav / 1e6).dropna(), f"{t}|aum": df.sh * df.nav / 1e6}


def fetch(st):
    """every request in parallel, hard-capped at BUDGET seconds — a slow/dead source is skipped, not waited on"""
    ids = {}
    for src, sid, _ in SERIES.values():
        ids.setdefault(src, []).append(sid)
    yahoo_done = Event()                                        # the 13 State Street files are large → wait for the prices first

    def prices():
        try:
            return yahoo(ids["yahoo"], st["yahoo"])
        finally:
            yahoo_done.set()

    def flows(t):
        yahoo_done.wait(40)
        return ssga(t, st["ssga"])
    jobs = {"yahoo": prices,
            "treasury": lambda: treasury(ids["treasury"], st["treasury"]),
            "cnn": lambda: cnn(st["cnn"])}
    for t in FUNDS:
        jobs[f"ssga {t}"] = lambda t=t: flows(t)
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
    etf_bad = [n for n in failed if n.startswith("ssga")]
    errors += [f"{n}: {e}" for n, e in failed.items() if not n.startswith(("fred", "ssga"))]
    if etf_bad:
        errors.append(f"ETF flows {len(etf_bad)}/{len(FUNDS)} failed: {', '.join(n.split()[1] for n in etf_bad)} "
                      f"({failed[etf_bad[0]].splitlines()[0]})")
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
    return s.diff() if col == "FEAR_GREED" else s.pct_change(fill_method=None)


def z(c):
    sd = c.iloc[-61:-1].std()                                   # vs prior 60 daily changes
    return c.iloc[-1] / sd if sd else float("nan")


def pc(x):
    return "n/a" if pd.isna(x) else "0.0%" if abs(x) < 5e-4 else f"{x:+.1%}"


def corr20(a, b, end=0):
    j = pd.concat([a, b], axis=1).dropna()
    j = j.iloc[:len(j) - end] if end else j
    return j.iloc[-20:].corr().iloc[0, 1]


def trend(r):
    """r: log relative price → 1W/1M/3M change, confirmed trend, trend it is moving to, sessions since the last change.
    The label changes only after CONFIRM sessions in a row, so a one-day swing around zero does not flip it."""
    r = r.dropna()
    if len(r) <= M3 + CONFIRM:
        return None
    a, b = r.diff(M1).dropna(), r.diff(M3).dropna()
    raw = [1 if x > 0 and y > 0 else 2 if x > 0 else 3 if y > 0 else 4 for x, y in zip(a.reindex(b.index), b)]
    cur = prev = raw[0]
    run, since = 0, 0
    for i, x in enumerate(raw):
        run = run + 1 if i and x == raw[i - 1] else 1
        since += 1
        if run >= CONFIRM and x != cur:
            prev, cur, since = cur, x, 0
    ch = lambda n: math.exp(r.iloc[-1] - r.iloc[-1 - n]) - 1
    return dict(w1=ch(W1), m1=ch(M1), m3=ch(M3), st=cur, nxt=raw[-1] if raw[-1] != cur else 0, prev=prev, since=since, run=run)


def big_picture(df, us):
    """the slow layer: sector and cross-asset rotation, ETF net flows, Fed liquidity"""
    s0, P = us[-1], df.loc[us].ffill()
    lg = lambda c: c.map(lambda v: math.log(v) if v > 0 else float("nan"))
    P = P[[*SECTORS, "SPY", "RSP", "IWM", "SPX", "SOX", "SX5E", "NIKKEI", "EURUSD", "USDJPY", "GOLD", "COPPER"]].apply(lg)

    sec, blank = [], dict(w1=None, m1=None, m3=None, st=0, nxt=0, prev=0, since=999, run=0)
    for t in FUNDS:
        x = dict(t=t, r1=float("nan"), f1w=None, f1m=None, fpc=None, fdate=None, was=None, **blank)
        if t in P and pd.notna(df[t].get(s0)):
            x["r1"] = math.exp(P[t].iloc[-1] - P[t].iloc[-2]) - 1
        if t in SECTORS:
            r = P[t] - P["SPY"]
            x.update(trend(r) or {})
            if x["st"]:                                         # (3M, 1M) one week ago, for the sector map
                x["was"] = [math.exp(r.iloc[-1 - W1] - r.iloc[-1 - W1 - n]) - 1 for n in (M3, M1)]
        f, aum = df[f"{t}_FLOW"].dropna(), df[f"{t}_AUM"].dropna()
        if len(f) >= M1 and len(aum) and (s0 - f.index[-1]).days <= 7:
            x.update(f1w=f.iloc[-W1:].sum(), f1m=f.iloc[-M1:].sum(), fpc=f.iloc[-M1:].sum() / aum.iloc[-1], fdate=f.index[-1])
        sec.append(x)
    sec.sort(key=lambda x: (x["t"] not in SECTORS, -(x["m1"] if x["m1"] is not None else -9)))

    cyc = P[[t for t in SECTORS if t not in DEFENSIVE]].mean(axis=1)
    pairs = {"경기민감 / 방어 섹터": cyc - P[sorted(DEFENSIVE)].mean(axis=1), "반도체 / S&P 500": P.SOX - P.SPX,
             "소형주 / 대형주": P.IWM - P.SPY, "동일가중 / 시총가중": P.RSP - P.SPY,
             "유럽 / 미국 (달러 기준)": P.SX5E + P.EURUSD - P.SPX, "일본 / 미국 (달러 기준)": P.NIKKEI - P.USDJPY - P.SPX,
             "금 / S&P 500": P.GOLD - P.SPX, "구리 / 금": P.COPPER - P.GOLD}
    rot = {k: x for k, x in ((k, trend(r)) for k, r in pairs.items()) if x}

    # weekly Fed figures come out the day after their date → a session only uses what was already published
    pub = lambda c: df[c].dropna()[lambda q: q.index < s0] if c != "RRP" else df[c].dropna()
    L_ = {c: pub(c) for c in ("FED_ASSETS", "TGA", "RRP")}
    net = pd.concat([L_["FED_ASSETS"], L_["TGA"], L_["RRP"]], axis=1).dropna()
    L_["NET"] = net.iloc[:, 0] - net.iloc[:, 1] - net.iloc[:, 2]
    ago = lambda q, off: (lambda p: p.iloc[-1] if len(p) else float("nan"))(q[q.index <= q.index[-1] - off])
    liq = [dict(id=c, good=good, last=q.iloc[-1], date=q.index[-1], w1=q.iloc[-1] - ago(q, pd.Timedelta(days=7)),
                m1=q.iloc[-1] - ago(q, pd.DateOffset(months=1)), m3=q.iloc[-1] - ago(q, pd.DateOffset(months=3)))
           for c, good in (("NET", 1), ("FED_ASSETS", 1), ("TGA", -1), ("RRP", -1))
           for q in [L_[c]] if len(q) > 1 and (s0 - q.index[-1]).days <= 21]
    return dict(sec=sec, rot=rot, liq=liq)


def eok(x):
    """$mn → 억 달러 text"""
    v = round(x / 100, 1) if abs(x) < 1000 else round(x / 100)
    return f"{v:+,}억 달러" if v else "0"


def big_lines(B):
    """takeaways for the slow layer: [(topic, [short lines])], short tags for the archive"""
    out, tags, rot = [], [], B["rot"]
    S = [x for x in B["sec"] if x["t"] in SECTORS and x["st"]]
    names = lambda q: ", ".join(f"{SEC_KO[x['t']]} {pc(x['m1'])}" for x in q)
    if S and "경기민감 / 방어 섹터" in rot:
        c, b = rot["경기민감 / 방어 섹터"], rot["동일가중 / 시총가중"]
        L1 = [{1: "경기민감 섹터가 방어 섹터를 계속 앞섬", 2: "경기민감 섹터가 다시 방어 섹터를 앞섬",
               3: "방어 섹터가 다시 경기민감 섹터를 앞섬", 4: "방어 섹터가 경기민감 섹터를 계속 앞섬"}[c["st"]]
              + f" (1M {pc(c['m1'])}, 3M {pc(c['m3'])})",
              f"강한 섹터: {names(S[:2])}", f"약한 섹터: {names(S[:-3:-1])}"]
        if abs(b["m1"]) >= 0.01:
            L1.append("초대형주가 평균 종목보다 강함" if b["m1"] < 0 else "초대형주보다 나머지 종목이 강함")
        out.append(("큰 흐름", L1))
        tags.append("경기민감 우위" if c["st"] < 3 else "방어 우위")
    ch = {}                                                     # new label → sectors that moved there in the last 5 sessions
    for x in S:
        if x["since"] < W1 and x["prev"] != x["st"]:
            ch.setdefault(x["st"], []).append(SEC_KO[x["t"]])
    if ch:
        out.append(("이번 주에 바뀐 섹터", [f"{TREND[k]}: {', '.join(v)}" for k, v in sorted(ch.items())]))
    F = {x["t"]: x for x in B["sec"] if x["f1m"] is not None}
    f = sorted((x for t, x in F.items() if t in SECTORS), key=lambda x: -x["f1m"])
    if len(f) >= 6:
        w = lambda q: ", ".join(f"{SEC_KO[x['t']]} {eok(abs(x['f1m']))[1:]}" for x in q)
        i, o = [x for x in f if x["f1m"] > 0][:2], [x for x in f if x["f1m"] < 0][:-3:-1]
        L3 = ([f"유입: {w(i)}"] if i else []) + ([f"유출: {w(o)}"] if o else [])
        etc = [f"{n} {eok(F[t]['f1m'])}" for t, n in (("SPY", "S&P 500(SPY)"), ("GLD", "금(GLD)")) if t in F]
        L3 += [", ".join(etc)] if etc else []
        div = [SEC_KO[x["t"]] for x in f if x["m1"] is not None and x["m1"] > 0.01 and x["fpc"] < -0.01]
        L3 += [f"시장보다 강한데 자금은 유출: {', '.join(div)}"] if div else []
        out.append(("ETF 자금 (1개월)", L3))
    n = next((x for x in B["liq"] if x["id"] == "NET"), None)
    if n and pd.notna(n["m1"]):
        k = n["m1"] / n["last"]
        out.append(("유동성", [f"연준 순유동성 {'증가' if k > 0.005 else '감소' if k < -0.005 else '제자리'}: "
                            f"{n['last'] / 1000:.2f}조 달러 (1M {n['m1'] * 10:+,.0f}억 달러)"]))
    return out, tags


def brief(df):
    """df: History columns by date (floats) → last US session, headline, takeaways by topic, archive tags, slow layer, regimes"""
    us = df["SPX"].dropna().index
    s0, df = us[-1], df[df.index <= us[-1]]                      # last US session

    # cross-asset: 1D change and z-score (stale series = market closed that day → skipped)
    xa = []
    for col in NAME:
        s = df[col].dropna()
        if len(s) > 60 and s.index[-1] == s0:
            c = chg(s, col)
            xa.append(dict(col=col, d=c.iloc[-1], z=z(c)))
    xa = pd.DataFrame(xa).set_index("col")
    g = lambda c, k="d": xa.loc[c, k] if c in xa.index else float("nan")
    B = big_picture(df, us)

    # correlation regimes — slow-moving, so reported only when the regime changes
    R = df[[*SECTORS, "SPY"]].loc[us].pct_change(fill_method=None)   # a gap = n/a, not 0%
    chgs = {c: chg(df[c], c).reindex(us) for c in ("SPX", "UST10Y", "DXY")}
    reg_sb = lambda x: "채권이 주식 하락을 방어" if x > 0.3 else "주식과 채권이 함께 움직임" if x < -0.3 else "뚜렷한 관계 없음"
    regime = [("S&P 500 / 10년물 금리", [corr20(chgs["SPX"], chgs["UST10Y"], e) for e in (0, 5, 21)]),
              ("S&P 500 / 달러지수", [corr20(chgs["SPX"], chgs["DXY"], e) for e in (0, 5, 21)])]
    if R["SPY"].count() > 60:
        avg = lambda e: (lambda m: (m.sum().sum() - len(m)) / (len(m) ** 2 - len(m)))(
            R[list(SECTORS)].iloc[:len(R) - e].iloc[-20:].corr())
        regime.append(("섹터 간 평균", [avg(e) for e in (0, 5, 21)]))

    # ---- last session: headline + short lines
    bp = lambda x: "0bp" if round(x) == 0 else f"{x:+.0f}bp"
    sz, spx, fg, day = g("SPX", "z"), g("SPX"), df["FEAR_GREED"].dropna(), []
    tone = ("급락" if sz <= -2 else "위험회피 장세" if sz <= -0.75 else "큰 방향성 없는 하루" if sz < 0.75
            else "위험선호 장세" if sz < 2 else "강한 랠리")
    dd = df["SPX"].dropna().iloc[-1] / df["SPX"].dropna().iloc[-252:].max() - 1
    head = (tone, f"S&P 500 {pc(spx)}, 나스닥 {pc(g('NASDAQ'))}." + (f" S&P 500은 52주 고점보다 {abs(dd):.0%} 낮은 수준입니다." if dd <= -0.05 else ""))
    d2, d10, tags = g("UST2Y"), g("UST10Y"), []
    if pd.notna(d2) and pd.notna(d10):
        lvl, slope = (d2 + d10) / 2, d10 - d2
        shape = ("금리 변동 미미" if abs(lvl) < 1 and abs(slope) < 2 else
                 f"금리 전반적으로 {'하락' if lvl < 0 else '상승'}" if abs(slope) < 2 else
                 ("불" if lvl < 0 else "베어") + (" 스티프닝" if slope > 0 else " 플래트닝"))
        day.append(f"{shape}: 2년물 {bp(d2)}, 10년물 {bp(d10)}")
        tags.append(shape)
    if len(fg) > 1 and (fg.iloc[-1] < 25 or fg.iloc[-1] > 75 or abs(fg.iloc[-1] - fg.iloc[-2]) >= 10):
        day.append(f"투자심리: Fear & Greed {fg.iloc[-2]:.0f} → {fg.iloc[-1]:.0f}"
                   + (" (극단적 공포)" if fg.iloc[-1] < 25 else " (극단적 탐욕)" if fg.iloc[-1] > 75 else ""))
    xo = xa.drop(index=["SPX", "NASDAQ", "SOX"], errors="ignore")
    xo = xo[xo.z.abs() >= 1.5].reindex(xo.z.abs().sort_values(ascending=False).index).dropna().head(2)
    if len(xo):
        big = [f"{KO[c]} {bp(x['d']) if c.startswith('UST') else pc(x['d'])}" for c, x in xo.iterrows()]
        day.append("평소보다 크게 움직인 자산: " + ", ".join(big))
        tags.append(big[0])
    if pd.notna(regime[0][1][0]) and reg_sb(regime[0][1][0]) != reg_sb(regime[0][1][1]):
        day.append(f"주식과 채권의 관계 변화: {reg_sb(regime[0][1][0])} (상관 {regime[0][1][1]:+.2f} → {regime[0][1][0]:+.2f})")
    for name, (now, _, m1) in regime[1:]:
        if pd.notna(now) and pd.notna(m1) and abs(now - m1) >= 0.25:
            day.append(f"한 달 새 상관 변화: {name} {m1:+.2f} → {now:+.2f}")
    big, btags = big_lines(B)
    return s0, head, big + ([("지난밤 시장", day)] if day else []), btags + tags, B, regime
