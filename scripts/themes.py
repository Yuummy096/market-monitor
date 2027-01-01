"""
Theme money: which US themes are drawing far more trading value than usual?  Shared by the website build and the PC script.

money ×   each stock's trading value (close × volume) ÷ its own median of the prior 20 sessions, averaged over the theme
          (geometric, so one huge stock cannot carry it), then ÷ the same ratio of the typical stock that day
          → 1.0 = normal for this kind of day, also on half-empty holiday sessions or on index-rebalancing days
signal    money ≥ 1.5×, theme beats SPY by more than 1%p, and at least half of its stocks do both (≥ 1.2× and ahead of SPY)
day N     N-th signal within 5 sessions · extended: the 5-session run is more than 3σ of the theme's own moves

  python scripts/themes.py              today's table
  python scripts/themes.py --backtest   what happened after past signals (bought at the next open)
To change a theme edit THEMES; a new ticker needs no other change. Prices are downloaded each time (~2s), nothing is stored.
"""
import math, sys, time
from concurrent.futures import ThreadPoolExecutor, wait

import numpy as np
import pandas as pd

import monitor as m

THEMES = {                                                      # Korean name, English name, tickers
    "반도체": ("Semis", "NVDA AVGO AMD TSM INTC QCOM ARM MRVL TXN"),
    "반도체 장비": ("Semi Equipment", "ASML AMAT LRCX KLAC TER ENTG ONTO"),
    "메모리·스토리지": ("Memory & Storage", "MU SNDK WDC STX"),
    "광통신·네트워크": ("Optical & Networking", "ANET CIEN LITE COHR CRDO ALAB AAOI GLW"),
    "AI 데이터센터": ("AI Data Centers", "CRWV NBIS IREN APLD CIFR ORCL DELL SMCI"),
    "전력 인프라": ("Power Infra", "VRT ETN PWR GEV NVT POWL HUBB"),
    "원전·우라늄": ("Nuclear & Uranium", "CCJ OKLO SMR NNE LEU UEC BWXT CEG VST"),
    "로봇·자동화": ("Robotics", "ISRG ROK SYM PATH CGNX SERV"),
    "양자컴퓨터": ("Quantum", "IONQ RGTI QBTS QUBT QNT INFQ"),
    "방산": ("Defense", "LMT RTX NOC GD LHX HII"),
    "드론": ("Drones", "AVAV KTOS ONDS RCAT UMAC"),
    "우주": ("Space", "SPCX RKLB ASTS LUNR PL RDW FLY"),
    "사이버보안": ("Cybersecurity", "CRWD PANW ZS FTNT NET S OKTA"),
    "AI 소프트웨어": ("AI Software", "PLTR NOW SNOW DDOG MDB CRM AI"),
    "크립토": ("Crypto", "COIN MSTR MARA RIOT CLSK HOOD CRCL"),
    "비만치료제": ("Obesity Drugs", "LLY NVO VKTX AMGN GPCR"),
    "바이오": ("Biotech", "VRTX REGN GILD MRNA BIIB ALNY CRSP"),
    "전기차·리튬": ("EV & Lithium", "TSLA RIVN LCID ALB SQM LAC"),
    "태양광·수소": ("Solar & Hydrogen", "FSLR ENPH NXT RUN SEDG BE PLUG"),
    "희토류·핵심광물": ("Rare Earths", "MP USAR CRML UAMY TMC"),
    "금광": ("Gold Miners", "NEM AEM B KGC GFI AU WPM"),
}
EN = {k: v[0] for k, v in THEMES.items()}
THEMES = {k: v[1].split() for k, v in THEMES.items()}
MONEY, XS, STOCK, HALF, HOT, MINTV = 1.5, 0.01, 1.2, 0.5, 3, 5e6    # MINTV: stocks trading under $5mn a day are left out


def fetch(start, deadline=20):
    """close and volume of every theme stock, in parallel; whatever has not arrived by the deadline is left out"""
    tick = sorted({t for v in THEMES.values() for t in v} | {"SPY"})
    ex = ThreadPoolExecutor(16)
    futs = {ex.submit(m._chart, t, start): t for t in tick}
    done, _ = wait(futs, timeout=deadline)
    ex.shutdown(wait=False, cancel_futures=True)
    got = {futs[f]: f.result() for f in done if not f.exception()}
    if "SPY" not in got or len(got) < 0.8 * len(tick):
        raise RuntimeError(f"theme prices: only {len(got)} of {len(tick)} stocks arrived")
    C, V = (pd.DataFrame({t: x[i] for t, x in got.items()}).sort_index() for i in (0, 1))
    return C[C.SPY.notna()], V.reindex(C.index[C.SPY.notna()])


