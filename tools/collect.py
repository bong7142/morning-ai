"""AI 뉴스와 AI 공모전 후보를 모아 JSON으로 저장한다. 고르고 요약하는 일은 하지 않는다.

사용법: python collect.py 후보.json [--hours 24]
"""
import argparse
import datetime as dt
import email.utils
import gzip
import html
import json
import pathlib
import re
import sys
import time
import urllib.parse
import urllib.request

KST = dt.timezone(dt.timedelta(hours=9))
FEEDS = {
    "AI타임스": "https://www.aitimes.com/rss/allArticle.xml",
    "전자신문": "https://rss.etnews.com/04046.xml",
    "ZDNet Korea": "https://feeds.feedburner.com/zdkorea",
    "The Decoder": "https://the-decoder.com/feed/",
    "SiliconANGLE": "https://siliconangle.com/category/ai/feed/",
    "Engadget": "https://www.engadget.com/rss.xml",
    "IEEE Spectrum": "https://spectrum.ieee.org/feeds/topic/artificial-intelligence.rss",
    "OpenAI": "https://openai.com/news/rss.xml",
    "Google": "https://blog.google/technology/ai/rss/",
    "Google DeepMind": "https://deepmind.google/blog/rss.xml",
}
WEVITY = "https://www.wevity.com/?c=find&s=1&gub=1&cidx={}&gp={}"
CONTESTKOREA = "https://www.contestkorea.com/sub/list.php?int_gbn=1&page={}"
AI = re.compile(r"(?<![A-Za-z])AI(?![A-Za-z])|인공지능|생성형|챗GPT|딥러닝|머신러닝|LLM|GPT", re.I)


def get(url):
    req = urllib.request.Request(
        url, headers={"User-Agent": "Mozilla/5.0 (compatible; personal-feed-reader)"}
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        body = r.read(5_000_000)
        if body[:2] == b"\x1f\x8b":
            body = gzip.decompress(body)
        return body.decode(r.headers.get_content_charset() or "utf-8", "replace")


def text(s):
    s = re.sub(r"(?s)<!\[CDATA\[(.*?)\]\]>", r"\1", s)
    s = re.sub(r"(?s)<(script|style)\b.*?</\1>", " ", html.unescape(s))
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def when(s):
    s = text(s)
    try:
        d = email.utils.parsedate_to_datetime(s)
    except (TypeError, ValueError):
        try:
            d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            return None
    return (d if d.tzinfo else d.replace(tzinfo=KST)).astimezone(KST)


def tag(item, names):
    m = re.search(rf"(?s)<(?:{names})(?:\s[^>]*)?>(.*?)</(?:{names})>", item)
    return m[1] if m else ""


def feed(name, url, since):
    rows = []
    for item in re.findall(r"(?s)<(?:item|entry)[ >].*?</(?:item|entry)>", get(url)):
        date = when(tag(item, "pubDate|published|updated|dc:date"))
        if not date or date < since:
            continue
        link = text(tag(item, "link"))
        if not link:
            m = re.search(r'<link[^>]*href="([^"]+)"', item)
            link = html.unescape(m[1]) if m else ""
        summary = text(tag(item, "description|summary|content:encoded|content"))[:400]
        title = text(tag(item, "title"))
        # 종합 매체는 AI와 관련된 소식만 남긴다
        if name in ("전자신문", "ZDNet Korea", "Engadget") and not AI.search(title + " " + summary):
            continue
        rows.append({"출처": name, "제목": title, "시각": f"{date:%m-%d %H:%M}", "링크": link, "설명": summary})
    return rows


def anthropic():
    """소식 목록(RSS)이 없어 뉴스 화면의 링크만 모은다. 날짜는 원문에서 확인한다."""
    page = get("https://www.anthropic.com/news")
    rows = {}
    for href, body in re.findall(r'(?s)<a[^>]*href="(/news/[^"#?]+)"[^>]*>(.*?)</a>', page):
        rows.setdefault(href, text(body)[:200])
    return [
        {"출처": "Anthropic", "제목": t, "시각": "", "링크": "https://www.anthropic.com" + h, "설명": ""}
        for h, t in list(rows.items())[:8]
    ]


def contests(name, pages, pattern):
    rows = {}
    for url in pages:
        page = get(url)
        for href, body in re.findall(pattern, page):
            title = text(body)
            if title and AI.search(title):
                rows.setdefault(urllib.parse.urljoin(url, html.unescape(href)), title[:200])
        time.sleep(2)  # 천천히 접속한다
    return [{"출처": name, "제목": t, "링크": h} for h, t in rows.items()]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--hours", type=int, default=24)
    a = ap.parse_args()
    now = dt.datetime.now(KST)
    result = {"수집": f"{now:%Y-%m-%d %H:%M}", "뉴스": [], "공모전": [], "실패": []}

    jobs = [("뉴스", n, lambda n=n, u=u: feed(n, u, now - dt.timedelta(hours=a.hours))) for n, u in FEEDS.items()]
    jobs.append(("뉴스", "Anthropic", anthropic))
    # 위비티: 20 웹·모바일·IT, 21 게임·소프트웨어, 3 영상, 1 기획·아이디어
    jobs.append(("공모전", "위비티", lambda: contests(
        "위비티",
        [WEVITY.format(c, p) for c in (20, 21, 3, 1) for p in (1, 2)],
        r'(?s)<a[^>]*href="(\?c=find[^"]*gbn=view[^"]*)"[^>]*>(.*?)</a>')))
    jobs.append(("공모전", "콘테스트코리아", lambda: contests(
        "콘테스트코리아",
        [CONTESTKOREA.format(p) for p in range(1, 6)],
        r'(?s)<a[^>]*href="(view\.php[^"]*)"[^>]*>(.*?)</a>')))
    for kind, name, run in jobs:
        try:
            rows = run()
            result[kind] += rows
            print(f"{name}: {len(rows)}건")
        except Exception as e:  # 한 곳이 실패해도 나머지로 계속한다
            result["실패"].append(name)
            print(f"{name}: 실패 ({e})")
    pathlib.Path(a.out).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
