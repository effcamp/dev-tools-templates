"""The board with all tasks: Backlog.md, one program without anything around it. The tasks are plain text files in a git repository of
their own, with a folder for each project: one board for every worktree. Each change is a commit at once, one at a time."""
import contextlib
import fcntl
import hashlib
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

from . import project
from .common import BOARDS_AT, REPO, Problem, clean_env, git, part

BOARDS = Path(os.environ.get(BOARDS_AT) or Path.home() / "task-boards")  # tests set another place: they never write to the real one
PROJECT = BOARDS / project.NAME
COMMAND, PORT = project.COMMAND, project.PORT
VERSION = "1.57.4"
URL = f"https://github.com/MrLesk/Backlog.md/releases/download/v{VERSION}/"
FILES = {"x86_64": ("backlog-bun-linux-x64", "64bd6045b0268da255ee482a023456a2dea3367675bac3a5dc8875faa25d07ce"),
         "aarch64": ("backlog-bun-linux-arm64", "d86cccf5728ca4b7beb25e9127a9cd316087a0bf62700f38ed2fc1203f4bb110")}
KEPT = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "backlog.md"  # 126 MB, once for all projects
PATIENCE = 60  # seconds to wait for someone else who is writing
ON_THE_PAGE = "changed on the page"
# Only reading: needs no turn. Anything not listed here is treated as writing.
READING = re.compile(r"(tasks?|drafts?|docs?|decisions?|milestones?)( (list|view|\d+(\.\d+)*|[a-z]+-\d\S*)\b.*)?|"
                     r"config (list|get)\b.*|(search|overview|instructions|completion|board)\b(?! export).*", re.I | re.S)
# What has to stand in the settings: nothing reaches out of this machine, and only we make commits.
SETTINGS = {"remote_operations": "false", "auto_commit": "false", "check_active_branches": "false", "browser_hostname": '"127.0.0.1"',
            "default_port": str(PORT)}
CONFIG = f'''project_name: {json.dumps(project.NAME)}
default_status: {json.dumps(project.STATES[0], ensure_ascii=False)}
statuses: {json.dumps(project.STATES, ensure_ascii=False)}
labels: []
date_format: "yyyy-mm-dd"
max_column_width: 20
auto_open_browser: true
filesystem_only: false
bypass_git_hooks: false
active_branch_days: 30
task_prefix: "task"
''' + "".join(f"{k}: {v}\n" for k, v in SETTINGS.items()) + "definition_of_done:\n" + "".join(f"  - {json.dumps(x, ensure_ascii=False)}\n" for x in project.DONE_MEANS)


