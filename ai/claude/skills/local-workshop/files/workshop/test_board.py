"""The board, with the real program but in a place of its own: one at a time, each change a commit, and what may not get on it."""
import json
import os
import re
import socket
import subprocess
import tempfile
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

from workshop import board, common
from workshop.farm import Farm


class Board(Farm):
    def setUp(self):
        super().setUp()
        self.work(self.main, "setup")
        self.project = self.boards / "farm"
        self.enterContext(mock.patch.multiple(board, BOARDS=self.boards, PROJECT=self.project, COMMAND="./work"))

    def do(self, *args, fails=False):
        out = self.work(self.main, "backlog", *args, fails=fails)
        self.assertEqual(board.touched(), [])  # whatever happened, nothing is left in no commit
        return out

    def commits(self):
        return self.git(self.boards, "log", "--format=%s").splitlines()

    def states(self):
        return {n: state for n, (state, _) in board.tasks().items()}

    def test_every_change_is_a_commit_and_reading_is_none(self):
        self.do("task", "create", "Mend the door", "--ac", "it closes", "--plain")
        self.do("task", "edit", "1", "-s", "Done", "--no-code")
        self.assertIn("Mend the door", self.do("task", "list", "--plain"))
        self.assertIn("it closes", self.do("task", "1", "--plain"))
        self.assertEqual(self.commits(), ["task edit 1 (main)", "task create Mend the door (main)", "a board for farm", "a place for the boards"])
        self.assertIn("The board is at", self.work(self.main, "setup"))  # again does no harm
        self.assertEqual(len(self.commits()), 4)

    def test_one_board_for_every_branch(self):
        w = self.branch("lane", {"docs/c.md": "c"})
        self.work(w, "backlog", "task", "create", "From the lane")
        self.assertIn("From the lane", self.do("task", "list", "--plain"))
        self.assertEqual(self.commits()[0], "task create From the lane (lane)")

    def test_many_at_once_get_numbers_of_their_own(self):
        started = [self.start(self.main, "backlog", "task", "create", f"Number {i}", "--plain") for i in range(4)]
        for p in started:
            out, _ = p.communicate(timeout=120)
            self.assertEqual(p.returncode, 0, out)
        self.assertEqual(sorted(self.states()), [f"TASK-{i}" for i in range(1, 5)])
        titles = re.findall(r"^title: (.*)$", "\n".join(text for _, text in board.tasks().values()), re.M)
        self.assertEqual(sorted(titles), [f"Number {i}" for i in range(4)])

    @unittest.skipUnless(common.part("gate"), "without a gate anybody may set Done")
    def test_done_by_hand_is_refused_however_it_is_said(self):
        self.do("task", "create", "First")
        before = self.commits()
        for args in (("task", "edit", "1", "-s", "Done"), ("task", "edit", "1", "--status=done", "-t", "Another title"),
                     ("task", "edit", "task-1", "-sDone", "--notes", "x"), ("task", "create", "Second", "-s", "Done")):
            out = self.do(*args, fails=True)
            self.assertRegex(out.strip(), r"^Nothing was changed\. Done comes from the gate.*--done [12]\..*--no-code\.$")
            self.assertEqual((self.states(), self.commits()), ({"TASK-1": "To Do"}, before))
        self.do("task", "edit", "1", "-s", "Done", "--no-code")
        self.do("task", "edit", "1", "--notes", "a finished task can still be changed")
        self.assertEqual(self.states(), {"TASK-1": "Done"})

    def test_no_commands_and_no_other_settings(self):
        before = self.commits()
        self.assertIn("remote_operations", self.do("config", "set", "remoteOperations", "true", fails=True))
        self.assertIn("./work board", self.do("browser", fails=True))
        self.assertEqual(self.commits(), before)

    def test_what_is_only_reading(self):
        for line in ("task list --plain", "task view 3", "task 3", "TASK task-3 --plain", "board", "search x -v", "config get statuses", "task create --help", "", "-v"):
            self.assertTrue(board.only_reads(line.split()), line)
        for args in (["task", "create", "about -v and --help here"], ["task", "create", "x", "-d", "a\ntask list"], ["task", "edit", "3"],
                     ["board", "export"], ["config", "set", "x", "y"], ["cleanup"], ["doctor", "--fix"], ["task", "archive", "3"], ["config"]):
            self.assertFalse(board.only_reads(args), args)

    def test_when_git_can_not_write_nothing_is_lost(self):
        self.do("task", "create", "First", "-d", "words “with” quotes")
        before = board.tasks()
        lock = self.boards / ".git/index.lock"
        lock.touch()
        for args in (("task", "edit", "1", "-t", "Other"), ("task", "create", "Second")):
            self.assertIn("Nothing was changed", self.do(*args, fails=True))
            self.assertEqual(board.tasks(), before)
        lock.unlink()
        self.do("task", "edit", "1", "-t", "Other")

    def test_someone_who_never_finishes_does_not_block_for_ever(self):
        with board.writing(), mock.patch.object(board, "PATIENCE", 0.2), self.assertRaisesRegex(common.Problem, "try again"):
            board.write(["task", "create", "x"])

    def test_what_is_changed_on_the_page_becomes_a_commit(self):
        self.do("task", "create", "First")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = str(s.getsockname()[1])
        settings = self.main / "workshop/project.py"
        settings.write_text(settings.read_text() + f"\nPORT = {port}\n")
        page = subprocess.Popen(["./work", "board", "--no-browser"], cwd=self.main, env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                start_new_session=True)
        self.addCleanup(lambda: page.poll() is None and os.killpg(page.pid, 9))
        listening = lambda: subprocess.run(["ss", "-tlnH", f"sport = :{port}"], capture_output=True, text=True).stdout.split()
        self.until(listening)
        self.assertEqual((listening()[3], len(listening())), (f"127.0.0.1:{port}", 5))  # there, and nowhere else
        urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/api/tasks/TASK-1", json.dumps({"status": "Done"}).encode(),
                                                      {"Content-Type": "application/json"}, method="PUT"), timeout=30).close()
        self.until(lambda: self.commits()[0] == board.ON_THE_PAGE)
        self.assertEqual((self.states(), board.touched()), ({"TASK-1": "Done"}, []))  # the owner may
        os.killpg(page.pid, 2)
        self.assertEqual(page.wait(60), 0)

    def test_the_gate_asks_whether_a_task_is_ready(self):
        self.assertEqual(board.numbers("12, task-13 12"), ["TASK-12", "TASK-13"])
        self.assertRaises(common.Problem, board.numbers, "twelve")
        self.do("task", "create", "First", "--ac", "one", "--ac", "two")
        self.do("task", "edit", "1", "--check-ac", "1")
        with self.assertRaises(common.Problem) as said:
            board.need_ready(["TASK-1", "TASK-7"])
        self.assertIn("TASK-1: not ticked: #2 two", str(said.exception))
        self.assertNotIn("#1", str(said.exception))
        self.assertIn("TASK-7: there is no such task", str(said.exception))


class Program(unittest.TestCase):
    def test_only_the_expected_program_is_accepted(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (folder / "source").write_text("something else")
        with self.assertRaisesRegex(common.Problem, "not the file we expect"):
            board.fetch((folder / "source").as_uri(), folder / "kept/x", "0" * 64)

    def test_without_a_board_it_says_so(self):
        with mock.patch.object(board, "PROJECT", Path("/nonexistent/farm")), self.assertRaisesRegex(common.Problem, "There is no board at"):
            board.backlog(["task", "list"])


if __name__ == "__main__":
    unittest.main()
