import copy
import unittest

from probe.verdict import plugin_errors, verdict

TB = '''2026-12-16 21:34:10,900 - octoprint.plugin - ERROR - Error while calling plugin {k}
Traceback (most recent call last):
  File "<base>/lib/python3.11/site-packages/octoprint/plugin/__init__.py", line 285, in call
    result = getattr(plugin, method)(*args, **kwargs)
  File "<tmp>/venv/lib/python3.11/site-packages/octoprint_{k}/__init__.py", line {n}, in on_event
    x
{exc}
2026-12-16 21:34:11,000 - octoprint.server - INFO - next
'''


def tb(k="foo", exc="AttributeError: no _selectedFile", n=7):
    return TB.format(k=k, exc=exc, n=n)


def result(log="", **kw):
    r = {"octoprint": "x", "installed": True, "keys": {"foo": "octoprint_foo"}, "started": True,
         "steps": {"page": True, "print": True}, "plugins": {"foo": {"enabled": True}}, "log": log, "install_log": ""}
    r.update(copy.deepcopy(kw))
    return r


class Verdict(unittest.TestCase):
    def check(self, expected, old, new):
        v = verdict(old, new)
        self.assertEqual(v["verdict"], expected, v)
        return v

    def test_clean(self):
        self.check("no-new-errors", result(), result())

    def test_same_error_on_both_is_not_news(self):
        self.check("no-new-errors", result(tb(n=7)), result(tb(n=9)))

    def test_new_error_has_message_and_place(self):
        v = self.check("errors", result(), result(tb()))
        self.assertEqual(v["errors"], [{"message": "AttributeError: no _selectedFile",
                                        "where": "octoprint_foo/__init__.py:7",
                                        "context": "Error while calling plugin foo"}])

    def test_repeated_error_counts_once(self):
        self.assertEqual(len(plugin_errors(result(tb() * 5))), 1)

    def test_errors_of_others_do_not_count(self):
        self.check("no-new-errors", result(), result(tb(k="softwareupdate")))
        self.check("no-new-errors", result(), result(tb(k="foobar")))

    def test_not_loaded(self):
        self.check("broken", result(), result(plugins={}))
        self.check("broken", result(), result(plugins={"foo": {"enabled": False}}))
        self.check("already-broken", result(plugins={}), result(plugins={}))

    def test_a_lost_step_is_broken(self):
        v = self.check("broken", result(), result(steps={"page": True, "print": False}))
        self.assertIn("print", v["reason"])
        self.check("no-new-errors", result(steps={"print": False}), result(steps={"print": False}))

    def test_install_and_start(self):
        no = result(installed=False, keys={}, started=False)
        self.check("not-installable", no, no)
        self.check("untested", no, result())
        self.check("broken", result(), no)
        self.check("broken", result(), result(started=False))
        self.check("untested", result(started=False), result())
        self.check("untested", result(keys={}), result(keys={}))


if __name__ == "__main__":
    unittest.main()
