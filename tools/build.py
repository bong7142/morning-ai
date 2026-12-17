"""소식.json으로 카톡 카드 2장(news.png, contest.png)과 전체 페이지(index.html)를 만든다.

사용법: python build.py 결과/2026-12-12
"""
import datetime as dt
import glob
import html
import json
import pathlib
import subprocess
import sys
import tempfile
import os
import urllib.request

W, H = 1080, 1350
BROWSERS = (
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    *sorted(glob.glob("/opt/pw-browsers/chromium*/chrome-linux*/chrome"), reverse=True),
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
)
FONT_URL = "https://raw.githubusercontent.com/google/fonts/main/ofl/notosanskr/NotoSansKR%5Bwght%5D.ttf"
DAYS = "월화수목금토일"
e = html.escape


def day_color(d):
    """한국 달력처럼 토요일은 파랑, 일요일은 빨강."""
    return {5: "#1F5FD0", 6: "#D7263D"}.get(d.weekday(), "#16202E")


def font():
    """카드 글꼴(Noto Sans KR). 컴퓨터에 없으면 한 번 내려받는다."""
    path = pathlib.Path(r"C:\Windows\Fonts\NotoSansKR-VF.ttf")
    if not path.is_file():
        path = pathlib.Path(tempfile.gettempdir()) / "NotoSansKR-VF.ttf"
    if not path.is_file():
        with urllib.request.urlopen(FONT_URL, timeout=60) as r:
            path.write_bytes(r.read())
    return path.as_uri()


def left(c, today):
    return (dt.date.fromisoformat(c["마감"]) - today).days


def dday(n):
    return "오늘" if n == 0 else f"D-{n}"


CARD_CSS = """*{margin:0;padding:0;box-sizing:border-box}
@font-face{font-family:K;src:url("VAR_FONT");font-weight:100 900}
html,body{width:1080px;height:1350px;overflow:hidden}
body{font-family:K,"Malgun Gothic",sans-serif;word-break:keep-all;letter-spacing:-.045em;
 display:flex;flex-direction:column;padding:56px 60px 60px}
header{display:flex;align-items:center;gap:36px;height:196px;flex:none;margin-bottom:20px}
.cal{width:176px;height:196px;background:#fff;border-top:26px solid VAR_BIND;text-align:center;color:VAR_DAY;flex:none}
.cal b{display:block;font-size:112px;line-height:116px;font-weight:800;letter-spacing:-.06em}
.cal span{display:block;font-size:40px;line-height:44px;font-weight:700}
h1{font-size:118px;font-weight:900;line-height:1}
main{flex:1;display:flex;flex-direction:column;min-height:0}
section{flex:1;display:flex;flex-direction:column;justify-content:center;min-height:0}
section+section{border-top:5px solid VAR_LINE}
h2{font-weight:800;font-size:80px;line-height:1.14;text-wrap:balance}
p{font-weight:500;font-size:57px;line-height:1.28;margin-top:14px}
"""
# 글자가 칸을 넘치면 조금씩 줄인다. 너무 작아지면 문구를 줄여야 하므로 표시를 남긴다.
FIT = """<script>
document.fonts.ready.then(()=>{let s=1;const m=document.querySelector('main');
const over=()=>[...m.children].some(x=>x.scrollHeight>x.clientHeight+1||[...x.querySelectorAll('h2,p,.d')].some(y=>y.scrollWidth>y.clientWidth+1))||m.scrollHeight>m.clientHeight+1;
const base=[...m.querySelectorAll('h2,p')].map(x=>[x,parseFloat(getComputedStyle(x).fontSize)]);
while(over()&&s>.8){s-=.02;base.forEach(([x,f])=>x.style.fontSize=f*s+'px')}
if(over())document.body.innerHTML='<h1>문구가 깁니다</h1>'})
</script>"""


def card(kind, d, body, colors, extra=""):
    css = CARD_CSS.replace("VAR_FONT", font()).replace("VAR_DAY", day_color(d)).replace("VAR_BIND", colors["bind"]).replace("VAR_LINE", colors["line"])
    css += f"body{{background:{colors['bg']};color:{colors['ink']}}}" + extra
    return (
        f'<!doctype html><meta charset="utf-8"><style>{css}</style><header><div class="cal"><b>{d.day}</b>'
        f"<span>{DAYS[d.weekday()]}요일</span></div><h1>{kind}</h1></header><main>{body}</main>{FIT}"
    )


