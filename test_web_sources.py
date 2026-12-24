import json
import unittest
from unittest.mock import Mock, patch

import web_sources as w


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.cfg = dict(kind="rss", enabled=True, url="https://example.org/feed")

    def read(self, data, **opts):
        return w.preview("test", self.cfg | opts, lambda _: data.encode())

    def test_off(self):
        loader = Mock()
        self.assertEqual(w.preview("x", dict(enabled=False), loader), [])
        loader.assert_not_called()

    def test_rss(self):
        rows = self.read("<rss><channel><item><title> 記事 </title><link>/abc</link>"
                         "<pubDate>Thu</pubDate></item></channel></rss>")
        self.assertEqual(rows, [w.Item("test", "記事", "https://example.org/abc", "Thu")])

    def test_atom(self):
        rows = self.read('<feed xmlns="urn:atom"><entry><title>News</title>'
                         '<link rel="self" href="/feed"/><link href="/x"/></entry></feed>')
        self.assertEqual(rows[0].url, "https://example.org/x")

    def test_json_mapping(self):
        rows = self.read(json.dumps({"a":{"b":[{"meta":{"title":"T"},"u":"/a"}]}}),
                         kind="json", items="a.b", title="meta.title", link="u")
        self.assertEqual(rows[0].title, "T")

    def test_html(self):
        rows = self.read('<a href="/skip">Skip</a><a class="x hit" href="/a">'
                         '<span>新着</span>  情報</a>', kind="html", link_class="hit")
        self.assertEqual([x.title for x in rows], ["新着 情報"])

    def test_filter(self):
        items = [{"t":"T","u":u} for u in ["https://other.example/a", "http://example.org/a",
                 "javascript:void(0)", "", "/a#1", "/a#2", "/b", "/c"]]
        rows = self.read(json.dumps(items), kind="json", title="t", link="u", limit=2)
        self.assertEqual([x.url for x in rows], ["https://example.org/a","https://example.org/b"])

    def test_dtd(self):
        with self.assertRaises(ValueError):
            self.read('<!DOCTYPE rss><rss/>')

    def test_bad_mapping(self):
        with self.assertRaises(ValueError):
            self.read("{}", kind="json", items="missing")

    def test_private_ip(self):
        with patch("socket.getaddrinfo", return_value=[(2,1,6,"",("127.0.0.1",443))]), \
                patch("socket.create_connection") as connect:
            with self.assertRaises(ValueError):
                w.fetch("https://example.org/")
            connect.assert_not_called()

    def test_bad_settings(self):
        for opts in [dict(enabled="false"), dict(limit=0), dict(kind="python"),
                     dict(url="https://user@example.org/"), dict(url="http://example.org")]:
            with self.assertRaises(ValueError):
                self.read("", **opts)
