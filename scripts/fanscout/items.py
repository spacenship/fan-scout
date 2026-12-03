"""Common result shape and printing (markdown for reading, JSON for piping)."""

from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime

from . import timeutil


@dataclass
class Item:
    platform: str  # x, youtube, dcinside, news, naver-blog, rss, web, ...
    id: str  # stable id used for "seen" tracking
    title: str
    url: str
    time: datetime | None = None
    author: str = ""
    text: str = ""
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["time"] = self.time.isoformat() if self.time else None
        d["time_kst"] = timeutil.fmt(self.time) if self.time else None
        return d


def clip(s: str, n: int) -> str:
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


def md_line(it: Item, snippet: int = 120) -> str:
    when = timeutil.fmt(it.time) if it.time else "시각 불명"
    who = f" · {it.author}" if it.author else ""
    head = f"- {when}{who} · [{clip(it.title, 90) or '(제목 없음)'}]({it.url})"
    body = clip(it.text, snippet) if snippet and it.text and it.text.strip() != it.title.strip() else ""
    extras = [f"{k}={v}" for k, v in it.extra.items() if k in ("views", "recommend", "comments", "duration", "source", "kind") and v not in (None, "")]
    tail = f"  \n  {body}" if body else ""
    if extras:
        tail += f"  \n  ({', '.join(extras)})"
    return head + tail


def print_items(items: list[Item], *, as_json: bool = False, snippet: int = 120, header: str | None = None) -> None:
    if as_json:
        json.dump([i.to_dict() for i in items], sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
        return
    if header:
        print(header)
    if not items:
        print("(결과 없음)")
        return
    for it in items:
        print(md_line(it, snippet))


def print_json(obj) -> None:
    json.dump(obj, sys.stdout, ensure_ascii=False, indent=2, default=str)
    sys.stdout.write("\n")
