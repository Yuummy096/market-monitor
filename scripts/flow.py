"""
Market regime, the big flow, and what protects a stock portfolio right now. Shared by the website build; the last two
download their own ~3.5 years of closes.

regime          direction of the QQQ 60-day EMA: average daily change over the last 3 sessions. Made for dip buying: stay out while
                the market is falling, buy pullbacks once it stops, hold in an uptrend.
                Above +0.10% a day = uptrend until the slope is back under +0.05%; below −0.10% = downtrend until it is above 0;
                else sideways. From sideways a 20-day EMA rising more than 0.25% a day already counts as an uptrend (until it falls): marked as
                early until the 60-day line confirms. A notice comes at half way (HINT), before the regime itself changes.
                Studied 2026-12-30 on QQQ 2001–2026 and nine other index histories (NASDAQ from 1971, S&P 500 from 1950, KOSPI, Nikkei, DAX ...):
                - End of a downtrend at slope 0 instead of −0.05%: the low was broken again (2%+ within 60 sessions) in 19% of cases, not
                  32% (others 26%, not 34%), for a start about 1–2 points higher. About 50 other signals (price, VIX, Fear & Greed, credit,
                  breadth, correlations) only traded speed against safety along the same line.
                - The 10Y yield does add something: when it had fallen over the previous 3 months the low was broken in 12% of cases, when it had
                  risen in 32% (S&P 500 1962–99: 9% and 37%). Shown next to the regime, not part of the rule. Stock–yield and sector
                  correlations added nothing steady.
                - Second round, same day: 141 conditions on VIX, Fear & Greed, yields, correlations and credit were allowed to move each threshold, to
                  switch to faster averages or to change the regime early (about 52,000 settings), plus learned models. Judged on periods left out
                  of the choice they lowered the score; the best correlation rule was no better than the same signal at random times.
                  The early uptrend above is what held up: agreement with the visible trends 60.8% → 62.7% on QQQ, better in all 11 other series.
                - KNIFE: how often a dip (close under the 20-day mean − 1 sd) lost another 7% within 20 sessions.
                It filters out falling knives; it is no source of profit by itself: dips bought in sideways markets earned about 0% on average.
                The workbook's own score is still computed (sum), for reference.

risk appetite   four ratios, risky side first: Semis / S&P 500, cyclical / defensive sectors, high-yield bonds / Treasuries,
                S&P 500 / gold. Each is scaled to equal volatility and averaged into one line. Same four states as the sectors.
                Kept because their 3-month direction told bull from bear phases in 2004–14 and in 2015–26 alike; small caps, equal
                weight, Europe, Japan and copper/gold did not. It describes the market, it does not forecast it.
protection      60-day correlation of the S&P 500 with the 10Y yield, the dollar and gold, turned so that + means "gains when
                stocks fall". Above +0.2 = protects, below −0.2 = falls together. On S&P down days of the following 20 sessions the
                protecting state did better than the falling-together state in all three periods checked (2004–14, 2015–21, 2022–26).
"""
import math
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

import monitor as m

PARTS = {"semi": "반도체 / S&P 500", "cyc": "경기민감 / 방어 업종", "credit": "하이일드 회사채 / 국채", "gold": "S&P 500 / 금"}
HEDGE = {"bond": "채권", "usd": "달러", "gld": "금"}
WIN, LINE, KEEP = 60, 0.2, 520                                  # correlation window · state threshold · sessions published


def _adj(t, start):
    """dividend-adjusted close: bond funds pay out most of their return"""
    r = m.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{t}", params={
        "period1": int(start.timestamp()), "period2": int(pd.Timestamp.now().timestamp()) + 86400, "interval": "1d"}).json()["chart"]["result"][0]
    i = pd.to_datetime(r["timestamp"], unit="s", utc=True).tz_convert(m.ET).tz_localize(None).normalize()
    f = pd.Series(r["indicators"]["adjclose"][0]["adjclose"], i, dtype="float64") / pd.Series(r["indicators"]["quote"][0]["close"], i, dtype="float64")
    c = m._chart(t, start)[0]
    return c * f[~f.index.duplicated(keep="last")].reindex(c.index).ffill()


