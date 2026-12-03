"""Sweep every registered source and report what is new since the last sweep.

Script-readable sources are fetched here. Sources that need a browser (X, Instagram, SPA pages,
X search) come back as a checklist of URLs plus the recipe to use, so the agent can open them
with whatever browser tool it has.
"""

from __future__ import annotations

import hashlib
from datetime import datetime

from . import config, dcinside, net, news, timeutil, web, youtube
from .items import Item

SEEN_CAP = 600

BROWSER_HINT = {
    "x": "로그아웃: 프로필에서 최근 글 ~5개 + 고정글. 로그인(사용자가 직접): /with_replies 로 셀프 답글 스레드까지.",
    "instagram": "로그아웃으로 프로필 최근 ~12개 게시물 링크 → 각 글의 og:description 이 캡션.",
    "threads": "로그아웃으로 프로필 최근 글 일부가 보임.",
    "tiktok": "프로필 페이지는 브라우저로만.",
    "weverse": "대부분 로그인 필요. 공지(notice)는 로그아웃으로 보이는 경우가 있음.",
    "berriz": "앱 중심. 웹 공지는 브라우저로.",
    "bubble": "앱 전용 — 사용자 화면 캡처로만 확인.",
    "facebook": "브라우저로만.",
    "web": "자바스크립트로 그려지는 페이지(SPA) — 브라우저에서 텍스트 읽기.",
    "x-search": "X 검색은 로그인 필요. 브라우저에 사용자가 로그인해 둔 경우에만, 최신순(f=live).",
}


def browser_url(src: dict) -> str:
    p, ident = src["platform"], src["id"]
    if p == "x":
        return f"https://x.com/{ident.lstrip('@')}"
    if p == "instagram":
        return f"https://www.instagram.com/{ident.lstrip('@')}/"
    if p == "threads":
        return f"https://www.threads.net/@{ident.lstrip('@')}"
    if p == "tiktok":
        return f"https://www.tiktok.com/@{ident.lstrip('@')}"
    if p == "x-search":
        return f"https://x.com/search?q={net.quote(ident)}&src=typed_query&f=live"
    return ident if ident.startswith("http") else ident


def _fetch_source(src: dict, since: datetime) -> list[Item]:
    p, ident = src["platform"], src["id"]
    if p == "youtube":
        return youtube.channel(ident)
    if p == "dcinside":
        kws = src.get("keywords") or [None]
        out = []
        for kw in kws:
            out += dcinside.lists(ident, kw, kind=src.get("kind", "auto"), pages=src.get("pages", 1), recommend=bool(src.get("recommend")), since=since)
        return out
    if p == "news":
        return news.google_news(ident, days=max(1, (timeutil.now() - since).days + 1))
    if p == "rss":
        return news.rss(ident)
    if p == "naver":
        out = []
        for kind in src.get("naver_kinds") or ["news", "blog", "cafearticle"]:
            out += news.naver(kind, ident, sort="date", limit=30)
        return out
    if p == "web":
        r = net.fetch(ident)
        text = r.text
        pattern = src.get("link_pattern")
        if pattern:
            return [Item(platform="web", id=href, title=label or href, url=href) for href, label in web.links(text, r.url, pattern)]
        digest = hashlib.sha1(web.body_text(text).encode("utf-8")).hexdigest()[:16]
        return [Item(platform="web", id=f"hash:{digest}", title=f"페이지 내용이 바뀜: {src.get('label') or ident}", url=r.url)]
    raise ValueError(f"스크립트로 읽을 수 없는 플랫폼: {p}")


