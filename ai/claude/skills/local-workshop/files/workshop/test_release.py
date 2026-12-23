"""What may go to the owner and how it comes back, in a throw-away project with a pretend home folder."""
import unittest

from workshop.farm import RELEASED, Farm


class Release(Farm):
    released = RELEASED

    def setUp(self):
        super().setUp()
        self.owner = self.root / "owner"

    def commit(self, code, full=True, **files):
        self.write(self.main, {"src/code": code, "docs/result": "good", **files})
        if full:
            self.work(self.main, "gate", "full")
        return self.tip()[:9]

    def now(self):
        return (self.owner / "app").read_text(), (self.owner / "data/x").read_text()

    def test_only_what_passed_everything_goes_out(self):
        self.commit("one", full=False)
        self.assertIn("Nothing in main has passed", self.work(self.main, "release", fails=True))
        self.assertFalse(self.owner.exists())
        good = self.commit("two")
        self.assertEqual(self.calls(), ["quick", "quick done", "full"])
        self.commit("three", full=False)
        out = self.work(self.main, "release")
        self.assertIn("stays out", out)
        self.assertIn(good, out)
        self.assertEqual(self.now(), ("two", "two"))
        self.assertIn("there already", self.work(self.main, "release"))
        self.assertIn(f"{good} of", self.work(self.main, "release", "status"))
        self.nothing_left()

    def test_not_after_a_failure_and_not_when_a_check_built_again(self):
        for result, said in (("bad", "Not all passed"), ("rebuilds", "not the ones that were tested")):
            self.write(self.main, {"src/code": result, "docs/result": result})
            self.assertIn(said, self.work(self.main, "gate", "full", fails=True))
            self.assertIn("Nothing in main has passed", self.work(self.main, "release", fails=True))

    def test_not_from_a_branch(self):
        w = self.branch("lane", {"src/code": "x"})
        self.assertIn("not in main", self.work(w, "gate", "full", self.tip("lane"), fails=True))

    def test_not_while_it_is_used_and_not_when_the_files_changed(self):
        self.commit("one")
        (self.root / "busy").touch()
        self.assertIn("in use", self.work(self.main, "release", fails=True))
        (self.root / "busy").unlink()
        next((self.main / ".git/workshop/built").iterdir()).joinpath("dist/app").write_text("something else")
        self.assertIn("not as they were", self.work(self.main, "release", fails=True))
        self.assertFalse(self.owner.exists())

    def test_back_and_forth(self):
        self.commit("one")
        self.work(self.main, "release")
        self.assertIn("no version before", self.work(self.main, "release", "back", fails=True))
        (self.owner / "settings").write_text("mine")
        self.commit("two")
        self.assertIn("release back", self.work(self.main, "release"))
        self.assertEqual(self.now(), ("two", "two"))
        self.assertIn("fully tested", self.work(self.main, "release", "back"))
        self.assertEqual(self.now(), ("one", "one"))
        self.work(self.main, "release", "back")
        self.assertEqual((self.now(), (self.owner / "settings").read_text()), (("two", "two"), "mine"))

    def test_when_it_goes_wrong_halfway_the_old_one_stays(self):
        self.commit("one")
        self.work(self.main, "release")
        self.commit("two")
        (self.owner / "data").chmod(0o500)  # its contents can't be taken away, so the second of the two fails
        self.addCleanup(lambda: (self.owner / "data").chmod(0o700))
        self.assertIn("What was there before is back", self.work(self.main, "release", fails=True))
        (self.owner / "data").chmod(0o700)
        self.assertEqual(self.now(), ("one", "one"))


if __name__ == "__main__":
    unittest.main()
