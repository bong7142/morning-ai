"""매일 아침 작업의 앞뒤를 맡는다. 고르고 요약하는 일은 그 사이에 Claude가 한다.

python daily.py start    후보를 모으고, 오늘 쓸 폴더와 오늘 알릴 공모전을 보여 준다
python daily.py finish   소식.json을 검사해 카드와 페이지를 만들고 올린 뒤, 열리는지 확인한다

올린 뒤에는 GitHub가 카톡을 보낸다(.github/workflows/send.yml).
오늘 카톡을 이미 보냈으면 연습만 하고 인터넷에는 올리지 않는다. 날짜는 한국 시간이다.
"""
import datetime as dt
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
DATA = REPO / "data"
NEWS = DATA / "news"  # 날짜별 소식. 여기에 올라가면 GitHub가 카톡을 보낸다
OUT = pathlib.Path(tempfile.gettempdir()) / "morning-ai"  # 만드는 동안만 쓰는 폴더
KST = dt.timezone(dt.timedelta(hours=9))
HISTORY = DATA / "contests.json"  # 이미 알렸거나 제외한 공모전
SITE = "https://bong7142.github.io/morning-ai"
FILES = ("index.html", "news.png", "contest.png")
NEWS_KEYS = ("제목", "한줄", "내용", "출처", "링크")
CONTEST_KEYS = ("ids", "이름", "마감", "시각", "상금", "자격", "내용", "주최", "링크", "확인", "목록")


def load(path, default):
    return json.loads(path.read_text("utf-8")) if path.exists() else default


def save(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")
    temp.replace(path)


def target(today):
    """(폴더, 연습인지)"""
    # "준비 실패 안내"만 나간 날은 아직 보낸 것이 아니다
    log = load(DATA / "sent.json", {}).get(today.isoformat(), {})
    sent = "뉴스" in log or "공모전" in log
    return OUT / ("practice" if sent else today.isoformat()), sent


def contest_id(url):
    m = re.search(r"[?&](ix|str_no)=(\d+)", url)
    return {"ix": "w", "str_no": "c"}[m[1]] + m[2] if m else url


def left(deadline, today):
    return (dt.date.fromisoformat(deadline) - today).days


def stages(days):
    """남은 날에 해당하는 알림 단계. 컴퓨터가 꺼져 하루 놓쳐도 다음 날 알린다."""
    return [s for s, limit in (("7일 전", 7), ("1일 전", 1)) if days <= limit]


def due(history, today):
    rows = []
    for h in history.values():
        if h.get("제외") or h in rows:
            continue
        n = left(h["공모전"]["마감"], today)
        if n >= 0 and set(stages(n)) - set(h["알림"]):
            rows.append(h)
    return [h["공모전"] for h in rows]


def start(today):
    folder, practice = target(today)
    folder.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, str(HERE / "collect.py"), str(folder / "후보.json")], check=True)
    found = load(folder / "후보.json", {})
    history = load(HISTORY, {})
    print(f"\n오늘: {today}  폴더: {folder}  {'[연습: 올리지 않음]' if practice else ''}")
    print("시간은 20분까지 써도 됩니다. 새 공모전은 실을 것이 5개가 될 때까지, 후보를 10개쯤 확인하세요. 검색에서 찾은 주최 측 공고는 WebFetch로 직접 열어 마감일을 확인하세요.")
    print("열리지 않은 출처:", found["실패"])
    print("\n== 최근 3일에 이미 실은 뉴스 (다시 싣지 않기) ==")
    for i in range(1, 4):
        for n in load(NEWS / f"{today - dt.timedelta(i)}.json", {}).get("뉴스", []):
            print("-", n["제목"], n["링크"])
    print("\n== 뉴스 후보 ==")
    for n in found["뉴스"]:
        print(f"- [{n['출처']} {n['시각']}] {n['제목']} | {n['링크']}")
    print("\n== 마감이 다가와 오늘 다시 알릴 공모전 (공식 페이지에서 마감일이 그대로인지 확인) ==")
    for c in due(history, today):
        print(json.dumps(c, ensure_ascii=False))
    print("\n== 아직 알리지 않은 공모전 후보 ==")
    seen = set(history)
    for c in found["공모전"]:
        i = contest_id(c["링크"])
        if i not in seen:
            seen.add(i)
            print(f"- {i} | {c['제목']} | {c['링크']}")


