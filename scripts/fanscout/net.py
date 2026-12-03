"""HTTP helpers: polite fetching, charset detection, redirect tracing, downloads."""

from __future__ import annotations

import gzip
import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from dataclasses import dataclass, field

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
DEFAULT_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
    "Accept-Encoding": "gzip, deflate",
}

# Minimum seconds between two requests to the same host. Keeps sweeps polite.
MIN_INTERVAL = 0.8
_last_hit: dict[str, float] = {}


class FetchError(Exception):
    def __init__(self, url: str, status: int | None, reason: str):
        super().__init__(f"{status or 'ERR'} {reason} — {url}")
        self.url = url
        self.status = status
        self.reason = reason


@dataclass
class Response:
    url: str  # final URL after redirects
    status: int
    headers: dict = field(default_factory=dict)
    body: bytes = b""

    @property
    def text(self) -> str:
        return decode(self.body, self.headers.get("content-type", ""))

    def json(self):
        return json.loads(self.text)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        return None


def _throttle(url: str) -> None:
    host = urllib.parse.urlsplit(url).netloc
    wait = MIN_INTERVAL - (time.monotonic() - _last_hit.get(host, 0.0))
    if wait > 0:
        time.sleep(wait)
    _last_hit[host] = time.monotonic()


def _decompress(body: bytes, encoding: str) -> bytes:
    encoding = (encoding or "").lower()
    if "gzip" in encoding:
        return gzip.decompress(body)
    if "deflate" in encoding:
        try:
            return zlib.decompress(body)
        except zlib.error:
            return zlib.decompress(body, -zlib.MAX_WBITS)
    return body


def fetch(
    url: str,
    *,
    headers: dict | None = None,
    referer: str | None = None,
    data: bytes | None = None,
    timeout: float = 20,
    follow: bool = True,
    retries: int = 1,
) -> Response:
    """GET (or POST when data is given). Raises FetchError on HTTP errors."""
    h = dict(DEFAULT_HEADERS)
    if referer:
        h["Referer"] = referer
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, headers=h, data=data)
    opener = urllib.request.build_opener() if follow else urllib.request.build_opener(_NoRedirect)
    attempt = 0
    while True:
        _throttle(url)
        try:
            with opener.open(req, timeout=timeout) as r:
                hdrs = {k.lower(): v for k, v in r.headers.items()}
                body = _decompress(r.read(), hdrs.get("content-encoding", ""))
                return Response(url=r.geturl(), status=r.status, headers=hdrs, body=body)
        except urllib.error.HTTPError as e:
            hdrs = {k.lower(): v for k, v in (e.headers or {}).items()}
            if not follow and 300 <= e.code < 400:
                return Response(url=url, status=e.code, headers=hdrs, body=b"")
            # Retry only on transient server errors; 403/404/429 are answers, not glitches.
            if e.code in (500, 502, 503, 504) and attempt < retries:
                attempt += 1
                time.sleep(1.5 * attempt)
                continue
            raise FetchError(url, e.code, e.reason or "HTTP error") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if attempt < retries:
                attempt += 1
                time.sleep(1.5 * attempt)
                continue
            raise FetchError(url, None, str(getattr(e, "reason", e))) from None


def get_json(url: str, **kw):
    return fetch(url, **kw).json()


_META_CHARSET = re.compile(rb"""<meta[^>]+charset=["']?([a-zA-Z0-9_-]+)""", re.I)


def decode(body: bytes, content_type: str = "") -> str:
    """Decode bytes using header charset, then <meta charset>, then utf-8, then cp949.

    Many Korean news and shop pages are still EUC-KR/CP949.
    """
    candidates = []
    m = re.search(r"charset=([\w-]+)", content_type or "", re.I)
    if m:
        candidates.append(m.group(1))
    m = _META_CHARSET.search(body[:4096])
    if m:
        candidates.append(m.group(1).decode("ascii", "ignore"))
    candidates += ["utf-8", "cp949"]
    for enc in candidates:
        enc = enc.lower()
        if enc in ("euc-kr", "ks_c_5601-1987", "x-windows-949"):
            enc = "cp949"
        try:
            return body.decode(enc)
        except (LookupError, UnicodeDecodeError):
            continue
    return body.decode("utf-8", "replace")


_META_REFRESH = re.compile(r"""<meta[^>]+http-equiv=["']?refresh["']?[^>]+content=["'][^"']*url=([^"'>]+)""", re.I)
_JS_LOCATION = re.compile(r"""location\.(?:replace|href)\s*[(=]\s*["']([^"']+)["']""")


def trace(url: str, max_hops: int = 10) -> list[tuple[int, str]]:
    """Follow redirects one hop at a time (HTTP 3xx, meta refresh, JS location).

    Returns [(status, url), ...]. Useful for t.co, naver.me, bit.ly, link shorteners.
    """
    chain: list[tuple[int, str]] = []
    current = url
    for _ in range(max_hops):
        r = fetch(current, follow=False)
        chain.append((r.status, current))
        nxt = None
        if 300 <= r.status < 400:
            nxt = r.headers.get("location")
        elif r.status == 200 and "html" in r.headers.get("content-type", ""):
            text = r.text[:20000]
            m = _META_REFRESH.search(text) or _JS_LOCATION.search(text)
            if m:
                nxt = html.unescape(m.group(1)).strip()
        if not nxt:
            break
        current = urllib.parse.urljoin(current, nxt)
    return chain


def download(url: str, path: str, referer: str | None = None) -> tuple[str, int, str]:
    """Save a URL to path. Returns (path, bytes, content-type)."""
    r = fetch(url, referer=referer, headers={"Accept": "*/*"})
    with open(path, "wb") as f:
        f.write(r.body)
    return path, len(r.body), r.headers.get("content-type", "")


def strip_tags(fragment: str) -> str:
    """HTML fragment -> readable text with line breaks preserved."""
    s = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", "", fragment)
    s = re.sub(r"(?i)<br\s*/?>", "\n", s)
    s = re.sub(r"(?i)</(p|div|li|h[1-6]|tr|section|article)>", "\n", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s).replace("\xa0", " ")
    s = re.sub(r"[ \t\r\f\v]+", " ", s)
    s = re.sub(r" *\n *", "\n", s)
    return re.sub(r"\n{3,}", "\n\n", s).strip()


def quote(s: str) -> str:
    return urllib.parse.quote(s, safe="")
