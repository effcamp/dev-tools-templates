"""Gives the owner what they use: only the very files that passed everything on a commit in main (./work gate full), with a way back."""
import contextlib
import hashlib
import os
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

from . import gate, project
from .common import Problem, git, main_folder, one_at_a_time, store

COMMAND, MAIN = project.COMMAND, project.MAIN


def places():
    """name in the project -> where the owner has it"""
    if not project.RELEASE:
        raise Problem("Nothing is released here: RELEASE in workshop/project.py is None.")
    return {name: Path(place).expanduser() for name, place in project.RELEASE["files"].items()}


def fingerprint(path):
    """One number for a file or a whole folder: names, contents, links, what may be run. None when it is not there."""
    if not os.path.lexists(path):
        return None
    whole = hashlib.sha256()
    for p in [path, *(sorted(path.rglob("*")) if path.is_dir() and not path.is_symlink() else [])]:
        if p.is_symlink():
            kind, inside = "link", os.readlink(p)
        elif p.is_dir():
            kind, inside = "folder", ""
        else:
            with open(p, "rb") as f:
                kind, inside = "program" if os.access(p, os.X_OK) else "file", hashlib.file_digest(f, "sha256").hexdigest()
        whole.update(f"{p.relative_to(path)}\0{kind}\0{inside}\0".encode(errors="surrogateescape"))
    return whole.hexdigest()


def prints(folder):
    """The fingerprints of all that is released, as it lies in a copy of the project."""
    found = {name: fingerprint(folder / name) for name in places()}
    if missing := [name for name, seen in found.items() if not seen]:
        raise Problem(f"`build` did not make {', '.join(missing)}. A release needs it.")
    return found


def delete(path):
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)


def beside(path):
    return path.with_name(path.name + ".new")


def bring(source, target):
    """Copies it to right beside its place. Nothing is replaced yet, so a full disk does no harm."""
    delete(beside(target))
    if not os.path.lexists(source):
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    if source.is_dir() and not source.is_symlink():
        shutil.copytree(source, beside(target), symlinks=True)
    else:
        shutil.copy2(source, beside(target), follow_symlinks=False)


def take(target):
    """What was brought takes the place of what is there. Nothing was brought: it goes away."""
    there = os.path.lexists(beside(target))
    if not there or target.is_dir():
        delete(target)
    if there:
        beside(target).replace(target)


def put(source, target):
    bring(source, target)
    take(target)


def keep(tree, folder):
    """For the gate: files away what has just passed everything."""
    delete(folder)
    for name in places():
        put(tree / name, folder / name)
    return {name: fingerprint(folder / name) for name in places()}


def now():
    return {name: fingerprint(place) for name, place in places().items()}


def tested():
    """What passed everything and is in main, newest first."""
    passed = {}
    for e in gate.tried(store()):
        if set(e.get("built") or ()) == set(places()):
            passed[e["commit"]] = e
        elif "FAILED" in str(e["results"]):  # it passed once and failed later: not good enough
            passed.pop(e["commit"], None)
    return [passed[c] for c in git("rev-list", MAIN, cwd=main_folder()).split() if c in passed]


def called(prints):
    """Which version these files are."""
    match = next((e for e in reversed(gate.tried(store())) if e.get("built") == prints), None)
    return f"{match['commit'][:9]} of {datetime.fromtimestamp(match['t']):%d %b %H:%M}, fully tested" if match else "something that did not come from here"


@contextlib.contextmanager
def alone():
    """Not while the owner is using it, and one release at a time."""
    places()
    with one_at_a_time(store() / "release.lock", "a release"):
        busy = project.RELEASE.get("in_use")
        if busy and not subprocess.run(gate.bash(busy), stdout=subprocess.DEVNULL).returncode:
            raise Problem("It is in use right now. Close it first, then try again.")
        yield


def swap(source):
    """Puts everything from `source` in its place; all of it or nothing. What was there is kept, for the way back."""
    before, draft = store() / "before", store() / "before.new"
    delete(draft)
    draft.mkdir()
    for name, place in places().items():
        put(place, draft / name)
    try:
        for name, place in places().items():
            bring(source / name, place)
        for place in places().values():
            take(place)
    except BaseException:
        for name, place in places().items():
            delete(beside(place))
            if fingerprint(place) != fingerprint(draft / name):
                put(draft / name, place)
        print("That did not work. What was there before is back.")
        raise
    delete(before)
    draft.rename(before)


def release(_=None):
    with alone():
        found = tested()
        if not found:
            raise Problem(f"Nothing in {MAIN} has passed everything yet, so nothing goes to the owner.\nTo test the newest: {COMMAND} gate full")
        entry = found[0]
        folder = store() / "built" / entry["commit"]
        if {name: fingerprint(folder / name) for name in places()} != entry["built"]:
            raise Problem(f"The tested files of {entry['commit'][:9]} are not as they were. Test it again: {COMMAND} gate full {entry['commit'][:9]}")
        newer = git("rev-list", "--count", "--first-parent", f"{entry['commit']}..{MAIN}", cwd=main_folder())
        if newer != "0":
            print(f"{MAIN} has moved {newer} times since then. That has not passed everything and stays out.")
        if now() == entry["built"]:
            return print(f"The newest tested version is there already: {called(entry['built'])}.")
        first = not any(now().values())
        swap(folder)
        print(f"In use now: {called(now())}." + ("" if first else f"\nBack to the version before: {COMMAND} release back"))


def back(_=None):
    """Changes places with the version before, so doing it twice changes nothing."""
    with alone():
        before = store() / "before"
        if not before.exists() or not any(before.iterdir()):
            raise Problem("There is no version before this one.")
        swap(before)
        print(f"In use now: {called(now())}.\nThe other one again: {COMMAND} release back")


def status(_=None):
    print(f"In use now: {called(now()) if any(now().values()) else 'nothing yet'}.")


def add_commands(sub):
    r = sub.add_parser("release", help="give the owner the newest version that passed everything; back: the one before; status: which one it is")
    r.add_argument("what", nargs="?", choices=("back", "status"))
    r.set_defaults(run=gate.run(lambda args: {"back": back, "status": status, None: release}[args.what](args)))