def check(data, today):
    bad = []
    if data.get("날짜") != today.isoformat():
        bad.append(f"날짜가 오늘({today})이 아닙니다")
    if not 1 <= len(data.get("뉴스", [])) <= 5:
        bad.append("뉴스는 1~5개여야 합니다")
    for n in data.get("뉴스", []):
        bad += [f"뉴스 '{n.get('제목')}': {k} 없음" for k in NEWS_KEYS if not n.get(k)]
    for c in data.get("공모전", []):
        name = c.get("이름")
        missing = [k for k in CONTEST_KEYS if k not in c]
        bad += [f"공모전 '{name}': {k} 없음" for k in missing]
        if missing:
            continue
        try:
            if left(c["마감"], today) < 0:
                bad.append(f"공모전 '{name}': 이미 마감")
        except ValueError:
            bad.append(f"공모전 '{name}': 마감은 YYYY-MM-DD로 적기")
        if not c["ids"] or not (c["링크"] or c["목록"]):
            bad.append(f"공모전 '{name}': ids나 링크가 비어 있음")
        if c["확인"] not in ("공식", "목록") or (c["확인"] == "공식" and not c["링크"]):
            bad.append(f"공모전 '{name}': 확인은 '공식'(공식 링크 필요) 또는 '목록'")
    for x in data.get("뉴스", []) + data.get("공모전", []):
        bad += [f"주소가 이상함: {x[k]}" for k in ("링크", "목록") if x.get(k) and not re.match(r"https?://", x[k])]
    if bad:
        sys.exit("소식.json을 고쳐 주세요:\n- " + "\n- ".join(bad))


def choose_cards(contests, history, today):
    """카드에는 마감 임박 2개 + 새 공모전 1개. 한쪽이 부족하면 다른 쪽으로 채운다."""
    rows = sorted(contests, key=lambda c: c["마감"])
    new = [c for c in rows if not any(i in history for i in c["ids"])]
    urgent = [c for c in rows if c not in new or left(c["마감"], today) <= 7]
    picked = urgent[:2]
    for c in [c for c in new if c not in picked][:1] + rows:
        if c not in picked and len(picked) < 3:
            picked.append(c)
    for c in contests:
        c["카드"] = c in picked


def git(*args):
    r = subprocess.run(["git", "-C", str(REPO), "-c", "user.name=bong7142", "-c", "user.email=bong7142@users.noreply.github.com", *args], capture_output=True, text=True, encoding="utf-8", timeout=120)
    if r.returncode:
        sys.exit(f"git {args[0]} 실패: {r.stderr.strip()}")
    return r.stdout


def online(url, body):
    """인터넷의 내용이 방금 만든 것과 같은지 본다. git이 줄바꿈을 바꾸므로 맞춰서 비교한다."""
    try:
        with urllib.request.urlopen(f"{url}?t={int(time.time())}", timeout=20) as r:
            return r.read().replace(b"\r\n", b"\n") == body.replace(b"\r\n", b"\n")
    except OSError:
        return False


def remember(data, history, today):
    for c in data["공모전"]:
        old = next((history[i] for i in c["ids"] if i in history and not history[i].get("제외")), None)
        done = sorted(set((old or {}).get("알림", [])) | {"처음", *stages(left(c["마감"], today))})
        for i in c["ids"]:
            history[i] = {"알림": done, "공모전": {k: c[k] for k in CONTEST_KEYS}}
    for i in data.get("제외", []):
        history[i] = {"제외": today.isoformat()}
    save(HISTORY, history)


def finish(today):
    folder, practice = target(today)
    data = load(folder / "소식.json", {})
    check(data, today)
    history = load(HISTORY, {})
    choose_cards(data["공모전"], history, today)
    save(folder / "소식.json", data)
    subprocess.run([sys.executable, str(HERE / "build.py"), str(folder)], check=True)
    if practice:
        git("push", "--dry-run", "origin", "HEAD:main")
        print("연습 완료: 올리지 않았고 기록도 바꾸지 않았습니다.")
        return
    day = REPO / today.isoformat()
    day.mkdir(exist_ok=True)
    for f in FILES:  # 이 세 파일만 공개한다
        shutil.copyfile(folder / f, day / f)
    shutil.copyfile(folder / "index.html", REPO / "index.html")
    NEWS.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(folder / "소식.json", NEWS / f"{today}.json")
    remember(data, history, today)
    git("add", "--", today.isoformat(), "index.html", "data")
    if git("status", "--porcelain"):
        git("commit", "-m", f"{today} 소식\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>")
    git("pull", "--rebase", "origin", "main")
    git("push", "origin", "HEAD:main")
    end = time.time() + 480
    waiting = list(FILES)
    while waiting and time.time() < end:
        waiting = [f for f in waiting if not online(f"{SITE}/{today}/{f}", (folder / f).read_bytes())]
        if waiting:
            time.sleep(10)
    if waiting:
        sys.exit(f"올렸지만 아직 열리지 않습니다: {waiting}. finish를 한 번 더 실행하세요.")
    print(f"준비 완료: {SITE}/{today}/index.html")
    print("카톡은 GitHub가 이어서 보냅니다.")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    run = {"start": start, "finish": finish}.get(sys.argv[1] if len(sys.argv) > 1 else "")
    run(dt.datetime.now(KST).date()) if run else sys.exit(__doc__)
