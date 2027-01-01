"""
Korean market tab: main assets, key summary, theme money, ETF money.  Written to data/kr.js (latest KEEP sessions, rebuilt from prices on every run).

money ×, signals and trends follow themes.py, measured against KOSPI.  Returns (1D/1W/1M) are the plain returns, not relative to KOSPI.
Prices and volumes: Yahoo Finance = KRX regular session (NXT trading is not included).  USD/KRW is taken around 15:30 Seoul time.
Investor flows (foreigners, institutions, individuals) come from kiwoom.py, stay on this PC and are never part of this file.

  python scripts/kr.py        rebuild data/kr.js and print the latest session
To change a theme or an ETF edit THEMES / ETFS (KOSDAQ stocks end in .Q); nothing else needs to change.
"""
import math, sys
from concurrent.futures import ThreadPoolExecutor, wait

import pandas as pd

import monitor as m
import themes as th

_T = {                                                          # theme: code+name, KOSDAQ stocks marked with .Q
    "메모리·파운드리": "005930 삼성전자, 000660 SK하이닉스, 402340 SK스퀘어, 000990 DB하이텍, 080220.Q 제주반도체",
    "HBM·후공정 장비": "042700 한미반도체, 089030.Q 테크윙, 039030.Q 이오테크닉스, 031980.Q 피에스케이홀딩스, 003160 디아이, 232140.Q 와이씨, 064290.Q 인텍플러스",
    "전공정 장비": "036930.Q 주성엔지니어링, 240810.Q 원익IPS, 403870.Q HPSP, 095610.Q 테스, 319660.Q 피에스케이, 084370.Q 유진테크, 089970.Q 브이엠, 281820 케이씨텍",
    "반도체 소재·부품": "058470.Q 리노공업, 095340.Q ISC, 064760.Q 티씨케이, 357780.Q 솔브레인, 005290.Q 동진쎄미켐, 014680 한솔케미칼, 166090.Q 하나머티리얼즈",
    "PCB·기판": "009150 삼성전기, 011070 LG이노텍, 007660 이수페타시스, 353200 대덕전자, 222800.Q 심텍, 007810 코리아써키트, 356860.Q 티엘비",
    "전력기기·전선": "267260 HD현대일렉트릭, 298040 효성중공업, 010120 LS ELECTRIC, 062040 산일전기, 103590 일진전기, 001440 대한전선, 006260 LS",
    "원전": "034020 두산에너빌리티, 052690 한전기술, 000720 현대건설, 083650.Q 비에이치아이, 032820.Q 우리기술",
    "방산": "012450 한화에어로스페이스, 079550 LIG디펜스앤에어로스페이스, 064350 현대로템, 047810 한국항공우주, 272210 한화시스템, 103140 풍산",
    "조선": "329180 HD현대중공업, 042660 한화오션, 010140 삼성중공업, 009540 HD한국조선해양, 443060 HD현대마린솔루션, 082740 한화엔진, 071970 HD현대마린엔진",
    "우주": "099320.Q 쎄트렉아이, 189300.Q 인텔리안테크, 295310.Q 에이치브이엠, 347700.Q 스피어",
    "2차전지": "373220 LG에너지솔루션, 006400 삼성SDI, 096770 SK이노베이션, 051910 LG화학, 247540.Q 에코프로비엠, 086520.Q 에코프로, 003670 포스코퓨처엠, 066970 엘앤에프",
    "자동차": "005380 현대차, 000270 기아, 012330 현대모비스, 307950 현대오토에버, 204320 HL만도, 018880 한온시스템, 161390 한국타이어앤테크놀로지",
    "로봇": "277810.Q 레인보우로보틱스, 454910 두산로보틱스, 108490.Q 로보티즈, 058610.Q 에스피지, 090710.Q 휴림로봇, 319400.Q 현대무벡스, 466100.Q 클로봇",
    "바이오": "207940 삼성바이오로직스, 068270 셀트리온, 196170.Q 알테오젠, 141080.Q 리가켐바이오, 298380.Q 에이비엘바이오, 028300.Q HLB, 000100 유한양행, 326030 SK바이오팜",
    "비만치료제": "128940 한미약품, 087010.Q 펩트론, 347850.Q 디앤디파마텍, 226950.Q 올릭스, 456160.Q 지투지바이오, 000250.Q 삼천당제약",
    "은행": "105560 KB금융, 055550 신한지주, 086790 하나금융지주, 316140 우리금융지주, 024110 기업은행, 138930 BNK금융지주, 323410 카카오뱅크",
    "증권": "006800 미래에셋증권, 071050 한국금융지주, 016360 삼성증권, 039490 키움증권, 005940 NH투자증권",
    "화장품": "278470 에이피알, 090430 아모레퍼시픽, 483650 달바글로벌, 257720.Q 실리콘투, 161890 한국콜마, 192820 코스맥스, 051900 LG생활건강",
    "엔터": "352820 하이브, 041510.Q 에스엠, 035900.Q JYP Ent., 122870.Q 와이지엔터테인먼트",
    "인터넷·AI 서비스": "035420 NAVER, 035720 카카오, 018260 삼성에스디에스, 064400 LG씨엔에스",
    "태양광·신재생": "009830 한화솔루션, 010060 OCI홀딩스, 322000 HD현대에너지솔루션, 475150 SK이터닉스, 112610 씨에스윈드",
    "광통신·네트워크": "010170.Q 대한광통신, 218410.Q RFHIC, 050890.Q 쏠리드, 138080.Q 오이솔루션, 069540.Q 빛과전자, 046970.Q 우리로",
    "건설": "047040 대우건설, 006360 GS건설, 375500 DL이앤씨, 028050 삼성E&A",
}
_E = ("069500 KODEX 200, 122630 KODEX 레버리지, 114800 KODEX 인버스, 252670 KODEX 200선물인버스2X, 229200 KODEX 코스닥150, 233740 KODEX 코스닥150레버리지, "
      "251340 KODEX 코스닥150선물인버스, 091160 KODEX 반도체, 395160 KODEX AI반도체TOP2플러스, 0167A0 SOL AI반도체TOP2플러스, 396500 TIGER 반도체TOP10, "
      "471990 KODEX AI반도체핵심장비, 455850 SOL AI반도체소부장, 494310 KODEX 반도체레버리지, 0193T0 KODEX SK하이닉스단일종목레버리지, 0193W0 KODEX 삼성전자단일종목레버리지, "
      "487240 KODEX AI전력핵심설비, 0117V0 TIGER 코리아AI전력기기TOP3플러스, 0091P0 TIGER 코리아원자력, 449450 PLUS K방산, 466920 SOL 조선TOP3플러스, 305720 KODEX 2차전지산업, "
      "364980 TIGER 2차전지TOP10, 091180 KODEX 자동차, 445290 KODEX 로봇액티브, 244580 KODEX 바이오, 091170 KODEX 은행, 102970 KODEX 증권, 228790 TIGER 화장품, 117700 KODEX 건설, 161510 PLUS 고배당주")


