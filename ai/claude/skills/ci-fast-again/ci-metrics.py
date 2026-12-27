#!/usr/bin/env python3
"""Numbers about a project's CI and its deploys: how long, how much work, what was red for nothing.

What each number means, and what misled us, is in playbook.md, beside it in the skill `ci-fast-again`. Nothing in here knows this project: the repo, the
machines and the names of jobs are arguments. It needs Python 3.11 and, for GitHub Actions, the `gh` program, signed in.

Fetching (reads GitHub, writes only into <dir>):
  ci-metrics.py fetch <dir> --repo <owner/name> --since 2026-01-31 [--until <date>] [--logs]
        [--second-tries <issue>] [--machine A=<start of its runners' names>]...
      <dir>/raw keeps GitHub's answers, so a second call only asks for what is new. From them: <dir>/jobs.csv, steps.csv,
      prs.csv, cpu.csv, and with --logs (the logs of red jobs, which GitHub keeps 90 days) failures.csv. --second-tries: the issue where scripts/second-tries.sh lists
      the tests that passed only the second time, for second-tries.csv. --machine gives a machine another name in the
      files, so that they can be shown to others.

Reading what was fetched:
  ci-metrics.py rounds <dir> [--need <job>]...    pull requests, from push to the last check green, per day. --need: only
                                                  rounds in which these jobs ran
  ci-metrics.py jobs <dir> [--per machine]        each job's wait for a runner and its run time, per day
  ci-metrics.py steps <dir> [--job <job>]         the same for each step
  ci-metrics.py reds <dir>                        red rounds, those proven to be nothing, and the tests that did it, with
                                                  those that passed only the second time, which no red round shows
  ci-metrics.py prs <dir> [--last 16]             each merged pull request: rounds, lost time, merge to released
  ci-metrics.py deploys <dir> [--last 10] [--day 2026-01-31] [--release-job release] [--seen <file>]
                                                  merge to released to running, and the same from the push, for the last
                                                  merges or those of a day (UTC). <file>: lines "<time> <commit> <where>",
                                                  one for each time a place began to run a commit, none left out

  ci-metrics.py budget <dir> [--last <lines>]
                                                  processor seconds of each job and test program, from the notices that
                                                  scripts/ci-budget.sh leaves, as lines for scripts/ci-budget.txt

Measuring a machine (Linux, cgroup v2, no root):
  ci-metrics.py sample <file.csv> [--every 5] [--disk nvme0n1]... --group <name>=<glob of cgroup folders>...
      Until it is stopped: the processor seconds and bytes written so far of each group and of the whole machine, the load
      and the memory available. {uid} in a glob is your user's number.
  ci-metrics.py late <file.csv> --group <name>=<glob of cgroup folders>...
      Until it is stopped: how long a program in each group had to wait for the processor, which is what a test that keeps
      time feels. A tiny program in each group sleeps 10 ms again and again and notes how much later it woke. Every 30 s a
      line: time, group, CPU weight, sleeps, p99 and longest in ms, how many over 100 ms, load.
  ci-metrics.py lates <file.csv>
      What `late` found: the longest per group and weight.
  ci-metrics.py waited <process number>
      For a job's own log: started beside its tests, it measures the same where it is started, and says it in a line or two
      once it gets a TERM. It ends with that process, the one that started it.
  ci-metrics.py cpu <file.csv> --group <name> --log <job's log>
      What each step and each Rust test program of one finished job used, from the samples and the times in its log.
  ci-metrics.py browser-tests <log>... [--workers 14]... [--first <file without its ending>]...
      Playwright's list output in a CI log: the longest files and tests, how full the places were in each minute, and how
      long the same run would take in other orders and with other numbers of workers.
"""

import argparse
import bisect
import collections
import csv
import datetime as dt
import glob
import json
import os
import re
import signal
import statistics
import subprocess
import sys
import time

BUDGET_STEP = "The processor time it took, and its budget"
COLOURS = re.compile(r"\x1b\[[0-9;]*m")


def seconds(text):
    """GitHub's time as seconds since 1970, or None."""
    return int(dt.datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()) if text else None


def day(at):
    return dt.datetime.fromtimestamp(at, dt.timezone.utc).strftime("%m-%d")


def middle(values):
    return statistics.median(values) if values else float("nan")


def ninety(values):
    """The value that nine of ten stay under."""
    return sorted(values)[min(len(values) - 1, int(0.9 * len(values)))] if values else float("nan")


# ---- Fetching -------------------------------------------------------------------------------------------------------


def gh(path, *more):
    """GitHub's answer to one request, tried three times."""
    for left in (2, 1, 0):
        done = subprocess.run(["gh", "api", *more, path], capture_output=True, text=True, check=False)
        if done.returncode == 0:
            return done.stdout
        if not left:
            sys.exit(f"gh api {path}: {done.stderr.strip()[:300]}")
        time.sleep(5)