def panel(C, V, themes=None, bench="SPY", mintv=MINTV):
    """every measure for all sessions at once: {name: DataFrame(date × theme)}, stock-level money and strength
    (kr.py uses it for Korean themes against KOSPI)"""
    themes = themes or THEMES
    st = [t for t in C if t != bench]
    TV = (C * V)[st]
    TV = TV.where(TV > 0)
    base = TV.shift(1).rolling(20, min_periods=15).median()
    ok = (base > mintv) & TV.notna()
    money = (TV / base).where(ok)
    money = money.div(money.median(axis=1), axis=0)
    R = C.pct_change(fill_method=None)
    xs = R[st].sub(R[bench], axis=0).where(ok)
    inn = (money >= STOCK) & (xs > 0)
    T = {k: [t for t in v if t in st] for k, v in themes.items()}
    th = lambda f: pd.DataFrame({k: f(v) for k, v in T.items()})
    n = th(lambda v: ok[v].sum(axis=1))
    live = n >= 3
    P = dict(n=n, live=live, x=th(lambda v: np.exp(np.log(money[v]).mean(axis=1))).where(live), k=th(lambda v: inn[v].sum(axis=1)),
             d1=th(lambda v: xs[v].mean(axis=1)).where(live), tv=th(lambda v: TV[v].where(ok[v]).sum(axis=1)) / 1e6)
    lvl = (1 + P["d1"].fillna(0)).cumprod().where(live)         # strength vs SPY
    P["lvl"] = lvl
    P["w1"], P["m1"] = lvl / lvl.shift(m.W1) - 1, lvl / lvl.shift(m.M1) - 1
    P["sig"] = (P["x"] >= MONEY) & (P["d1"] > XS) & (P["k"] >= HALF * n) & live
    P["day"] = P["sig"].rolling(5, min_periods=1).sum()
    P["hot"] = P["w1"] / (P["d1"].rolling(60, min_periods=30).std() * 5 ** 0.5) > HOT
    P["money"] = money
    return P, money.where(inn), xs


def table(P, inn, d, themes=None):
    """themes of session d, most money first"""
    if d not in P["x"].index:
        return []
    out = []
    for k in P["x"].columns[P["x"].loc[d].notna()]:
        g = lambda c: P[c].at[d, k]
        s = P["lvl"][k].loc[:d].dropna()
        lead = inn.loc[d].reindex((themes or THEMES)[k]).dropna().sort_values(ascending=False)
        out.append(dict(n=k, x=round(float(g("x")), 2), d1=float(g("d1")), k=int(g("k")), of=int(g("n")), w1=float(g("w1")), m1=float(g("m1")),
                        st=(m.trend(s.map(math.log)) or {}).get("st", 0), tv=round(float(g("tv"))), day=int(g("day")) if g("sig") else 0,
                        hot=bool(g("hot")), top=list(lead.index[:3])))
    return sorted(out, key=lambda r: -r["x"])


def by_day(days, start=None):
    """{date: table} for the given sessions; warm-up for the 3-month trend included"""
    days = pd.DatetimeIndex(days)
    P, inn, _ = panel(*fetch(start or days[0] - pd.Timedelta(days=300)))
    return {d: table(P, inn, d) for d in days}


def signals(rows):
    return [r for r in rows if r["day"]]


# ================================================================ check: what happened after past signals
def backtest():
    C, V = fetch(pd.Timestamp("2021-01-01"), 60)
    P, _, _ = panel(C, V)
    O = {}
    for t in C:                                                 # opens: a signal is known after the close → bought at the next open
        r = m.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{t}", params={"period1": 1609459200, "period2": int(time.time()), "interval": "1d"}).json()["chart"]["result"][0]
        i = pd.to_datetime(r["timestamp"], unit="s", utc=True).tz_convert(m.ET).tz_localize(None).normalize()
        O[t] = pd.Series(r["indicators"]["quote"][0]["open"], i, dtype="float64")[lambda s: ~s.index.duplicated()]
    O = pd.DataFrame(O).reindex(C.index)
    print(f"{C.index[0]:%Y-%m-%d} ~ {C.index[-1]:%Y-%m-%d} · equal-weight theme vs SPY, minus the theme's own average (themes were chosen in hindsight)")
    F = {}
    for h in (1, 5, 10, 20):
        f = (C.shift(-h) / O.shift(-1) - 1)
        f = pd.DataFrame({k: f[[t for t in v if t in f]].mean(axis=1) for k, v in THEMES.items()}).sub(f.SPY, axis=0).where(P["live"])
        F[h] = f - f.mean()
    up = P["d1"] > XS
    for name, q in {"signal": P["sig"], "  first day": P["sig"] & (P["day"] == 1), "  day 2+": P["sig"] & (P["day"] >= 2), "  extended": P["sig"] & P["hot"],
                    "  not extended": P["sig"] & ~P["hot"], "  without Quantum": P["sig"].assign(양자컴퓨터=False), "up >1%p, no money (<1.1×)": up & (P["x"] < 1.1)}.items():
        o = []
        for h, f in F.items():
            x = f.where(q).stack().dropna()
            o.append(f"{h}d {x.mean() * 100:+.2f}%p win {(x > 0).mean():.0%}")
        x = F[10].where(q).stack().dropna()
        yr = x.groupby(x.index.get_level_values(0).year).mean() * 100
        print(f"{name:26s} n={int(q.sum().sum()):5d} | " + " | ".join(o) + " | 10d by year " + " ".join(f"{y % 100}:{v:+.1f}" for y, v in yr.items()))


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if "--backtest" in sys.argv:
        backtest()
    else:
        P, inn, _ = panel(*fetch(pd.Timestamp.now().normalize() - pd.Timedelta(days=300)))
        for r in table(P, inn, P["x"].index[-1]):
            print(f"{EN[r['n']]:22s} {r['x']:.2f}×  1D {r['d1']:+.1%}  {r['k']}/{r['of']}  1W {r['w1']:+.1%}  1M {r['m1']:+.1%}  "
                  f"{m.TREND.get(r['st'], ''):2s} {'DAY ' + str(r['day']) if r['day'] else ''} {'extended' if r['hot'] else ''} {','.join(r['top'])}")