def _split(s):
    return [x.strip().split(" ", 1) for x in s.split(",")]


THEMES = {k: [c[:6] for c, _ in _split(v)] for k, v in _T.items()}
NAMES = {c[:6]: n for v in _T.values() for c, n in _split(v)}
YAHOO = {c[:6]: c[:6] + (".KQ" if c.endswith(".Q") else ".KS") for v in _T.values() for c, _ in _split(v)}
ETFS = dict(_split(_E))
YAHOO |= {c: c + ".KS" for c in ETFS} | {"KOSPI": "^KS11", "KOSDAQ": "^KQ11"}
ASSETS = {"KOSPI": ("KOSPI", "Indices"), "KOSDAQ": ("KOSDAQ", "Indices"), "005930": ("Samsung Electronics", "Large Caps"), "000660": ("SK hynix", "Large Caps"), "USDKRW": ("USD/KRW", "FX")}
MINTV, KEEP, KST = 5e9, 20, "Asia/Seoul"                         # MINTV: stocks trading under ₩5bn a day are left out


# ================================================================ data
def last_close():
    """last date whose KRX regular session is surely over"""
    now = pd.Timestamp.now(tz=KST)
    return (now.normalize() - pd.Timedelta(days=0 if now.hour >= 16 else 1)).tz_localize(None)


