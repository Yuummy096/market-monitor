"""
Investor flows for the Korean tab: foreigners, institutions, individuals.  Runs on this PC only.

Kiwoom allows its API data for your own investing only, not for third parties or public pages.  So the result goes to
data/private/flow.js (shown only when index.html is opened from this PC) and to your own Telegram.  publish.py never uploads it.

  python kiwoom.py --setup     save the Kiwoom key and check the numbers once (kiwoom_setup.bat)
  python kiwoom.py             refresh the flows of the latest session (update_monitor.py does this after every run)

Only the three calls in PATH can be made: no orders, no account data.  The key is kept outside OneDrive and is never printed.
"""
import argparse, json, os, sys, time, webbrowser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests

import build
import kr

API = os.environ.get("MM_KIWOOM_API", "https://api.kiwoom.com")
KEY = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "MarketMonitor" / "kiwoom_key.json"
OUT = build.DATA / "private" / "flow.js"
SENT = OUT.parent / "sent.txt"
PATH = {"au10001": "/oauth2/token", "ka10059": "/api/dostk/stkinfo", "ka10051": "/api/dostk/sect"}
GAP, DAYS, KEEP = 0.4, 20, 60                                   # seconds between calls of one kind · sessions needed · sessions stored
MKT = {"KOSPI": ("0", "001"), "KOSDAQ": ("1", "101")}           # market code of the request, index code of "종합" in the answer


class Stop(Exception):
    """a problem the user can act on, message in Korean"""


# ================================================================ calls
last = {}


def call(api, token=None, head=None, **body):
    for k in range(6):
        time.sleep(max(0, last.get(api, 0) + GAP - time.time()))
        last[api] = time.time()
        try:
            r = requests.post(API + PATH[api], json=body, timeout=(5, 20), headers={"Content-Type": "application/json;charset=UTF-8", "api-id": api,
                              **({"authorization": f"Bearer {token}"} if token else {}), **(head or {})})
        except requests.RequestException as e:
            if k == 3:
                raise (RuntimeError if token else Stop)(f"키움 서버에 연결하지 못했습니다 ({type(e).__name__})") from None
            time.sleep(1 + k)
            continue
        try:
            j = r.json()
        except ValueError:
            j = {}
        msg = str(j.get("return_msg") or "")
        if r.status_code == 429 or r.status_code >= 500 or "초과" in msg:          # too fast or a short outage
            time.sleep(0.7 * 2 ** k)
            continue
        if not r.ok or j.get("return_code") not in (0, None):
            if api == "au10001" or "IP" in msg.upper() or "Token" in msg or r.status_code in (401, 403):
                raise Stop(f"키움 키 또는 IP 문제입니다: {msg[:120]} (집이나 카페처럼 인터넷이 바뀌면 openapi.kiwoom.com의 '계좌 App Key 관리'에서 현재 IP를 추가해야 합니다)")
            raise RuntimeError(f"{api}: {msg[:120] or r.status_code}")
        return j, r.headers
    raise RuntimeError(f"{api}: 호출 제한으로 받지 못했습니다")


def token():
    k = json.loads(KEY.read_text(encoding="utf-8"))
    t = call("au10001", grant_type="client_credentials", appkey=k["appkey"], secretkey=k["secretkey"])[0].get("token")
    if not t:
        raise Stop("키움 접근토큰을 받지 못했습니다")
    return t


def n(x):
    s = str(x or "0").replace(",", "").replace("--", "-").strip()
    return float(s) if s not in ("", "-", "+") else 0.0


ymd = lambda d: str(d).replace("-", "")
iso = lambda s: f"{s[:4]}-{s[4:6]}-{s[6:8]}"


def stock(tk, code, d, need=DAYS, qty=False):
    """{date: [foreign, institution, individual, securities firms, trading value]} in ₩mn (qty=True: shares); KRX session only"""
    out, head = {}, None
    for _ in range(4):
        j, h = call("ka10059", tk, head, dt=ymd(d), stk_cd=code, amt_qty_tp="2" if qty else "1", trde_tp="0", unit_tp="1" if qty else "1000")
        for r in j.get("stk_invsr_orgn") or []:
            f, i, p, o, v = (n(r.get(c)) for c in ("frgnr_invsr", "orgn", "ind_invsr", "etc_corp", "acc_trde_prica"))
            if r.get("dt") and v > 0:
                out[iso(r["dt"])] = [int(f), int(i), int(p), int(n(r.get("fnnc_invt"))), int(v), int(f + i + p + o)]
        if len(out) >= need or h.get("cont-yn") != "Y":
            break
        head = {"cont-yn": "Y", "next-key": h.get("next-key", "")}
    return out


