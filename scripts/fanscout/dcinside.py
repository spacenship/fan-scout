"""DC Inside galleries: list / keyword search / read a post. Works without login.

Gallery kinds: "board" (정식), "mgallery" (마이너), "mini" (미니). kind="auto" tries each.
Search type s_type: search_subject_memo (제목+내용, default), search_subject (제목),
search_memo (내용), search_name (글쓴이).

DC search works in blocks of ~10,000 post numbers; the "다음 검색" link (search_pos) moves
one block further back in time. pages= counts result pages across blocks.
"""

from __future__ import annotations

import html
import re

from . import net, timeutil
from .items import Item

BASE = "https://gall.dcinside.com"
PREFIX = {"board": "/board", "mgallery": "/mgallery/board", "mini": "/mini/board"}
_kind_cache: dict[str, str] = {}

_ROW = re.compile(r'<tr class="ub-content[^"]*"[^>]*data-no="(\d+)"[^>]*data-type="([^"]*)"(.*?)</tr>', re.S)


def _list_url(gallery: str, kind: str, **params) -> str:
    q = "&".join(f"{k}={net.quote(str(v))}" for k, v in params.items() if v not in (None, ""))
    return f"{BASE}{PREFIX[kind]}/lists/?id={gallery}" + (f"&{q}" if q else "")


def _parse_rows(page: str, gallery: str, kind: str) -> list[Item]:
    items = []
    for no, dtype, body in _ROW.findall(page):
        num = re.search(r'<td class="gall_num"[^>]*>(.*?)</td>', body, re.S)
        if num and not net.strip_tags(num.group(1)).strip().isdigit():
            continue  # 공지 / AD / 설문
        tit = re.search(r'<td class="gall_tit[^"]*"[^>]*>(.*?)</td>', body, re.S)
        title_html = tit.group(1) if tit else ""
        reply = re.search(r'class="reply_num"[^>]*>\[(\d+)', title_html)
        title = net.strip_tags(re.sub(r'<a class="reply_numbox.*?</a>', "", title_html, flags=re.S))
        head = re.search(r'<td class="gall_subject"[^>]*>(.*?)</td>', body, re.S)
        date = re.search(r'<td class="gall_date" title="([^"]+)"', body)
        nick = re.search(r'data-nick="([^"]*)"', body)
        uid = re.search(r'data-uid="([^"]*)"', body)
        ip = re.search(r'data-ip="([^"]*)"', body)
        views = re.search(r'<td class="gall_count"[^>]*>(.*?)</td>', body)
        rec = re.search(r'<td class="gall_recommend"[^>]*>(.*?)</td>', body)
        writer = html.unescape(nick.group(1)) if nick else ""
        if uid and uid.group(1):
            writer += f" ({uid.group(1)})"
        elif ip and ip.group(1):
            writer += f" ({ip.group(1)})"
        items.append(
            Item(
                platform="dcinside",
                id=f"{gallery}:{no}",
                title=" ".join(title.split()),
                url=f"{BASE}{PREFIX[kind]}/view/?id={gallery}&no={no}",
                time=timeutil.parse(date.group(1)) if date else None,
                author=writer,
                extra={
                    "no": int(no),
                    "kind": {
                        "icon_pic": "이미지", "icon_txt": "글", "icon_movie": "영상",
                        "icon_recomimg": "개념글", "icon_recomtxt": "개념글", "icon_recomovie": "개념글(영상)",
                    }.get(dtype, dtype),
                    "head": net.strip_tags(head.group(1)) if head else "",
                    "views": net.strip_tags(views.group(1)) if views else "",
                    "recommend": net.strip_tags(rec.group(1)) if rec else "",
                    "comments": reply.group(1) if reply else "",
                },
            )
        )
    return items


def _detect(gallery: str, kind: str) -> tuple[str, str]:
    """Return (kind, first page html)."""
    kinds = [kind] if kind != "auto" else ([_kind_cache[gallery]] if gallery in _kind_cache else ["mgallery", "board", "mini"])
    last = None
    for k in kinds:
        try:
            r = net.fetch(_list_url(gallery, k))
        except net.FetchError as e:
            last = e
            continue
        if _ROW.search(r.text):
            _kind_cache[gallery] = k
            return k, r.text
    raise last or net.FetchError(gallery, None, "갤러리를 찾지 못했습니다 (id·종류 확인)")