def news_card(data, d):
    body = "".join(
        f"<section><h2>{e(n['제목'])}</h2><p>{e(n['한줄'])}</p></section>" for n in data["뉴스"][:3]
    )
    colors = {"bg": "#FFCB2E", "ink": "#16202E", "bind": "#16202E", "line": "#16202E"}
    return card("AI 뉴스", d, body, colors)


def contest_card(data, d):
    rows = [c for c in data["공모전"] if c.get("카드")][:3]
    body = "".join(
        f'<section class="{"now" if left(c, d) <= 3 else ""}"><div class="d{" long" if left(c, d) > 9 else ""}">{dday(left(c, d))}</div>'
        f"<div><h2>{e(c['이름'])}</h2><p>{e(c['상금'])}</p></div></section>"
        for c in rows
    ) or "<section><div><h2>오늘은 새 소식이 없습니다</h2></div></section>"
    colors = {"bg": "#0F5B4F", "ink": "#FFFFFF", "bind": "#FF8A5C", "line": "#4F8A80"}
    extra = """section{flex-direction:row;align-items:center;justify-content:flex-start;gap:40px}
section>div:last-child{flex:1;min-width:0}h2{font-size:72px}
.d{width:268px;flex:none;font-size:118px;font-weight:900;line-height:196px;text-align:center;background:#fff;color:#0F5B4F;letter-spacing:-.06em}
.d.long{font-size:96px}.now .d{background:#FF8A5C;color:#16202E}"""
    return card("AI 공모전", d, body, colors, extra)


PAGE_CSS = """*{margin:0;padding:0;box-sizing:border-box}
body{font-family:"Pretendard","Apple SD Gothic Neo","Noto Sans KR","Malgun Gothic",sans-serif;color:#16202E;background:#fff;
 font-size:17px;line-height:1.65;word-break:keep-all;overflow-wrap:anywhere;letter-spacing:-.015em}
a{color:inherit}
a:focus-visible{outline:3px solid #1F5FD0;outline-offset:3px}
.top{background:#FFCB2E}
.in{max-width:680px;margin:0 auto;padding:0 20px}
.top .in{display:flex;align-items:center;gap:20px;padding-top:28px;padding-bottom:28px}
.cal{width:104px;background:#fff;border-top:16px solid #16202E;text-align:center;flex:none;color:VAR_DAY}
.cal b{display:block;font-size:64px;line-height:68px;font-weight:800;letter-spacing:-.05em}
.cal span{display:block;font-weight:700;padding-bottom:8px;line-height:24px}
h1{font-size:32px;line-height:1.2;font-weight:800;letter-spacing:-.04em}
.top p{margin-top:8px}
nav{display:flex;gap:10px;margin-top:10px}
nav a{font-weight:700;min-height:44px;display:inline-flex;align-items:center;margin-right:8px}
h2{font-size:26px;font-weight:800;letter-spacing:-.04em;padding:40px 0 8px}
article{padding:22px 0;border-bottom:1px solid #D5DAE1}
h3{font-size:21px;line-height:1.35;font-weight:800;letter-spacing:-.035em}
article p{margin-top:8px}
.go{display:inline-flex;align-items:center;min-height:44px;font-weight:700;color:#1B54B8}
.sub{color:#566070;font-size:15px}
.c{display:grid;grid-template-columns:76px 1fr;gap:16px}
.d{font-size:26px;font-weight:800;line-height:56px;height:56px;text-align:center;background:#DCEBE7;color:#0F5B4F;letter-spacing:-.05em}
.now .d{background:#FF8A5C;color:#16202E}
dl{margin-top:8px;display:grid;grid-template-columns:auto 1fr;column-gap:12px}
dt{color:#566070}dd{font-weight:600}
footer{margin-top:40px;background:#F0F3F6;color:#4A5463;font-size:15px}
footer .in{padding-top:24px;padding-bottom:32px}"""


def link(url, label, what):
    return f'<a class="go" href="{e(url)}" target="_blank" rel="noopener noreferrer" aria-label="{e(what)} {label}">{label}</a>'


