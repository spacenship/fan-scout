"""Offline tests: parsing and bookkeeping only, no network.  Run: python -m unittest discover -s tests"""

import os
import sys
import tempfile
import tomllib
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from fanscout import config, dcinside, net, timeutil, web, x  # noqa: E402


class TimeTests(unittest.TestCase):
    def test_x_created_at_to_kst(self):
        dt = timeutil.parse("2026-12-03T02:18:34.000Z")
        self.assertEqual(timeutil.fmt(dt), "2026-12-03 (목) 11:18")

    def test_epoch_ms(self):
        self.assertEqual(timeutil.fmt(timeutil.parse(1796569199000)), "2026-12-06 (일) 23:59")

    def test_rfc2822_and_dc_format(self):
        self.assertEqual(timeutil.fmt(timeutil.parse("Wed, 03 Dec 2026 13:23:00 GMT")), "2026-12-03 (목) 22:23")
        self.assertEqual(timeutil.fmt(timeutil.parse("2026-12-03 23:17:56")), "2026-12-03 (목) 23:17")

    def test_weekday(self):
        self.assertEqual(timeutil.weekday(date(2026, 12, 5)), "토")
        self.assertEqual(timeutil.weekday(timeutil.parse_day("2026-12-25")), "금")

    def test_parse_since(self):
        self.assertLess(timeutil.parse_since("24h"), timeutil.now())
        with self.assertRaises(ValueError):
            timeutil.parse_since("어제쯤")


class XTests(unittest.TestCase):
    def test_parse_id(self):
        self.assertEqual(x.parse_id("https://x.com/a/status/2128312908312617390?s=20"), "2128312908312617390")
        self.assertEqual(x.parse_id("2128312908312617390"), "2128312908312617390")
        with self.assertRaises(ValueError):
            x.parse_id("https://x.com/RESCENEofficial")

    def test_token_is_alnum(self):
        tok = x._token("2128312908312617390")
        self.assertTrue(tok and tok.isalnum() and "0" not in tok)

    def test_to_item_expands_links_and_media(self):
        d = {
            "id_str": "1",
            "created_at": "2026-12-03T02:18:34.000Z",
            "text": "공지 https://t.co/abc https://t.co/pic",
            "user": {"screen_name": "someone", "name": "Some One"},
            "entities": {
                "urls": [{"url": "https://t.co/abc", "expanded_url": "https://example.com/notice"}],
                "media": [{"url": "https://t.co/pic"}],
            },
            "mediaDetails": [{"type": "photo", "media_url_https": "https://pbs.twimg.com/media/X.jpg"}],
        }
        it = x._to_item(d)
        self.assertEqual(it.text, "공지 https://example.com/notice")
        self.assertEqual(it.extra["media"][0]["url"], "https://pbs.twimg.com/media/X.jpg?name=orig")
        self.assertEqual(it.url, "https://x.com/someone/status/1")


DC_FIXTURE = """
<table><tbody>
<tr class="ub-content us-post" data-no="10" data-type="icon_notice">
  <td class="gall_num">공지</td><td class="gall_tit ub-word"><a href="#">공지사항</a></td>
</tr>
<tr class="ub-content us-post" data-no="1080592" data-type="icon_recomimg">
  <td class="gall_num">1080592</td>
  <td class="gall_subject">정보/기사</td>
  <td class="gall_tit ub-word"><a href="/x"><em class="icon_img icon_recomimg"></em>음총팀) 사전투표 1위</a>
    <a class="reply_numbox" href="#"><span class="reply_num">[19]</span></a></td>
  <td class="gall_writer ub-writer" data-nick="악천몽" data-uid="collar3395" data-ip=""></td>
  <td class="gall_date" title="2026-12-03 11:34:00">11:34</td>
  <td class="gall_count">627</td><td class="gall_recommend">22</td>
</tr>
</tbody></table>
"""


