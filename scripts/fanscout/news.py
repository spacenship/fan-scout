"""News and feeds.

- google_news(): Google News RSS search for Korean news (no key needed)
- rss(): any RSS 2.0 / Atom feed (blogs, press rooms, YouTube, ...)
- naver(): Naver Search API (news / blog / cafearticle / webkr) with the user's own app keys
"""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET

from . import config, net, timeutil
from .items import Item

ATOM = "{http://www.w3.org/2005/Atom}"


def _strip(s: str) -> str:
    return net.strip_tags(html.unescape(s or ""))


def google_news(query: str, *, days: int | None = None, limit: int = 30) -> list[Item]:
    q = query + (f" when:{days}d" if days else "")
    url = f"https://news.google.com/rss/search?q={net.quote(q)}&hl=ko&gl=KR&ceid=KR:ko"
    items = rss(url, limit=200)
    out, seen = [], set()
    for it in items:
        it.platform = "news"
        # Google titles end with " - 언론사"; keep the outlet separately.
        m = re.match(r"^(.*) - ([^-]+)$", it.title)
        if m:
            it.title, it.author = m.group(1).strip(), m.group(2).strip()
        key = re.sub(r"\W+", "", it.title)[:40]
        if key in seen:
            continue
        seen.add(key)
        out.append(it)
    out.sort(key=lambda i: i.time or timeutil.now(), reverse=True)
    return out[:limit]


def rss(url: str, *, limit: int = 30) -> list[Item]:
    root = ET.fromstring(net.fetch(url, headers={"Accept": "application/rss+xml, application/atom+xml, */*"}).body)
    items: list[Item] = []
    if root.tag == ATOM + "feed":
        for e in root.findall(ATOM + "entry"):
            link = e.find(ATOM + "link")
            href = link.get("href") if link is not None else ""
            items.append(
                Item(
                    platform="rss",
                    id=(e.findtext(ATOM + "id") or href),
                    title=_strip(e.findtext(ATOM + "title") or ""),
                    url=href,
                    time=timeutil.parse(e.findtext(ATOM + "published") or e.findtext(ATOM + "updated")),
                    author=_strip(e.findtext(f"{ATOM}author/{ATOM}name") or ""),
                    text=_strip(e.findtext(ATOM + "summary") or e.findtext(ATOM + "content") or ""),
                )
            )
    else:
        for e in root.iter("item"):
            src = e.find("source")
            items.append(
                Item(
                    platform="rss",
                    id=(e.findtext("guid") or e.findtext("link") or ""),
                    title=_strip(e.findtext("title") or ""),
                    url=(e.findtext("link") or "").strip(),
                    time=timeutil.parse(e.findtext("pubDate") or e.findtext("{http://purl.org/dc/elements/1.1/}date")),
                    author=(src.text if src is not None else "") or _strip(e.findtext("author") or ""),
                    text=_strip(e.findtext("description") or ""),
                    extra={"source": src.get("url") if src is not None else ""},
                )
            )
    return items[:limit]


NAVER_KINDS = ("news", "blog", "cafearticle", "webkr", "image", "kin")


def naver(kind: str, query: str, *, sort: str = "date", limit: int = 30) -> list[Item]:
    """Naver Search API. Needs NAVER_CLIENT_ID / NAVER_CLIENT_SECRET (developers.naver.com app)."""
    if kind not in NAVER_KINDS:
        raise ValueError(f"kind must be one of {NAVER_KINDS}")
    cid, secret = config.secret("naver", "client_id"), config.secret("naver", "client_secret")
    if not (cid and secret):
        raise config.MissingKey(
            "네이버 검색 API 키가 없습니다. developers.naver.com 에서 애플리케이션(검색 API)을 등록한 뒤 "
            "환경변수 NAVER_CLIENT_ID / NAVER_CLIENT_SECRET 또는 secrets.toml 의 [naver] 에 넣어 주세요. "
            "(python scout.py keys 로 위치 확인)"
        )
    url = f"https://openapi.naver.com/v1/search/{kind}.json?query={net.quote(query)}&display={min(limit, 100)}&sort={sort}"
    d = net.get_json(url, headers={"X-Naver-Client-Id": cid, "X-Naver-Client-Secret": secret})
    out = []
    for r in d.get("items", []):
        when = timeutil.parse(r.get("pubDate") or r.get("postdate"))
        link = r.get("originallink") or r.get("link", "")
        author = r.get("bloggername") or r.get("cafename") or ""
        out.append(
            Item(
                platform=f"naver-{kind}",
                id=r.get("link", link),
                title=_strip(r.get("title", "")),
                url=r.get("link", link) if kind in ("blog", "cafearticle") else link,
                time=when,
                author=author,
                text=_strip(r.get("description", "")),
                extra={"source": r.get("cafeurl") or r.get("bloggerlink") or ""},
            )
        )
    return out
