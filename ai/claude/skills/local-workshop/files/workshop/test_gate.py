"""The way into main, tried for real in throw-away repositories. Only the checks it starts there are stand-ins."""
import signal
import unittest

from workshop import gate
from workshop.common import part
from workshop.farm import Farm


class Merge(Farm):
    def test_a_clean_merge(self):
        w = self.branch("lane", {"docs/c.md": "c"})
        self.write(self.main, {"docs/other.md": "meanwhile"})
        self.assertIn("Merged", self.work(w, "merge"))
        self.assertEqual((self.main / "docs/c.md").read_text(), "c")
        self.assertTrue((self.main / "docs/other.md").exists())
        self.assertEqual(self.calls(), ["quick", "quick done"])
        self.assertIn(f"{self.tip()[:9]}  in main      lane: quick tests passed", self.work(w, "gate", "log"))
        self.nothing_left()
        self.assertIn("in main already", self.work(w, "merge"))

    def test_a_conflict_changes_nothing(self):
        w = self.branch("lane", {"docs/shared.md": "two\n"})
        self.write(self.main, {"docs/shared.md": "three\n"})
        before = self.tip()
        out = self.work(w, "merge", fails=True)
        self.assertIn("Conflict", out)
        self.assertIn("docs/shared.md", out)
        self.assertEqual((self.tip(), self.calls()), (before, []))
        self.assertEqual(self.git(w, "status", "--porcelain"), "")
        self.nothing_left()

    def test_each_good_alone_but_not_together(self):
        a, b = self.branch("a", {"docs/a.md": "a"}), self.branch("b", {"docs/b.md": "b"})
        self.work(a, "merge")
        before = self.tip()
        self.assertIn("do not go together", self.work(b, "merge", fails=True))
        self.assertEqual(self.tip(), before)
        self.assertFalse((self.main / "docs/b.md").exists())
        self.assertIn("NOT in main  b: quick tests FAILED", self.work(b, "gate", "log"))
        self.nothing_left()

    def test_an_untidy_main_folder_is_left_alone(self):
        w = self.branch("lane", {"docs/shared.md": "two\n"})
        before = self.tip()
        for name in ("docs/shared.md", "docs/new.md"):
            self.write(self.main, {name: "someone's work"}, message=None)
            self.assertIn(name, self.work(w, "merge", fails=True))
            self.assertEqual((self.main / name).read_text(), "someone's work")
            self.assertEqual(self.tip(), before)
            self.git(self.main, "checkout", "-q", "--", ".")
        self.assertEqual(self.calls(), [])

    def test_a_file_git_ignores_is_not_overwritten(self):
        w = self.branch("lane", {".gitignore": "__pycache__/\n", "fetched": "from the branch"})
        self.write(self.main, {"fetched": "from the net"}, message=None)
        before = self.tip()
        self.assertIn("could not be updated", self.work(w, "merge", fails=True))
        self.assertEqual(((self.main / "fetched").read_text(), self.tip()), ("from the net", before))

    def test_only_from_a_branch_with_everything_committed(self):
        w = self.branch("lane", {"docs/c.md": "c"})
        self.assertIn("own worktree", self.work(self.main, "merge", fails=True))
        self.write(w, {"docs/c.md": "d"}, message=None)
        self.assertIn("docs/c.md", self.work(w, "merge", fails=True))
        self.assertEqual(self.calls(), [])

    def test_mains_own_gate_is_used(self):
        w = self.branch("lane", {"docs/c.md": "c", "work": "#!/usr/bin/env python3\nimport workshop.gate as g; g.hand_over()\n"})
        self.write(self.main, {"work": "import os, sys; print('main’s gate:', sys.argv[1:], os.getcwd())"})
        self.assertEqual(self.work(w, "merge", "--full").strip(), f"main’s gate: ['merge', '--full'] {w}")

    # --- which checks, and what counts as passed

    def test_a_changed_file_brings_its_checks(self):
        for files, need in {"docs/plan.md": "", "README.md": "", "src/README.md": "app", "docs/x src/y": "app", "something/new": "app"}.items():
            w = self.branch(f"lane-{need}-{len(self.calls())}", {name: "x" for name in files.split()})
            done = len(self.calls())
            self.work(w, "merge")
            self.assertEqual(self.calls()[done:], ["quick", "quick done", *(["short"] if need else [])], files)
        self.work(self.branch("last", {"docs/last.md": "x"}), "merge", "--full")
        self.assertEqual(self.calls()[-1], "full")

    def test_red_and_a_check_that_says_nothing(self):
        w = self.branch("lane", {"src/code": "2", "docs/result": "bad"})
        before = self.tip()
        self.assertIn("the real app: FAILED", self.work(w, "merge", fails=True))
        self.write(w, {"docs/result": "silent"})
        self.assertIn("left no report", self.work(w, "merge", fails=True))
        self.assertEqual(self.tip(), before)
        self.write(w, {"docs/result": "good"})
        self.assertIn("the real app passed", self.work(w, "merge"))

    def test_what_git_ignores_is_carried_along(self):
        self.write(self.main, {"fetched/thing": "x"}, message=None)
        self.write(self.main, {"checks/quick.py": "import sys; from pathlib import Path; sys.exit(not Path('fetched/thing').exists())"})
        self.work(self.branch("lane", {"docs/c.md": "c"}), "merge")

    # --- several at once, and killed ones

    def test_two_at_once_go_in_one_after_the_other(self):
        c, d = self.branch("c", {"docs/c.md": "c"}), self.branch("d", {"docs/d.md": "d"})
        (self.stand / "hold").touch()
        one = self.start(c, "merge")
        self.until(self.calls)
        two = self.start(d, "merge")
        self.assertIn("Another one is running (c,", two.stdout.readline())
        self.assertEqual(self.calls(), ["quick"])
        (self.stand / "hold").unlink()
        for p in (one, two):
            out, _ = p.communicate(timeout=120)
            self.assertEqual(p.returncode, 0, out)
        self.assertEqual(self.calls(), ["quick", "quick done"] * 2)
        self.assertTrue((self.main / "docs/c.md").exists() and (self.main / "docs/d.md").exists())
        self.nothing_left()

    def test_a_killed_run_is_not_in_the_way(self):
        w = self.branch("lane", {"docs/c.md": "c"})
        before = self.tip()
        for sign, left in ((signal.SIGTERM, False), (signal.SIGKILL, True)):
            (self.stand / "hold").touch()
            (self.stand / "calls").unlink(missing_ok=True)
            p = self.start(w, "merge")
            self.until(self.calls)
            run = next((self.main / ".git/workshop/runs").iterdir())
            self.assertTrue(gate.marked(run))
            p.send_signal(sign)
            p.communicate(timeout=60)
            self.assertEqual(bool(gate.marked(run)), left)  # killed without warning, its test lives on…
            self.assertEqual(self.tip(), before)
        (self.stand / "hold").unlink()
        self.work(w, "merge")
        self.assertEqual(gate.marked(run), [])  # …until the next run clears it away
        self.nothing_left()

    def test_main_moves_while_testing(self):
        w = self.branch("lane", {"src/code": "2"})
        for file, again in (("docs/new.md", 1), ("src/new", 2)):
            self.write(w, {"src/code": f"for {file}"})
            (self.stand / "calls").unlink(missing_ok=True)
            (self.stand / "hold").touch()
            p = self.start(w, "merge")
            self.until(self.calls)
            self.write(self.main, {file: "new"}, message="feat: straight into main")
            (self.stand / "hold").unlink()
            out, _ = p.communicate(timeout=120)
            self.assertIn("main has moved meanwhile", out)
            self.assertEqual((self.calls().count("quick"), self.calls().count("short")), (2, again))
            self.assertEqual((self.main / file).read_text(), "new")