def fetch(url, target, digest):
    """Gets a program from the net once, and accepts only the very file we expect."""
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        print(f"Fetching {target.name}…", file=sys.stderr)
        draft = target.with_name(f"{target.name}.{os.getpid()}.part")
        with urllib.request.urlopen(url, timeout=60) as r, open(draft, "wb") as f:
            shutil.copyfileobj(r, f)
        draft.rename(target)
    with open(target, "rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != digest:
            raise Problem(f"{target} is not the file we expect. Delete it and try again.")
    if not os.access(target, os.X_OK):
        target.chmod(0o755)
    return target


def program():
    if platform.system() != "Linux" or platform.machine() not in FILES:
        raise Problem("The board's program is only known for Linux on x86_64 and aarch64. Add this machine's file and its checksum to FILES in workshop/board.py.")
    name, digest = FILES[platform.machine()]
    return fetch(URL + name, KEPT / f"backlog-{VERSION}", digest)


def need_board():
    if not (PROJECT / "backlog/config.yml").exists():
        raise Problem(f"There is no board at {PROJECT}. Make it with: {COMMAND} setup")


# --- one at a time, and each change a commit

@contextlib.contextmanager
def writing():
    """The system lets go of this lock when the program dies, however it dies."""
    need_board()
    with open(BOARDS / ".git/boards.lock", "w") as f:
        until = time.monotonic() + PATIENCE
        while True:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() > until:
                    raise Problem(f"Someone has been writing to the board for {PATIENCE} seconds. Nothing was changed; try again.") from None
                time.sleep(0.05)
        yield


def touched():
    """Files of this board that are not as in the last commit."""
    found = git("status", "--porcelain", "-z", "-uall", "--no-renames", "--", ".", cwd=PROJECT, env={"GIT_OPTIONAL_LOCKS": "0"})
    return [BOARDS / entry[3:] for entry in found.split("\0") if entry]


def keep(what):
    if touched():
        git("add", "-A", "--", ".", cwd=PROJECT)
        git("commit", "-q", "-m", what, "--", ".", cwd=PROJECT)


def undo(files):
    """Puts files back as they are in the last commit, without needing git to write anything."""
    known = set(git("ls-tree", "-r", "--name-only", "-z", "--full-tree", "HEAD", cwd=BOARDS).split("\0"))
    for file in files:
        name = str(file.relative_to(BOARDS))
        if name in known:
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(subprocess.run(["git", "cat-file", "blob", f"HEAD:{name}"], cwd=BOARDS, env=clean_env(), capture_output=True, check=True).stdout)
        else:
            file.unlink(missing_ok=True)


def only_reads(args):
    return not args or args[0] in ("-v", "--version") or args[-1] in ("-h", "--help") or READING.fullmatch(" ".join(args)) is not None


def tasks():
    """number -> (state, text) of every task, also of those in the archive"""
    found = {}
    for file in (PROJECT / "backlog").rglob("*.md"):
        text = file.read_text(encoding="utf8", errors="replace")
        number = re.search(r"\A---\n(?:.*\n)*?id: (TASK-\S+)$", text, re.M)
        if number:
            state = re.search(r"^status: ['\"]?(.*?)['\"]?$", text, re.M)
            found[number[1]] = (state[1] if state else "", text)
    return found


def not_allowed(before, may_finish):
    """Why what was just written can't stay, or None."""
    files = touched()
    if not may_finish and part("gate"):
        finished = [n for n, (state, _) in tasks().items() if state == "Done" and before.get(n, ("",))[0] != "Done"]
        if finished:
            numbers = ",".join(n.removeprefix("TASK-") for n in finished)
            return f"Done comes from the gate, with the merge: {COMMAND} merge --done {numbers}. A task without code: the same command again with --no-code."
    if any(re.search(r"^on_?status_?change", f.read_text(encoding="utf8", errors="replace"), re.M | re.I) for f in files if f.exists()):
        return "A command that runs by itself has no place on the board."
    config = PROJECT / "backlog/config.yml"
    settings = dict(re.findall(r"^(\w+): (.+)$", config.read_text(encoding="utf8"), re.M)) if config.exists() else {}
    wrong = [k for k, v in SETTINGS.items() if settings.get(k) != v]
    if wrong and config in files:
        return f"These settings stay as they are: {', '.join(wrong)}."


# --- the commands

def backlog(args):
    """./work backlog …: hands everything on to the program, for the one board there is."""
    may_finish = "--no-code" in args
    args = [a for a in args if a != "--no-code"]
    need_board()
    if args[:1] and args[0] in ("browser", "mcp", "init", "agents"):
        raise Problem(f"The page is opened with: {COMMAND} board. The rest of that is set up already.")
    if only_reads(args):
        return subprocess.call([program(), *args], cwd=PROJECT)
    code, out = write(args, may_finish)
    sys.stdout.write(out)
    return code


def write(args, may_finish=False):
    """One change: made, looked at, and then either a commit or undone. Gives back (error code, what the program said)."""
    who = git("branch", "--show-current", cwd=REPO, may_fail=True).stdout.strip()
    with writing():
        keep(ON_THE_PAGE)
        before = tasks()
        quiet = not sys.stdout.isatty()  # someone at a terminal may be asked things; a program gets the answer only when it holds
        done = subprocess.run([program(), *args], cwd=PROJECT, stdout=subprocess.PIPE if quiet else None, text=True)
        reason = not_allowed(before, may_finish)
        if reason:
            undo(touched())
            raise Problem(f"Nothing was changed. {reason}")
        try:
            keep(" ".join(" ".join(args[:3]).split())[:80] + (f" ({who})" if who else ""))
        except Problem as problem:
            undo(touched())
            raise Problem(f"Nothing was changed on the board, git could not keep it: {problem}") from None
    return done.returncode, done.stdout or ""


def page(args):
    need_board()
    address = f"http://127.0.0.1:{PORT}"
    with socket.socket() as s:
        runs = not s.connect_ex(("127.0.0.1", PORT))
    if runs:
        print(f"Something listens there already, most likely the board: {address}")
        if not args.no_browser:
            webbrowser.open(address)
        return
    # The address is said here again, whatever the settings say: never open to the network.
    server = subprocess.Popen([program(), "browser", "--host", "127.0.0.1", "--port", str(PORT), "--non-interactive",
                               *(["--no-open"] if args.no_browser else [])], cwd=PROJECT)
    try:
        while server.poll() is None:
            time.sleep(1)
            keep_the_page()
    except KeyboardInterrupt:
        server.wait()
    finally:
        server.terminate()
        server.wait()
        keep_the_page()


def keep_the_page():
    """What was changed on the page is a commit within a second. If that fails once, the next change takes it along."""
    try:
        if touched():
            with writing():
                keep(ON_THE_PAGE)
    except Problem as problem:
        print(problem)


def setup():
    """An empty board, and the repository around it when this is the first project. Committed with this project's name and address."""
    if (PROJECT / "backlog/config.yml").exists():
        return print(f"The board is at {PROJECT}.")
    if git("config", "user.email", cwd=REPO, may_fail=True).returncode:
        raise Problem("Git does not know who commits here: user.name and user.email are not set.")
    if not (BOARDS / ".git").exists():
        git("init", "-q", "-b", "main", BOARDS)
        for key in ("user.name", "user.email"):
            git("config", key, git("config", key, cwd=REPO), cwd=BOARDS)
        (BOARDS / ".gitignore").write_text(".locks/\n")
        git("add", ".gitignore", cwd=BOARDS)
        git("commit", "-q", "-m", "a place for the boards", cwd=BOARDS)
    (PROJECT / "backlog").mkdir(parents=True, exist_ok=True)
    (PROJECT / "backlog/config.yml").write_text(CONFIG, encoding="utf8")
    with writing():
        keep(f"a board for {project.NAME}")
    print(f"There is a board now, at {PROJECT}.")


def add_commands(sub):
    b = sub.add_parser("board", help="the board with all tasks, in the browser")
    b.add_argument("--no-browser", action="store_true", help="only serve the page, do not open it")
    b.set_defaults(run=page)
    sub.add_parser("backlog", help=f"the same tasks, for programs: {COMMAND} backlog task list --plain", add_help=False)


# --- for the gate

def numbers(text):
    """“12, task-13” -> TASK-12, TASK-13"""
    found = [t.upper() if t.upper().startswith("TASK-") else f"TASK-{t}" for t in re.split(r"[\s,]+", text or "") if t]
    wrong = [n for n in found if not re.fullmatch(r"TASK-\d+(\.\d+)*", n)]
    if wrong:
        raise Problem(f"Not a task: {', '.join(wrong)}. Say it like this: --done 12,13")
    return list(dict.fromkeys(found))


def need_ready(wanted):
    """Before the gate spends time on them: the tasks exist, and every point is ticked."""
    need_board()
    known, wrong = tasks(), []
    for number in wanted:
        if number not in known:
            wrong.append(f"  {number}: there is no such task")
        else:
            wrong += [f"  {number}: not ticked: {point}" for point in re.findall(r"^- \[ \] (#\d+ .*)$", known[number][1], re.M)]
    if wrong:
        raise Problem("These can't be Done yet. Nothing was merged:\n" + "\n".join(wrong)
                      + f"\nTick a point with: {COMMAND} backlog task edit <number> --check-ac 1 (or --check-dod 1)")


def finish(wanted, note):
    """Sets them to Done, with a note. What is Done already stays as it is."""
    for number in wanted:
        if tasks().get(number, ("",))[0] == "Done":
            continue
        code, out = write(["task", "edit", number, "-s", "Done", "--append-notes", note], may_finish=True)
        if code or tasks().get(number, ("",))[0] != "Done":
            raise Problem(f"{number} could not be set to Done. {out.strip()}")
