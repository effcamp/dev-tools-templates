"""The one way into main: joins a branch with the newest main in a folder of its own, tests that, and only then moves main.

What it keeps is in .git/workshop: log.jsonl (every try and its results), logs/ (all output), built/ (files that passed everything)."""
import contextlib
import fcntl
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

from . import project
from .common import BOARDS_AT, MARK, PASS, REPO, Problem, clean_env, git, main_folder, one_at_a_time, part, store

MAIN, COMMAND, CHECKS = project.MAIN, project.COMMAND, project.CHECKS
KEEP_LOGS, KEEP_BUILT = 40, 5
OURS = "workshop gate"  # by this a hook is known to be ours

HOOK = f"""#!/bin/sh
# {OURS}: {MAIN} moves only through {COMMAND} merge. Off with: {COMMAND} gate off
[ "$1" = prepared ] || exit 0
[ -z "${PASS}" ] || exit 0
while read -r old new ref; do
    [ "$ref" = refs/heads/{MAIN} ] || continue
    now=$(git rev-parse --verify --quiet refs/heads/{MAIN}) || continue
    [ "$new" = "$now" ] && continue
    # git tidying up (gc, pack-refs): the loose copy goes after the same value was put into packed-refs
    [ "$old" = "$now" ] && grep -qx "$now refs/heads/{MAIN}" "$(git rev-parse --git-common-dir)/packed-refs" 2>/dev/null &&
        case $new in *[!0]*) false ;; esac && continue
    echo "Refused: {MAIN} moves only through the gate. Work on a branch in a worktree, then: {COMMAND} merge" >&2
    echo "Nothing is lost. A commit: your changes are still there, take them to a branch with: git switch -c <name>" >&2
    echo "A merge or reset may have changed files here already: git status shows them." >&2
    exit 1
done
exit 0
"""


def say(text=""):
    print(text, flush=True)


# --- a folder for each run, and nothing left behind

@contextlib.contextmanager
def scratch(folder, repo):
    """A folder for one run. What killed runs left is cleared away first."""
    for old in (folder / "runs").iterdir():
        with contextlib.suppress(OSError), open(old / "alive", "a") as f:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            clear(old, repo)
    run = folder / "runs" / f"{datetime.now():%m%d-%H%M%S}-{os.getpid()}"
    draft = folder / f"new-{os.getpid()}"
    draft.mkdir(exist_ok=True)
    with open(draft / "alive", "w") as alive:
        fcntl.flock(alive, fcntl.LOCK_EX)
        draft.rename(run)  # others see it only once it is marked as alive
        try:
            yield run
        finally:
            clear(run, repo)


def clear(run, repo):
    for how in (signal.SIGTERM, signal.SIGKILL):
        for _ in range(20):
            left = marked(run)
            for pid in left:
                with contextlib.suppress(OSError):
                    os.kill(pid, how)
            if not left:
                break
            time.sleep(0.25)
    shutil.rmtree(run, ignore_errors=True)
    git("worktree", "prune", cwd=repo, may_fail=True)


def marked(run):
    """Every process a run started, also those that outlived it."""
    found, mark = [], f"{MARK}={run}".encode()
    for p in Path("/proc").glob("[0-9]*"):
        with contextlib.suppress(OSError):
            if mark in (p / "environ").read_bytes().split(b"\0") and (p / "stat").read_text().rsplit(")", 1)[1].split()[0] != "Z":
                found.append(int(p.name))
    return found


# --- testing

def wanted(files):
    """The checks these files need, in the order of the list."""
    checks = {project.ALWAYS}
    for file in files:
        checks |= set(next((need for pattern, need in project.RULES if re.match(pattern, file)), CHECKS))
    return [c for c in CHECKS if c in checks]


def changed(old, new, cwd):
    return [f for f in git("diff", "--name-only", "--no-renames", "-z", old, new, cwd=cwd).split("\0") if f]


def test_env(report):
    """For everything that is tested: the real board is out of reach."""
    return {**clean_env(), "PYTHONUNBUFFERED": "1", BOARDS_AT: "/nonexistent", "REPORT": str(report)}


def bash(line):
    return ["bash", "-o", "pipefail", "-c", line]  # without pipefail, "tests | tail" always passes


