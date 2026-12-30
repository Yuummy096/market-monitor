"""
Builds the website data. The site itself (index.html / style.css / app.js) is static and only reads data/*.js.

  python scripts/build.py                         fetch 2 years of prices, publish the latest US session,
                                                  and fill in or correct the previous few sessions
  python scripts/build.py --notes-only            only rebuild data/notes.js from notes/*.md
  python scripts/build.py --xlsx FILE --days 252  build past sessions from Daily_Market_Monitor.xlsx
  (publish.py calls update() with that workbook every time the PC script runs)

Published per day: changes (1D/1W/1M/1Y), z-scores, sector and cross-asset trends, ETF net flows, Fed liquidity,
takeaways. Price levels are kept for the latest session only (data/latest.js); raw price history is never written.
HY and IG spreads stay in the Excel file only: ICE BofA data may not be republished.
"""
import argparse, json, math, os, re, sys
from datetime import date
from pathlib import Path

import pandas as pd
import requests

import monitor as m

ROOT = Path(__file__).resolve().parent.parent
DATA, DAYS, NOTES = ROOT / "data", ROOT / "data" / "days", ROOT / "notes"
REBUILD = 6                                                     # sessions re-checked on every run (late yields, revisions)

GROUPS = {"주식": ["SPX", "NASDAQ", "SOX", "SX5E", "NIKKEI", "TAIEX"],
          "미국채 금리": ["UST2Y", "UST5Y", "UST10Y", "UST30Y"],
          "환율": ["DXY", "USDKRW", "USDJPY", "EURUSD"],
          "원자재": ["WTI", "GOLD", "SILVER", "COPPER"],
          "투자심리": ["FEAR_GREED"]}
LIQ = {"NET": "순유동성", "FED_ASSETS": "연준 자산", "TGA": "재무부 계좌 (TGA)", "RRP": "역레포 (RRP)"}
LABEL = m.KO
UNIT = lambda c: "bp" if c.startswith("UST") else "pt" if c == "FEAR_GREED" else "%"


def num(x, nd=4):
    return None if x is None or pd.isna(x) or math.isinf(x) else round(float(x), nd)


def change(s, col, ref):
    """change of the last value vs the last value on or before `ref` (same rule as the Excel Monitor sheet)"""
    p = s[s.index <= ref]
    if p.empty:
        return None
    a, b = s.iloc[-1], p.iloc[-1]
    return num((a - b) * 100, 1) if col.startswith("UST") else num(a - b, 1) if UNIT(col) != "%" else num(a / b - 1)


# ================================================================ one session
def session(df, d):
    """everything the site shows for US session d, using only data up to d"""
    df = df[df.index <= d]
    s0, head, lines, tags, B, regime = m.brief(df)
    assets, last = [], {}
    for g, cols in GROUPS.items():
        for c in cols:
            s = df[c].dropna()
            if len(s) < 62 or (s0 - s.index[-1]).days > 10:      # no data / dead source → row left out
                continue
            e, traded = s.index[-1], s.index[-1] == s0
            ch = m.chg(s, c)
            assets.append(dict(id=c, g=g, n=LABEL[c], u=UNIT(c),
                               d1=(num(ch.iloc[-1]) if UNIT(c) == "%" else num(ch.iloc[-1], 1)) if traded else None,
                               z=num(m.z(ch), 2) if traded else None,
                               w1=change(s, c, e - pd.Timedelta(days=7)), m1=change(s, c, e - pd.DateOffset(months=1)),
                               y1=change(s, c, e - pd.DateOffset(years=1))))
            last[c] = num(s.iloc[-1], 4)
    tr = lambda x: dict(w1=num(x["w1"], 6), m1=num(x["m1"], 6), m3=num(x["m3"], 6), st=x["st"], nx=x["nxt"], run=min(x["run"], m.CONFIRM - 1),
                        pv=x["prev"] if x["since"] < m.W1 and x["prev"] != x["st"] else 0)
    fl = lambda x: dict(f1w=num(x["f1w"], 0), f1m=num(x["f1m"], 0), fpc=num(x["fpc"]))
    sectors = [dict(t=x["t"], n=m.SEC_KO[x["t"]], d1=num(x["r1"]), **tr(x), was=x["was"] and [num(v) for v in x["was"]], **fl(x))
               for x in B["sec"] if x["t"] in m.SECTORS and x["st"]]
    funds = [dict(t=x["t"], n={"SPY": "S&P 500", "GLD": "금"}[x["t"]], **fl(x)) for x in B["sec"] if x["t"] not in m.SECTORS and x["f1m"] is not None]
    fdate = max((x["fdate"] for x in B["sec"] if x["fdate"] is not None and x["t"] in m.SECTORS), default=None)
    pairs = [dict(n=n, **tr(x)) for n, x in B["rot"].items()]
    liq = [dict(id=x["id"], n=LIQ[x["id"]], good=x["good"], v=num(x["last"], 1), w1=num(x["w1"], 1), m1=num(x["m1"], 1), m3=num(x["m3"], 1),
                d=f"{x['date']:%Y-%m-%d}") for x in B["liq"]]
    fg = next((num(df["FEAR_GREED"].dropna().iloc[-1], 0) for a in assets if a["id"] == "FEAR_GREED"), None)
    day = dict(date=f"{s0:%Y-%m-%d}", head=list(head), lines=[list(x) for x in lines], tags=tags, sectors=sectors, funds=funds,
               fdate=fdate and f"{fdate:%Y-%m-%d}", pairs=pairs, liq=liq, assets=assets, fg=fg,
               regimes=[dict(n=n, v=[num(v, 2) for v in vals]) for n, vals in regime])
    return day, last, (s0, head, lines)


