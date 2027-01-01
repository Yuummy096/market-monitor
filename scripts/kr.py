"""
Korean market tab: main assets, key summary, theme money, ETF money.
data/kr.js = list of sessions, names, latest levels · data/kr/YYYY-MM.js = the sessions of a month.  A run adds new sessions and re-checks the last REBUILD;
the past year is recomputed only when themes, ETFs or RULES change (themes of today are then applied to the past as well).

money ×, signals and trends follow themes.py, measured against KOSPI.  Returns (1D/1W/1M) are the plain returns, not relative to KOSPI.
Prices and volumes: Yahoo Finance = KRX regular session (NXT trading is not included).  USD/KRW is taken around 15:30 Seoul time.
Investor flows (foreigners, institutions, individuals) come from kiwoom.py, stay on this PC and are never part of this file.

  python scripts/kr.py        update and print the latest session
To change a theme or an ETF edit THEMES / ETFS (KOSDAQ stocks end in .Q); nothing else needs to change.
"""
import hashlib, json, math, sys
from concurrent.futures import ThreadPoolExecutor, wait

import pandas as pd

import monitor as m
import themes as th

_T = {                                                          # theme: code+name, KOSDAQ stocks marked with .Q
    "메모리·파운드리·팹리스": "000660 SK하이닉스, 005930 삼성전자, 402340 SK스퀘어, 080220.Q 제주반도체, 440110.Q 파두, 000990 DB하이텍, 490470.Q 세미파이브, 399720.Q 가온칩스, 200710.Q 에이디테크놀로지, 032580.Q 피델릭스",
    "HBM·후공정 장비": "042700 한미반도체, 031980.Q 피에스케이홀딩스, 092870.Q 엑시콘, 039030.Q 이오테크닉스, 232140.Q 와이씨, 089030.Q 테크윙, 003160 디아이, 064290.Q 인텍플러스, 253590.Q 네오셈, 089890.Q 코세스, 053610.Q 프로텍",
    "전공정 장비": "036930.Q 주성엔지니어링, 403870.Q HPSP, 240810.Q 원익IPS, 095610.Q 테스, 281820 케이씨텍, 319660.Q 피에스케이, 089970.Q 브이엠, 084370.Q 유진테크, 122640.Q 예스티, 083450.Q GST, 036810.Q 에프에스티, 079370.Q 제우스",
    "반도체 소재·부품": "058470.Q 리노공업, 095340.Q ISC, 131290.Q 티에스이, 281740.Q 레이크머티리얼즈, 183300.Q 코미코, 064760.Q 티씨케이, 005290.Q 동진쎄미켐, 014680 한솔케미칼, 357780.Q 솔브레인, 074600.Q 원익QnC, 101490.Q 에스앤에스텍, 166090.Q 하나머티리얼즈, 102710.Q 이엔에프테크놀로지",
    "PCB·기판": "009150 삼성전기, 353200 대덕전자, 222800.Q 심텍, 011070 LG이노텍, 007660 이수페타시스, 356860.Q 티엘비, 007810 코리아써키트, 323280.Q 태성, 420770.Q 기가비스, 195870 해성디에스, 090460 비에이치, 219130.Q 타이거일렉",
    "전력기기·전선": "267260 HD현대일렉트릭, 298040 효성중공업, 010120 LS ELECTRIC, 006260 LS, 001440 대한전선, 006340 대원전선, 062040 산일전기, 000500 가온전선, 103590 일진전기, 229640 LS에코에너지, 033100.Q 제룡전기",
    "원전": "034020 두산에너빌리티, 015760 한국전력, 000720 현대건설, 032820.Q 우리기술, 052690 한전기술, 083650.Q 비에이치아이, 051600 한전KPS, 006910.Q 보성파워텍, 046120.Q 오르비텍, 105840 우진, 094820.Q 일진파워",
    "방산": "012450 한화에어로스페이스, 079550 LIG디펜스앤에어로스페이스, 272210 한화시스템, 064350 현대로템, 047810 한국항공우주, 103140 풍산, 214430.Q 아이쓰리시스템, 484870 엠앤씨솔루션, 077970 STX엔진, 065450.Q 빅텍, 010820 퍼스텍, 003570 SNT다이내믹스",
    "조선": "329180 HD현대중공업, 009540 HD한국조선해양, 010140 삼성중공업, 042660 한화오션, 082740 한화엔진, 443060 HD현대마린솔루션, 071970 HD현대마린엔진, 017960 한국카본, 097230 HJ중공업, 014620.Q 성광벤드, 023160.Q 태광, 033500.Q 동성화인텍",
    "우주": "347700.Q 스피어, 295310.Q 에이치브이엠, 211270.Q AP위성, 099320.Q 쎄트렉아이, 189300.Q 인텔리안테크, 451760.Q 컨텍, 274090.Q 켄코아에어로스페이스, 462350.Q 이노스페이스, 478340.Q 나라스페이스테크놀로지, 474170.Q 루미르",
    "2차전지": "006400 삼성SDI, 373220 LG에너지솔루션, 003670 포스코퓨처엠, 051910 LG화학, 086520.Q 에코프로, 096770 SK이노베이션, 247540.Q 에코프로비엠, 078600.Q 대주전자재료, 066970 엘앤에프, 020150 롯데에너지머티리얼즈, 450080 에코프로머티, 005070 코스모신소재, 361610 SK아이이테크놀로지",
    "자동차": "005380 현대차, 012330 현대모비스, 000270 기아, 307950 현대오토에버, 086280 현대글로비스, 204320 HL만도, 018880 한온시스템, 161390 한국타이어앤테크놀로지, 005850 에스엘, 011210 현대위아, 073240 금호타이어, 200880 서연이화",
    "로봇": "277810.Q 레인보우로보틱스, 108490.Q 로보티즈, 058610.Q 에스피지, 090710.Q 휴림로봇, 454910 두산로보틱스, 466100.Q 클로봇, 319400.Q 현대무벡스, 160190.Q 하이젠알앤엠, 348340.Q 뉴로메카, 389500.Q 에스비비테크, 056080.Q 유진로봇, 090360.Q 로보스타, 117730.Q 티로보틱스",
    "바이오": "068270 셀트리온, 207940 삼성바이오로직스, 196170.Q 알테오젠, 298380.Q 에이비엘바이오, 310210.Q 보로노이, 141080.Q 리가켐바이오, 0126Z0 삼성에피스홀딩스, 009420 한올바이오파마, 000100 유한양행, 140410.Q 메지온, 950160.Q 코오롱티슈진, 326030 SK바이오팜, 028300.Q HLB",
    "비만치료제": "347850.Q 디앤디파마텍, 226950.Q 올릭스, 128940 한미약품, 087010.Q 펩트론, 000250.Q 삼천당제약, 456160.Q 지투지바이오, 195940.Q HK이노엔, 069620 대웅제약, 214370.Q 케어젠, 249420 일동제약, 389470.Q 인벤티지랩",
    "은행": "105560 KB금융, 086790 하나금융지주, 055550 신한지주, 316140 우리금융지주, 024110 기업은행, 175330 JB금융지주, 323410 카카오뱅크, 138930 BNK금융지주, 139130 iM금융지주, 279570 케이뱅크, 006220 제주은행",
    "증권": "006800 미래에셋증권, 039490 키움증권, 071050 한국금융지주, 016360 삼성증권, 005940 NH투자증권, 003530 한화투자증권, 001510 SK증권, 003540 대신증권, 001200 유진투자증권, 003470 유안타증권, 030610 교보증권, 001500 현대차증권",
    "화장품": "278470 에이피알, 192820 코스맥스, 090430 아모레퍼시픽, 257720.Q 실리콘투, 161890 한국콜마, 483650 달바글로벌, 051900 LG생활건강, 241710.Q 코스메카코리아, 439090.Q 마녀공장, 251970.Q 펌텍코리아, 002790 아모레퍼시픽홀딩스, 018290.Q 브이티, 237880.Q 클리오",
    "엔터·콘텐츠": "352820 하이브, 035900.Q JYP Ent., 041510.Q 에스엠, 253450.Q 스튜디오드래곤, 122870.Q 와이지엔터테인먼트, 035760.Q CJ ENM, 020120 키다리스튜디오, 079160 CJ CGV, 067160.Q SOOP, 376300.Q 디어유, 419530.Q SAMG엔터",
    "인터넷·AI 서비스": "064400 LG씨엔에스, 018260 삼성에스디에스, 035420 NAVER, 035720 카카오, 042000.Q 카페24, 181710 NHN, 030520.Q 한컴, 486990.Q 노타, 304100.Q 솔트룩스, 108860.Q 셀바스AI, 047560.Q 이스트소프트, 300080.Q 플리토",
    "사이버보안": "053800.Q 안랩, 263860.Q 지니언스, 356680.Q 엑스게이트, 042510.Q 라온시큐어, 054920.Q 한컴위드, 203650.Q 드림시큐리티, 053300.Q 한국정보인증, 136540.Q 윈스테크넷, 411080.Q 샌즈랩, 488280.Q 에스투더블유, 150900.Q 파수AI, 067920.Q 이글루",
    "태양광·신재생": "009830 한화솔루션, 010060 OCI홀딩스, 322000 HD현대에너지솔루션, 336260 두산퓨얼셀, 112610 씨에스윈드, 475150 SK이터닉스, 389260.Q 대명에너지, 456040 OCI, 100090 SK오션플랜트, 011930 신성이엔지, 018000.Q 유니슨",
    "광통신·네트워크": "010170.Q 대한광통신, 218410.Q RFHIC, 050890.Q 쏠리드, 327260.Q RF머트리얼즈, 115440.Q 우리넷, 073490.Q LIG아큐버, 069540.Q 빛과전자, 032500.Q 케이엠더블유, 138080.Q 오이솔루션, 046970.Q 우리로, 056360.Q 코위버, 230240.Q 에치에프알, 062970.Q 한국첨단소재",
    "건설": "028050 삼성E&A, 000720 현대건설, 047040 대우건설, 006360 GS건설, 375500 DL이앤씨, 002990 금호건설, 013580 계룡건설, 294870 IPARK현대산업개발, 317400 자이에스앤디, 005960 동부건설",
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
MINTV, KST = 2e9, "Asia/Seoul"                                   # MINTV: stocks trading under ₩2bn a day are left out of money ×
PAST, REBUILD, RECENT, LIVE = 250, 6, 20, "2027-01-04"          # sessions in the archive · re-checked · handed to kiwoom.py · first session published on its own day
RULES = 3                                                       # raise it when a calculation changes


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
    st = [c for c in NAMES if c in V]                           # some days Yahoo's volumes are broken for most stocks (2026-06-10) → no money × that day
    V.loc[(V[st] < 0.1 * V[st].shift(1).rolling(20, min_periods=5).median()).mean(axis=1) > 0.2] = float("nan")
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


def compute(C, V, n):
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
    return [session(C, P, inn, R, MX, d) for d in C.index[-n:]]


def row(D):
    """one line of the archive"""
    a = {x["id"]: x["d1"] for x in D["a"]}
    m1 = {x["id"]: x["m1"] for x in D["a"]}
    gap = (m1["KOSDAQ"] or 0) - (m1["KOSPI"] or 0)
    sig, o = th.signals(D["t"]), sorted((r for r in D["t"] if r["m1"] is not None), key=lambda r: -r["m1"])
    return dict(d=D["d"], h=D["head"][0], t=[f"{r['n']} {r['x']:.1f}배" for r in sig[:2]] + ([f"1개월 {'코스닥' if gap > 0 else '코스피'} 우위"] if abs(gap) >= .03 else []),
                k=a["KOSPI"], q=a["KOSDAQ"], f=[r["n"] for r in sig[:3]], s=[r["n"] for r in o[:2]], w=[r["n"] for r in o[:-3:-1]])


def stored():
    import build
    return {x["d"]: x for p in (build.DATA / "kr").glob("*.js") for x in build.read(p)}


def load():
    """what is on disk: names, lists and the RECENT latest sessions"""
    import build
    D = stored()
    return {**build.read(build.DATA / "kr.js"), "days": [D[d] for d in sorted(D)[-RECENT:]]}


def update():
    """data/kr.js and data/kr/; raises when the download is not good enough → the site keeps its last version"""
    import build
    p, now = build.DATA / "kr.js", pd.Timestamp.now(tz=KST)
    old, D = build.read(p) if p.exists() else {}, stored()
    v = hashlib.sha1(json.dumps([RULES, THEMES, ETFS, MINTV], ensure_ascii=False).encode()).hexdigest()[:10]
    full = old.get("v") != v or len(D) < RECENT
    C, V = fetch(now.tz_localize(None).normalize() - pd.Timedelta(days=830 if full else 430), 90 if full else 40)
    e = f"{C.index[-1]:%Y-%m-%d}"
    if D and max(D) > e:
        raise RuntimeError("Korean prices are older than what the site already shows")
    for x in compute(C, V, PAST if full else max(REBUILD, sum(f"{d:%Y-%m-%d}" > max(D) for d in C.index))):
        D[x["d"]] = x
    for mth in sorted({d[:7] for d in D}):
        build.js(build.DATA / "kr" / f"{mth}.js", "MM.krm", [D[d] for d in sorted(D) if d[:7] == mth])
    new = dict(idx=[row(D[d]) for d in sorted(D, reverse=True)], last={k: num(C[k].iloc[-1], 2) for k in ASSETS if k in C},
               names=NAMES, etfs=ETFS, themes=THEMES, live=LIVE, v=v)
    if {k: old.get(k) for k in new} != new:
        build.js(p, "MM.kr", {**new, "at": f"{now:%Y-%m-%dT%H:%M}"})
    return {**new, "days": [D[d] for d in sorted(D)[-RECENT:]]}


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