def won():
    """USD/KRW around the 15:30 Seoul close: middle of the 15:00-16:00 bar (Yahoo's own daily bar ends at midnight in London)"""
    r = m.get("https://query1.finance.yahoo.com/v8/finance/chart/KRW=X", params={"range": "2y", "interval": "60m"}).json()["chart"]["result"][0]
    q, i = r["indicators"]["quote"][0], pd.to_datetime(r["timestamp"], unit="s", utc=True).tz_convert(KST)
    s = pd.DataFrame({"o": q["open"], "c": q["close"]}, i, dtype="float64").mean(axis=1, skipna=False).dropna()
    s = s[s.index.hour == 15]
    s.index = s.index.tz_localize(None).normalize()
    return s[~s.index.duplicated(keep="last")]


def fetch(start, deadline=40):
    """close and volume of everything on the tab; a few missing stocks are fine, missing indices are not"""
    ex = ThreadPoolExecutor(16)
    futs = {ex.submit(m._chart, y, start): k for k, y in YAHOO.items()}
    fx = ex.submit(won)
    done, _ = wait([*futs, fx], timeout=deadline)
    ex.shutdown(wait=False, cancel_futures=True)
    got = {futs[f]: f.result() for f in done if f is not fx and not f.exception()}
    if not {"KOSPI", "KOSDAQ", "005930", "000660"} <= set(got) or len(got) < 0.9 * len(YAHOO):
        raise RuntimeError(f"Korean prices: only {len(got)} of {len(YAHOO)} arrived")
    C, V = (pd.DataFrame({k: x[i] for k, x in got.items()}).sort_index() for i in (0, 1))
    day = C.KOSPI.notna() & (V["005930"] > 0) & (C.index <= last_close())          # real sessions only
    C, V = C[day], V.reindex(C.index)[day]
    e = C.index[-1]
    if C.loc[e].notna().mean() < 0.9:                           # the newest session has not fully arrived yet
        C, V = C.iloc[:-1], V.iloc[:-1]
    C["USDKRW"] = fx.result().reindex(C.index) if fx in done and not fx.exception() else float("nan")
    return C, V


# ================================================================ one session
num = lambda x, nd=4: None if x is None or pd.isna(x) or math.isinf(x) else round(float(x), nd)
pc = m.pc


def asset(C, k, d):
    s = C[k].loc[:d].dropna()
    if len(s) < 62 or s.index[-1] != d:
        return None
    chg = lambda n: num(s.iloc[-1] / s.iloc[-1 - n] - 1) if len(s) > n else None      # sessions, the same as in the theme and ETF tables
    y = s[s.index <= d - pd.DateOffset(years=1)]
    r = s.pct_change(fill_method=None).dropna()
    return dict(id=k, n=ASSETS[k][0], g=ASSETS[k][1], u="%", d1=num(r.iloc[-1]), z=num(m.z(r), 2),
                w1=chg(m.W1), m1=chg(m.M1), y1=num(s.iloc[-1] / y.iloc[-1] - 1) if len(y) else None)


