import unittest

from probe.merge import clean, merge

REG = [{"id": "a", "title": "A", "homepage": "javascript:alert(1)", "page": "https://x.org/a",
        "stats": {"instances_month": 5}}, {"id": "b", "title": "B", "stats": {"instances_month": 9}}]


def row(i, v, **kw):
    return {"id": i, "verdict": v, "reason": "r", "errors": [], "octoprint": ["1.11.8", "2.0.3"], **kw}


class Merge(unittest.TestCase):
    def test_order_versions_and_unknown_ids(self):
        d, ev = merge(REG, [[row("a", "broken"), row("zzz", "broken")]], {}, "2026-12-17")
        self.assertEqual([p["id"] for p in d["plugins"]], ["b", "a"])
        self.assertEqual((d["old"], d["new"], ev), ("1.11.8", "2.0.3", []))
        self.assertEqual(d["plugins"][0]["verdict"], "untested")
        self.assertIsNone(d["plugins"][1]["homepage"])

    def test_events_and_lost_shard(self):
        one, _ = merge(REG, [[row("a", "broken"), row("b", "errors")]], {}, "2026-12-17")
        two, ev = merge(REG, [[row("a", "no-new-errors", version="2")]], one, "2026-12-24")
        self.assertEqual([(e["id"], e["from"], e["to"]) for e in ev], [("a", "broken", "no-new-errors")])
        b = next(p for p in two["plugins"] if p["id"] == "b")
        self.assertEqual((b["verdict"], b["checked"]), ("errors", "2026-12-17"))

    def test_shards_are_untrusted(self):
        self.assertIsNone(clean({"verdict": "<b>"}))
        self.assertIsNone(clean("x"))
        c = clean({"verdict": "errors", "reason": "a\nb" * 500, "errors": [1, {"message": ["x"]}], "commit": "../..", "evil": 1})
        self.assertNotIn("evil", c)
        self.assertEqual((len(c["reason"]), c["commit"], c["errors"][0]["message"]), (200, None, None))


if __name__ == "__main__":
    unittest.main()