def page(data, d):
    news = "".join(
        f"<article><h3>{e(n['제목'])}</h3><p>{e(n['내용'])}</p>"
        f'{link(n["링크"], n["출처"] + "에서 원문 보기", n["제목"])}</article>'
        for n in data["뉴스"]
    )
    rows = ""
    for c in sorted(data["공모전"], key=lambda c: c["마감"]):
        n, end = left(c, d), dt.date.fromisoformat(c["마감"])
        time = f" {c['시각']}까지" if c["시각"] else "까지 (시각은 공고 확인 필요)"
        note = "" if c["확인"] == "공식" else '<p class="sub">공모전 목록 사이트의 정보입니다. 신청 전에 공식 공고를 확인하세요.</p>'
        links = (link(c["링크"], "공식 사이트 보기", c["이름"]) if c["링크"] else "") + (
            "&emsp;" if c["링크"] and c["목록"] else "") + (link(c["목록"], "공고 내용 보기", c["이름"]) if c["목록"] else "")
        rows += (
            f'<article class="c {"now" if n <= 3 else ""}"><div class="d">{dday(n)}</div><div><h3>{e(c["이름"])}</h3>'
            f"<p>{e(c['내용'])}</p><dl><dt>마감</dt><dd>{end.month}월 {end.day}일({DAYS[end.weekday()]}){time}</dd>"
            f"<dt>상금</dt><dd>{e(c['상금'])}</dd><dt>자격</dt><dd>{e(c['자격'])}</dd><dt>주최</dt><dd>{e(c['주최'])}</dd></dl>"
            f"{note}{links}</div></article>"
        )
    rows = rows or "<article><p>오늘은 새로 알려드릴 공모전이 없습니다.</p></article>"
    failed = f"<p>오늘 열리지 않아 빠진 곳: {e(', '.join(data['실패']))}</p>" if data.get("실패") else ""
    return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>{d.month}월 {d.day}일 AI 아침 소식</title>
<style>{PAGE_CSS.replace("VAR_DAY", day_color(d))}</style></head><body>
<div class="top"><div class="in"><div class="cal"><b>{d.day}</b><span>{DAYS[d.weekday()]}요일</span></div>
<div><h1>{d.month}월 {d.day}일<br>AI 아침 소식</h1><nav aria-label="바로 가기"><a href="#news">뉴스 {len(data['뉴스'])}개</a><a href="#contest">공모전 {len(data['공모전'])}개</a></nav></div></div></div>
<div class="in"><h2 id="news">AI 뉴스</h2>{news}<h2 id="contest">AI 공모전</h2>{rows}</div>
<footer><div class="in"><p>AI가 기사와 공고를 읽고 짧게 정리했습니다. 중요한 내용은 원문에서 확인하세요.</p>{failed}</div></footer>
</body></html>"""


def shoot(browser, source, target):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp = pathlib.Path(tmp)
        (tmp / "c.html").write_text(source, encoding="utf-8")
        subprocess.run(
            [browser, *([] if os.name == "nt" else ["--no-sandbox"]), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
             f"--window-size={W},{H}", "--virtual-time-budget=4000", f"--user-data-dir={tmp / 'p'}",
             f"--screenshot={tmp / 'c.png'}", (tmp / "c.html").as_uri()],
            capture_output=True, timeout=120,
        )
        if not (tmp / "c.png").is_file():
            sys.exit(f"{target.name}을 만들지 못했습니다.")
        target.write_bytes((tmp / "c.png").read_bytes())


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    out = pathlib.Path(sys.argv[1])
    data = json.loads((out / "소식.json").read_text(encoding="utf-8"))
    d = dt.date.fromisoformat(data["날짜"])
    browser = next((b for b in BROWSERS if os.path.exists(b)), None) or sys.exit("Edge나 Chrome을 찾지 못했습니다.")
    shoot(browser, news_card(data, d), out / "news.png")
    shoot(browser, contest_card(data, d), out / "contest.png")
    (out / "index.html").write_text(page(data, d), encoding="utf-8")
    print("완성:", *(f.name for f in sorted(out.iterdir())))


if __name__ == "__main__":
    main()