def headline(a, high):
    k, q = a["KOSPI"]["d1"], a["KOSDAQ"]["d1"]
    up, dn, B = lambda x: x >= 0.005, lambda x: x <= -0.005, 0.02
    h = ("강한 랠리" if k >= B and q >= B else "급락" if k <= -B and q <= -B else "코스피·코스닥 동반 상승" if up(k) and up(q) else "코스피·코스닥 동반 하락" if dn(k) and dn(q)
         else "코스닥만 강했던 날" if up(q) else "코스피만 강했던 날" if up(k) else "코스피가 밀린 날" if dn(k) else "코스닥이 밀린 날" if dn(q) else "큰 방향성 없는 하루")
    return [h, f"KOSPI {pc(k)}, KOSDAQ {pc(q)}. " + ("KOSPI는 52주 최고 종가입니다." if high > -5e-4 else f"KOSPI는 52주 최고 종가보다 {abs(high):.0%} 낮은 수준입니다.")]


def session(C, P, inn, R, MX, d):
    a = {k: x for k in ASSETS if (x := asset(C, k, d))}
    K = C.KOSPI.loc[:d].iloc[-252:]
    ret = lambda k, n: num(R["lvl"][k].loc[:d].pipe(lambda s: s.iloc[-1] / s.iloc[-1 - n] - 1 if len(s) > n else None))
    T = []
    for r in th.table(P, inn, d, THEMES):
        s = m.trend(R["rel"][r["n"]].loc[:d]) or dict(st=0, nxt=0, run=0, prev=0, since=99)
        T.append(dict(n=r["n"], x=r["x"], k=r["k"], of=r["of"], day=r["day"], hot=r["hot"], top=[NAMES[c] for c in r["top"]],
                      d1=ret(r["n"], 1), w1=ret(r["n"], m.W1), m1=ret(r["n"], m.M1),
                      st=s["st"], nx=s["nxt"], run=min(s["run"], m.CONFIRM - 1), pv=s["prev"] if s["since"] < m.W1 and s["prev"] != s["st"] else 0))
    i = C.index.get_loc(d)
    chg = lambda c, n: num(C[c].iloc[i] / C[c].iloc[i - n] - 1)
    S = {c: [num(P["money"].at[d, c], 2), chg(c, 1), chg(c, m.W1), chg(c, m.M1)] for c in NAMES if c in C and pd.notna(C.at[d, c])}
    E = [[c, num(MX["x"].at[d, c], 2), chg(c, 1), chg(c, m.W1), chg(c, m.M1), num(MX["tv"].at[d, c] / 1e8, 0)] for c in ETFS if c in C and pd.notna(MX["x"].at[d, c])]
    E.sort(key=lambda e: -e[1])

    L = []
    up, n = sum(s[1] > 0 for s in S.values() if s[1] is not None), sum(s[1] is not None for s in S.values())
    k, q = a["KOSPI"], a["KOSDAQ"]
    gap = q["m1"] - k["m1"]
    L.append(["Market", f"최근 1개월 KOSPI {pc(k['m1'])}, KOSDAQ {pc(q['m1'])}로 {'비슷함' if abs(gap) < .01 else ('코스닥' if gap > 0 else '코스피') + f'이 {abs(gap) * 100:.0f}%p 앞섬'}. 테마 종목 {n}개 중 {up}개 상승".replace("코스피이", "코스피가")])
    if {"005930", "000660"} <= set(a):
        L.append(["Semis", f"삼성전자 {pc(a['005930']['d1'])}, SK하이닉스 {pc(a['000660']['d1'])}. 1개월은 {pc(a['005930']['m1'])}, {pc(a['000660']['m1'])}"])
    sig = th.signals(T)
    if T:
        L.append(["Themes", ", ".join(f"{r['n']} {r['x']:.1f}배({'첫날' if r['day'] == 1 else str(r['day']) + '일째'}{', 과열' if r['hot'] else ''})" for r in sig[:3]) + "에 자금 몰림" if sig
                  else f"뚜렷하게 몰린 테마 없음. 거래대금 1위는 {T[0]['n']} {T[0]['x']:.1f}배 ({pc(T[0]['d1'])})"])
        o = sorted((r for r in T if r["m1"] is not None), key=lambda r: -r["m1"])
        L.append(["Trend", f"최근 1개월 강한 곳은 {o[0]['n']} {pc(o[0]['m1'])}, {o[1]['n']} {pc(o[1]['m1'])}. 약한 곳은 {o[-1]['n']} {pc(o[-1]['m1'])}, {o[-2]['n']} {pc(o[-2]['m1'])}"])
    if E:
        b = [e for e in E if e[1] >= th.MONEY][:3]
        L.append(["ETFs", "평소보다 거래대금이 몰린 ETF는 " + ", ".join(f"{ETFS[e[0]]} {e[1]:.1f}배" for e in b) if b else f"평소보다 크게 몰린 ETF 없음. 1위는 {ETFS[E[0][0]]} {E[0][1]:.1f}배"])
    if "USDKRW" in a:
        w = a["USDKRW"]
        L.append(["FX", f"USD/KRW {pc(w['d1'])}, 1개월 {pc(w['m1'])}. 1개월 기준 " + ("원화 약세" if w["m1"] > .005 else "원화 강세" if w["m1"] < -.005 else "원화는 제자리")])
    return dict(d=f"{d:%Y-%m-%d}", head=headline(a, K.iloc[-1] / K.max() - 1), lines=L, a=list(a.values()),
                b=[chg("KOSPI", 1), chg("KOSPI", m.W1), chg("KOSPI", m.M1)], t=T, s=S, e=E)