def filled(x):
    return sum(filled(v) for v in (x.values() if isinstance(x, dict) else x)) if isinstance(x, (dict, list)) else x is not None


# ================================================================ files (plain JS so the page also opens by double-click)
def js(path, call, obj):
    txt = f"{call}({json.dumps(obj, ensure_ascii=False, separators=(',', ':'))});\n"
    if not path.exists() or path.read_text(encoding="utf-8") != txt:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(txt, encoding="utf-8", newline="\n")
        return True


def read(path):
    t = path.read_text(encoding="utf-8")
    return json.loads(t[t.index("(") + 1:t.rindex(")")])


def stored():
    """all published sessions, {date: day} — kept in one file per month"""
    return {d["date"]: d for p in DAYS.glob("*.js") for d in read(p)}


def save_day(days, day, live):
    """never replaces a day with a less complete version of itself; returns True if the session is new"""
    old = days.get(day["date"])
    if old:
        size = lambda d: sum(filled(d.get(k, [])) for k in ("assets", "sectors", "funds", "pairs", "liq"))
        if "head" in old and size(day) < size(old):
            return False
        live = old["live"]
    days[day["date"]] = {**day, "live": live}
    return old is None


def write_days(days):
    n = 0
    for mth in sorted({d[:7] for d in days}):
        n += bool(js(DAYS / f"{mth}.js", "MM.month", [days[d] for d in sorted(days) if d[:7] == mth]))
    return n


def write_index(days):
    rows = []
    for d in (days[k] for k in sorted(days, reverse=True)):
        spx = next((a["d1"] for a in d["assets"] if a["id"] == "SPX"), None)
        if "head" not in d:                                     # written before the 2026-12-30 redesign
            d = {**d, "head": d["lines"][0], "tags": [x[0] for x in d["lines"][1:]]}
        f = sorted((s for s in d["sectors"] if s.get("f1m")), key=lambda s: -s["f1m"])   # ETF net flow over 1M: two largest each way
        rows.append(dict(d=d["date"], h=d["head"][0], t=d["tags"], spx=spx, fg=d["fg"], live=d["live"],
                         i=[s["t"] for s in f if s["f1m"] > 0][:2], o=[s["t"] for s in f if s["f1m"] < 0][:-3:-1]))
    js(DATA / "index.js", "MM.index", rows)


def write_notes():
    """notes/YYYY-MM-DD.md or notes/YYYY-MM-DD-anything.md · first '# heading' = title · files starting with _ are skipped"""
    import markdown
    out = []
    for p in sorted(NOTES.glob("*.md"), reverse=True):
        k = re.match(r"(\d{4}-\d{2}-\d{2})", p.name)
        if not k:
            continue
        try:
            date.fromisoformat(k[1])
        except ValueError:
            print(f"  ⚠ {p.name}: not a real date, skipped")
            continue
        t = p.read_text(encoding="utf-8-sig").strip()
        h = re.match(r"#\s+(.+?)\s*(?:\n|$)", t)
        body = t[h.end():] if h else t
        if not (h or body.strip()):
            continue
        out.append(dict(d=k[1], id=p.stem, t=h[1] if h else "",
                        html=markdown.markdown(body, extensions=["tables", "sane_lists", "nl2br"])))
    js(DATA / "notes.js", "MM.notes", out)
    print(f"  notes: {len(out)}")


