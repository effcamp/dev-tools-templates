---
name: ci-fast-again
description: Make slow CI and deploys fast again on self-hosted runners (mostly GitHub Actions on Linux) - which numbers to collect, a script that collects them, what to fix in which order with what each step brought, and how to keep it that way. Use when checks, builds or releases take too long, a runner machine is always busy, tests are red for nothing, CI writes too much to the SSD, or to add metrics or a budget to CI. For one slow machine without CI use a skill about that machine instead.
---

# CI and deploys fast again

For a project whose checks and releases have become slow, on machines of your own. Every step was done once, on a project with about 3,400 Rust tests, 730 browser tests and 120 merges in four days, on two machines (A: 24 threads, 62 GB, shared with ten coding agents; B: 32 threads, 30 GB). The right column is what it brought there. Yours will differ: the order matters more than the numbers.

**The number to lead with is the one people feel: from "the change is ready" to "it runs".** Everything else explains it.

| | Do this | What it brought |
|---|---|---|
| 1 | **Fetch the history, start counting, change nothing yet.** GitHub has all wall times of the last months; processor time and bytes only from the day you count them. | An hour of work. Without it none of the lines below could be shown |
| 2 | **Fix the largest single cost by processor time.** By program first, then by function. | One test program read the same file ten times per test: the job went from 114 to 64 core-minutes |
| 3 | **Stop work nobody needs.** Old rounds when a new push comes; the same files tested again after the merge (only with exactly the same inputs, tools included, and never the safety tests). | 60 to 65 % of merges didn't test the same files twice |
| 4 | **Build once, use it everywhere.** The same program compiled by a pull request, by main and for an image; a library compiled anew because another crate asks for one more feature of it. | After a merge: programs taken over instead of 13 minutes of compiling. By hand: about 350 to 66 processor seconds for the next crate's tests |
| 5 | **Other people's libraries with optimisation in test builds.** They are compiled once and run in every test. | 1,224 to 860 processor seconds in the largest test program |
| 6 | **Longest test files first, and one run with everything instead of two with half.** | Browser tests 583 to 361 s on the same machine |
| 7 | **Say what goes first.** What keeps time before what only has to get done; the job a round ends with before the others; main before pull requests. | Longest wait for the processor in the browser tests' group 38 ms at a load of 100. Main's programs 800 to 380 s |
| 8 | **A runner of its own for the last, short job** that everybody waits for. | Releases that waited over a minute for a runner: 27 of 195 before, none since |
| 9 | **The pick-up.** How often does the server look for a new version? | Every 15 minutes, now every 3: 6 minutes less on average, for one line |
| 10 | **Throwaway files into RAM**, with a limit, tied to the job's life. | A usual round of builds after a change: 4.7 GB on the SSD, then nothing |
| 11 | **In an image, what changes with every commit goes last.** | 725 to 55 MB per release |
| 12 | **Tests that are red for nothing, by name, most frequent first.** A second try for the few that failed, alone, and never for a safety test. Count those second tries as faults. | Most weren't the machine's load: the test didn't wait for the thing itself |
| 13 | **A budget that CI checks by itself.** Processor seconds and bytes, never minutes; what a part usually takes, per kind of machine, and a third of room; the first time a warning, the second time red. | One feature's tests had taken the largest test program from 787 to 1,080 seconds. The list of slowest tests named them, and an hour later it was 668 |

## How to go about it

- **One change at a time**, old and new in turns (old, new, old, new), with the load written beside each number. Compare processor time. Wall time on a shared machine says little: the same tests took 740 and 908 s an hour apart.
- **Ask what a gain is worth before building it.** Take the times of the last 50 rounds, make one job three minutes shorter on paper, and look at the round. With us, three minutes less in the second longest job were half a minute per round, and nothing in the middle one. We left it.
- **Show that nothing was made faster by leaving it out:** count the tests that ran, before and after.
- **Write down what didn't help, and why.** It is asked again within a week.
- **Let somebody attack each choice.** Two models of other makers made their own proposals before they saw ours, and then looked for faults in the one we took. They found real ones each time.
- **Don't measure on people's backs.** A trial beside other people's checks makes their round slow and brings out every test that depends on time.

## What comes with this skill

- [playbook.md](playbook.md): everything in full, how to collect each number, what misled us, runners, budgets. Read parts 1 to 3 before measuring.
- [ci-metrics.py](ci-metrics.py): one file, Python 3.11, no dependencies. It knows nothing of a project: the repo and the machines are arguments. Copy it into the project (`scripts/ci-metrics.py`), so that others find it there.

| Command | For |
|---|---|
| `fetch`, `rounds`, `jobs`, `steps`, `prs`, `reds` | Wall times, waits for a runner, each pull request's way, red rounds with nothing wrong, by test |
| `deploys` | Merge, released, running, for the last merges |
| `sample`, `cpu` | Processor time and bytes per runner while it works, then per step and test program |
| `late`, `lates`, `waited` | How long a program had to wait for the processor. The load doesn't say it |
| `browser-tests` | How full the workers were, and how long the same run would take in a better order |

These depend on the project, so write them there, each a short shell script. What they have to do:

| Script | What it does |
|---|---|
| Skip what already passed (step 3) | After the merge, ask GitHub whether a job passed on exactly this tree with the same tools, and skip it. If anything is unclear, run it. Never for safety tests |
| One second try (step 12) | Run the failed tests again, alone, once. Write every one that then passed into one issue, with run, job, machine and load. Never for safety tests |
| Whose turn it is (steps 6 and 7) | `flock` for one browser run at a time per machine, main first, and `systemctl --user set-property --runtime <runner unit> CPUWeight=...` while tests run |
| Builds in RAM (step 10) | A build folder in `/tmp`, only while enough memory is available, with a limit, cleared by the next job on that runner |
| The budget (step 13) | Compare processor seconds and bytes with a file in the repo, a column for each kind of machine. A warning first, red the second time |

## What misled us

- **"The machine was overloaded."** The load counts who waits, not how long. Measure the wait itself. Most of the reds we blamed on it were faults in tests.
- **A shell that counts itself.** `times | awk` gives 0. Look at the first numbers of every new measurement.
- **What isn't in the count.** Docker's builds and every browser ran outside of the runner's control group.
- **`write_bytes` counts files that are deleted before they reach the disk.** The disk's own counter is right for the sum; the other is right for watching growth.
- **Steps that only main runs.** No pull request can show that they are broken. Give each a check that hands it exactly what main does.
- **Old documents.** Ask the machine, not the page about it.

## When you are done

Report the number people feel first, before and after, from a whole ordinary day, and say what was different in it. Keep the raw data and a list of every change with its result, also of those that didn't help, in the project's docs.
