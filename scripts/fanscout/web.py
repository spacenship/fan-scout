"""Generic page inspection: meta tags, text, images, links, regex grep.

Most Korean event/shop/notice pages put what matters in:
  - og:title / og:description / meta description (Instagram captions, fan boards, news)
  - inline JS variables (cafe24: option_stock_data, product_price; countdowns: endDate)
  - images (the actual notice is often a tall image: download it, then read it)
"""

from __future__ import annotations

import html
import re
import urllib.parse

from . import net

_META = re.compile(r"<meta\s+[^>]*>", re.I)
_ATTR = re.compile(r'([a-zA-Z:_-]+)\s*=\s*("([^"]*)"|\'([^\']*)\')')

WANTED_META = (
    "og:title", "og:description", "description", "og:image", "og:url", "og:type", "og:site_name",
    "article:published_time", "article:modified_time", "og:regdate", "twitter:title", "twitter:description",
    "keywords", "author", "date", "pubdate",
)


def metas(text: str) -> dict:
    found = {}
    for m in _META.finditer(text):
        attrs = {a.group(1).lower(): html.unescape(a.group(3) if a.group(3) is not None else a.group(4) or "") for a in _ATTR.finditer(m.group(0))}
        name = (attrs.get("property") or attrs.get("name") or attrs.get("itemprop") or "").lower()
        if name in WANTED_META and "content" in attrs and name not in found:
            found[name] = attrs["content"]
    t = re.search(r"<title[^>]*>(.*?)</title>", text, re.S | re.I)
    if t:
        found["title"] = html.unescape(t.group(1)).strip()
    c = re.search(r'<link[^>]+rel="canonical"[^>]+href="([^"]+)"', text, re.I)
    if c:
        found["canonical"] = c.group(1)
    return found


def images(text: str, base: str, limit: int = 80) -> list[str]:
    out = []
    for m in re.finditer(r"<img\b[^>]*>", text, re.I):
        tag = m.group(0)
        src = None
        for attr in ("data-original", "data-src", "data-lazy-src", "ec-data-src", "src"):
            a = re.search(attr + r'\s*=\s*["\']([^"\']+)["\']', tag, re.I)
            if a and not a.group(1).startswith("data:"):
                src = a.group(1)
                break
        if src:
            out.append(urllib.parse.urljoin(base, html.unescape(src)))
    # og:image and CSS background images often hold the key visual / notice
    out += [urllib.parse.urljoin(base, html.unescape(u)) for u in re.findall(r'url\(["\']?([^"\')]+\.(?:jpe?g|png|gif|webp)[^"\')]*)', text, re.I)]
    return list(dict.fromkeys(out))[:limit]


def links(text: str, base: str, pattern: str | None = None, limit: int = 200) -> list[tuple[str, str]]:
    rx = re.compile(pattern) if pattern else None
    out, seen = [], set()
    for m in re.finditer(r"<a\b[^>]*href\s*=\s*[\"']([^\"'#]+)[\"'][^>]*>(.*?)</a>", text, re.I | re.S):
        href = urllib.parse.urljoin(base, html.unescape(m.group(1)).strip())
        if href.startswith("javascript:") or href in seen:
            continue
        label = " ".join(net.strip_tags(m.group(2)).split())
        if rx and not (rx.search(href) or rx.search(label)):
            continue
        seen.add(href)
        out.append((href, label))
        if len(out) >= limit:
            break
    return out


def grep(text: str, pattern: str, context: int = 120, limit: int = 20) -> list[str]:
    out = []
    for m in re.finditer(pattern, text, re.I | re.S):
        a, b = max(0, m.start() - context), min(len(text), m.end() + context)
        out.append(" ".join(text[a:b].split()))
        if len(out) >= limit:
            break
    return out


def body_text(text: str) -> str:
    m = re.search(r"<body[^>]*>(.*)</body>", text, re.S | re.I)
    return net.strip_tags(m.group(1) if m else text)
