"""X (Twitter): read one post without logging in, through X's own embed endpoint.

cdn.syndication.twimg.com/tweet-result is what embedded-tweet widgets use. It returns the text,
created_at, media, the quoted post and the parent post. Very long posts ("note tweets") come back
cut short; open the status URL in a browser for those.

Listing a profile's timeline or searching X is NOT possible here: those need a browser
(search needs a logged-in session). See references/browser-recipes.md.
"""

from __future__ import annotations

import math
import re

from . import net, timeutil
from .items import Item

_ID = re.compile(r"status(?:es)?/(\d{1,25})")
_DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"


def parse_id(value: str) -> str:
    value = value.strip()
    if value.isdigit():
        return value
    m = _ID.search(value)
    if not m:
        raise ValueError(f"X 글 ID나 URL이 아닙니다: {value!r}")
    return m.group(1)


def _token(tweet_id: str) -> str:
    """Port of the widget's token: ((id / 1e15) * PI).toString(36).replace(/(0+|\\.)/g, '')."""
    x = (int(tweet_id) / 1e15) * math.pi
    ip, frac = int(x), x - int(x)
    whole = ""
    while ip:
        whole = _DIGITS[ip % 36] + whole
        ip //= 36
    out = (whole or "0") + "."
    for _ in range(11):
        frac *= 36
        d = int(frac)
        out += _DIGITS[d]
        frac -= d
    return re.sub(r"(0+|\.)", "", out)


def _expand(text: str, entities: dict) -> str:
    for u in (entities or {}).get("urls", []) or []:
        if u.get("url") and u.get("expanded_url"):
            text = text.replace(u["url"], u["expanded_url"])
    for m in (entities or {}).get("media", []) or []:
        if m.get("url"):
            text = text.replace(m["url"], "").rstrip()
    return text


def _media(d: dict) -> list[dict]:
    out = []
    for m in d.get("mediaDetails", []) or []:
        kind = m.get("type")
        if kind == "photo":
            out.append({"type": "photo", "url": m.get("media_url_https", "") + "?name=orig"})
        elif kind in ("video", "animated_gif"):
            variants = [v for v in (m.get("video_info") or {}).get("variants", []) if v.get("content_type") == "video/mp4"]
            best = max(variants, key=lambda v: v.get("bitrate", 0), default=None)
            out.append({"type": kind, "poster": m.get("media_url_https"), "url": best and best.get("url")})
    return out


def _to_item(d: dict) -> Item:
    user = d.get("user") or {}
    handle = user.get("screen_name", "")
    tid = d.get("id_str", "")
    text = _expand(d.get("text", ""), d.get("entities") or {})
    # The endpoint cuts long posts. These hints tell the caller to open the post in a browser.
    maybe_cut = bool(d.get("note_tweet")) or text.endswith("…") or text.endswith("...")
    extra = {
        "handle": handle,
        "name": user.get("name", ""),
        "likes": d.get("favorite_count"),
        "replies": d.get("conversation_count"),
        "media": _media(d),
        "lang": d.get("lang"),
        "maybe_truncated": maybe_cut,
    }
    if d.get("in_reply_to_status_id_str"):
        extra["in_reply_to"] = d["in_reply_to_status_id_str"]
    if d.get("quoted_tweet"):
        extra["quoted"] = _to_item(d["quoted_tweet"]).to_dict()
    if d.get("parent"):
        extra["parent"] = _to_item(d["parent"]).to_dict()
    return Item(
        platform="x",
        id=tid,
        title=text.split("\n", 1)[0][:120],
        url=f"https://x.com/{handle or 'i'}/status/{tid}",
        time=timeutil.parse(d.get("created_at")),
        author=f"@{handle}" if handle else "",
        text=text,
        extra=extra,
    )


def tweet(value: str) -> Item:
    tid = parse_id(value)
    last_err = None
    for token in (_token(tid), "4"):
        url = f"https://cdn.syndication.twimg.com/tweet-result?id={tid}&lang=ko&token={token}"
        try:
            r = net.fetch(url)
        except net.FetchError as e:
            last_err = e
            continue
        if not r.body.strip():
            last_err = net.FetchError(url, r.status, "empty body")
            continue
        d = r.json()
        if d.get("__typename") == "TweetTombstone" or "tombstone" in d:
            raise net.FetchError(url, r.status, "삭제됐거나 비공개/연령제한 글 (tombstone)")
        return _to_item(d)
    raise last_err or net.FetchError(tid, None, "unknown")


def print_tweet(it: Item, indent: str = "") -> None:
    e = it.extra
    print(f"{indent}{e.get('name','')} ({it.author}) · {timeutil.fmt(it.time)} KST")
    print(f"{indent}{it.url}")
    if e.get("in_reply_to"):
        print(f"{indent}↳ 답글 대상: {e['in_reply_to']}")
    print()
    for line in it.text.splitlines() or [""]:
        print(f"{indent}{line}")
    for m in e.get("media") or []:
        print(f"{indent}[{m['type']}] {m.get('url') or m.get('poster')}")
    if e.get("maybe_truncated"):
        print(f"{indent}⚠ 본문이 잘렸을 수 있음 → 브라우저로 {it.url} 를 열어 전체 확인")
    if e.get("quoted"):
        q = e["quoted"]
        print(f"\n{indent}── 인용한 글: {q['author']} · {q['time_kst']} · {q['url']}")
        for line in q["text"].splitlines():
            print(f"{indent}   {line}")
    if e.get("parent"):
        p = e["parent"]
        print(f"\n{indent}── 원글(답글 대상): {p['author']} · {p['time_kst']} · {p['url']}")
        for line in p["text"].splitlines()[:6]:
            print(f"{indent}   {line}")
