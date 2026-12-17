import json
import re
import unittest
import xml.dom.minidom
from html.parser import HTMLParser
from pathlib import Path

from probe.site import feed, page


def plug(i, v="no-new-errors", **kw):
    return {"id": i, "title": i.upper(), "homepage": "https://x.org/?a=1&b=2", "page": None, "abandoned": False, "instances": 1200,
            "verdict": v, "reason": "it loads", "errors": [], "version": "1.0", **kw}


def data(*plugins):
    return {"generated": "2026-12-17", "old": "1.11.8", "new": "2.0.3", "plugins": list(plugins)}


class Site(unittest.TestCase):
    def test_everything_is_escaped(self):
        x = '"><script>alert(1)</script>'
        html = page(data(plug("a", "errors", title=x, version=x, old_error=x, detail=x,
                              errors=[{"message": x, "where": x, "context": x}])))
        self.assertNotIn("<script>alert", html)

    def test_rows_have_anchors_and_broken_ones_go_first(self):
        html = page(data(plug("big", instances=9000), plug("Small", "broken", instances=1)))
        self.assertLess(html.index('id="small"'), html.index('id="big"'))
        self.assertIn("<strong>1 plugins", html)

    def test_comm_hint(self):
        err = {"message": "AttributeError: module 'octoprint.util' has no attribute 'comm'", "where": None, "context": ""}
        self.assertIn("one line", page(data(plug("a", "errors", errors=[err]))))
        self.assertNotIn("one line", page(data(plug("a"))))

    def test_links_only_while_there_is_a_problem(self):
        links = {"a": [{"url": "https://github.com/x/y/pull/1", "text": "Fix <proposed>"}]}
        bad = page(data(plug("a", "broken")), links)
        self.assertIn('href="https://github.com/x/y/pull/1">Fix &lt;proposed&gt;', bad)
        self.assertIn("1 of the plugins", bad)
        good = page(data(plug("a")), links)
        self.assertNotIn("y/pull/1", good)
        self.assertNotIn("of the plugins with problems", good)

    def test_links_file(self):
        root = Path(__file__).resolve().parent.parent / "data"
        ids = {p["id"] for p in json.loads((root / "index.json").read_text())["plugins"]}
        for i, xs in json.loads((root / "links.json").read_text()).items():
            self.assertIn(i, ids)
            for x in xs:
                self.assertEqual(set(x), {"url", "text"})
                self.assertTrue(re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+/(issues|pull)/\d+", x["url"]), x["url"])

    def test_html_is_balanced(self):
        stack, test = [], self

        class P(HTMLParser):
            def handle_starttag(self, tag, attrs):
                if tag not in ("meta", "link", "br", "input"):
                    stack.append(tag)

            def handle_endtag(self, tag):
                test.assertEqual(stack.pop(), tag)

        P().feed(page(data(plug("a"), plug("b", "already-broken", old_error="x"))))
        self.assertEqual(stack, [])

    def test_feed_is_xml(self):
        xml.dom.minidom.parseString(feed([{"date": "2026-12-24", "id": "a", "title": "A & <b>", "from": "broken",
                                           "to": "no-new-errors", "version": "2"}]))
        xml.dom.minidom.parseString(feed([]))


if __name__ == "__main__":
    unittest.main()
