"""Run the probe on our own fake plugins, with two real OctoPrint environments.

    OLD=path/to/venv NEW=path/to/venv python -m unittest tests.test_live
"""
import os
import unittest
from pathlib import Path

from probe.run import probe
from probe.verdict import verdict

OLD, NEW = os.environ.get("OLD"), os.environ.get("NEW")
HERE = Path(__file__).parent / "plugins"


@unittest.skipUnless(OLD and NEW, "needs OLD and NEW")
class Live(unittest.TestCase):
    def both(self, name):
        src = str(HERE / name)
        return verdict(probe(os.path.abspath(OLD), src), probe(os.path.abspath(NEW), src))

    def test_good(self):
        self.assertEqual(self.both("good")["verdict"], "no-new-errors")

    def test_removed_import(self):
        v = self.both("badimport")
        self.assertEqual(v["verdict"], "broken")
        self.assertIn("admin_permission", v["errors"][0]["message"])

    def test_error_that_only_appears_while_printing(self):
        v = self.both("badprint")
        self.assertEqual(v["verdict"], "errors", v)
        self.assertIn("getAllUsers", v["errors"][0]["message"])

    def test_missing_hardware_is_not_blamed_on_the_update(self):
        self.assertEqual(self.both("hardware")["verdict"], "no-new-errors")

    def test_pins_exist(self):
        r = probe(os.path.abspath(NEW), str(HERE / "gpio"))
        self.assertIn("no_such_attribute", r["log"])
        self.assertTrue(r["plugins"]["gpio"]["enabled"])

    def test_removed_import_behind_another_failure(self):
        v = self.both("oldbroken")
        self.assertEqual(v["verdict"], "broken", v)
        self.assertIn("no_such_dependency", v["old_error"])

    def test_pip_downgrades_octoprint(self):
        new = probe(os.path.abspath(NEW), str(HERE / "oldpillow"))
        self.assertTrue(new["replaced"].startswith("1."), new["replaced"])
        self.assertTrue(new["octoprint"].startswith("2."), new["octoprint"])
        self.assertTrue(new["plugins"]["oldpillow"]["enabled"])
        self.assertEqual(verdict(probe(os.path.abspath(OLD), str(HERE / "oldpillow")), new)["verdict"], "downgrades")

    def test_environment_is_not_inherited(self):
        os.environ["PROBE_SECRET"] = "x"
        from probe.run import clean_env
        self.assertNotIn("PROBE_SECRET", clean_env("/tmp"))


if __name__ == "__main__":
    unittest.main()