def market(tk, name, d):
    """[foreign, institution, individual] of a whole market on day d, ₩100mn"""
    mk, idx = MKT[name]
    j, _ = call("ka10051", tk, mrkt_tp=mk, amt_qty_tp="0", base_dt=ymd(d), stex_tp="1")
    r = next((r for r in j.get("inds_netprps") or [] if str(r.get("inds_cd"))[:3] == idx), None)
    v = r and [int(n(r.get(c))) for c in ("frgnr_netprps", "orgn_netprps", "ind_netprps")]
    return v if v and any(v) else None


# ================================================================ the daily refresh
def stored():
    return build.read(OUT) if OUT.exists() else {"s": {}, "m": {}}


def refresh(K):
    """returns the flow data of the sessions in K, or raises"""
    t0, tk, d = time.time(), token(), K["days"][-1]["d"]
    F, codes, fails = stored(), [*K["names"], *K["etfs"]], []

    def one(c):
        try:
            return c, stock(tk, c, d)
        except RuntimeError as e:
            fails.append(f"{c}: {e}")
            if len(fails) > 15:                                 # not a single stock any more
                raise
            return c, {}

    def whole():
        days = [x["d"] for x in K["days"]]
        for name in MKT:
            have = F["m"].setdefault(name, {})
            for x in days:
                if x not in have or x in days[-2:]:             # the last two are read again: late corrections
                    try:
                        if v := market(tk, name, x):
                            have[x] = v
                    except RuntimeError as e:
                        fails.append(f"{name} {x}: {e}")

    with ThreadPoolExecutor(2) as ex:                           # limits count per kind of call → the two kinds run side by side
        w = ex.submit(whole)
        got = [one(c) for c in codes]
        w.result()
    rows = [r for _, x in got for r in x.values()]
    if not rows or sum(1 for _, x in got if d in x) < 0.5 * len(codes):
        raise RuntimeError(f"수급이 아직 {d}까지 나오지 않았거나 받지 못했습니다 ({(fails or ['빈 응답'])[0][:100]})")
    off = sum(abs(r[5]) > max(5, 0.005 * r[4]) for r in rows) / len(rows)            # buyers and sellers must cancel out
    if off > 0.05:
        raise RuntimeError(f"투자자별 합계가 0이 아닌 행이 {off:.0%}라 저장하지 않았습니다")
    tv, e = dict(got), {x[0]: x[5] for x in K["days"][-1]["e"]}
    q = pd.Series([tv[c][d][4] / 100 / v for c, v in e.items() if v and d in tv.get(c, {})])
    if len(q) and not 0.8 < q.median() < 1.25:                  # ₩mn against the trading value we know
        raise RuntimeError(f"키움 거래대금 단위가 예상과 다릅니다 (비율 {q.median():.2f})")
    for c, x in got:
        if x:
            F["s"][c] = {**F["s"].get(c, {}), **{k: v[:4] for k, v in x.items()}}
    F["s"] = {c: dict(sorted(x.items())[-KEEP:]) for c, x in F["s"].items() if c in codes}
    F["m"] = {c: dict(sorted(x.items())[-KEEP:]) for c, x in F["m"].items()}
    build.js(OUT, "MM.flow", dict(d=d, at=f"{pd.Timestamp.now(tz=kr.KST):%Y-%m-%dT%H:%M}", s=F["s"], m=F["m"]))
    print(f"  ✓ Korean flows {d}: {len(codes) - len(fails)} of {len(codes)} codes, {time.time() - t0:.0f}s" + (f" | missing {'; '.join(fails)[:200]}" if fails else ""))
    return F


# ================================================================ Telegram text
def total(x, d, k, c):
    """sum of column c over the k sessions up to d; None when one is missing"""
    days = [y for y in sorted(x) if y <= d][-k:]
    return sum(x[y][c] for y in days) if len(days) == k and days[-1] == d else None


def message(K, F=None):
    esc = lambda x: str(x).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    D = K["days"][-1]
    d, t = D["d"], pd.Timestamp(D["d"])
    w = lambda v: "–" if v is None else f"{v:+,.0f}"
    out = [f"🇰🇷 <b>국내장 {t.month}월 {t.day}일({'월화수목금토일'[t.dayofweek]}): {esc(D['head'][0])}</b>\n{esc(D['head'][1])}"]
    if F:
        L = []
        for name in MKT:
            x = F["m"].get(name, {})
            a = [f"{who} {w(total(x, d, 1, c))} / {w(total(x, d, 5, c))}" for c, who in enumerate(("외국인", "기관", "개인"))]
            L.append(f"{name}: " + ", ".join(a))
        two = lambda c, k=5: None if (f := total(F["s"].get(c, {}), d, k, 0)) is None else (f + total(F["s"][c], d, k, 1)) / 100
        T = sorted(((sum(v), k) for k, cs in K["themes"].items() if (v := [x for c in cs if (x := two(c)) is not None])), reverse=True)
        S = sorted(((v, K["names"][c]) for c in K["names"] if (v := two(c)) is not None), reverse=True)
        E = sorted(((v / 100, K["etfs"][c]) for c in K["etfs"] if (v := total(F["s"].get(c, {}), d, 5, 2)) is not None), reverse=True)
        top = lambda z, m=3: ", ".join(f"{b} {w(a)}" for a, b in z[:m])
        end = lambda z, m=3: ", ".join(f"{b} {w(a)}" for a, b in z[:-m - 1:-1])
        out.append("💰 <b>수급</b> (억원, 1일 / 5일)\n" + "\n".join(L))
        if T and S:
            out.append(f"📥 <b>외국인+기관 5일</b>\n테마 매수: {esc(top(T))}\n테마 매도: {esc(end(T))}\n종목 매수: {esc(top(S))}\n종목 매도: {esc(end(S))}")
        if E:
            out.append(f"🧺 <b>ETF 개인 5일</b>\n매수: {esc(top(E))}\n매도: {esc(end(E))}")
    out.append("\n".join(f"<b>{esc(h)}</b> {esc(x)}" for h, x in D["lines"]))
    return "\n\n".join(out)