def run(
    *,
    platforms: set[str] | None = None,
    tags: set[str] | None = None,
    since: datetime | None = None,
    show_all: bool = False,
    save: bool = True,
    max_per_source: int = 15,
) -> dict:
    wl = config.load_watchlist()
    state = config.load_state()
    now = timeutil.now()
    result = {
        "watchlist": wl["_path"],
        "ran_at": now.isoformat(),
        "new": [],
        "overflow": {},
        "browser": [],
        "errors": [],
        "quiet": [],
        "baseline": [],
    }
    if wl.get("_missing"):
        result["errors"].append({"source": "watchlist", "error": f"watchlist 없음: {wl['_path']} — `scout.py init` 으로 만드세요"})
        return result

    sources = [s for s in wl["source"] if s.get("enabled", True)]
    if platforms:
        sources = [s for s in sources if s["platform"] in platforms]
    if tags:
        sources = [s for s in sources if tags & set(s.get("tags", [])) or s.get("tier") in tags]

    # X keyword searches from the profile become browser checklist entries.
    if not platforms or "x" in platforms or "x-search" in platforms:
        for q in wl["profile"].get("x_search", []) or []:
            sources.append({"platform": "x-search", "id": q, "label": f"X 검색 “{q}”", "tier": "community", "tags": []})

    for src in sources:
        key = config.source_key(src)
        st = state.get(key, {})
        is_browser = src["platform"] in config.BROWSER_PLATFORMS or src["platform"] == "x-search" or (src["platform"] == "web" and src.get("browser"))
        if is_browser:
            last = st.get("last_checked")
            result["browser"].append(
                {
                    "label": src.get("label"),
                    "platform": src["platform"],
                    "tier": src.get("tier"),
                    "url": browser_url(src),
                    "hint": BROWSER_HINT.get(src["platform"], ""),
                    "note": src.get("note", ""),
                    "last_checked": last,
                    "key": key,
                }
            )
            continue

        last_run = timeutil.parse(st.get("last_run")) if st.get("last_run") else None
        window = since or last_run or timeutil.parse_since(None)
        try:
            items = _fetch_source(src, window)
        except config.MissingKey as e:
            result["errors"].append({"source": src.get("label"), "error": str(e)})
            continue
        except (net.FetchError, ValueError, Exception) as e:  # keep sweeping other sources
            result["errors"].append({"source": src.get("label"), "error": f"{type(e).__name__}: {e}"})
            continue

        uniq: dict[str, Item] = {}
        for it in items:
            uniq.setdefault(it.id, it)
        items = list(uniq.values())
        seen = set(st.get("seen", []))
        fresh = []
        for it in items:
            in_window = it.time is None or it.time >= window
            if show_all or (it.id not in seen and in_window):
                fresh.append(it)
        if src["platform"] == "web" and "seen" not in st and not show_all:
            # Web pages carry no dates: the first look only records a baseline.
            fresh = []
            result["baseline"].append(src.get("label"))
        fresh.sort(key=lambda i: i.time.isoformat() if i.time else "", reverse=True)
        if max_per_source and len(fresh) > max_per_source:
            result["overflow"][src.get("label")] = len(fresh) - max_per_source
            fresh = fresh[:max_per_source]
        for it in fresh:
            d = it.to_dict()
            d.update(source=src.get("label"), tier=src.get("tier"), source_key=key)
            result["new"].append(d)
        if not fresh:
            result["quiet"].append(src.get("label"))
        if save:
            merged = [it.id for it in items] + [i for i in st.get("seen", []) if i not in {it.id for it in items}]
            state[key] = {"seen": merged[:SEEN_CAP], "last_run": now.isoformat(), "count": len(items)}

    if save:
        config.save_state(state)
    result["new"].sort(key=lambda d: d.get("time") or "", reverse=True)
    return result


def mark_checked(keys: list[str]) -> None:
    """Record that browser-only sources were looked at (so the next checklist shows when)."""
    state = config.load_state()
    stamp = timeutil.now().isoformat()
    for k in keys:
        state.setdefault(k, {})["last_checked"] = stamp
    config.save_state(state)


def print_report(res: dict) -> None:
    print(f"# fan-scout sweep · {timeutil.fmt(timeutil.parse(res['ran_at']))} KST")
    print(f"watchlist: {res['watchlist']}\n")
    print(f"## 새 항목 {len(res['new'])}개")
    if not res["new"]:
        print("(새로 올라온 것 없음)")
    by_source: dict[str, list[dict]] = {}
    for d in res["new"]:
        by_source.setdefault(f"{d['source']} [{d['tier']}]", []).append(d)
    for name, rows in by_source.items():
        print(f"\n### {name}")
        for d in rows:
            when = d.get("time_kst") or "시각 불명"
            who = f" · {d['author']}" if d.get("author") else ""
            print(f"- {when}{who} · [{(d['title'] or '(제목 없음)')[:90]}]({d['url']})")
        more = res["overflow"].get(rows[0]["source"])
        if more:
            print(f"- …외 {more}개 더 (--max-per-source 로 늘리기)")
    if res["quiet"]:
        print(f"\n새 글 없음: {', '.join(res['quiet'])}")
    if res["baseline"]:
        print(f"처음 본 페이지(기준선만 기록): {', '.join(res['baseline'])}")
    if res["browser"]:
        print(f"\n## 브라우저로 확인할 소스 {len(res['browser'])}개")
        by_platform: dict[str, list[dict]] = {}
        for b in res["browser"]:
            by_platform.setdefault(b["platform"], []).append(b)
        for platform, rows in by_platform.items():
            hint = BROWSER_HINT.get(platform, "")
            print(f"\n{platform}" + (f" — {hint}" if hint else ""))
            for b in rows:
                last = f" (마지막 확인 {timeutil.fmt(timeutil.parse(b['last_checked']))})" if b.get("last_checked") else ""
                note = f"\n      메모: {b['note']}" if b.get("note") else ""
                print(f"- [ ] {b['label']} [{b['tier']}] {b['url']}{last}{note}")
        print("\n확인을 마치면: scout.py checked --all-browser")
    if res["errors"]:
        print(f"\n## 읽지 못한 소스 {len(res['errors'])}개")
        for e in res["errors"]:
            print(f"- {e['source']}: {e['error']}")