def kept(path, make):
    """The file's content, made and kept if it isn't there."""
    if not os.path.exists(path):
        text = make()
        with open(path + ".new", "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(path + ".new", path)
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def write_csv(path, head, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(head)
        w.writerows(rows)
    print(f"{path}: {len(rows)} lines, {os.path.getsize(path) // 1000} kB")


def failed_tests(log):
    """The names of the tests that failed, as cargo, Playwright and Vitest print them."""
    log = COLOURS.sub("", log)
    names = set(re.findall(r"^\S+\s+test (\S+) \.\.\. FAILED", log, re.M))
    names |= {f"{f.split('/')[-1]}: {t.strip()[:80]}" for f, t in re.findall(r"✘\s+\d+ \[\w+\] › (\S+?):\d+\S* › (.*?) \(", log)}
    names |= {t.strip()[:120] for t in re.findall(r" FAIL\s+(.*)", log)}
    return sorted(names)


def second_tries(comment, machine):
    """What one comment of scripts/second-tries.sh says: run, attempt, day, job, test, machine and load of each test."""
    round_ = re.search(r"/actions/runs/(\d+)/attempts/(\d+)", comment)
    if not round_:
        return []
    lines = re.findall(r"^\| (\d{4}-\d\d-\d\d) \| (.*?) \| (.*?) \| (.*?) \| (.*?) \| .*\|$", comment, re.M)
    return [[*round_.groups(), day_, job, test, machine(runner), load] for day_, job, test, runner, load in lines]


def fetch(a):
    raw = os.path.join(a.dir, "raw")
    for d in ("jobs", "logs", "notices", "prs"):
        os.makedirs(os.path.join(raw, d), exist_ok=True)
    runs = {}
    first = dt.date.fromisoformat(a.since)
    last = dt.date.fromisoformat(a.until) if a.until else dt.datetime.now(dt.timezone.utc).date()
    while first <= last:  # day by day: GitHub lists at most 1,000 for one question
        for page in range(1, 11):
            got = json.loads(gh(f"repos/{a.repo}/actions/runs?created={first}&per_page=100&page={page}"))["workflow_runs"]
            runs.update({r["id"]: r for r in got})
            if len(got) < 100:
                break
        first += dt.timedelta(days=1)

    def machine(runner):
        for m in a.machine:
            name, start = m.split("=", 1)
            if (runner or "").startswith(start):
                return name
        return runner or ""

    merged = {}
    for page in range(1, 11):
        got = json.loads(gh(f"repos/{a.repo}/pulls?state=closed&sort=updated&direction=desc&per_page=100&page={page}"))
        for p in got:
            merged.setdefault(p["head"]["ref"], []).append(p)
        if len(got) < 100 or got[-1]["updated_at"][:10] < a.since:
            break

    def number(run):
        """The pull request of a run: GitHub leaves it out of runs once it is merged, so by its branch and the time."""
        if run["event"] != "pull_request":
            return ""
        if run["pull_requests"]:
            return run["pull_requests"][0]["number"]
        fits = [p for p in merged.get(run["head_branch"], []) if p["created_at"] <= run["created_at"] <= p["closed_at"]]
        return fits[0]["number"] if fits else ""

    jobs, steps, failures, cpu = [], [], [], []
    for run in sorted(runs.values(), key=lambda r: r["created_at"]):
        if run["status"] != "completed":
            continue
        file = os.path.join(raw, "jobs", f"{run['id']}-{run['run_attempt']}.json")
        said = kept(file, lambda run=run: gh(f"repos/{a.repo}/actions/runs/{run['id']}/jobs?filter=all&per_page=100"))
        for j in json.loads(said)["jobs"]:
            if j["conclusion"] in (None, "skipped"):
                continue
            began, ended = seconds(j["started_at"]), seconds(j["completed_at"])
            jobs.append([run["id"], j["run_attempt"], run["event"], number(run), run["head_sha"][:9], run["path"].split("/")[-1],
                         seconds(run["created_at"]), j["name"], j["conclusion"], machine(j["runner_name"]),
                         seconds(j["created_at"]), began, ended])
            for s in j["steps"]:
                b, e = seconds(s["started_at"]), seconds(s["completed_at"])
                if s["conclusion"] in ("success", "failure") and b and e and e - b >= 3:
                    steps.append([run["id"], j["run_attempt"], run["event"], j["name"], s["name"][:80], s["conclusion"], b, e - b])
            # What scripts/ci-budget.sh left on the job. Only a job with that step is asked.
            if any(s["name"] == BUDGET_STEP and s["conclusion"] == "success" for s in j["steps"]):
                notices = kept(os.path.join(raw, "notices", f"{j['id']}.json"),
                               lambda j=j: gh(f"repos/{a.repo}/check-runs/{j['id']}/annotations?per_page=100"))
                for n in json.loads(notices):
                    if n["title"] == "Processor time":
                        cpu += [[run["id"], j["run_attempt"], run["event"], run["head_sha"][:9], j["name"], machine(j["runner_name"]), part, s]
                                for part, s in (p.rsplit("=", 1) for p in n["message"].split(": ", 1)[1].split(", "))]
            if a.logs and j["conclusion"] in ("failure", "timed_out"):
                log = kept(os.path.join(raw, "logs", f"{j['id']}.log"), lambda j=j: log_of(a.repo, j["id"]))
                for name in failed_tests(log) or ["(no test named)"]:
                    failures.append([run["id"], j["run_attempt"], j["name"], name])
    write_csv(os.path.join(a.dir, "jobs.csv"),
              ["run", "attempt", "event", "pr", "commit", "workflow", "run_created", "job", "result", "machine", "queued", "started", "ended"], jobs)
    write_csv(os.path.join(a.dir, "steps.csv"), ["run", "attempt", "event", "job", "step", "result", "started", "seconds"], steps)
    write_csv(os.path.join(a.dir, "cpu.csv"), ["run", "attempt", "event", "commit", "job", "machine", "part", "seconds"], cpu)
    if a.logs:
        write_csv(os.path.join(a.dir, "failures.csv"), ["run", "attempt", "job", "test"], failures)

    if a.second_tries:
        tries = []
        for page in range(1, 100):
            got = json.loads(gh(f"repos/{a.repo}/issues/{a.second_tries}/comments?per_page=100&page={page}"))
            for c in got:
                tries += second_tries(c["body"], machine)
            if len(got) < 100:
                break
        write_csv(os.path.join(a.dir, "second-tries.csv"), ["run", "attempt", "day", "job", "test", "machine", "load"],
                  [t for t in tries if t[2] >= a.since and (not a.until or t[2] <= a.until)])

    prs = []
    for p in sorted((p for l in merged.values() for p in l if p["merged_at"] and p["merged_at"][:10] >= a.since), key=lambda p: p["merged_at"]):
        n = p["number"]
        commits = json.loads(kept(os.path.join(raw, "prs", f"{n}.json"), lambda n=n: gh(f"repos/{a.repo}/pulls/{n}/commits?per_page=100")))
        prs.append([n, seconds(min(c["commit"]["author"]["date"] for c in commits)), seconds(p["created_at"]),
                    seconds(p["merged_at"]), p["merge_commit_sha"][:9]])
    write_csv(os.path.join(a.dir, "prs.csv"), ["pr", "first_commit", "opened", "merged", "merge_commit"], prs)


def log_of(repo, job):
    done = subprocess.run(["gh", "api", "--allow-escape-sequences", f"repos/{repo}/actions/jobs/{job}/logs"], capture_output=True, check=False)
    if done.returncode != 0:  # an older gh doesn't know the switch; a log can also be gone
        done = subprocess.run(["gh", "api", f"repos/{repo}/actions/jobs/{job}/logs"], capture_output=True, check=False)
    return done.stdout.decode(errors="replace")


# ---- Reading --------------------------------------------------------------------------------------------------------


def table(folder, name):
    path = os.path.join(folder, name)
    if not os.path.exists(path):
        sys.exit(f"{path} isn't there: run `fetch` first{' with --logs' if name == 'failures.csv' else ''}.")
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for k in ("run_created", "queued", "started", "ended", "seconds", "attempt", "first_commit", "opened", "merged"):
            if k in r:
                r[k] = int(r[k]) if r[k] else None
    return rows


def by_run(folder):
    """Each run's jobs, with how it ended: green, red or cancelled, the last attempt of each job counting."""
    runs = collections.defaultdict(list)
    for j in table(folder, "jobs.csv"):
        runs[j["run"]].append(j)
    out = []
    for run, jobs in runs.items():
        latest = {}
        for j in sorted(jobs, key=lambda j: j["attempt"]):
            latest[j["job"]] = j
        ends = {j["result"] for j in latest.values()}
        red = ends & {"failure", "timed_out"}
        out.append({"run": run, "jobs": jobs, "latest": latest, "event": jobs[0]["event"], "pr": jobs[0]["pr"], "commit": jobs[0]["commit"],
                    "created": jobs[0]["run_created"], "attempts": max(j["attempt"] for j in jobs),
                    "end": "red" if red else "cancelled" if "cancelled" in ends else "green",
                    "first_red": any(j["attempt"] == 1 and j["result"] in ("failure", "timed_out") for j in jobs)})
    return sorted(out, key=lambda r: r["created"])


def rounds(a):
    days = collections.defaultdict(list)
    for r in by_run(a.dir):
        if r["event"] == "pull_request" and r["end"] == "green" and r["attempts"] == 1 and set(a.need) <= set(r["latest"]):
            jobs = r["latest"].values()
            days[day(r["created"])].append(((max(j["ended"] for j in jobs) - r["created"]) / 60, sum(j["ended"] - j["started"] for j in jobs) / 60))
    print("day    rounds  push to green, minutes: middle  p90   longest   all jobs added up")
    for d, v in sorted(days.items()):
        t = [x[0] for x in v]
        print(f"{d}  {len(v):6}  {middle(t):31.1f}  {ninety(t):4.1f}  {max(t):6.1f}   {middle([x[1] for x in v]):8.0f}")


def jobs(a):
    groups = collections.defaultdict(lambda: ([], []))
    for j in table(a.dir, "jobs.csv"):
        if j["result"] == "success" and j["started"] and j["queued"]:
            key = (day(j["run_created"]), j["event"], j["job"]) + ((j["machine"],) if a.per == "machine" else ())
            groups[key][0].append(max(0, j["started"] - j["queued"]) / 60)
            groups[key][1].append((j["ended"] - j["started"]) / 60)
    print("day, event, job: how many, wait for a runner (middle, p90), run time (middle, p90), minutes")
    for k, (wait, run) in sorted(groups.items()):
        print(f"{' '.join(k):52} {len(run):4}   {middle(wait):5.1f} {ninety(wait):5.1f}   {middle(run):5.1f} {ninety(run):5.1f}")


def steps(a):
    groups = collections.defaultdict(list)
    for s in table(a.dir, "steps.csv"):
        if s["result"] == "success" and s["event"] == "pull_request" and a.job in (None, s["job"]):
            groups[day(s["started"]), s["job"], s["step"]].append(s["seconds"])
    print("day, job, step: how many, seconds (middle, p90)")
    for k, v in sorted(groups.items(), key=lambda x: (x[0][:2], -middle(x[1]))):
        print(f"{k[0]} {k[1]:14} {k[2]:72} {len(v):4}  {middle(v):5.0f} {ninety(v):5.0f}")


def reds(a):
    runs = by_run(a.dir)
    tests = collections.defaultdict(set)
    for f in table(a.dir, "failures.csv"):
        tests[f["run"], f["attempt"]].add(f["test"])
    passed = collections.defaultdict(list)  # when each job passed on each commit
    for r in runs:
        for j in r["jobs"]:
            if j["result"] == "success":
                passed[j["workflow"], j["job"], j["commit"]].append(j["ended"])
    days = collections.defaultdict(collections.Counter)
    names = collections.Counter()
    proven = collections.Counter()
    for r in runs:
        d = days[day(r["created"])]
        d["runs"] += 1
        d["cancelled"] += r["end"] == "cancelled"
        if not r["first_red"] and r["end"] != "red":
            continue
        d["red"] += 1
        bad = [j for j in r["jobs"] if j["result"] in ("failure", "timed_out")]
        nothing = all(any(t > j["ended"] for t in passed[j["workflow"], j["job"], j["commit"]]) for j in bad)
        d["passed later on the same commit"] += nothing
        for name in {t for (run, _), ts in tests.items() if run == r["run"] for t in ts}:
            names[name] += 1
            proven[name] += nothing
    for d, c in sorted(days.items()):
        print(d, ", ".join(f"{k} {v}" for k, v in c.items()))
    print("\nTests by how many red rounds they were in, and in how many of those the same commit passed later:")
    for name, n in names.most_common(40):
        print(f"{n:4} {proven[name]:4}  {name}")
    if os.path.exists(os.path.join(a.dir, "second-tries.csv")):
        tries = table(a.dir, "second-tries.csv")
        print("\nPassed only the second time, in rounds that may be green (it has to go down like the red ones):")
        for d, n in sorted(collections.Counter(t["day"][5:] for t in tries).items()):
            print(f"{d}  {n} tests in {len({t['run'] for t in tries if t['day'][5:] == d})} rounds")
        for (job, test), n in collections.Counter((t["job"], t["test"]) for t in tries).most_common(40):
            loads = ", ".join(t["load"] for t in tries if (t["job"], t["test"]) == (job, test))
            print(f"{n:4}  {job}: {test} (load {loads})")


def released(runs, job):
    """For each run on the main branch with a green release: when it was done, and its commit."""
    return [(r["latest"][job]["ended"], r["created"], r["commit"]) for r in runs
            if r["event"] == "push" and job in r["latest"] and r["latest"][job]["result"] == "success"]


def carries(pulls):
    """Whether a commit of the main branch holds what this pull request brought: it is that merge, or a later one."""
    merged = {p["merge_commit"]: p["merged"] for p in pulls}
    return lambda commit, p: commit == p["merge_commit"] or merged.get(commit, 0) > p["merged"]


def prs(a):
    runs = by_run(a.dir)
    out = released(runs, a.release_job)
    holds = carries(table(a.dir, "prs.csv"))
    print("minutes: pr, first commit to first push | rounds, red, cancelled | first push to merge, last round, green to merge | merge to released")
    for p in table(a.dir, "prs.csv")[-a.last:]:
        mine = [r for r in runs if r["event"] == "pull_request" and r["pr"] == p["pr"] and r["created"] <= p["merged"]]
        if not mine:
            print(f"#{p['pr']}: no round in this data")
            continue
        first, last = mine[0]["created"], mine[-1]
        end = max(j["ended"] for j in last["latest"].values())
        done = [t for t, _, commit in out if holds(commit, p)]
        print(f"#{p['pr']:5} {(first - p['first_commit']) / 60:5.0f} | {len(mine)} {sum(r['first_red'] for r in mine)} "
              f"{sum(r['end'] == 'cancelled' for r in mine)} | {(p['merged'] - first) / 60:4.0f} {(end - last['created']) / 60:4.0f} "
              f"{(p['merged'] - end) / 60:4.0f} | {(min(done) - p['merged']) / 60 if done else float('nan'):4.0f}")


def deploys(a):
    """A merge is released by the first green release of its commit or of a later merge, and runs in a place once that place
    runs one of those. Also counted from the push that was merged, and from the first push of the pull request."""
    out = sorted(released(by_run(a.dir), a.release_job))
    holds = carries(table(a.dir, "prs.csv"))
    seen = collections.defaultdict(list)
    if a.seen:
        with open(a.seen, encoding="utf-8") as f:
            for line in f:
                if line.strip() and not line.startswith("#"):
                    at, commit, where = line.split(None, 2)
                    seen[where.strip()].append((int(at) if at.isdigit() else seconds(at), commit))
    pushed = collections.defaultdict(list)
    for r in table(a.dir, "jobs.csv"):
        if r["event"] == "pull_request" and r["pr"]:
            pushed[r["pr"]].append(r["run_created"])
    day = lambda p: str(dt.datetime.fromtimestamp(p["merged"], dt.timezone.utc).date())
    print("merged (UTC)       pr      minutes to: released" + "".join(f"  on {w}" for w in seen))
    waits = collections.defaultdict(list)
    for p in [p for p in table(a.dir, "prs.csv") if a.day in ("", day(p))][0 if a.day else -a.last:]:
        done = next(((e, commit) for e, _, commit in out if holds(commit, p)), None)
        line = f"{dt.datetime.fromtimestamp(p['merged'], dt.timezone.utc):%Y-%m-%d %H:%M}  #{p['pr']:5}"
        if not done:
            print(line, " nothing released since")
            continue
        starts = {"": p["merged"]}
        if pushed[p["pr"]]:
            starts |= {"last push to ": max(pushed[p["pr"]]), "first push to ": min(pushed[p["pr"]])}
        for start, t in starts.items():
            waits[start + "released"].append((done[0] - t) / 60)
        line += f"  {waits['released'][-1]:19.0f}"
        for where, times in seen.items():
            # What was released before the first line of a place may have run there earlier than that line says.
            on = [t for t, commit in times if holds(commit, p)] if min(times)[0] <= done[0] else []
            line += f"  {(min(on) - p['merged']) / 60:{len(where) + 3}.0f}" if on else f"  {'-':>{len(where) + 3}}"
            for start, t in starts.items() if on else ():
                waits[start + where].append((min(on) - t) / 60)
        print(line)
    for where, v in waits.items():
        print(f"{where}: middle {middle(v):.0f} min, p90 {ninety(v):.0f}, longest {max(v):.0f}")


def budget(a):
    """What each job and test program took of the processor, and a line for each in scripts/ci-budget.txt."""
    took = collections.defaultdict(lambda: collections.defaultdict(list))
    for r in table(a.dir, "cpu.csv")[-a.last:]:  # 0 is all of them
        took[r["job"], r["part"]][r["machine"]].append(float(r["seconds"]))
    machines = sorted({m for by in took.values() for m in by})
    print("the most seen, as lines for the file: job, part, s or MB, " + ", ".join(machines) + "    # rounds and the middle, per machine")
    for (job, part), by in sorted(took.items(), key=lambda x: (x[0][0], -max(max(v) for v in x[1].values()))):
        top = max(max(v) for v in by.values())
        if top < 60:
            continue
        name, _, unit = part.partition(":")
        said = "  ".join(f"{m}: {len(v)} {middle(v):.0f}" for m, v in sorted(by.items()))
        print(f"{job} {name} {unit or 's'} {' '.join(f'{max(by[m]):.0f}' if m in by else '-' for m in machines)}    # {said}")


# ---- Measuring ------------------------------------------------------------------------------------------------------


def sample(a):
    groups = [g.split("=", 1) for g in a.group]
    gone, last = collections.Counter(), {}

    def used(folder):
        with open(folder + "/cpu.stat", encoding="ascii") as f:
            return int(f.readline().split()[1]) / 1e6

    def written(folder):
        total = 0
        with open(folder + "/cgroup.procs", encoding="ascii") as f:
            pids = f.read().split()
        for pid in pids:
            try:
                with open(f"/proc/{pid}/io", encoding="ascii") as f:
                    total += next(int(l.split()[1]) for l in f if l.startswith("write_bytes"))
            except (OSError, StopIteration):
                pass
        return total

    with open(a.file, "a", buffering=1, encoding="ascii") as f:
        while True:
            at = time.time()
            for name, where in groups:
                now, wrote = {}, 0
                for folder in glob.glob(where.replace("{uid}", str(os.getuid()))):
                    try:
                        now[folder] = used(folder)
                        wrote += written(folder)
                    except OSError:
                        pass
                # What a group had used that is gone by now still counts: a browser's own group lives for seconds.
                gone[name] += sum(v for k, v in last.get(name, {}).items() if v > now.get(k, -1))
                last[name] = now
                f.write(f"{at:.1f},{name},{gone[name] + sum(now.values()):.2f},{wrote}\n")
            with open("/proc/stat", encoding="ascii") as s:
                ticks = [int(x) for x in s.readline().split()[1:9]]
            sectors = 0
            for d in a.disk:
                with open(f"/sys/block/{d}/stat", encoding="ascii") as s:
                    sectors += int(s.read().split()[6])
            f.write(f"{at:.1f},machine,{(sum(ticks) - ticks[3] - ticks[4]) / os.sysconf('SC_CLK_TCK'):.2f},{sectors * 512}\n")
            with open("/proc/meminfo", encoding="ascii") as s:
                free = next(int(l.split()[1]) for l in s if l.startswith("MemAvailable"))
            f.write(f"{at:.1f},load and free memory,{os.getloadavg()[0]:.2f},{free * 1024}\n")
            time.sleep(max(0.1, a.every - (time.time() - at)))


def late(a):
    out = os.open(a.file, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    groups = [g.split("=", 1) for g in a.group]

    def probe(name, folder):
        with open(folder + "/cgroup.procs", "w", encoding="ascii") as f:
            f.write(str(os.getpid()))
        parent = os.getppid()
        while os.getppid() == parent:
            waits, end = [], time.monotonic() + 30
            while (begin := time.monotonic()) < end:
                time.sleep(0.01)
                waits.append((time.monotonic() - begin - 0.01) * 1000)
            waits.sort()
            with open(folder + "/cpu.weight", encoding="ascii") as f:
                weight = f.read().strip()
            over, load = sum(x > 100 for x in waits), os.getloadavg()[0]
            os.write(out, (f"{time.time():.0f},{name},{weight},{len(waits)},{waits[int(0.99 * (len(waits) - 1))]:.1f},"
                           f"{waits[-1]:.1f},{over},{load:.0f}\n").encode())

    running = {}
    while True:
        try:
            while pid := os.waitpid(-1, os.WNOHANG)[0]:
                running = {k: v for k, v in running.items() if v != pid}
        except ChildProcessError:
            pass
        for name, where in groups:
            for folder in glob.glob(where.replace("{uid}", str(os.getuid()))):
                if folder not in running:
                    pid = os.fork()
                    if pid == 0:
                        try:
                            probe(name, folder)
                        except OSError as e:  # gone, or a group that only holds other groups
                            print(f"{folder}: no program can be put there: {e.strerror}", file=sys.stderr, flush=True)
                        finally:
                            os._exit(1)
                    running[folder] = pid
        time.sleep(10)


def memory_stalls():
    """Seconds in which some program of this control group stood still for memory (Linux counts them). None: not here."""
    try:
        with open("/proc/self/cgroup", encoding="ascii") as f:
            group = next(line for line in f if line.startswith("0::")).strip()[3:]
        with open(f"/sys/fs/cgroup{group}/memory.pressure", encoding="ascii") as f:
            return int(f.readline().rsplit("total=", 1)[1]) / 1e6
    except (OSError, StopIteration, IndexError, ValueError):
        return None


def waited(a):
    waits, long, over = collections.Counter(), [], False
    stalls = collections.deque()  # the seconds so far, looked at once a second: the last five of them
    first, looked, worst_stall = memory_stalls(), 0.0, (0.0, 0.0)

    def stop(*_):
        nonlocal over
        over = True

    signal.signal(signal.SIGTERM, stop)
    count = 0
    while not over and os.getppid() == a.pid:  # asked for by number: it may be gone before this line runs
        begin = time.monotonic()
        time.sleep(0.01)
        wait = (time.monotonic() - begin - 0.01) * 1000
        waits[round(wait)] += 1
        count += 1
        if wait >= 100:
            long.append((wait, time.time()))
        if first is not None and begin - looked >= 1:
            looked, so_far = begin, memory_stalls() or first
            stalls.append(so_far)
            if len(stalls) > 6:
                stalls.popleft()
            worst_stall = max(worst_stall, (so_far - stalls[0], time.time()))
    if not over or not count:
        return
    left = count // 100  # the p99, from the longest down
    for p99 in sorted(waits, reverse=True):
        left -= waits[p99]
        if left < 0:
            break
    print(f"How long a program here waited for the processor while the tests ran: at most {max(waits)} ms, in 99 of 100 cases "
          f"{p99} ms or less, {len(long)} times 100 ms or more. The machine's load now: {os.getloadavg()[0]:.0f}.")
    if long:
        worst = sorted(sorted(long, reverse=True)[:8], key=lambda x: x[1])
        print("The longest: " + ", ".join(
            f"{ms:.0f} ms at {dt.datetime.fromtimestamp(at, dt.timezone.utc):%H:%M:%S}" for ms, at in worst) + " UTC.")
    if first is not None:
        when = f" (until {dt.datetime.fromtimestamp(worst_stall[1], dt.timezone.utc):%H:%M:%S} UTC)" if worst_stall[0] else ""
        print(f"Some program here stood still for want of memory for {(memory_stalls() or first) - first:.1f} s in all, "
              f"at worst {worst_stall[0]:.1f} s of 5{when}.")


def lates(a):
    found = collections.defaultdict(list)
    with open(a.file, encoding="ascii") as f:
        for r in csv.reader(f):
            found[(r[1], r[2])].append((float(r[5]), int(r[6]), float(r[4])))
    print("group            weight  minutes  longest ms  over 100 ms  middle p99 ms")
    for (name, weight), v in sorted(found.items()):
        print(f"{name:16} {weight:>6}  {len(v) / 2:7.1f}  {max(x[0] for x in v):10.0f}  {sum(x[1] for x in v):11}"
              f"  {statistics.median(x[2] for x in v):13.1f}")


def log_time(line):
    return dt.datetime.fromisoformat(line.lstrip("\ufeff")[:26] + "+00:00").timestamp()


def cpu(a):
    series = []
    with open(a.file, newline="", encoding="ascii") as f:
        for r in csv.reader(f):
            if len(r) == 4 and r[1] == a.group:
                series.append((float(r[0]), float(r[2])))
    if len(series) < 2:
        sys.exit(f"no samples of {a.group} in {a.file}")

    def at(t):
        i = min(max(1, bisect.bisect_left(series, (t, 0))), len(series) - 1)
        (t0, v0), (t1, v1) = series[i - 1], series[i]
        return v0 + (v1 - v0) * (t - t0) / (t1 - t0 or 1)

    marks, end = [], None
    with open(a.log, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = COLOURS.sub("", line)
            if not re.match(r"\ufeff?20\d\d-", line):
                continue
            end = log_time(line)
            if m := re.search(r"##\[group\]Run (.*)", line):
                marks.append((end, "step: " + m[1].strip()[:60]))
            elif m := re.search(r"Running (?:unittests )?(\S+) \((\S+)\)", line):
                # The newer layout of cargo's build folder says the package, the older one only the program.
                package = re.search(r"/build/([^/]+)/[0-9a-f]{16}/out/", m[2]) or re.search(r"/([\w-]+?)-[0-9a-f]{16}$", m[2])
                marks.append((end, f"tests: {package[1] if package else m[2]} {m[1]}"))
            elif m := re.search(r"Doc-tests (\S+)", line):
                marks.append((end, "doc tests: " + m[1]))
    if marks and marks[0][0] < series[0][0]:
        print("The job began before the samples: the first lines are wrong.")
    print("seconds   processor seconds")
    for (t, name), (after, _) in zip(marks, marks[1:] + [(end, "")]):
        if after - t >= 4:
            print(f"{after - t:7.0f}   {at(after) - at(t):7.0f}   {name}")


# ---- Playwright -----------------------------------------------------------------------------------------------------

UNITS = {"ms": 0.001, "s": 1, "m": 60}
TEST = re.compile(r"(\S+)Z\s+[✓✘]\s+\d+ \[(\w+)\] › (\S+?):\d+:\d+ › (.*) \(([\d.]+)(ms|s|m)\)\s*$")


def busy(order, workers, between):
    """How long it takes when each worker gets the next file as soon as it is free. `between`: what a file costs beside
    its tests, about 2 s for us."""
    ends = [0.0] * workers
    for length in order:
        ends[ends.index(min(ends))] += length + between
    return max(ends)


def browser_tests(a):
    for path in a.log:
        tests = []
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                if m := TEST.match(COLOURS.sub("", line)):
                    tests.append((m[2], m[3], m[4], float(m[5]) * UNITS[m[6]], log_time(m[1])))
        if not tests:
            print(f"{path}: no tests in it")
            continue
        start = min(e - t for *_, t, e in tests)
        wall = max(e for *_, e in tests) - start
        total = sum(t for *_, t, _ in tests)
        print(f"{path}: {len(tests)} tests, {total:.0f} s added up, {wall:.0f} s in all, {total / wall:.1f} at a time")
        files = collections.OrderedDict()
        for project, file, _, t, _ in tests:
            files[project, file] = files.get((project, file), 0) + t
        print("  longest files:", ", ".join(f"{p} {f.split('/')[-1]} {t:.0f}" for (p, f), t in sorted(files.items(), key=lambda x: -x[1])[:12]))
        print("  longest tests:", "; ".join(f"{p} {n[:60]} {t:.0f}" for p, _, n, t, _ in sorted(tests, key=lambda x: -x[3])[:6]))
        minutes = [0.0] * (int(wall // 60) + 1)
        for *_, t, e in tests:
            for i in range(len(minutes)):
                minutes[i] += max(0, min(e, start + 60 * i + 60) - max(e - t, start + 60 * i)) / 60
        print("  at a time, per minute:", " ".join(f"{x:.0f}" for x in minutes))
        projects = list(dict.fromkeys(p for p, _ in files))
        alphabet = [files[k] for k in sorted(files, key=lambda k: (projects.index(k[0]), k[1]))]
        # As a list of files that start first is run: those of the first project, those of the next, then the rest.
        listed = [files[k] for k in sorted(files, key=lambda k: (not any(f"/{n}." in f"/{k[1]}" for n in a.first),
                                                                 projects.index(k[0]), k[1]))]
        print("  workers: seconds by the alphabet, with the files of --first first, longest file first, and no less than")
        for w in a.workers or (10, 14, 18, 24):
            print(f"    {w:3}: {busy(alphabet, w, 2):5.0f} {busy(listed, w, 2):5.0f} {busy(sorted(files.values(), reverse=True), w, 2):5.0f} {max(total / w, max(files.values())):5.0f}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="what", required=True)

    def command(name, run, *arguments):
        c = sub.add_parser(name)
        c.set_defaults(run=run)
        for flags, options in arguments:
            c.add_argument(*flags, **options)

    folder = (["dir"], {})
    many = {"action": "append", "default": []}
    release = (["--release-job"], {"default": "release"})
    command("fetch", fetch, folder, (["--repo"], {"required": True}), (["--since"], {"required": True}), (["--until"], {}),
            (["--logs"], {"action": "store_true"}), (["--second-tries"], {"type": int}), (["--machine"], many))
    command("rounds", rounds, folder, (["--need"], many))
    command("jobs", jobs, folder, (["--per"], {"choices": ["machine"]}))
    command("steps", steps, folder, (["--job"], {}))
    command("reds", reds, folder)
    command("prs", prs, folder, (["--last"], {"type": int, "default": 16}), release)
    command("deploys", deploys, folder, (["--last"], {"type": int, "default": 10}), (["--day"], {"default": ""}), release, (["--seen"], {}))
    command("budget", budget, folder, (["--last"], {"type": int, "default": 0}))
    command("sample", sample, (["file"], {}), (["--every"], {"type": float, "default": 5}), (["--disk"], many),
            (["--group"], {**many, "required": True}))
    command("late", late, (["file"], {}), (["--group"], {**many, "required": True}))
    command("lates", lates, (["file"], {}))
    command("waited", waited, (["pid"], {"type": int}))
    command("cpu", cpu, (["file"], {}), (["--group"], {"required": True}), (["--log"], {"required": True}))
    command("browser-tests", browser_tests, (["log"], {"nargs": "+"}), (["--workers"], {**many, "type": int}),
            (["--first"], many))
    a = p.parse_args()
    try:
        a.run(a)
    except (KeyboardInterrupt, BrokenPipeError):
        pass


if __name__ == "__main__":
    main()