def daily(quiet=False):
    """refresh, then hand the message to update_monitor.py (one message per session, again only when the flows were missing before)"""
    p = build.DATA / "kr.js"
    try:
        K = kr.update() if not p.exists() or time.time() - p.stat().st_mtime > 1800 else kr.load()
    except Exception as e:
        print(f"  ⚠ Korean prices: {str(e)[:120]}")
        if not p.exists():
            return
        K = kr.load()
    d, F = K["days"][-1]["d"], None
    if not KEY.exists():
        print("  Korean flows: no Kiwoom key yet (run kiwoom_setup.bat once)")
    else:
        try:
            F = refresh(K)
        except (Stop, RuntimeError) as e:
            print(f"  ⚠ Korean flows: {e}")
            old = stored()                                      # a second run on the same day may still have them
            F = old if old.get("d") == d else None
    state = f"{d} {int(bool(F))}"
    if not quiet and (SENT.read_text() if SENT.exists() else "") < state:
        SENT.parent.mkdir(parents=True, exist_ok=True)
        SENT.write_text(state)
        print("KR_TEXT: " + json.dumps(message(K, F)))


# ================================================================ first time
def setup():
    if not KEY.exists() or input("저장된 키움 키가 있습니다. 그대로 쓰려면 Enter, 새로 넣으려면 n: ").strip().lower() == "n":
        print("\n[1] 브라우저에 키움 REST API 홈페이지가 열립니다. 로그인한 뒤 오른쪽 위 'API 사용신청'으로 들어가세요.")
        print("    - '계좌 App Key 관리'에서 현재 나의 IP를 추가")
        print("    - 계좌를 등록하고 App Key와 Secret Key를 내려받기 (한 번만 받을 수 있습니다)\n")
        webbrowser.open("https://openapi.kiwoom.com")
        k = {a: input(f"[2] {b}를 붙여넣고 Enter: ").strip().strip('"\'') for a, b in (("appkey", "App Key"), ("secretkey", "Secret Key"))}
        os.system("cls" if os.name == "nt" else "clear")
        if min(map(len, k.values())) < 20:
            raise Stop("키가 너무 짧습니다. 내려받은 파일의 내용을 그대로 붙여넣어 주세요")
        KEY.parent.mkdir(parents=True, exist_ok=True)
        KEY.write_text(json.dumps(k), encoding="utf-8")
    tk = token()                                                # refused → the key stays saved; run again after adding the IP, or type n for a new key
    print("키움에 연결됐습니다. 숫자를 확인합니다.\n")
    d = f"{kr.last_close():%Y-%m-%d}"
    a, q = stock(tk, "005930", d), stock(tk, "005930", d, qty=True)
    x = max(a)
    print(f"  삼성전자 {x}: 외국인 {a[x][0] / 100:+,.0f}억, 기관 {a[x][1] / 100:+,.0f}억, 개인 {a[x][2] / 100:+,.0f}억 (거래대금 {a[x][4] / 100:,.0f}억)")
    r = [a[y][0] * 1e6 / q[y][0] for y in sorted(a)[-5:] if y in q and abs(q[y][0]) > 1e5]      # ₩ per share → must look like the share price
    if r:
        print(f"  단위 확인: 금액 ÷ 수량 = 주당 {pd.Series(r).median():,.0f}원 (삼성전자 주가와 비슷해야 정상)")
    for name in MKT:
        v = market(tk, name, x)
        print(f"  {name} {x}: " + ("자료 없음" if not v else f"외국인 {v[0]:+,}억, 기관 {v[1]:+,}억, 개인 {v[2]:+,}억"))
    print("\n국내 수급을 받는 중입니다. 3분쯤 걸립니다...")
    daily(quiet=True)
    print("\n끝났습니다. 이제 매일 아침 실행 때 수급이 같이 갱신됩니다. 국내주식_수급.html을 열면 볼 수 있습니다.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--setup", action="store_true")
    try:
        setup() if ap.parse_args().setup else daily()
    except Stop as e:
        print(f"  ⚠ {e}")
        sys.exit(1)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