class Tests:
    """Runs the checks in one folder and remembers how each went."""

    def __init__(self, folder, run, name):
        self.run_folder, self.tree, self.results = run, run / "tree", {}
        self.log = folder / "logs" / f"{datetime.now():%Y-%m-%d_%H-%M-%S}_{re.sub(r'[^A-Za-z0-9]+', '-', name)}_{os.getpid()}.txt"
        for old in sorted((folder / "logs").glob("*.txt"))[:-KEEP_LOGS]:
            old.unlink(missing_ok=True)

    def prepare(self, commit, repo):
        if self.tree.exists():
            git("switch", "--detach", "--discard-changes", commit, cwd=self.tree)
            git("clean", "-fdq", cwd=self.tree)
            return
        git("worktree", "add", "--detach", self.tree, commit, cwd=repo)
        for name in project.CARRY:
            source, target = main_folder(repo) / name, self.tree / name
            if source.exists() and not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                subprocess.run(["cp", "-a", "--reflink=auto", source, target], check=True)

    def check(self, what, full=False):
        """True when it passed."""
        check, how = CHECKS[what], " (full)" if full and "full" in CHECKS[what] else ""
        lines, minutes = (check["full"], check.get("full_minutes", check["minutes"])) if how else (check["run"], check["minutes"])
        say(f"  {check['name']}{how}…")
        began = time.time()
        bad = next((b for line in lines if (b := self.command(line, minutes))), None)
        self.results[what] = ("FAILED" if bad else "passed") + how
        say(f"  {check['name']}: {'FAILED' if bad else 'passed'} after {time.time() - began:.0f} s")
        if bad:
            say(f"\n{bad}. The last lines:\n" + "\n".join("    " + x[:200] for x in self.tail()) + f"\n\nAll of it: {self.log}")
        return not bad

    def command(self, line, minutes):
        """What went wrong, or None."""
        report = self.run_folder / "report.json"
        report.unlink(missing_ok=True)
        with open(self.log, "a", encoding="utf8") as log:
            print(f"\n$ {line}", file=log, flush=True)
            process = subprocess.Popen(bash(line), cwd=self.tree, env={**test_env(report), MARK: str(self.run_folder)},
                                       stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
            try:
                code = process.wait(minutes * 60)
            except subprocess.TimeoutExpired:
                with contextlib.suppress(OSError):
                    os.killpg(process.pid, signal.SIGKILL)
                process.wait()
                return f"It was not done after {minutes} minutes"
            missing = "$REPORT" in line and self.look_at(report, log)  # also when it failed: why is in there, and the folder goes
        return f"It ended with error {code}" if code else missing or None

    def look_at(self, report, log):
        try:
            text = report.read_text(encoding="utf8")
            json.loads(text)
        except (OSError, ValueError):
            return "It left no report, so nothing says that anything was tested"
        log.write(f"\nIts report:\n{text}\n")

    def tail(self):
        return [x for x in self.log.read_text(encoding="utf8", errors="replace").splitlines() if x.strip()][-15:]


@contextlib.contextmanager
def undisturbed():
    """Changing the main folder is not stopped halfway: Ctrl+C and the like wait until it is done."""
    old = signal.pthread_sigmask(signal.SIG_BLOCK, (signal.SIGINT, signal.SIGTERM, signal.SIGHUP))
    try:
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, old)


def write_down(folder, **entry):
    with open(folder / "log.jsonl", "a", encoding="utf8") as f:
        f.write(json.dumps({"t": round(time.time()), **entry}, ensure_ascii=False) + "\n")


def tried(folder):
    file, found = folder / "log.jsonl", []
    for line in file.read_text(encoding="utf8").splitlines() if file.exists() else []:
        with contextlib.suppress(ValueError):  # half a line, from a run that was killed
            found.append(json.loads(line))
    return found


def told(results):
    return ", ".join(f"{CHECKS[k]['name'] if k in CHECKS else k} {v}" for k, v in results.items())


# --- the commands

def merge(args):
    board = part("board")  # now: the files here change when main moves
    if args.done and not board:
        raise Problem("This project has no board, so leave --done out.")
    finished = board.numbers(args.done) if board else []
    if finished:
        board.need_ready(finished)
    here = Path(git("rev-parse", "--show-toplevel"))
    branch = git("symbolic-ref", "--short", "--quiet", "HEAD", may_fail=True).stdout.strip()
    folder = main_folder()
    if not branch or branch == MAIN or here == folder:
        raise Problem("Run this in your own worktree, on your own branch.")
    if git("status", "--porcelain", cwd=here):
        raise Problem("There are changes here that are in no commit. Commit them first:\n" + git("status", "--short", cwd=here))
    tip = git("rev-parse", "HEAD", cwd=here)
    kept = store()
    with one_at_a_time(kept / "lock", branch), scratch(kept, folder) as run:
        tests, passed = Tests(kept, run, branch), {}
        while True:
            base = need_tidy(folder)
            if in_main(tip, folder):
                say(f"Everything on this branch is in {MAIN} already.")
                return finish(board, finished, came_in_with(tip, folder), branch)
            result = join(tests, base, tip, branch, folder)
            files = changed(base, result, folder)
            say(f"{branch} joined with {MAIN} ({len(files)} files differ). Testing the two together:")
            entry = dict(branch=branch, commit=result, base=base, log=str(tests.log))
            for what in CHECKS if args.full else wanted(files):
                # Main moved meanwhile: again, but a check that passed only when something it looks at is new.
                if what in passed and what != project.ALWAYS and what not in wanted(changed(passed[what], result, folder)):
                    continue
                if not tests.check(what, args.full):
                    write_down(kept, results=tests.results, **entry)
                    raise Problem(f"Nothing was changed, {MAIN} is as it was. Put it right on your branch, commit, and run {COMMAND} merge again.\n"
                                  f"It may only fail together with what is new in {MAIN}: git merge {MAIN} brings that here.")
                passed[what] = result
            if need_tidy(folder) != base:
                say(f"{MAIN} has moved meanwhile. Once more with the new one:")
                continue
            write_down(kept, results=tests.results, **entry)
            with undisturbed():
                done = git("merge", "--ff-only", "--no-overwrite-ignore", result, cwd=folder, may_fail=True, env={PASS: "1"})
            if done.returncode:
                raise Problem(f"All tests passed, but the main folder could not be updated. {MAIN} is as it was. Git says:\n" + (done.stderr or done.stdout).strip())
            break
    say(f"\nMerged. {MAIN} is now {result[:9]}: {told(tests.results)}\nTo go on with this branch: git merge {MAIN}")
    finish(board, finished, result, branch, told(tests.results))


