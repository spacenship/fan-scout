"""Where the user's watchlist, API keys and sweep state live.

Lookup order for the watchlist:
  1. --watchlist PATH
  2. $FAN_SCOUT_WATCHLIST
  3. ./.fan-scout/watchlist.toml   (per-project)
  4. $FAN_SCOUT_HOME/watchlist.toml, default ~/.fan-scout/watchlist.toml

Keys: environment variables first (NAVER_CLIENT_ID, NAVER_CLIENT_SECRET, KAKAO_REST_API_KEY),
then secrets.toml in the same folder as the watchlist, then in FAN_SCOUT_HOME.
State (what a sweep has already shown) is state.json next to the watchlist.

None of these files belong in the skill's own folder, so updating the skill never touches them.
"""

from __future__ import annotations

import json
import os
import tomllib
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[2]
EXAMPLE = SKILL_DIR / "watchlist.example.toml"

SCRIPT_PLATFORMS = {"youtube", "dcinside", "news", "naver", "rss", "web"}
BROWSER_PLATFORMS = {"x", "instagram", "threads", "tiktok", "weverse", "berriz", "bubble", "facebook"}
ALL_PLATFORMS = SCRIPT_PLATFORMS | BROWSER_PLATFORMS
TIERS = ("official", "press", "fan", "community")

_override: Path | None = None


class MissingKey(Exception):
    pass


def set_watchlist(path: str | None) -> None:
    global _override
    _override = Path(path).expanduser() if path else None


def home() -> Path:
    return Path(os.environ.get("FAN_SCOUT_HOME") or Path.home() / ".fan-scout").expanduser()


def watchlist_path() -> Path:
    if _override:
        return _override
    env = os.environ.get("FAN_SCOUT_WATCHLIST")
    if env:
        return Path(env).expanduser()
    local = Path.cwd() / ".fan-scout" / "watchlist.toml"
    if local.exists():
        return local
    return home() / "watchlist.toml"


def load_watchlist() -> dict:
    p = watchlist_path()
    if not p.exists():
        return {"profile": {}, "source": [], "_path": str(p), "_missing": True}
    with open(p, "rb") as f:
        data = tomllib.load(f)
    data.setdefault("profile", {})
    data.setdefault("source", [])
    data["_path"] = str(p)
    for s in data["source"]:
        s.setdefault("enabled", True)
        s.setdefault("tier", "community")
        s.setdefault("tags", [])
        s.setdefault("label", s.get("id", ""))
    return data


def source_key(s: dict) -> str:
    extra = ",".join(s.get("keywords", []) or [])
    return f"{s.get('platform')}:{s.get('id')}" + (f"[{extra}]" if extra else "")


# ---------- keys ----------

_ENV = {
    ("naver", "client_id"): "NAVER_CLIENT_ID",
    ("naver", "client_secret"): "NAVER_CLIENT_SECRET",
    ("kakao", "rest_api_key"): "KAKAO_REST_API_KEY",
}


def secrets_paths() -> list[Path]:
    paths = [watchlist_path().parent / "secrets.toml", home() / "secrets.toml"]
    return list(dict.fromkeys(paths))


def secret(section: str, name: str) -> str | None:
    env = _ENV.get((section, name))
    if env and os.environ.get(env):
        return os.environ[env]
    for p in secrets_paths():
        if p.exists():
            with open(p, "rb") as f:
                val = tomllib.load(f).get(section, {}).get(name)
            if val:
                return str(val)
    return None


def key_status() -> dict:
    return {f"{sec}.{name}": bool(secret(sec, name)) for (sec, name) in _ENV}


# ---------- state ----------


def state_path() -> Path:
    return watchlist_path().parent / "state.json"


def load_state() -> dict:
    p = state_path()
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
    return {}


def save_state(state: dict) -> None:
    p = state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


# ---------- editing the watchlist without losing comments ----------


def _toml_value(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_toml_value(x) for x in v) + "]"
    return json.dumps(str(v), ensure_ascii=False)  # TOML basic strings accept JSON escapes


def append_source(src: dict) -> Path:
    p = watchlist_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    order = ["platform", "id", "label", "tier", "tags", "keywords", "kind", "link_pattern", "browser", "naver_kinds", "note"]
    lines = ["", "[[source]]"]
    for k in order + [k for k in src if k not in order]:
        if k in src and src[k] not in (None, "", []):
            lines.append(f"{k} = {_toml_value(src[k])}")
    with open(p, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return p


def remove_source(platform: str, ident: str) -> int:
    """Delete every [[source]] block with this platform and id. Returns how many were removed."""
    p = watchlist_path()
    if not p.exists():
        return 0
    text = p.read_text(encoding="utf-8")
    blocks, current = [], []
    for line in text.splitlines(keepends=True):
        if line.lstrip().startswith("[") and current:
            blocks.append(current)
            current = []
        current.append(line)
    if current:
        blocks.append(current)
    kept, removed = [], 0
    for b in blocks:
        chunk = "".join(b)
        if chunk.lstrip().startswith("[[source]]"):
            try:
                parsed = tomllib.loads(chunk.replace("[[source]]", "", 1))
            except tomllib.TOMLDecodeError:
                parsed = {}
            if parsed.get("platform") == platform and str(parsed.get("id", "")).lower() == ident.lower():
                removed += 1
                continue
        kept.append(chunk)
    if removed:
        p.write_text("".join(kept), encoding="utf-8")
    return removed