class DcTests(unittest.TestCase):
    def test_rows_skip_notice_and_parse_fields(self):
        rows = dcinside._parse_rows(DC_FIXTURE, "rescene1", "mgallery")
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual(r.title, "음총팀) 사전투표 1위")
        self.assertEqual(r.author, "악천몽 (collar3395)")
        self.assertEqual(r.extra["comments"], "19")
        self.assertEqual(r.extra["kind"], "개념글")
        self.assertEqual(timeutil.fmt(r.time), "2026-12-03 (목) 11:34")
        self.assertIn("mgallery/board/view/?id=rescene1&no=1080592", r.url)

    def test_balanced_div(self):
        html = '<div class="write_div"><div>a<div>b</div></div>c</div><div>tail</div>'
        self.assertEqual(dcinside._balanced_div(html, 0), "<div>a<div>b</div></div>c")


class WebTests(unittest.TestCase):
    PAGE = """<html><head><title>이벤트</title>
      <meta property="og:title" content="할리스 &amp; 이벤트">
      <meta name="description" content="기간 12/1~12/7">
      </head><body><img data-original="/img/a.png"><img src="https://cdn.example.com/b.jpg">
      <a href="/news/eventView.do?idx=5">새 이벤트</a><a href="/about">회사</a>
      <script>var option_stock_data = '{"stock_number":3}';</script></body></html>"""

    def test_metas(self):
        m = web.metas(self.PAGE)
        self.assertEqual(m["og:title"], "할리스 & 이벤트")
        self.assertEqual(m["description"], "기간 12/1~12/7")
        self.assertEqual(m["title"], "이벤트")

    def test_images_links_grep(self):
        base = "https://www.example.com/news/list.do"
        self.assertEqual(web.images(self.PAGE, base)[:2], ["https://www.example.com/img/a.png", "https://cdn.example.com/b.jpg"])
        self.assertEqual(web.links(self.PAGE, base, "eventView"), [("https://www.example.com/news/eventView.do?idx=5", "새 이벤트")])
        self.assertTrue(web.grep(self.PAGE, r"option_stock_data")[0].find("stock_number") > 0)

    def test_decode_cp949(self):
        body = '<meta charset="euc-kr"><p>리센느</p>'.encode("cp949")
        self.assertIn("리센느", net.decode(body))
        self.assertIn("리센느", net.decode("리센느".encode("cp949")))


class WatchlistTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "watchlist.toml"
        self.path.write_text('# 내 메모\n[profile]\nname = "테스트"\n', encoding="utf-8")
        config.set_watchlist(str(self.path))

    def tearDown(self):
        config.set_watchlist(None)
        self.tmp.cleanup()

    def test_append_and_remove_keep_comments(self):
        config.append_source({"platform": "x", "id": "Someone", "label": "따옴표 \"테스트\"", "tier": "official", "tags": ["a", "b"]})
        config.append_source({"platform": "youtube", "id": "@chan", "label": "채널", "tier": "press"})
        data = tomllib.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual([s["id"] for s in data["source"]], ["Someone", "@chan"])
        self.assertEqual(data["source"][0]["label"], '따옴표 "테스트"')
        self.assertEqual(config.remove_source("x", "someone"), 1)
        text = self.path.read_text(encoding="utf-8")
        self.assertIn("# 내 메모", text)
        self.assertEqual([s["id"] for s in tomllib.loads(text)["source"]], ["@chan"])

    def test_example_watchlist_parses(self):
        with open(config.EXAMPLE, "rb") as f:
            data = tomllib.load(f)
        self.assertTrue(data["source"])
        for s in data["source"]:
            self.assertIn(s["platform"], config.ALL_PLATFORMS)
            self.assertIn(s["tier"], config.TIERS)

    def test_secret_from_env(self):
        os.environ["NAVER_CLIENT_ID"] = "x"
        try:
            self.assertEqual(config.secret("naver", "client_id"), "x")
        finally:
            del os.environ["NAVER_CLIENT_ID"]


if __name__ == "__main__":
    unittest.main()