def need_tidy(folder):
    """The newest commit of main, and nothing in its folder that would get lost."""
    files = git("status", "--short", "-uall", cwd=folder).splitlines()
    if files:
        raise Problem(f"The main folder {folder} has changes that are in no commit. Nobody works there; I leave them alone:\n" + "\n".join(files[:15])
                      + "\nIf they are yours, take them to a branch. If not, tell whoever gave you this task. Then try again.")
    return git("rev-parse", MAIN, cwd=folder)


def join(tests, base, tip, branch, folder):
    """The merge, made in the scratch folder. A conflict changes nothing anywhere."""
    tests.prepare(base, folder)
    done = git("merge", "--no-ff", "-m", f"chore: merge {branch}", tip, cwd=tests.tree, may_fail=True)
    if done.returncode:
        files = git("diff", "--name-only", "--diff-filter=U", cwd=tests.tree)
        raise Problem(f"Conflict: this branch and {MAIN} changed the same lines. Nothing was changed.\n"
                      + ("\n".join("  " + f for f in files.splitlines()) or (done.stderr or done.stdout).strip())
                      + f"\nIn your worktree: git merge {MAIN}, settle it, commit, then {COMMAND} merge again.")
    return git("rev-parse", "HEAD", cwd=tests.tree)


def finish(board, tasks, commit, branch, results=""):
    """The merge stands, whatever happens to the board."""
    if not tasks:
        return
    listed = ",".join(t.removeprefix("TASK-") for t in tasks)
    try:
        board.finish(tasks, f"In {MAIN} with {commit[:9]}, from {branch}, {datetime.now():%d %b %Y}." + (f" Tested: {results}." if results else ""))
    except (Problem, OSError) as problem:
        raise Problem(f"\nTHE MERGE STANDS: this branch is in {MAIN}, with {commit[:9]}. Only the board could not be written:\n{problem}"
                      f"\nOnly that is left to do: {COMMAND} merge --done {listed}") from None
    say(f"Done on the board: {listed}")


def in_main(commit, folder):
    return not git("merge-base", "--is-ancestor", commit, MAIN, cwd=folder, may_fail=True).returncode


def came_in_with(tip, folder):
    """The commit of main that brought this branch in."""
    later = set(git("rev-list", "--ancestry-path", f"{tip}..{MAIN}", cwd=folder).split())
    return next((c for c in reversed(git("rev-list", "--first-parent", MAIN, cwd=folder).split()) if c in later), tip)


def full(args):
    """Everything, on a commit that is in main already. Merges can go on meanwhile. What a release takes comes from here."""
    folder, release = main_folder(), part("release") if project.RELEASE else None
    commit = git("rev-parse", "--verify", "--quiet", f"{args.commit or MAIN}^{{commit}}", may_fail=True).stdout.strip()
    if not commit or not in_main(commit, folder):
        raise Problem(f"That commit is not in {MAIN}.")
    kept = store()
    with scratch(kept, folder) as run:
        tests, built = Tests(kept, run, "full"), {}
        tests.prepare(commit, folder)
        say(f"Testing {commit[:9]} from {MAIN} with everything:")
        if release:
            for line in project.RELEASE["build"]:
                if bad := tests.command(line, 60):
                    raise Problem(f"It could not be built: {line}\n{bad}\n" + "\n".join("    " + x[:200] for x in tests.tail()))
            before = release.prints(tests.tree)
        good = all(tests.check(what, True) for what in CHECKS)
        if good and release:
            if release.prints(tests.tree) != before:
                raise Problem("All passed, but a check changed or rebuilt the files to be released, so they are not the ones that were tested. "
                              "Let the checks use what `build` made.")
            built = release.keep(tests.tree, kept / "built" / commit)
            for old in sorted((kept / "built").iterdir(), key=lambda p: p.stat().st_mtime)[:-KEEP_BUILT]:
                shutil.rmtree(old, ignore_errors=True)
        write_down(kept, branch=MAIN, commit=commit, log=str(tests.log), results=tests.results, built=built)
    if not good:
        raise Problem(f"Not all passed. {MAIN} is as it was" + (", and this one can't be released." if release else "."))
    say("All passed." + (f" It can go to the owner: {COMMAND} release" if release else ""))


