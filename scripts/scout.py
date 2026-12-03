#!/usr/bin/env python3
"""fan-scout CLI — collect and check fandom / brand / broadcast info from Korean web sources.

Run `python scout.py -h` or `python scout.py <command> -h`. Standard library only (Python 3.11+).
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # works under python -I too

from fanscout import __version__, config, dcinside, korea, net, news, sweep, timeutil, web, x, youtube  # noqa: E402
from fanscout.items import clip, print_items, print_json  # noqa: E402

for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass


# ---------------------------------------------------------------- commands


def cmd_x(a):
    for v in a.ids:
        it = x.tweet(v)
        if a.json:
            print_json(it.to_dict())
        else:
            x.print_tweet(it)
            print()


def cmd_yt(a):
    if a.yt_cmd == "search":
        items = youtube.search(a.query, recent=a.recent, limit=a.limit)
        if a.json:
            print_items(items, as_json=True)
            return
        for it in items:
            e = it.extra
            print(f"- {e.get('published') or '?'} · {it.author} · [{clip(it.title, 90)}]({it.url}) · {e.get('duration') or ''}")
            if a.verbose and it.text:
                print(f"  {clip(it.text, 160)}")
        print("\n(업로드 시각은 상대값 — 정확한 시각은 `scout.py yt video <id>`)" if items else "(결과 없음)")
    elif a.yt_cmd == "channel":
        print_items(youtube.channel(a.channel, limit=a.limit), as_json=a.json, snippet=100 if a.verbose else 0)
    elif a.yt_cmd == "video":
        it = youtube.video(a.video)
        if a.json:
            print_json(it.to_dict())
            return
        e = it.extra
        print(f"{it.title}\n{it.url} · {it.author}")
        if e.get("live_start"):
            print(f"라이브 시작: {timeutil.fmt(timeutil.parse(e['live_start']))} KST" + (" (지금 라이브 중)" if e.get("is_live_now") else ""))
        print(f"게시: {timeutil.fmt(it.time)} KST · 조회수 {e.get('views')} · 길이 {e.get('duration')}")
        print("\n" + (it.text or "(설명 없음)"))


def cmd_dc(a):
    since = timeutil.parse_since(a.since) if getattr(a, "since", None) else None
    if a.dc_cmd == "list":
        items = dcinside.lists(a.gallery, None, kind=a.kind, pages=a.pages, recommend=a.recommend, since=since)
        print_items(items, as_json=a.json, snippet=0)
    elif a.dc_cmd == "search":
        stype = {"subject_memo": "search_subject_memo", "subject": "search_subject", "memo": "search_memo", "name": "search_name"}[a.type]
        items = dcinside.lists(a.gallery, a.keyword, kind=a.kind, s_type=stype, pages=a.pages, since=since)
        print_items(items, as_json=a.json, snippet=0)
    elif a.dc_cmd == "post":
        gallery, no = a.gallery, a.no
        if gallery.startswith("http"):
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(gallery).query)
            gallery, no = q["id"][0], q["no"][0]
        it = dcinside.post(gallery, no, kind=a.kind)
        if a.json:
            print_json(it.to_dict())
            return
        e = it.extra
        head = f"[{e['head']}] " if e.get("head") else ""
        print(f"{head}{it.title}\n{it.url}\n{it.author} · {timeutil.fmt(it.time)} KST\n")
        print(it.text or "(본문 텍스트 없음)")
        if e["x_posts"]:
            print("\n임베드된 X 글 (원문 확인: scout.py x <url>):")
            for u in e["x_posts"]:
                print(f"  {u}")
        if e["links"]:
            print("\n본문 링크:")
            for u in e["links"][:20]:
                print(f"  {u}")
        if e["images"]:
            print(f"\n이미지 {len(e['images'])}개 (받기: scout.py download <url> --referer {e['image_referer']}):")
            for u in e["images"][:30]:
                print(f"  {u}")


def cmd_news(a):
    print_items(news.google_news(a.query, days=a.days, limit=a.limit), as_json=a.json, snippet=0)


def cmd_naver(a):
    print_items(news.naver(a.kind, a.query, sort=a.sort, limit=a.limit), as_json=a.json, snippet=140)
    if a.kind == "cafearticle" and not a.json:
        print("\n(카페 글은 제목·요약만 나옵니다. 본문은 로그인 필요 — 같은 내용의 공식 글이나 커뮤니티 재게시를 찾으세요)")


def cmd_rss(a):
    print_items(news.rss(a.url, limit=a.limit), as_json=a.json, snippet=120)


def cmd_page(a):
    r = net.fetch(a.url, referer=a.referer)
    text = r.text
    out = {"url": a.url, "final_url": r.url, "status": r.status, "content_type": r.headers.get("content-type"), "meta": web.metas(text)}
    if a.images:
        out["images"] = web.images(text, r.url)
    if a.links is not None:
        out["links"] = web.links(text, r.url, a.links or None)
    if a.grep:
        out["grep"] = {p: web.grep(text, p) for p in a.grep}
    if a.text:
        body = web.body_text(text)
        out["text"] = body[: a.max_chars] + ("…" if len(body) > a.max_chars else "")
    if a.json:
        print_json(out)
        return
    print(f"{out['status']} {out['final_url']}  ({out['content_type']})")
    for k, v in out["meta"].items():
        print(f"  {k}: {v}")
    if "grep" in out:
        for p, hits in out["grep"].items():
            print(f"\n/{p}/ — {len(hits)}건")
            for h in hits:
                print(f"  … {h} …")
    if "images" in out:
        print(f"\n이미지 {len(out['images'])}개:")
        for u in out["images"]:
            print(f"  {u}")
    if "links" in out:
        print(f"\n링크 {len(out['links'])}개:")
        for href, label in out["links"]:
            print(f"  {clip(label, 50) or '-'} → {href}")
    if "text" in out:
        print("\n" + out["text"])
    if not out["meta"].get("og:description") and not a.text and len(web.body_text(text)) < 200:
        print("\n⚠ 본문이 거의 없음 → 자바스크립트로 그리는 페이지(SPA)일 수 있음. 브라우저로 여세요.")


def cmd_resolve(a):
    for u in a.urls:
        chain = net.trace(u)
        final = chain[-1][1] if chain else u
        if a.json:
            print_json({"url": u, "final": final, "chain": chain})
            continue
        for status, step in chain:
            print(f"  {status} {step}")
        print(f"→ {final}")
        m = re.search(r"(?:pinId=|/place/|/entry/place/)(\d+)", final)
        if m:
            print(f"  네이버 장소 ID: {m.group(1)}")
        print()


def cmd_download(a):
    out_dir = Path(a.out_dir or ".")
    out_dir.mkdir(parents=True, exist_ok=True)
    for u in a.urls:
        name = a.output if (a.output and len(a.urls) == 1) else (Path(urllib.parse.urlsplit(u).path).name or "download")
        name = re.sub(r"[^\w.\-]+", "_", name)[:120]
        if "." not in name:
            name += ".bin"
        path, size, ctype = net.download(u, str(out_dir / name), referer=a.referer)
        print(f"{size:>9,}B  {ctype:<24} {path}")


def cmd_slice(a):
    try:
        from PIL import Image  # optional dependency
    except ImportError:
        sys.exit("Pillow가 필요합니다: pip install pillow  (긴 공지 이미지를 여러 장으로 잘라 읽을 때만 필요)")
    img = Image.open(a.image)
    w, h = img.size
    out_dir = Path(a.out_dir or Path(a.image).with_suffix(""))
    out_dir.mkdir(parents=True, exist_ok=True)
    step = a.height
    n = 0
    for top in range(0, h, step - a.overlap):
        box = (0, top, w, min(h, top + step))
        part = img.crop(box)
        if a.width and w > a.width:
            part = part.resize((a.width, int(part.height * a.width / w)))
        n += 1
        p = out_dir / f"part{n:02d}.png"
        part.convert("RGB").save(p)
        print(p)
        if top + step >= h:
            break
    print(f"({w}x{h} → {n}조각)")


def cmd_tv(a):
    start = timeutil.parse_day(a.date)
    rx = re.compile(a.grep, re.I) if a.grep else None
    for day, progs in korea.tv_range(a.channel, start, a.days):
        rows = [p for p in progs if not rx or rx.search(p["title"] + " " + p["subtitle"])]
        if a.json:
            print_json({"channel": a.channel, "date": str(day), "programs": rows})
            continue
        print(f"## {a.channel.upper()} {day} ({timeutil.weekday(day)})")
        for p in rows:
            flags = "".join([" [재]" if p["rerun"] and "(재)" not in p["title"] else "", " [생]" if p["live"] else ""])
            sub = f" — {p['subtitle']}" if p["subtitle"] and p["subtitle"] != p["title"] else ""
            print(f"  {p['start']}–{p['end']}  {p['title']}{sub}{flags}")
        if not rows:
            print("  (해당 없음)")


def cmd_place(a):
    rows = korea.place(a.query, limit=a.limit)
    if a.json:
        print_json(rows)
        return
    for r in rows:
        print(f"- {r['name']} · {r['road_address'] or r['address']} · {r['category']}\n  {r['url']}  (tel {r['tel'] or '-'}, {r['via']})")
    if not rows:
        print("(결과 없음)")


def cmd_app(a):
    rows = korea.app_search(a.term, limit=a.limit)
    if a.json:
        print_json(rows)
        return
    for r in rows:
        print(f"- {r['name']} · {r['seller']}\n  App Store id{r['app_store_id']} · bundle {r['bundle_id']} · {r['url']}")
    print("\n(구글 플레이 패키지 ID는 bundle과 다를 수 있음 → scout.py play <package> 로 확인)")


def cmd_play(a):
    for p in a.packages:
        r = korea.play_check(p)
        print_json(r) if a.json else print(f"{'✓' if r['exists'] else ('✗' if r['exists'] is False else '?')} {p} {r.get('title') or ''} ({r['status']}) {r['url']}")


def cmd_date(a):
    today = timeutil.now().date()
    for v in a.dates:
        # Epoch (s/ms) or a full timestamp with a time part -> convert to KST first.
        if (v.isdigit() and len(v) >= 10) or re.search(r"\d[T ]\d{1,2}:\d{2}", v):
            dt = timeutil.parse(v)
            if dt is None:
                raise ValueError(f"시각을 이해하지 못했습니다: {v!r}")
            diff = (dt.date() - today).days
            rel = "오늘" if diff == 0 else (f"D-{diff}" if diff > 0 else f"{-diff}일 전")
            print(f"{timeutil.fmt(dt)} KST  {rel}   ← {v}")
            continue
        d = timeutil.parse_day(v)
        diff = (d - today).days
        rel = "오늘" if diff == 0 else (f"D-{diff}" if diff > 0 else f"{-diff}일 전")
        print(f"{d} ({timeutil.weekday(d)})  {rel}")


def cmd_sweep(a):
    since = timeutil.parse_since(a.since) if a.since else None
    res = sweep.run(
        platforms=set(a.platform) if a.platform else None,
        tags=set(a.tag) if a.tag else None,
        since=since,
        show_all=a.all,
        save=not a.dry_run,
        max_per_source=a.max_per_source,
    )
    print_json(res) if a.json else sweep.print_report(res)


def cmd_checked(a):
    keys = list(a.keys)
    if a.all_browser:
        wl = config.load_watchlist()
        keys += [config.source_key(s) for s in wl["source"] if s["platform"] in config.BROWSER_PLATFORMS or s.get("browser")]
        keys += [config.source_key({"platform": "x-search", "id": q}) for q in wl["profile"].get("x_search", []) or []]
    sweep.mark_checked(keys)
    print(f"확인 기록: {len(keys)}개")


def cmd_watch(a):
    if a.watch_cmd == "path":
        print(config.watchlist_path())
        print(f"state: {config.state_path()}")
        return
    if a.watch_cmd == "list":
        wl = config.load_watchlist()
        if wl.get("_missing"):
            sys.exit(f"watchlist 없음: {wl['_path']}  → python scout.py init")
        if a.json:
            print_json(wl)
            return
        prof = wl["profile"]
        print(f"# {prof.get('name', '(이름 없음)')} — {wl['_path']}")
        if prof.get("keywords"):
            print(f"키워드: {', '.join(prof['keywords'])}")
        if prof.get("x_search"):
            print(f"X 검색어: {', '.join(prof['x_search'])}")
        for s in sorted(wl["source"], key=lambda s: (config.TIERS.index(s["tier"]) if s["tier"] in config.TIERS else 9, s["platform"])):
            off = " (꺼짐)" if not s.get("enabled", True) else ""
            kw = f" kw={s['keywords']}" if s.get("keywords") else ""
            how = "browser" if s["platform"] in config.BROWSER_PLATFORMS or s.get("browser") else "script"
            print(f"- [{s['tier']:<9}] {s['platform']:<9} {s['id']:<34} {s.get('label','')}{kw} · {how}{off}")
        return
    if a.watch_cmd == "add":
        if a.platform not in config.ALL_PLATFORMS:
            sys.exit(f"platform 은 {sorted(config.ALL_PLATFORMS)} 중 하나")
        if a.tier not in config.TIERS:
            sys.exit(f"tier 는 {config.TIERS} 중 하나")
        wl = config.load_watchlist()
        ident = a.id.lstrip("@") if a.platform in ("x", "instagram", "threads", "tiktok") else a.id
        if any(s["platform"] == a.platform and str(s["id"]).lower() == ident.lower() for s in wl["source"]):
            sys.exit(f"이미 등록됨: {a.platform} {ident}")
        src = {
            "platform": a.platform,
            "id": ident,
            "label": a.label or ident,
            "tier": a.tier,
            "tags": a.tags.split(",") if a.tags else [],
            "keywords": a.keywords.split(",") if a.keywords else [],
            "kind": a.kind,
            "link_pattern": a.link_pattern,
            "browser": True if a.browser else None,
            "note": a.note,
        }
        p = config.append_source(src)
        print(f"등록: {a.platform} {ident} → {p}")
        return
    if a.watch_cmd == "remove":
        n = config.remove_source(a.platform, a.id.lstrip("@"))
        print(f"삭제 {n}개" if n else "해당 소스 없음")


def cmd_init(a):
    dest = config.watchlist_path() if not a.local else Path.cwd() / ".fan-scout" / "watchlist.toml"
    if dest.exists() and not a.force:
        sys.exit(f"이미 있음: {dest} (덮어쓰려면 --force)")
    dest.parent.mkdir(parents=True, exist_ok=True)
    if a.blank:
        dest.write_text('[profile]\nname = ""\nkeywords = []\nx_search = []\n', encoding="utf-8")
    else:
        shutil.copyfile(config.EXAMPLE, dest)
    print(f"만듦: {dest}")
    print("다음: 파일을 열어 profile 과 [[source]] 를 고치거나, `scout.py watch add …` 로 계정을 등록하세요.")


def cmd_keys(a):
    print("API 키 상태 (값은 출력하지 않음):")
    for k, ok in config.key_status().items():
        print(f"  {'✓' if ok else '·'} {k}")
    print("\n키를 두는 곳 (위에서부터 우선):")
    print("  1. 환경변수 NAVER_CLIENT_ID, NAVER_CLIENT_SECRET, KAKAO_REST_API_KEY")
    for p in config.secrets_paths():
        print(f"  2. {p}{'  (있음)' if p.exists() else ''}")
    print("\nsecrets.toml 예:\n  [naver]\n  client_id = \"...\"\n  client_secret = \"...\"\n  [kakao]\n  rest_api_key = \"...\"")


def cmd_doctor(a):
    ok = sys.version_info >= (3, 11)
    print(f"{'✓' if ok else '✗'} Python {sys.version.split()[0]} (3.11+ 필요)")
    wl = config.load_watchlist()
    if wl.get("_missing"):
        print(f"· watchlist 없음 ({wl['_path']}) → scout.py init")
    else:
        print(f"✓ watchlist {wl['_path']} — 소스 {len(wl['source'])}개")
    for k, v in config.key_status().items():
        print(f"{'✓' if v else '·'} key {k}{'' if v else ' (선택)'}")
    try:
        import PIL  # noqa: F401
        print("✓ Pillow (긴 이미지 자르기)")
    except ImportError:
        print("· Pillow 없음 (선택: 긴 공지 이미지 자르기용)")
    if a.online:
        checks = [
            ("X 단일 글", lambda: x.tweet("20")),
            ("YouTube RSS", lambda: youtube.channel("UC_x5XG1OV2P6uZZ5FSM9Ttw", limit=1)),
            ("Google News RSS", lambda: news.google_news("케이팝", limit=1)),
            ("DC 갤러리", lambda: dcinside.lists("programming", kind="board")),
            ("KBS 편성표", lambda: korea.tv("kbs2", timeutil.now().date())),
            ("MBC 편성표", lambda: korea.tv("mbc", timeutil.now().date())),
        ]
        for name, fn in checks:
            try:
                fn()
                print(f"✓ {name}")
            except Exception as e:  # noqa: BLE001
                print(f"✗ {name}: {e}")


# ---------------------------------------------------------------- parser


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="scout.py", description="fan-scout: 한국 웹·SNS·커뮤니티 정보 수집")
    p.add_argument("--version", action="version", version=f"fan-scout {__version__}")
    p.add_argument("--watchlist", help="watchlist.toml 경로 (기본: 자동 탐색)")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="JSON으로 출력")
    sub = p.add_subparsers(dest="cmd", required=True, metavar="command")

    s = sub.add_parser("x", parents=[common], help="X 글 하나 읽기 (로그인 불필요)")
    s.add_argument("ids", nargs="+", help="글 ID 또는 x.com/…/status/… URL")
    s.set_defaults(func=cmd_x)

    yt = sub.add_parser("yt", help="유튜브 검색·채널 새 영상·영상 정보")
    ys = yt.add_subparsers(dest="yt_cmd", required=True)
    s = ys.add_parser("search", parents=[common])
    s.add_argument("query")
    s.add_argument("--recent", action="store_true", help="업로드 날짜순")
    s.add_argument("--limit", type=int, default=20)
    s.add_argument("-v", "--verbose", action="store_true")
    s = ys.add_parser("channel", parents=[common], help="채널 최신 영상 (RSS, 정확한 게시 시각)")
    s.add_argument("channel", help="@handle, UC… 채널 ID 또는 채널 URL")
    s.add_argument("--limit", type=int, default=15)
    s.add_argument("-v", "--verbose", action="store_true")
    s = ys.add_parser("video", parents=[common], help="게시/라이브 시각, 설명란")
    s.add_argument("video")
    yt.set_defaults(func=cmd_yt)

    dc = sub.add_parser("dc", help="디시인사이드 갤러리 목록·검색·글 읽기")
    ds = dc.add_subparsers(dest="dc_cmd", required=True)
    for name in ("list", "search", "post"):
        s = ds.add_parser(name, parents=[common])
        s.add_argument("gallery", help="갤러리 id (예: rescene1) — post 는 글 URL도 가능")
        if name == "search":
            s.add_argument("keyword")
            s.add_argument("--type", choices=["subject_memo", "subject", "memo", "name"], default="subject_memo")
        if name == "post":
            s.add_argument("no", nargs="?", help="글 번호")
        else:
            s.add_argument("--pages", type=int, default=1, help="가져올 결과 페이지 수")
            s.add_argument("--since", help="이 시점 이후만 (24h, 3d, 2026-12-01)")
        if name == "list":
            s.add_argument("--recommend", action="store_true", help="개념글만")
        s.add_argument("--kind", choices=["auto", "mgallery", "board", "mini"], default="auto")
    dc.set_defaults(func=cmd_dc)

    s = sub.add_parser("news", parents=[common], help="구글 뉴스 검색 (한국어)")
    s.add_argument("query")
    s.add_argument("--days", type=int, help="최근 N일")
    s.add_argument("--limit", type=int, default=30)
    s.set_defaults(func=cmd_news)

    s = sub.add_parser("naver", parents=[common], help="네이버 검색 API (키 필요): news/blog/cafearticle/webkr")
    s.add_argument("kind", choices=news.NAVER_KINDS)
    s.add_argument("query")
    s.add_argument("--sort", choices=["date", "sim"], default="date")
    s.add_argument("--limit", type=int, default=30)
    s.set_defaults(func=cmd_naver)

    s = sub.add_parser("rss", parents=[common], help="RSS/Atom 피드 읽기")
    s.add_argument("url")
    s.add_argument("--limit", type=int, default=30)
    s.set_defaults(func=cmd_rss)

    s = sub.add_parser("page", parents=[common], help="웹페이지 메타·이미지·링크·텍스트·정규식")
    s.add_argument("url")
    s.add_argument("--images", action="store_true")
    s.add_argument("--links", nargs="?", const="", metavar="REGEX", help="링크 목록 (정규식으로 거르기)")
    s.add_argument("--grep", action="append", metavar="REGEX", help="HTML/JS 안에서 찾기 (여러 번 가능)")
    s.add_argument("--text", action="store_true", help="본문 텍스트")
    s.add_argument("--max-chars", type=int, default=6000)
    s.add_argument("--referer")
    s.set_defaults(func=cmd_page)

    s = sub.add_parser("resolve", parents=[common], help="단축 링크 풀기 (t.co, naver.me, bit.ly …)")
    s.add_argument("urls", nargs="+")
    s.set_defaults(func=cmd_resolve)

    s = sub.add_parser("download", help="이미지·파일 받기 (Referer 지정 가능)")
    s.add_argument("urls", nargs="+")
    s.add_argument("-o", "--output", help="파일 이름 (URL 하나일 때)")
    s.add_argument("-d", "--out-dir", help="저장 폴더 (기본: 현재 폴더)")
    s.add_argument("--referer")
    s.set_defaults(func=cmd_download)

    s = sub.add_parser("slice", help="세로로 긴 공지 이미지를 읽기 좋게 자르기 (Pillow)")
    s.add_argument("image")
    s.add_argument("--height", type=int, default=1600)
    s.add_argument("--overlap", type=int, default=80)
    s.add_argument("--width", type=int, default=1000, help="이보다 넓으면 줄임")
    s.add_argument("-d", "--out-dir")
    s.set_defaults(func=cmd_slice)

    s = sub.add_parser("tv", parents=[common], help=f"편성표: {', '.join(korea.TV_CHANNELS)}")
    s.add_argument("channel")
    s.add_argument("date", nargs="?", default="today", help="today, tomorrow, +3, 12/5, 2026-12-05")
    s.add_argument("--days", type=int, default=1)
    s.add_argument("--grep", help="프로그램 이름 거르기 (정규식)")
    s.set_defaults(func=cmd_tv)

    s = sub.add_parser("place", parents=[common], help="카카오맵 장소 검색 (장소 ID·주소)")
    s.add_argument("query")
    s.add_argument("--limit", type=int, default=5)
    s.set_defaults(func=cmd_place)

    s = sub.add_parser("app", parents=[common], help="앱스토어 앱 ID 찾기 (iTunes Search API)")
    s.add_argument("term")
    s.add_argument("--limit", type=int, default=5)
    s.set_defaults(func=cmd_app)

    s = sub.add_parser("play", parents=[common], help="구글 플레이 패키지 ID 확인")
    s.add_argument("packages", nargs="+")
    s.set_defaults(func=cmd_play)

    s = sub.add_parser("date", help="날짜의 요일·D-day (머릿속 계산 대신)")
    s.add_argument("dates", nargs="+")
    s.set_defaults(func=cmd_date)

    s = sub.add_parser("sweep", parents=[common], help="등록한 소스의 새 소식 한 번에 모으기")
    s.add_argument("--since", help="이 시점 이후 (24h, 3d, 2026-12-01). 기본: 소스별 지난 실행 이후")
    s.add_argument("--platform", action="append", help="특정 플랫폼만 (여러 번 가능)")
    s.add_argument("--tag", action="append", help="특정 태그/등급만 (official 등)")
    s.add_argument("--all", action="store_true", help="이미 본 것도 다시 보여주기")
    s.add_argument("--dry-run", action="store_true", help="본 것으로 기록하지 않기")
    s.add_argument("--max-per-source", type=int, default=15, help="소스마다 보여줄 최대 개수 (0 = 전부)")
    s.set_defaults(func=cmd_sweep)

    s = sub.add_parser("checked", help="브라우저로 확인한 소스를 '확인함'으로 기록")
    s.add_argument("keys", nargs="*")
    s.add_argument("--all-browser", action="store_true")
    s.set_defaults(func=cmd_checked)

    w = sub.add_parser("watch", help="감시 계정·소스 등록/목록/삭제")
    ws = w.add_subparsers(dest="watch_cmd", required=True)
    ws.add_parser("list", parents=[common])
    ws.add_parser("path")
    s = ws.add_parser("add")
    s.add_argument("platform", help=", ".join(sorted(config.ALL_PLATFORMS)))
    s.add_argument("id", help="핸들(@없이), 채널, 갤러리 id, 검색어, URL")
    s.add_argument("--label")
    s.add_argument("--tier", default="community", help="official / press / fan / community")
    s.add_argument("--tags", help="쉼표로 구분")
    s.add_argument("--keywords", help="dcinside: 검색어 (쉼표로 구분)")
    s.add_argument("--kind", help="dcinside: mgallery/board/mini")
    s.add_argument("--link-pattern", help="web: 새 글로 볼 링크의 정규식")
    s.add_argument("--browser", action="store_true", help="web: 브라우저로만 읽히는 페이지")
    s.add_argument("--note")
    s = ws.add_parser("remove")
    s.add_argument("platform")
    s.add_argument("id")
    w.set_defaults(func=cmd_watch)

    s = sub.add_parser("init", help="watchlist 만들기 (예시 복사)")
    s.add_argument("--force", action="store_true")
    s.add_argument("--local", action="store_true", help="현재 폴더의 .fan-scout/ 에 만들기")
    s.add_argument("--blank", action="store_true", help="예시 대신 빈 파일")
    s.set_defaults(func=cmd_init)

    s = sub.add_parser("keys", help="API 키 상태와 넣는 곳")
    s.set_defaults(func=cmd_keys)

    s = sub.add_parser("doctor", help="환경 점검")
    s.add_argument("--online", action="store_true", help="주요 출처 접속도 시험")
    s.set_defaults(func=cmd_doctor)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    config.set_watchlist(args.watchlist)
    if not hasattr(args, "json"):
        args.json = False
    try:
        args.func(args)
    except net.FetchError as e:
        hint = {
            403: "접근 거부 — 우회하지 말고 브라우저나 다른 출처로",
            404: "없음 — 삭제·비공개·주소 오류",
            429: "요청이 너무 잦음 — 잠시 뒤에, 횟수를 줄여서",
        }.get(e.status, "")
        print(f"✗ {e}" + (f"\n  → {hint}" if hint else ""), file=sys.stderr)
        return 2
    except config.MissingKey as e:
        print(f"✗ {e}", file=sys.stderr)
        return 3
    except ValueError as e:
        print(f"✗ {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