def fetch(end):
    start = pd.Timestamp(end) - pd.Timedelta(days=1300)
    plain = ["^GSPC", "^SOX", "GC=F", "DX-Y.NYB", "^TNX", *m.SECTORS]
    with ThreadPoolExecutor(12) as ex:
        a = {t: ex.submit(m._chart, t, start) for t in plain}
        b = {t: ex.submit(_adj, t, start) for t in ("HYG", "IEF")}
        C = pd.DataFrame({**{t: f.result()[0] for t, f in a.items()}, **{t: f.result() for t, f in b.items()}}).sort_index()
    return C


def history(C):
    """one row per US session: risk line and its state, the four ratios (log), the three protection correlations"""
    us = C["^GSPC"].dropna().index
    lg = np.log(C.drop(columns="^TNX")).reindex(us).ffill(limit=5)
    cyc = lg[[t for t in m.SECTORS if t not in m.DEFENSIVE]].mean(axis=1)
    H = pd.DataFrame({"semi": lg["^SOX"] - lg["^GSPC"], "cyc": cyc - lg[sorted(m.DEFENSIVE)].mean(axis=1),
                      "credit": lg["HYG"] - lg["IEF"], "gold": lg["^GSPC"] - lg["GC=F"]})
    d = H.diff()
    H["risk"] = (d / d.rolling(252, min_periods=120).std()).mean(axis=1, skipna=False).cumsum()
    ret = lambda c: C[c].dropna().pct_change(fill_method=None).reindex(us)   # own trading days, then S&P sessions
    spx, k = ret("^GSPC"), int(WIN * 0.8)
    H["bond"] = spx.rolling(WIN, min_periods=k).corr(C["^TNX"].dropna().diff().reindex(us))
    H["usd"] = -spx.rolling(WIN, min_periods=k).corr(ret("DX-Y.NYB"))
    H["gld"] = -spx.rolling(WIN, min_periods=k).corr(ret("GC=F"))
    return H


def ema(s, n):
    """TradingView ta.ema, same as update_monitor.py: SMA(n) seed, then a·price + (1−a)·prev"""
    e = s.astype(float).copy()
    e.iloc[:n - 1] = np.nan
    if len(s) >= n:
        e.iloc[n - 1] = s.iloc[:n].mean()
        e.iloc[n - 1:] = e.iloc[n - 1:].ewm(alpha=2 / (n + 1), adjust=False).mean()
    return e


ENTER, HALF, SPAN = 0.001, 0.0005, 3                            # slope per day that starts a trend · half way · sessions averaged
EARLY = 0.0025                                                  # slope of the 20-day EMA that starts an uptrend early


