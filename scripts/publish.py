"""
PC → website. update_monitor.py calls this after every run; it can also be started by hand.

  python publish.py --xlsx FILE     build the latest sessions from the workbook and upload the changed data files
  python publish.py --setup         save the GitHub key (first time: also uploads the site code and the full history)
  python publish.py --code          rebuild the full history as well

Site code changed on this PC is uploaded too; code edited on github.com is brought back to the PC. index.html is never touched, and data/private (Kiwoom flows) is never uploaded.

One commit per run through GitHub's API (no git needed). A commit starts the "Daily update" workflow, which puts the
site online about a minute later. The key is kept outside OneDrive and is never printed or uploaded.
"""
import argparse, base64, hashlib, json, os, sys, webbrowser
from datetime import datetime
from pathlib import Path

import requests

import build

REPO, BRANCH = "yuummy096/market-monitor", "main"
API = os.environ.get("MM_GITHUB_API", "https://api.github.com")
ROOT = Path(__file__).resolve().parent.parent
KEY = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "MarketMonitor" / "github_token.txt"
CODE = ["app.js", "style.css", "README.md", "requirements.txt", "scripts/build.py", "scripts/monitor.py", "scripts/flow.py", "scripts/themes.py", "scripts/kr.py", "scripts/kiwoom.py", "scripts/publish.py"]
NO_REDO = {"scripts/publish.py", "scripts/kr.py", "scripts/kiwoom.py"}   # a change here does not touch the US history
SEEN = KEY.parent / "site_code.json"                            # code versions after the last sync → tells which side changed
NEW_KEY = ("https://github.com/settings/personal-access-tokens/new?name=market-monitor-pc&description=PC+to+website"
           "&target_name=yuummy096&expires_in=365&contents=write")


class Stop(Exception):
    """a problem the user can act on, message in Korean"""


class BadKey(Stop):
    """key wrong, expired or without permission"""


class Moved(Exception):
    """someone else committed in between"""


def call(method, path, key, **body):
    url = f"{API}/graphql" if path == "graphql" else f"{API}/repos/{REPO}{path}"
    try:
        r = requests.request(method, url, json=body or None, timeout=(5, 60),
                             headers={"Authorization": f"Bearer {key}", "Accept": "application/vnd.github+json"})
    except requests.RequestException as e:
        raise Stop(f"GitHub에 연결하지 못했습니다 ({type(e).__name__})") from None
    try:
        j = r.json()
    except ValueError:
        j = {}
    if r.status_code == 401:
        raise BadKey("GitHub 키가 틀렸거나 만료됐습니다. site_setup.bat을 다시 실행해 주세요")
    if r.status_code in (403, 404) and "rate limit" not in str(j.get("message")):
        raise BadKey("GitHub 키에 권한이 없습니다. 저장소 market-monitor, Contents: Read and write로 새 키를 만들어 주세요")
    if r.status_code in (409, 422) and method == "PATCH" and "fast forward" in str(j.get("message")):
        raise Moved
    if not r.ok or j.get("errors"):                             # GitHub's own reason, never the key
        why = "; ".join(str(x.get("message") or x.get("code") or x) if isinstance(x, dict) else str(x) for x in j.get("errors") or [])
        raise Stop(f"GitHub 오류 {r.status_code}, {method} {path.split('?')[0][:30]}: {j.get('message') or ''} {why}".strip()[:400])
    return j


def body(p):
    b = p.read_bytes()
    return b if p.suffix == ".woff2" else b.replace(b"\r\n", b"\n")   # same bytes on Windows and in the repository


def sha(b):
    return hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()


