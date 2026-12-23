"""A small pretend project with the workshop in it, for the tests. Everything in it is thrown away afterwards."""
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from workshop import common, project
from workshop.common import REPO

# The settings of the throw-away project: nothing here depends on those of the real one.
PROJECT = """
NAME, COMMAND, MAIN, ALWAYS, PORT = "farm", "./work", "main", "quick", 6421
CHECKS = {"quick": dict(name="quick tests", run=["python3 checks/quick.py"], minutes=MINUTES),
          "app": dict(name="the real app", run=["python3 checks/app.py short $REPORT"], full=["python3 checks/app.py full $REPORT"], minutes=1)}
RULES = [(r"docs/|[^/]*\\.md$|checks/", ()), (r"src/", ("app",))]
CARRY = ("fetched",)
STATES, DONE_MEANS = ("To Do", "Done"), ()
RELEASE = RELEASED
"""
RELEASED = """dict(build=["mkdir -p dist/data && cp src/code dist/app && cp src/code dist/data/x"],
    files={"dist/app": "~/owner/app", "dist/data": "~/owner/data"}, in_use="test -e ~/busy")"""
# The stand-ins write down that they ran, and wait while a file called "hold" is there.
CALLED = """import os, sys, time
from pathlib import Path
stand = Path(os.environ["STAND_IN"])
def called(what):
    with open(stand / "calls", "a") as f: f.write(what + "\\n")
    while (stand / "hold").exists(): time.sleep(0.02)
"""
QUICK = CALLED + """
called("quick")
if Path("docs/a.md").exists() and Path("docs/b.md").exists(): sys.exit("a and b do not go together")
called("quick done")
"""
APP = CALLED + """
how, report = sys.argv[1:]
called(how)
result = Path("docs/result").read_text() if Path("docs/result").exists() else "good"
if result == "rebuilds": Path("dist/app").write_text("built again")
if result != "silent": Path(report).write_text('{"result": "%s"}' % result)
sys.exit(result == "bad")
"""


class Farm(unittest.TestCase):
    # What a test class can set otherwise: RELEASE, and how long the quick tests may take.
    released, minutes = None, 1

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        self.main, self.stand, self.boards = self.root / "main", self.root / "stand", self.root / "boards"
        self.stand.mkdir()
        # The gate drops every GIT_ variable, so git finds its settings through the home folder.
        (self.root / ".gitconfig").write_text("[user]\nname = Test\nemail = test@example.com\n")
        cache = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
        self.env = {**common.clean_env(), "HOME": str(self.root), "STAND_IN": str(self.stand), "XDG_CACHE_HOME": cache,
                    common.BOARDS_AT: str(self.boards)}
        self.env.pop("XDG_CONFIG_HOME", None)
        subprocess.run(["git", "init", "-q", "-b", "main", self.main], check=True, env=self.env)
        shutil.copytree(REPO / "workshop", self.main / "workshop", ignore=shutil.ignore_patterns("test_*", "__pycache__"))
        shutil.copy2(REPO / project.COMMAND, self.main / "work")
        settings = PROJECT.replace("MINUTES", str(self.minutes)).replace("RELEASED", self.released or "None")
        self.write(self.main, {"workshop/project.py": settings, "checks/quick.py": QUICK, "checks/app.py": APP, "docs/shared.md": "one\n",
                               "src/code": "1", ".gitignore": "__pycache__/\n/fetched\n/dist/\n"})
        self.addCleanup(lambda: (self.stand / "hold").unlink(missing_ok=True))

    def git(self, where, *args, fails=False):
        done = subprocess.run(["git", *args], cwd=where, env=self.env, capture_output=True, text=True)
        self.assertEqual(bool(done.returncode), fails, f"git {args}: {done.stdout}{done.stderr}")
        return (done.stdout + done.stderr).strip() if fails else done.stdout.strip()

    def write(self, where, files, message="chore: files"):
        for name, text in files.items():
            (where / name).parent.mkdir(parents=True, exist_ok=True)
            (where / name).write_text(text)
        if message:
            self.git(where, "add", "-A")
            self.git(where, "commit", "-qm", message)

    def branch(self, name, files):
        where = self.root / name
        self.git(self.main, "worktree", "add", "-q", "-b", name, str(where), "main")
        self.write(where, files)
        return where

    def start(self, where, *args):
        return subprocess.Popen(["./work", *args], cwd=where, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def work(self, where, *args, fails=False):
        process = self.start(where, *args)
        out, _ = process.communicate(timeout=120)
        self.assertEqual(bool(process.returncode), fails, out)
        return out

    def calls(self):
        return (self.stand / "calls").read_text().split("\n")[:-1] if (self.stand / "calls").exists() else []

    def until(self, check):
        end = time.time() + 60
        while not check():
            self.assertLess(time.time(), end)
            time.sleep(0.02)

    def tip(self, name="main"):
        return self.git(self.main, "rev-parse", name)

    def nothing_left(self):
        self.assertEqual(list((self.main / ".git/workshop/runs").iterdir()), [])
        self.assertNotIn("workshop/runs", self.git(self.main, "worktree", "list"))
        self.assertEqual(self.git(self.main, "status", "--porcelain"), "")