def regime(df):
    """df: QQQ, VIX, FEAR_GREED by date → slope of the EMA60 and regime (1 up, 0 sideways, −1 down) per US session"""
    c = df["QQQ"].dropna()
    r = pd.DataFrame({"c": c, "e20": ema(c, 20), "e60": ema(c, 60)})
    r["g"] = np.log(r.e60).diff(SPAN) / SPAN
    for k in ("FEAR_GREED", "VIX"):
        r[k] = df[k].dropna().reindex(df.index).ffill().reindex(c.index)
    r = r.dropna(subset=["g"])
    r["g20"] = np.log(r.e20).diff(SPAN) / SPAN
    st, cur, early = [], 0, False                               # cur: verdict of the 60-day line alone
    for g, g20 in zip(r.g, r.g20):
        cur = 1 if g > ENTER else -1 if g < -ENTER else 1 if cur == 1 and g > HALF else -1 if cur == -1 and g < 0 else 0
        early = True if cur == 0 and g20 > EARLY else early and g20 >= 0 and cur != -1
        st.append(1 if cur == 0 and early else cur)
    r["st"] = st
    r["hint"] = np.select([(r.st == 0) & (r.g > HALF), (r.st == 0) & (r.g < -HALF), (r.st == -1) & (r.g > -HALF), (r.st == 1) & (r.g <= HALF)], [1, 2, 3, 4], 0)
    r["prev"] = r.st.shift().where(r.st != r.st.shift()).ffill()   # the regime before this one
    r["y3"] = df["UST10Y"].dropna().reindex(df.index).ffill().reindex(c.index).diff(63)   # counted in stock sessions, as in the study
    r["days"] = r.groupby((r.st != r.st.shift()).cumsum()).cumcount() + 1
    # for reference: the score of 매매원칙_매매일지.xlsx (+1 / 0 / −1 each)
    sc = lambda up, dn: up.astype(int) - dn.astype(int)
    r["ma"] = sc((r.e20 > r.e60) & (r.c > r.e60), (r.e20 < r.e60) & (r.c < r.e60))
    r["fg"], r["vx"] = sc(r.FEAR_GREED > 50, r.FEAR_GREED < 20), sc(r.VIX < 13, r.VIX > 22)
    r["sum"] = r.ma + r.fg + r.vx
    return r


KNIFE = {1: (11, 85), 0: (25, 81), -1: (48, 40)}                 # QQQ 2001–2026: % of dips that lost another 7%, number of dips
HINT = {1: "상승 전환 조짐", 2: "하락 전환 조짐", 3: "하락세 둔화", 4: "60일선은 아직 확인 전"}
REGIME = {1: "상승추세", 0: "횡보장", -1: "하락추세"}


def states(r):
    """confirmed state on every date (same rule as monitor.trend, which only returns the last one)"""
    a, b = r.diff(m.M1), r.diff(m.M3)
    out, cur, run, prev = [], 0, 0, None
    for x, y in zip(a, b):
        s = 0 if pd.isna(x) or pd.isna(y) else 1 if x > 0 and y > 0 else 2 if x > 0 else 3 if y > 0 else 4
        run, prev = run + 1 if s == prev else 1, s
        cur = s if s and (not cur or run >= m.CONFIRM) else cur
        out.append(cur)
    return pd.Series(out, r.index)


def at(H, d):
    """what the site shows for session d"""
    h = H[H.index <= d]
    if not len(h) or h.index[-1] != d:
        return None
    t = m.trend(h["risk"])
    g = {k: float(h[k].iloc[-1]) for k in HEDGE}
    return dict(risk={k: t[k] for k in ("st", "nxt", "prev", "since", "run")},
                parts=[dict(id=k, **m.trend(h[k])) for k in PARTS],
                hedge={k: dict(v=v, st=1 if v > LINE else -1 if v < -LINE else 0) for k, v in g.items()})


def lines(F):
    r, n = F["risk"], sum(p["m1"] > 0 for p in F["parts"])
    says = {1: "위험자산이 계속 앞섬", 2: "위험자산으로 돌아오는 중", 3: "위험자산의 힘이 빠지는 중", 4: "안전자산이 계속 앞섬"}[r["st"]]
    by = lambda s: [HEDGE[k] for k, x in F["hedge"].items() if x["st"] == s]
    good, bad = by(1), by(-1)
    say = [f"{', '.join(good)}{'가' if good[-1] == '달러' else '이'} 막아주는 편"] if good else []
    say += [f"{', '.join(bad)}{'는' if bad[-1] == '달러' else '은'} 주식과 같이 빠지는 편"] if bad else []
    h = ". ".join(say) or "뚜렷하게 막아주는 자산 없음"
    return ("큰 흐름", f"{says}. 최근 1개월은 " + (f"4개 지표 중 {n}개에서 위험자산이 우위" if n < 4 else "4개 지표 모두 위험자산이 우위") if n else f"{says}. 최근 1개월은 4개 지표 모두 안전자산이 우위"), ("주가 하락 때", h)