def publish(key, xlsx, code=False):
    """returns the number of uploaded files"""
    head = call("GET", f"/git/ref/heads/{BRANCH}", key)["object"]["sha"]
    base = call("GET", f"/git/commits/{head}", key)["tree"]["sha"]
    online = {x["path"]: x["sha"] for x in call("GET", f"/git/trees/{base}?recursive=1", key)["tree"] if x["type"] == "blob"}

    seen, send, clash = json.loads(SEEN.read_text()) if SEEN.exists() else {}, [], []
    for f in CODE:
        mine, theirs = sha(body(ROOT / f)), online.get(f)
        if mine == theirs:
            continue
        if theirs and f in seen and theirs != seen[f]:          # edited on github.com since the last run
            if mine == seen[f]:
                (ROOT / f).write_bytes(base64.b64decode(call("GET", f"/git/blobs/{theirs}", key)["content"]))
                print(f"  {f}: GitHub에서 고친 내용을 PC로 가져왔습니다")
            else:
                clash.append(f)                                 # stays a clash until one side matches the other
                print(f"  ⚠ {f}: PC와 GitHub에서 모두 바뀌어 GitHub 버전을 그대로 둡니다")
        else:
            send.append(f)
    code = code or any(f.startswith("scripts/") and f not in NO_REDO for f in send)   # calculations changed → redo the history
    for path, s in online.items():                              # start from what is online (the cloud run may have added days)
        p = ROOT / path
        if path.startswith("data/") and path.endswith(".js") and ".." not in path and "private" not in path and not (p.exists() and sha(body(p)) == s):
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(base64.b64decode(call("GET", f"/git/blobs/{s}", key)["content"]))
    build.update(xlsx, 260 if code else build.REBUILD)

    data = [p.relative_to(ROOT).as_posix() for p in [build.DATA / "index.js", build.DATA / "latest.js", build.DATA / "history.js", build.DATA / "kr.js", *sorted(build.DAYS.glob("*.js")), *sorted((build.DATA / "kr").glob("*.js"))]]
    data = [f for f in data if (ROOT / f).exists() and "private" not in f]
    todo = [f for f in data + send if sha(body(ROOT / f)) != online.get(f)]
    done = lambda: SEEN.write_text(json.dumps({f: seen[f] if f in clash else sha(body(ROOT / f)) for f in CODE})) if KEY.exists() else None
    if not todo:
        done()
        return 0
    title = f"PC update {datetime.now():%Y-%m-%d %H:%M}"
    try:                                                        # all files in one request
        t = call("POST", "/git/trees", key, base_tree=base,
                 tree=[dict(path=f, mode="100644", type="blob", content=body(ROOT / f).decode("utf-8")) for f in todo])
        c = call("POST", "/git/commits", key, message=title, tree=t["sha"], parents=[head])
        call("PATCH", f"/git/refs/heads/{BRANCH}", key, sha=c["sha"], force=False)
    except BadKey:
        raise
    except Stop as first:                                       # refused → GitHub's other way of writing a commit
        print(f"  {first}\n  다른 방식으로 다시 시도합니다...")
        call("POST", "graphql", key, query="mutation($i: CreateCommitOnBranchInput!) { createCommitOnBranch(input: $i) { commit { oid } } }",
             variables={"i": {"branch": {"repositoryNameWithOwner": REPO, "branchName": BRANCH}, "expectedHeadOid": head, "message": {"headline": title},
                              "fileChanges": {"additions": [dict(path=f, contents=base64.b64encode(body(ROOT / f)).decode()) for f in todo]}}})
    done()
    return len(todo)


def run(key, xlsx, code=False):
    for i in range(3):
        try:
            return publish(key, xlsx, code)
        except Moved:
            pass
    raise Stop("다른 업데이트와 겹쳐 올리지 못했습니다. 다음 실행 때 다시 올립니다")


def setup(xlsx):
    key = KEY.read_text(encoding="utf-8").strip() if KEY.exists() else ""
    if key:
        print("\n저장된 GitHub 키로 연결합니다.")
    else:
        print("\n[1] 브라우저에 GitHub 키 만들기 화면이 열립니다.")
        print("    Repository access → Only select repositories → market-monitor 선택")
        print("    Permissions에 Contents: Read and write가 있는지 확인 → Generate token\n")
        webbrowser.open(NEW_KEY)
        key = input("[2] 만들어진 키(github_pat_...)를 복사해 여기에 붙여넣고 Enter: ").strip()
        os.system("cls" if os.name == "nt" else "clear")
        if not key.startswith("github_pat_"):
            raise Stop("github_pat_ 로 시작하는 키가 아닙니다. site_setup.bat을 다시 실행해 주세요")
        call("GET", f"/git/ref/heads/{BRANCH}", key)
        KEY.parent.mkdir(parents=True, exist_ok=True)           # GitHub knows the key → no need to make another one if a later step fails
        KEY.write_text(key, encoding="utf-8")
    print("사이트 코드와 1년 치 기록을 올리는 중입니다. 1분쯤 걸립니다...")
    try:
        n = run(key, xlsx)
    except BadKey:
        KEY.unlink(missing_ok=True)                             # ask for a new one next time
        raise
    print(f"\n연결됐습니다. 파일 {n}개를 올렸고, 1~2분 뒤 사이트에 보입니다." if n else "\n연결됐습니다. 사이트는 이미 최신입니다.")
    print("이제 PC에서 코드가 돌 때마다 사이트도 같이 갱신됩니다.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--xlsx", default=str(ROOT.parent / "Daily_Market_Monitor.xlsx"))
    ap.add_argument("--setup", action="store_true")
    ap.add_argument("--code", action="store_true")
    a = ap.parse_args()
    try:
        if a.setup:
            return setup(a.xlsx)
        if not KEY.exists():
            print("  site: not connected yet (run site_setup.bat once)")
            return
        n = run(KEY.read_text(encoding="utf-8").strip(), a.xlsx, a.code)
        print(f"  ✓ Site updated ({n} files)" if n else "  ✓ Site already up to date")
    except Stop as e:
        print(f"SITE_ERROR: {e}")
        sys.exit(1)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