def lists(
    gallery: str,
    keyword: str | None = None,
    *,
    kind: str = "auto",
    s_type: str = "search_subject_memo",
    pages: int = 1,
    recommend: bool = False,
    since=None,
) -> list[Item]:
    """Recent posts, or keyword search results, newest first."""
    if kind == "auto":
        kind, first = _detect(gallery, kind)
    else:
        first = None
    params = {"exception_mode": "recommend" if recommend else None}
    if keyword:
        params.update(s_type=s_type, s_keyword=keyword)
    url = _list_url(gallery, kind, **params)
    items: list[Item] = []
    fetched = 0
    page_no = 1
    while url and fetched < pages:
        text = first if (first and not keyword and not recommend and fetched == 0) else net.fetch(url, referer=BASE + "/").text
        fetched += 1
        rows = _parse_rows(text, gallery, kind)
        items += rows
        if since and rows and all(r.time and r.time < since for r in rows):
            break
        # Next page inside this search block, else jump to the next block ("다음 검색").
        nxt = None
        m = re.search(r'<a href="([^"]*[?&]page=' + str(page_no + 1) + r'[^"]*)"', text)
        if m and rows:
            nxt, page_no = m.group(1), page_no + 1
        elif keyword:
            m = re.search(r'<a[^>]+href="([^"]*search_pos=[^"]*)"[^>]*class="search_next"', text) or re.search(
                r'class="search_next"[^>]*href="([^"]*search_pos=[^"]*)"', text
            )
            if m:
                nxt, page_no = m.group(1), 1
        url = html.unescape(BASE + nxt) if nxt and nxt.startswith("/") else (html.unescape(nxt) if nxt else None)
    seen, out = set(), []
    for it in items:
        if it.id not in seen and (since is None or (it.time and it.time >= since)):
            seen.add(it.id)
            out.append(it)
    out.sort(key=lambda i: i.extra["no"], reverse=True)
    return out


def _balanced_div(text: str, start: int) -> str:
    """Return inner HTML of the <div> that opens at text[start]."""
    depth, i = 0, start
    tag = re.compile(r"<(/?)div\b[^>]*>", re.I)
    open_end = None
    for m in tag.finditer(text, start):
        if m.group(1):
            depth -= 1
            if depth == 0:
                return text[open_end : m.start()]
        else:
            if depth == 0:
                open_end = m.end()
            depth += 1
    return text[open_end or start :]


def post(gallery: str, no: int | str, *, kind: str = "auto") -> Item:
    kinds = [kind] if kind != "auto" else ([_kind_cache[gallery]] if gallery in _kind_cache else ["mgallery", "board", "mini"])
    last = None
    for k in kinds:
        url = f"{BASE}{PREFIX[k]}/view/?id={gallery}&no={no}"
        try:
            text = net.fetch(url, referer=_list_url(gallery, k)).text
        except net.FetchError as e:
            last = e
            continue
        m = re.search(r'<div class="write_div"[^>]*>', text)
        if not m:
            last = net.FetchError(url, 200, "본문을 찾지 못했습니다 (삭제됐거나 다른 갤러리 종류)")
            continue
        _kind_cache[gallery] = k
        body_html = _balanced_div(text, m.start())
        title = re.search(r'<span class="title_subject">(.*?)</span>', text, re.S)
        head = re.search(r'<span class="title_headtext">(.*?)</span>', text, re.S)
        date = re.search(r'<span class="gall_date" title="([^"]+)"', text)
        nick = re.search(r'<div class="gall_writer[^"]*"[^>]*data-nick="([^"]*)"[^>]*data-uid="([^"]*)"[^>]*data-ip="([^"]*)"', text)
        images = []
        for im in re.finditer(r"<img[^>]+>", body_html):
            src = re.search(r'(?:data-original|src)="([^"]+)"', im.group(0))
            if src and "dcinside" in src.group(1) and "/dccon" not in src.group(1):
                images.append(html.unescape(src.group(1)))
        x_posts = [html.unescape(u) for u in re.findall(r'data-x-url="([^"]+)"', body_html)]
        links = [html.unescape(u) for u in re.findall(r'<a[^>]+href="(https?://[^"]+)"', body_html)]
        writer = ""
        if nick:
            writer = html.unescape(nick.group(1)) + (f" ({nick.group(2)})" if nick.group(2) else (f" ({nick.group(3)})" if nick.group(3) else ""))
        return Item(
            platform="dcinside",
            id=f"{gallery}:{no}",
            title=net.strip_tags(title.group(1)) if title else "",
            url=url,
            time=timeutil.parse(date.group(1)) if date else None,
            author=writer,
            text=net.strip_tags(body_html),
            extra={
                "head": net.strip_tags(head.group(1)).strip("[]") if head else "",
                "images": list(dict.fromkeys(images)),
                "x_posts": list(dict.fromkeys(x_posts)),
                "links": list(dict.fromkeys(l for l in links if "dcinside.com" not in l)),
                "image_referer": BASE + "/",
            },
        )
    raise last or net.FetchError(str(no), None, "글을 찾지 못했습니다")
