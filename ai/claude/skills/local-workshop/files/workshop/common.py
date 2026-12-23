"""What the parts of the workshop share."""
import contextlib
import fcntl
import importlib
import os
import subprocess
from datetime import datetime
from pathlib import Path

from . import project

REPO = Path(__file__).resolve().parent.parent
PASS = "WORKSHOP_GATE"         # set only for the one git command that may move main; the hook looks for it
MARK = "WORKSHOP_RUN"          # set for every test, so that what a killed run left behind can be found
BOARDS_AT = "WORKSHOP_BOARDS"  # where the boards are, if not in the usual place


class Problem(Exception):
    """Something that whoever gave the command can act on."""


def part(name):
    """Another part of the workshop, or None when this project did not take it over."""
    return importlib.import_module(f"{__package__}.{name}") if (REPO / __package__ / f"{name}.py").exists() else None


def clean_env():
    """Without the variables that would send git to another repository, or let a test move main."""
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_") and k not in (PASS, MARK)}


def git(*args, cwd=None, may_fail=False, env=None):
    done = subprocess.run(["git", *map(str, args)], cwd=cwd, capture_output=True, text=True, errors="replace", env={**clean_env(), **(env or {})})
    if done.returncode and not may_fail:
        raise Problem(f"git {args[0]} did not work:\n{(done.stderr or done.stdout).strip()}")
    return done if may_fail else done.stdout.rstrip("\n")


def main_folder(cwd=None):
    """The folder that has main checked out."""
    where = None
    for line in git("worktree", "list", "--porcelain", cwd=cwd).splitlines():
        if line.startswith("worktree "):
            where = Path(line[9:])
        elif line == f"branch refs/heads/{project.MAIN}":
            return where
    raise Problem(f"No folder has {project.MAIN} checked out. In the main folder: git switch {project.MAIN}")


def store(cwd=None):
    """What the workshop remembers. In .git, so that all worktrees share it and no commit ever has it."""
    folder = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=cwd)) / "workshop"
    for name in ("runs", "logs", "built"):
        (folder / name).mkdir(parents=True, exist_ok=True)
    return folder


@contextlib.contextmanager
def one_at_a_time(file, who):
    """The system itself lets go of this lock when the program dies, however it dies."""
    with open(file, "a+") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            f.seek(0)
            print(f"Another one is running ({f.read().strip() or 'just started'}). Waiting for it…", flush=True)
            fcntl.flock(f, fcntl.LOCK_EX)
        f.truncate(0)
        f.write(f"{who}, since {datetime.now():%H:%M}")
        f.flush()
        yield
