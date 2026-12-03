"""Korea-specific lookups: TV listings, map places, app store ids."""

from __future__ import annotations

import html
import re
from datetime import date, timedelta

from . import config, net

# ---------- TV listings ----------

# KBS mediafactory channel codes (local_station_code 00 = 서울).
KBS_CHANNELS = {"kbs1": "11", "kbs2": "12", "kbs1radio": "21", "kbs2radio": "22", "classicfm": "24", "coolfm": "25"}
TV_CHANNELS = sorted(list(KBS_CHANNELS) + ["mbc"])
BROWSER_ONLY_TV = {
    "sbs": "https://www.sbs.co.kr/schedule/index.html (스크립트 접근 403 → 브라우저로 열기)",
    "jtbc": "https://tv.jtbc.co.kr/schedule (브라우저)",
    "mnet": "https://www.mnetplus.world 또는 tvN/Mnet 편성표 (브라우저)",
}


def _hhmm(s: str) -> str:
    s = (s or "").strip()
    return f"{s[:2]}:{s[2:4]}" if len(s) >= 4 else s


def tv(channel: str, day: date) -> list[dict]:
    """Programs for one channel/day: [{start, end, title, subtitle, rerun, live}]"""
    channel = channel.lower()
    ymd = day.strftime("%Y%m%d")
    if channel in KBS_CHANNELS:
        url = (
            "https://static.api.kbs.co.kr/mediafactory/v1/schedule/weekly?rtype=json&local_station_code=00"
            f"&channel_code={KBS_CHANNELS[channel]}&program_planned_date_from={ymd}&program_planned_date_to={ymd}"
        )
        data = net.get_json(url, referer="https://schedule.kbs.co.kr/")
        out = []
        for block in data:
            for p in block.get("schedules", []):
                out.append(
                    {
                        "start": _hhmm(p.get("service_start_time") or p.get("program_planned_start_time")),
                        "end": _hhmm(p.get("service_end_time") or p.get("program_planned_end_time")),
                        "title": p.get("program_title") or "",
                        "subtitle": p.get("programming_table_title") or p.get("program_subtitle") or "",
                        "rerun": (p.get("rerun_classification") or "") in ("재방", "재방송"),
                        "live": "생방" in (p.get("rerun_classification") or ""),
                    }
                )
        return out
    if channel == "mbc":
        url = f"https://control.imbc.com/Schedule/TV?sType=TV&sDate={ymd}"
        data = net.get_json(url, referer="https://schedule.imbc.com/")
        return [
            {
                "start": _hhmm(p.get("StartTime")),
                "end": _hhmm(p.get("EndTime")),
                "title": p.get("Title") or "",
                "subtitle": p.get("SubTitle") or "",
                "rerun": "(재)" in (p.get("Title") or ""),
                "live": p.get("Live") == "Y",
            }
            for p in data
        ]
    if channel in BROWSER_ONLY_TV:
        raise net.FetchError(channel, None, "스크립트로 못 읽는 편성표: " + BROWSER_ONLY_TV[channel])
    raise ValueError(f"지원 채널: {', '.join(TV_CHANNELS)} (브라우저: {', '.join(BROWSER_ONLY_TV)})")


def tv_range(channel: str, start: date, days: int) -> list[tuple[date, list[dict]]]:
    return [(start + timedelta(days=i), tv(channel, start + timedelta(days=i))) for i in range(days)]


# ---------- places ----------


def place(query: str, limit: int = 5) -> list[dict]:
    """Kakao place search. Uses the official Kakao Local API when KAKAO_REST_API_KEY is set,
    otherwise the public kakao map web search."""
    key = config.secret("kakao", "rest_api_key")
    if key:
        url = f"https://dapi.kakao.com/v2/local/search/keyword.json?query={net.quote(query)}&size={min(limit, 15)}"
        d = net.get_json(url, headers={"Authorization": f"KakaoAK {key}"})
        return [
            {
                "name": p.get("place_name"),
                "id": p.get("id"),
                "url": f"https://place.map.kakao.com/{p.get('id')}",
                "address": p.get("address_name"),
                "road_address": p.get("road_address_name"),
                "tel": p.get("phone"),
                "category": p.get("category_name"),
                "lat": p.get("y"),
                "lon": p.get("x"),
                "via": "kakao-local-api",
            }
            for p in d.get("documents", [])[:limit]
        ]
    url = f"https://search.map.kakao.com/mapsearch/map.daum?q={net.quote(query)}&msFlag=A&sort=0"
    d = net.get_json(url, referer="https://map.kakao.com/")
    out = []
    for p in (d.get("place") or [])[:limit]:
        cats = [p.get(f"cate_name_depth{i}") for i in range(1, 6)]
        out.append(
            {
                "name": p.get("name"),
                "id": p.get("confirmid"),
                "url": f"https://place.map.kakao.com/{p.get('confirmid')}",
                "address": p.get("address"),
                "road_address": p.get("new_address") or "",
                "tel": p.get("tel"),
                "category": " > ".join(c for c in cats if c),
                "lat": p.get("lat"),
                "lon": p.get("lon"),
                "via": "kakao-map-web",
            }
        )
    return out


# ---------- apps ----------


def app_search(term: str, limit: int = 5) -> list[dict]:
    """iTunes Search API (official, KR store)."""
    url = f"https://itunes.apple.com/search?term={net.quote(term)}&country=kr&entity=software&limit={limit}"
    d = net.get_json(url)
    return [
        {
            "name": r.get("trackName"),
            "seller": r.get("sellerName"),
            "app_store_id": r.get("trackId"),
            "bundle_id": r.get("bundleId"),
            "url": f"https://apps.apple.com/kr/app/id{r.get('trackId')}",
        }
        for r in d.get("results", [])
    ]


def play_check(package: str) -> dict:
    """Is this Google Play package id real? (200 = exists, 404 = no)."""
    url = f"https://play.google.com/store/apps/details?id={net.quote(package)}&hl=ko&gl=KR"
    try:
        r = net.fetch(url)
    except net.FetchError as e:
        return {"package": package, "exists": False if e.status == 404 else None, "status": e.status, "url": url}
    title = re.search(r'<meta property="og:title" content="([^"]+)"', r.text)
    return {"package": package, "exists": True, "status": r.status, "title": title and html.unescape(title.group(1)), "url": url}
