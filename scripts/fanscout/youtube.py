"""YouTube without an API key.

- search():  results page -> ytInitialData (relative upload times like "3일 전")
- channel(): official RSS feed (exact publish times, newest ~15 uploads)
- video():   watch page -> exact publishDate, live start time, full description
"""

from __future__ import annotations

import html
import json
import re

from . import net, timeutil
from .items import Item

YT = "https://www.youtube.com"


def _initial(text: str, var: str) -> dict:
    m = re.search(r"(?:var\s+)?" + re.escape(var) + r"\s*=\s*(\{.*?\});\s*(?:var\s|</script>)", text, re.S)
    if not m:
        return {}
    try:
        return json.loads(m.group(1))
    except json.JSONDecodeError:
        return {}


def _walk(node, key):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == key:
                yield v
            else:
                yield from _walk(v, key)
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v, key)


def _txt(obj) -> str:
    if not obj:
        return ""
    if isinstance(obj, str):
        return obj
    if "simpleText" in obj:
        return obj["simpleText"]
    if "content" in obj:
        return obj["content"]
    return "".join(r.get("text", "") for r in obj.get("runs", []))


def search(query: str, *, recent: bool = False, limit: int = 20) -> list[Item]:
    url = f"{YT}/results?search_query={net.quote(query)}" + ("&sp=CAI%253D" if recent else "")
    data = _initial(net.fetch(url).text, "ytInitialData")
    items, seen = [], set()
    for v in _walk(data, "videoRenderer"):
        vid = v.get("videoId")
        if not vid or vid in seen:
            continue
        seen.add(vid)
        items.append(
            Item(
                platform="youtube",
                id=vid,
                title=_txt(v.get("title")),
                url=f"https://youtu.be/{vid}",
                author=_txt(v.get("ownerText")),
                text=_txt((v.get("detailedMetadataSnippets") or [{}])[0].get("snippetText")),
                extra={
                    "published": _txt(v.get("publishedTimeText")),  # relative, e.g. "3시간 전"
                    "views": _txt(v.get("viewCountText")),
                    "duration": _txt(v.get("lengthText")),
                },
            )
        )
        if len(items) >= limit:
            break
    return items


def channel_id(handle_or_id: str) -> str:
    s = handle_or_id.strip()
    m = re.search(r"(UC[\w-]{22})", s)
    if m:
        return m.group(1)
    if s.startswith("http"):
        url = s
    else:
        url = f"{YT}/{s if s.startswith('@') else '@' + s}"
    text = net.fetch(url).text
    m = re.search(r'"externalId":"(UC[\w-]{22})"', text) or re.search(r'<link rel="canonical" href="https://www\.youtube\.com/channel/(UC[\w-]{22})"', text)
    if not m:
        raise net.FetchError(url, None, "채널 ID를 찾지 못했습니다")
    return m.group(1)


def channel(handle_or_id: str, limit: int = 15) -> list[Item]:
    cid = channel_id(handle_or_id)
    xml = net.fetch(f"{YT}/feeds/videos.xml?channel_id={cid}").text
    items = []
    for entry in re.findall(r"<entry>(.*?)</entry>", xml, re.S):
        def tag(name):
            m = re.search(rf"<{name}[^>]*>(.*?)</{name}>", entry, re.S)
            return html.unescape(m.group(1)).strip() if m else ""
        vid = tag("yt:videoId")
        items.append(
            Item(
                platform="youtube",
                id=vid,
                title=tag("title"),
                url=f"https://youtu.be/{vid}",
                time=timeutil.parse(tag("published")),
                author=tag("name"),
                text=tag("media:description"),
                extra={"channel_id": cid, "views": (re.search(r'views="(\d+)"', entry) or [None, ""])[1]},
            )
        )
    items.sort(key=lambda i: i.time or timeutil.now(), reverse=True)
    return items[:limit]


def video(value: str) -> Item:
    m = re.search(r"(?:v=|youtu\.be/|shorts/|live/|^)([\w-]{11})(?:\b|$)", value.strip())
    if not m:
        raise ValueError(f"유튜브 영상 ID/URL이 아닙니다: {value!r}")
    vid = m.group(1)
    text = net.fetch(f"{YT}/watch?v={vid}&hl=ko").text
    pr = _initial(text, "ytInitialPlayerResponse")
    det = pr.get("videoDetails", {})
    mf = (pr.get("microformat") or {}).get("playerMicroformatRenderer", {})
    live = mf.get("liveBroadcastDetails") or {}
    when = timeutil.parse(live.get("startTimestamp") or mf.get("publishDate") or mf.get("uploadDate"))
    return Item(
        platform="youtube",
        id=vid,
        title=det.get("title", ""),
        url=f"https://youtu.be/{vid}",
        time=when,
        author=det.get("author", ""),
        text=det.get("shortDescription", ""),
        extra={
            "views": det.get("viewCount"),
            "duration": det.get("lengthSeconds") and f"{int(det['lengthSeconds'])//60}:{int(det['lengthSeconds'])%60:02d}",
            "is_live_content": det.get("isLiveContent"),
            "live_start": live.get("startTimestamp"),
            "live_end": live.get("endTimestamp"),
            "is_live_now": live.get("isLiveNow"),
            "publish_date": mf.get("publishDate"),
            "upload_date": mf.get("uploadDate"),
            "channel_id": det.get("channelId"),
        },
    )
