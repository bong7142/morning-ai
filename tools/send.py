"""GitHub에서 실행되어 카카오톡 나에게 보내기로 메시지를 보낸다.

python send.py cards   오늘 카드 2장을 보낸다 (이미 보낸 것은 다시 보내지 않음)
python send.py check   오늘 소식이 아직 없으면 안내를 한 번 보낸다
python send.py test    연결을 확인하는 짧은 글을 보낸다

카카오 키와 로그인 정보는 GitHub 비밀 보관함의 KAKAO에서 읽고, 화면이나 파일에 남기지 않는다.
"""
import datetime as dt
import json
import os
import pathlib
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
LOG = ROOT / "data" / "sent.json"
SITE = "https://bong7142.github.io/morning-ai"
TOKEN_URL = "https://kauth.kakao.com/oauth/token"
SEND_URL = "https://kapi.kakao.com/v2/api/talk/memo/default/send"
KST = dt.timezone(dt.timedelta(hours=9))
RELOGIN_DAYS = 24  # 30일이 지나면 로그인 정보가 바뀌어 다음 날부터 못 보내므로 그 전에 알린다


def now():
    return dt.datetime.now(KST)


def post(url, data, headers=None):
    req = urllib.request.Request(url, urllib.parse.urlencode(data).encode(), headers or {})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def reason(e):
    """카카오의 오류 번호와 설명만 남긴다."""
    try:
        d = json.loads(e.read())
        return f"{e.code} {d.get('error_code') or d.get('code')} {d.get('error_description') or d.get('msg')}"
    except ValueError:
        return str(e.code)


def login():
    """(접속 토큰, 로그인한 날)"""
    raw = os.environ.get("KAKAO", "").strip()
    if not raw:
        sys.exit("GitHub 비밀 보관함에 KAKAO가 없습니다.")
    try:
        s = json.loads(raw)
        data = {"grant_type": "refresh_token", "client_id": s["key"], "client_secret": s["secret"], "refresh_token": s["refresh"]}
        day = dt.date.fromisoformat(s["login"])
    except (ValueError, KeyError, TypeError):
        sys.exit("KAKAO 값의 모양이 맞지 않습니다. 다시 복사해 넣어 주세요.")  # 값은 출력하지 않는다
    if os.environ.get("GITHUB_ACTIONS"):
        for k in ("key", "secret", "refresh"):
            print(f"::add-mask::{s[k]}")
    try:
        return post(TOKEN_URL, data)["access_token"], day
    except urllib.error.HTTPError as e:
        sys.exit(f"카카오 로그인을 다시 해야 합니다: {reason(e)}")


def wait_online(paths, seconds=720):
    """방금 올린 파일이 공개 페이지에서 그대로 열릴 때까지 기다린다."""
    end = time.time() + seconds
    for path in paths:
        body = (ROOT / path).read_bytes().replace(b"\r\n", b"\n")
        while True:
            try:
                with urllib.request.urlopen(f"{SITE}/{path}?t={int(time.time())}", timeout=20) as r:
                    if r.read().replace(b"\r\n", b"\n") == body:
                        break
            except OSError:
                pass
            if time.time() > end:
                sys.exit(f"공개 페이지가 열리지 않아 보내지 않았습니다: {path}")
            time.sleep(10)


def text(message):
    link = {"web_url": SITE + "/", "mobile_web_url": SITE + "/"}
    return {"object_type": "text", "text": message, "link": link, "button_title": "지난 소식 보기"}


def deliver(today, messages, files=()):
    log = json.loads(LOG.read_text("utf-8")) if LOG.exists() else {}
    done = log.setdefault(today, {})
    messages = {k: v for k, v in messages.items() if k not in done}
    if not messages:
        print("오늘은 이미 보냈습니다.")
        return
    wait_online(files)
    token, login_day = login()
    age = (now().date() - login_day).days
    if age >= RELOGIN_DAYS and "cards" in sys.argv:
        messages["다시 로그인 안내"] = text(
            f"카카오 로그인을 다시 할 때가 됐습니다.\n{max(0, 30 - age)}일 안에 Claude에게 '카카오 다시 로그인'이라고 말해 주세요.")

    def write_log():
        LOG.write_text(json.dumps(log, ensure_ascii=False, indent=1), "utf-8", newline="\n")

    for name, template in messages.items():
        # 응답을 못 받아도 두 번 보내지 않도록 먼저 적고, 거절이 확실할 때만 지운다
        done[name] = "결과 모름"
        write_log()
        for attempt in (1, 2):
            try:
                answer = post(SEND_URL, {"template_object": json.dumps(template, ensure_ascii=False)}, {"Authorization": f"Bearer {token}"})
                error = None if answer.get("result_code") == 0 else str(answer.get("result_code"))
            except urllib.error.HTTPError as e:
                error = reason(e)
            except OSError as e:
                sys.exit(f"{name}: 응답을 받지 못했습니다. 카톡을 확인해 주세요. ({type(e).__name__})")
            if not error or attempt == 2:
                break
            time.sleep(20)
        if error:
            del done[name]
            write_log()
            sys.exit(f"{name}: 보내지 못했습니다: {error}")
        done[name] = f"{now():%H:%M:%S}"
        write_log()
        print(f"{name}: {done[name]} 보냈습니다.")


def cards(today):
    path = ROOT / "data" / "news" / f"{today}.json"
    if not path.exists():
        print("오늘 소식이 없어 보내지 않습니다.")
        return
    news = json.loads(path.read_text("utf-8"))
    page = f"{SITE}/{today}/index.html"
    link = {"web_url": page, "mobile_web_url": page}
    n = len(news["공모전"])
    titles = {
        "뉴스": (f"오늘의 AI 뉴스 {len(news['뉴스'])}개", "news.png"),
        "공모전": (f"지금 낼 수 있는 AI 공모전 {n}개" if n else "오늘은 새 공모전 소식이 없습니다", "contest.png"),
    }
    deliver(today, {
        name: {
            "object_type": "feed",
            "content": {"title": title, "image_url": f"{SITE}/{today}/{image}", "image_width": 1080, "image_height": 1350, "link": link},
            "buttons": [{"title": "전체 보기", "link": link}],
        }
        for name, (title, image) in titles.items()
    }, [f"{today}/{f}" for f in ("index.html", "news.png", "contest.png")])


def check(today):
    if (ROOT / "data" / "news" / f"{today}.json").exists():
        cards(today)  # 올라왔는데 아직 못 보냈으면 지금 보낸다
    else:
        deliver(today, {"준비 실패 안내": text("오늘 소식이 아직 준비되지 않았습니다.\n늦게라도 만들어지면 바로 보내드립니다.")})


def test(today):
    deliver(today, {f"연결 시험 {now():%H:%M}": text("클라우드 연결 시험입니다.\n노트북 없이 GitHub에서 보냈습니다.")})


if __name__ == "__main__":
    run = {"cards": cards, "check": check, "test": test}.get(sys.argv[1] if len(sys.argv) > 1 else "")
    run(now().date().isoformat()) if run else sys.exit(__doc__)