class TooLong(Farm):
    minutes = 0.02

    def test_what_never_ends_is_a_failure(self):
        w = self.branch("lane", {"docs/c.md": "c"})
        (self.stand / "hold").touch()
        self.assertIn("not done after 0.02 minutes", self.work(w, "merge", fails=True))
        self.nothing_left()


@unittest.skipUnless(part("board"), "this project has no board")
class Tasks(Farm):
    def setUp(self):
        super().setUp()
        self.work(self.main, "setup")
        self.work(self.main, "gate", "off")
        for title in ("one", "two", "three"):
            self.work(self.main, "backlog", "task", "create", title, "--ac", "it works", "--no-dod-defaults")

    def tick(self, *numbers):
        for number in numbers:
            self.work(self.main, "backlog", "task", "edit", number, "--check-ac", "1")

    def task(self, number):
        return self.work(self.main, "backlog", "task", number, "--plain")

    def test_tasks_are_done_when_main_has_moved(self):
        w = self.branch("lane", {"docs/c.md": "c"})
        before = self.tip()
        out = self.work(w, "merge", "--done", "1,2,9", fails=True)
        for said in ("TASK-1: not ticked: #1 it works", "TASK-9: there is no such task", "Nothing was merged"):
            self.assertIn(said, out)
        self.assertEqual((self.calls(), self.tip()), ([], before))  # said before any test was run
        self.tick("1", "2")
        (self.stand / "hold").touch()
        p = self.start(w, "merge", "--done", "1,2")
        self.until(self.calls)
        self.assertIn("Status: ○ To Do", self.task("1"))  # not a moment too early
        (self.stand / "hold").unlink()
        self.assertIn("Done on the board: 1,2", p.communicate(timeout=120)[0])
        for number in "12":
            for said in ("Done", f"In main with {self.tip()[:9]}, from lane", "quick tests passed"):
                self.assertIn(said, self.task(number))
        self.assertIn("To Do", self.task("3"))

    def test_red_tests_leave_the_task_as_it_is(self):
        self.tick("1")
        self.work(self.branch("a", {"docs/a.md": "a", "docs/b.md": "b"}), "merge", "--done", "1", fails=True)
        self.assertIn("To Do", self.task("1"))

    def test_the_merge_stands_when_the_board_breaks(self):
        self.tick("1")
        w = self.branch("lane", {"docs/c.md": "c"})
        (self.stand / "hold").touch()
        p = self.start(w, "merge", "--done", "1")
        self.until(self.calls)
        (self.boards / ".git/index.lock").touch()  # git can't make a commit there now
        (self.stand / "hold").unlink()
        out, _ = p.communicate(timeout=120)
        self.assertEqual(p.returncode, 1)
        self.assertIn("THE MERGE STANDS", out)
        self.assertEqual((self.main / "docs/c.md").read_text(), "c")
        merged = self.tip()
        self.write(self.main, {"docs/later.md": "x"})
        (self.boards / ".git/index.lock").unlink()
        self.assertIn("Done on the board: 1", self.work(w, "merge", "--done", "1"))  # what it said to do
        self.assertEqual(self.calls(), ["quick", "quick done"])
        self.assertIn(f"In main with {merged[:9]}", self.task("1"))