# ================================================================ data sources
def from_xlsx(path):
    df = pd.read_excel(path, sheet_name="History").dropna(subset=["Date"])
    return df.set_index(pd.to_datetime(df.pop("Date")))


def from_web():
    start = pd.Timestamp.now().normalize() - pd.Timedelta(days=760)
    raw, errors, took, stuck = m.fetch({k: start for k in ("yahoo", "treasury", "fred", "cnn", "ssga")})
    now = pd.Timestamp.now(tz=m.ET)                             # up to the last completed US session
    cutoff = (now.normalize() - pd.Timedelta(days=0 if now.hour >= 17 else 1)).tz_localize(None)
    cols = {}
    for col, (_, sid, mult) in m.SERIES.items():
        s = raw.get(sid)
        if s is not None:
            s.index = pd.DatetimeIndex(s.index).tz_localize(None).normalize()
            s = s[(s.index <= cutoff) & (s.index.dayofweek < 5)]
            cols[col] = (s[~s.index.duplicated(keep="last")] * mult).round(4)
    print("  " + " · ".join(f"{k} {v:.1f}s" for k, v in took.items()))
    for e in errors:
        print("  ⚠", e)
    return pd.DataFrame(cols), stuck


def telegram(brief_out):
    """optional: only when both secrets are set in the repository"""
    tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not (tok and chat):
        return
    s0, head, lines = brief_out
    esc = lambda x: str(x).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    text = (f"📊 <b>{s0.month}월 {s0.day}일({'월화수목금토일'[s0.dayofweek]}) 미국장: {esc(head[0])}</b>\n{esc(head[1])}\n\n"
            + "\n\n".join(f"<b>{esc(b)}</b>\n" + "\n".join(esc(r) for r in rows) for b, rows in lines))
    if os.environ.get("SITE_URL"):
        text += f"\n\n{os.environ['SITE_URL']}#/{s0:%Y-%m-%d}"
    api = f"https://api.telegram.org/bot{tok}"
    try:                                                        # error text may contain the token → not printed
        ok = requests.post(f"{api}/sendMessage", timeout=10, json={
            "chat_id": chat, "text": text[:4000], "parse_mode": "HTML", "link_preview_options": {"is_disabled": True}}).ok
        print("  ✓ Telegram sent" if ok else "  ⚠ Telegram rejected (check the two secrets)")
    except requests.RequestException:
        print("  ⚠ Telegram send failed (network)")


# ================================================================ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--notes-only", action="store_true")
    ap.add_argument("--xlsx")
    ap.add_argument("--days", type=int, default=REBUILD)
    a = ap.parse_args()
    write_notes()
    if not a.notes_only:
        update(a.xlsx, a.days)


def update(xlsx=None, n=REBUILD):
    df, stuck = (from_xlsx(xlsx), False) if xlsx else from_web()
    if "SPX" not in df or df["SPX"].count() < 300:
        raise SystemExit("No usable S&P 500 history: nothing published, the site keeps its last version.")
    df = df.reindex(columns=list(m.SERIES)).apply(pd.to_numeric, errors="coerce").sort_index()

    us, new, out, days = df["SPX"].dropna().index, False, None, stored()
    n = max(n, 1, (us > max(days)).sum() if days else 0)        # also every session since the last update
    todo = us[max(0, len(us) - n):]
    today = pd.Timestamp.now(tz=m.ET).tz_localize(None).normalize()
    fresh = lambda d: len(pd.bdate_range(d, today)) <= 2        # last session, or the one before it (weekends don't count)
    for d in todo:
        day, last, out = session(df, d)
        new = save_day(days, day, live=d == us[-1] and fresh(d))   # else "reconstructed"
    p, now = DATA / "latest.js", dict(date=day["date"], last=last)
    old = read(p) if p.exists() else {}
    if write_days(days) or {k: old.get(k) for k in now} != now or "at" not in old:   # time stamp moves only when the data did
        js(p, "MM.latest", {**now, "at": f"{pd.Timestamp.now(tz='Asia/Seoul'):%Y-%m-%dT%H:%M}"})
    write_index(days)
    print(f"  latest session {day['date']}{' (new)' if new else ''} | {len(days)} sessions on the site")
    if new and not xlsx:
        telegram(out)
    if stuck:                                                   # don't wait for hung requests on exit
        sys.stdout.flush()
        os._exit(0)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