def compute(C, V, keep=KEEP):
    st = [c for c in NAMES if c in C]
    P, inn, _ = th.panel(C[["KOSPI", *st]], V, THEMES, "KOSPI", MINTV)
    r = C[st].pct_change(fill_method=None)
    avg = pd.DataFrame({k: r[[c for c in v if c in st]].mean(axis=1) for k, v in THEMES.items()})
    lvl = (1 + avg.fillna(0)).cumprod()                         # equal-weight theme, all of its stocks
    R = dict(lvl=lvl, rel=lvl.div(C.KOSPI / C.KOSPI.iloc[0], axis=0).map(math.log))        # plain, and against KOSPI (for the trend state)
    et = [c for c in ETFS if c in C]
    tv = (C * V)[et]
    tv = tv.where(tv > 0)
    x = tv / tv.shift(1).rolling(20, min_periods=15).median()
    MX = dict(tv=tv, x=x.div(x.median(axis=1), axis=0))         # ÷ the typical ETF of the day, like the stocks
    return [session(C, P, inn, R, MX, d) for d in C.index[-keep:]]


def update():
    """data/kr.js; raises when the download is not good enough → the site keeps its last version"""
    import build
    C, V = fetch(pd.Timestamp.now().normalize() - pd.Timedelta(days=430))
    days = compute(C, V)
    last = {k: num(C[k].iloc[-1], 2) for k in ASSETS if k in C}
    p = build.DATA / "kr.js"
    old = build.read(p) if p.exists() else {}
    if old.get("days") and old["days"][-1]["d"] > days[-1]["d"]:
        raise RuntimeError("Korean prices are older than what the site already shows")
    new = dict(days=days, last=last, names=NAMES, etfs=ETFS, themes=THEMES)
    if {k: old.get(k) for k in new} != new:
        build.js(p, "MM.kr", {**new, "at": f"{pd.Timestamp.now(tz=KST):%Y-%m-%dT%H:%M}"})
    return new


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    K = update()
    D = K["days"][-1]
    print(D["d"], *D["head"], sep=" | ")
    for h, t in D["lines"]:
        print(f"  {h}: {t}")
    for r in D["t"]:
        print(f"  {r['n']:14s} {r['x']:.2f}× 1D {pc(r['d1'])} 1W {pc(r['w1'])} 1M {pc(r['m1'])} {r['k']}/{r['of']} {m.TREND.get(r['st'], '')} {r['day'] or ''} {','.join(r['top'])}")