class Guard(Farm):
    def test_the_guard_stops_every_other_way_into_main(self):
        self.assertIn("is OFF", self.work(self.main, "gate", "status"))
        w = self.branch("lane", {"docs/c.md": "c"})
        self.assertIn("is ON", self.work(w, "gate", "on"))
        before = self.tip()
        self.git(self.main, "pack-refs", "--all")
        self.write(self.main, {"docs/x.md": "x"}, message=None)
        self.git(self.main, "add", "docs/x.md")
        self.assertIn("./work merge", self.git(self.main, "commit", "-m", "x", fails=True))
        self.assertEqual((self.main / "docs/x.md").read_text(), "x")
        self.git(self.main, "switch", "-q", "-c", "rescue")  # what the message tells to do
        self.git(self.main, "commit", "-qm", "x")
        self.git(self.main, "switch", "-q", "main")
        for args in (("merge", "lane"), ("merge", "--no-ff", "--no-edit", "lane"), ("reset", "--hard", "lane"), ("cherry-pick", "lane"),
                     ("pull", "-q", ".", "lane"), ("branch", "-D", "main"), ("branch", "-m", "main", "old")):
            self.git(self.main, *args, fails=True)
            self.assertEqual(self.tip(), before, args)
            self.git(self.main, "cherry-pick", "--quit")
            self.git(self.main, "reset", "-q", "--hard", "main")
            self.git(self.main, "clean", "-fdq")
        self.git(w, "branch", "-f", "main", "lane", fails=True)
        self.git(w, "update-ref", "refs/heads/main", "lane", fails=True)
        self.git(w, "push", "-q", ".", "lane:main", fails=True)
        self.assertEqual(self.tip(), before)
        self.work(w, "merge")  # the gate itself gets through
        self.work(w, "gate", "off")
        self.write(self.main, {"docs/y.md": "y"})

    def test_the_guard_lets_all_other_work_go_on(self):
        self.work(self.main, "gate", "on")
        w = self.branch("lane", {"docs/c.md": "c"})
        self.write(w, {"docs/c.md": "d"})
        other = self.branch("other", {"docs/d.md": "d"})
        self.git(other, "rebase", "-q", "lane")
        self.git(other, "commit", "-q", "--amend", "-m", "again")
        self.git(other, "reset", "-q", "--hard", "HEAD~1")
        self.write(other, {"docs/d.md": "e"}, message=None)
        self.git(other, "add", "-A")
        self.git(other, "stash", "-q")
        self.git(other, "stash", "pop", "-q")
        self.git(other, "reset", "-q", "--hard")
        self.git(other, "switch", "-q", "--detach", "main")
        self.git(other, "branch", "-m", "lane", "lane2")
        self.git(other, "branch", "-D", "other")
        self.git(other, "tag", "x", "main")
        self.git(self.main, "pack-refs", "--all", "--prune")
        self.git(self.main, "gc", "-q", "--prune=now")
        self.git(self.main, "fetch", "-q", ".", "lane2:third")
        self.git(self.main, "reset", "-q", "--hard", "main")
        self.git(self.main, "worktree", "remove", "--force", str(other))

    def test_a_hook_of_someone_else_stays(self):
        hook = self.main / ".git/hooks/reference-transaction"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\n")
        for what in ("on", "off"):
            self.assertIn("another hook", self.work(self.main, "gate", what, fails=True))
        self.assertEqual(hook.read_text(), "#!/bin/sh\n")


if __name__ == "__main__":
    unittest.main()