def test(args):
    """The same commands as in the gate, on this folder as it is. Tells nobody."""
    if unknown := set(args.check) - set(CHECKS):
        raise Problem(f"There is no check called {', '.join(unknown)}. There are: {', '.join(CHECKS)}")
    for what in args.check or [project.ALWAYS]:
        with tempfile.TemporaryDirectory() as folder:
            for line in CHECKS[what]["run"]:
                if code := subprocess.call(bash(line), cwd=REPO, env=test_env(Path(folder) / "report.json")):
                    return code


def log(args):
    folder, entries = main_folder(), tried(store())
    if args.commit:
        commit = git("rev-parse", "--verify", "--quiet", args.commit, may_fail=True).stdout.strip() or args.commit
        entries = [e for e in entries if e["commit"].startswith(commit)]
    for e in entries[-15:]:
        where = f"in {MAIN}    " if in_main(e["commit"], folder) else f"NOT in {MAIN}"
        say(f"{datetime.fromtimestamp(e['t']):%d %b %H:%M}  {e['commit'][:9]}  {where}  {e['branch']}: {told(e['results'])}")
        if args.commit:
            say(f"    all output: {e['log']}")
    if not entries:
        say("Nothing is written down" + (" about that commit: it did not come through the gate." if args.commit else " yet."))


# --- guarding main

def hook():
    """The file, and whether it is there and ours."""
    file = Path(git("rev-parse", "--path-format=absolute", "--git-path", "hooks/reference-transaction"))
    return file, file.exists() and OURS in file.read_text(errors="replace")


def switch(on):
    file, ours = hook()
    if file.exists() and not ours:
        raise Problem(f"There is another hook at {file} already. I leave it alone.")
    if on:
        file.parent.mkdir(exist_ok=True)
        draft = file.with_name(file.name + ".new")
        draft.write_text(HOOK)
        draft.chmod(0o755)
        draft.replace(file)
    else:
        file.unlink(missing_ok=True)
    status()


def status(_=None):
    say(f"The gate is ON: {MAIN} moves only through {COMMAND} merge." if hook()[1] else
        f"The gate is OFF: {MAIN} can still be changed directly. Switch it on with: {COMMAND} gate on")


def setup():
    switch(True)


# --- how it is started

def hand_over():
    """Uses main's own gate, so that a branch from yesterday is still tested by the rules of today."""
    with contextlib.suppress(Problem):
        folder = main_folder()
        if (folder / "workshop/gate.py").exists() and folder.resolve() != REPO:
            sys.stdout.flush()
            os.execv(sys.executable, [sys.executable, str(folder / COMMAND), *sys.argv[1:]])


def run(what):
    def start(args):
        hand_over()
        for sign in (signal.SIGTERM, signal.SIGHUP):  # being asked to stop ends a run as an error does: tests stopped, folder gone
            signal.signal(sign, lambda *_: sys.exit(f"Stopped. {COMMAND} gate log shows whether {MAIN} has moved."))
        try:
            what(args)
        except KeyboardInterrupt:
            sys.exit(f"Stopped. {COMMAND} gate log shows whether {MAIN} has moved.")
    return start


def add_commands(sub):
    t = sub.add_parser("test", help="run checks on this folder as it is: " + ", ".join(CHECKS))
    t.add_argument("check", nargs="*")
    t.set_defaults(run=test)
    m = sub.add_parser("merge", help=f"test this branch together with {MAIN}, and move {MAIN} when all is well")
    m.add_argument("--full", action="store_true", help="run every check, in its long form")
    m.add_argument("--done", metavar="12,13", help=f"the tasks this finishes: set to Done once they are in {MAIN}")
    m.set_defaults(run=run(merge))
    g = sub.add_parser("gate", help=f"what was tested (log), test {MAIN} with everything (full), guard {MAIN} or not (on, off, status)")
    g.add_argument("what", choices=("log", "full", "status", "on", "off"))
    g.add_argument("commit", nargs="?")
    whats = {"log": log, "full": full, "status": status, "on": lambda _: switch(True), "off": lambda _: switch(False)}
    g.set_defaults(run=run(lambda args: whats[args.what](args)))
