# Making CI and deploys fast again: a playbook

How to find out why a change takes an hour to get from "ready" to "running", what to do about it in which order, and how to notice when it gets slow again.

**All of this file is general.** Numbers in it are an example, from the project it was written in. One page with only the order is [SKILL.md](SKILL.md). Commands are written as `scripts/ci-metrics.py`: copy [ci-metrics.py](ci-metrics.py) there. The other scripts it names belong to that project; what each has to do is in SKILL.md.

The example: about 500 CI runs in four days on our own machines. A has 24 threads and 62 GB, runs six jobs at a time, and about ten coding agents work on it as well. B has 32 threads and 30 GB and joined during the study. Rust, TypeScript, about 3,400 Rust tests and 734 browser tests. All of it is measured with `scripts/ci-metrics.py`, one file without dependencies that takes the repo and the machines as arguments.

## 1. The numbers to collect

The first one is what people feel. The others say why.

| Number | Why this one | How to get it |
|---|---|---|
| **Ready to running**, split into local checks, waiting for a runner, the round, rounds lost, waiting for the merge, main's own run, the release, the pick-up by the server | Each step has another cure, and the biggest is often not the tests | `ci-metrics.py prs`, `deploys`; local checks from a log of their own (below) |
| **Push to green**: middle and p90 per day | The middle shows an ordinary day, the p90 the days people complain about | `ci-metrics.py rounds --need <the long jobs>` |
| **Wait for a runner**, apart from run time | Waiting needs more machines or fewer jobs; running needs less work | `ci-metrics.py jobs`, `--per machine` |
| **Core-minutes** (processor time) per job and per test program | The only measure of work that doesn't depend on what else the machine does | `ci-metrics.py sample` while jobs run, then `cpu` |
| **How full the workers are** in each minute of a parallel test run | A run with 14 workers whose last three minutes have one test in them is a matter of order, not of speed | `ci-metrics.py browser-tests` |
| **Red for nothing**: red rounds whose commit passes later unchanged, by test | Each costs a whole round and trust. It is a lower bound: many people push a new commit instead of running again | `ci-metrics.py fetch --logs`, then `reds` |
| **Passed only the second time**: tests that failed and then passed alone, in a round that is green | A second try makes this invisible: without its own count, "fewer red rounds" can mean "more hidden faults". It has to go down as well | `scripts/second-tries.sh` writes them down in CI, `ci-metrics.py fetch --second-tries <issue>` and `reds` count them |
| **Bytes written to the disk**: whole disk, and per job | SSDs wear out, and a busy disk slows everything | `ci-metrics.py sample --disk`, or `/sys/block/<disk>/stat` before and after |
| **Memory available** at its lowest, and files in RAM | It decides how much may run at a time | `ci-metrics.py sample` ("load and free memory", its last column) |
| **Load** at the time of each measurement | Without it no two wall times can be compared | the same line of `sample` |
| **How long a program had to wait for the processor**, in the group the tests run in | The only number that says whether "the machine was busy" can have failed a test. The load can't | `ci-metrics.py late`, then `lates`. In a job's own log: `ci-metrics.py waited`, started beside its tests |
| **How many tests ran**, passed and ignored, before and after each change | The proof that nothing was made faster by leaving it out | from the logs: the sums of cargo's `test result` lines; `playwright test --list` |

Local checks: if people or agents share a machine for them, put them behind one script that lets them take turns and writes a line for each: came, began, ended, exit code, load, command. Ours has ten lines for that. Without it the time before a push can't be seen: from the first commit to the push also holds all the work itself.

## 2. How to collect them

```bash
scripts/ci-metrics.py fetch ~/ci-data --repo <owner/name> --since <date> --logs --machine A=<start of its runners' names>
scripts/ci-metrics.py rounds ~/ci-data --need <job> --need <job>
scripts/ci-metrics.py jobs ~/ci-data
scripts/ci-metrics.py reds ~/ci-data
scripts/ci-metrics.py prs ~/ci-data --last 16
scripts/ci-metrics.py deploys ~/ci-data --last 10 --seen <file with times at which a commit began to run>
```

GitHub's list of runs has all wall times, for months back, so there is a baseline from before you started. Processor time and bytes aren't in it: start `sample` on the runner machine on the first day and leave it running.

```bash
scripts/ci-metrics.py sample ~/ci-data/samples.csv --disk nvme0n1 --group 'runner1=/sys/fs/cgroup/<folder of the runner unit>'
scripts/ci-metrics.py cpu ~/ci-data/samples.csv --group runner1 --log <the job's log>
```

It needs each runner as a systemd unit of its own, because the kernel then counts for it. The second line gives the seconds and processor seconds of every step and every Rust test program of a finished job.

## 3. What misled us

- **A shell that counts itself.** Our budget said 0 seconds for each test program. `times | awk` asks a new shell for its time, which has used none. Look at the first numbers of every new measurement before you trust its silence.
- **Wall time on a busy machine.** The same browser tests took 740 s and 908 s an hour apart. Compare processor time, or run old and new in turns (old, new, old, new) and note the load.
- **"The machine was overloaded."** We wrote that under red rounds for days, because the load was 100 on 24 threads. The load only counts who waits, not who and how long. Measured at a load of 105 to 150, a program in the browser tests' group never waited more than 143 ms, and tests there wait for seconds. Two of the reds we blamed on it were faults in the tests. Over four days: of 78 browser runs in the calmest quarter 5 were red for nothing, in the busiest 9 of 81. That looks like about twice as likely on a busy machine, but 14 runs are too few to be sure: it could be anything from no difference to five times. What is sure is that a calm machine doesn't make it go away. Both need a cure of their own: limits that hold (part 5), and tests that wait for the thing itself.
- **A test that holds up the program it tests.** One layout test made 1,770 comparisons, each with its own assertion at about a millisecond, and so its process did nothing else for 1.5 s. The stand-in for our proxy ran in that same process. The program behind it heard nothing for 2 s, took the server for gone, and the test failed, four times in two days, on both machines. It looked like load every time. In its log stood that no program had waited more than 6 ms for the processor. So: whatever stands between the programs gets a thread or process of its own, and many comparisons get one assertion.
- **Fixed waits that hide faults.** When we shortened one wait before a click, two tests failed at once, both rightly: one had never waited for what it had just asked for, and in the other the program forgot a device that had been connected for less than a second. Every wait that goes may bring out one like that. That is worth it, but plan the time.
- **Waiting for memory isn't waiting for the processor.** A machine whose jobs reach their memory limit stops programs for moments, with a calm processor. Linux counts it per group (`memory.pressure`), and it belongs beside the other number in a job's log.
- **`nice` and shares that don't reach everything.** `nice` counts only within one control group. Every Chromium moved itself into a group of its own with the same share as a whole runner, and image builds run under Docker's, which weighs as much as everything a user runs. So look at the groups (`systemd-cgtop`, or `cpu.stat` of each) while it is busy, before setting any priority.
- **One round as proof.** Of the 136 red rounds in four days, at least 36 had nothing wrong. A single green or fast round says as little. We ask for three, and write down how many there were.
- **Your own measuring.** A trial that builds beside other people's checks makes their round slow, and brings out every test that depends on time. We first took two such red tests for our own load; read closely, both were faults in the tests. Trials get a quiet machine, a pause of the runners, or numbers that are there anyway: the order of the browser tests was worked out from two old logs, without running anything.
- **What isn't in the count.** Docker's builds and every browser ran outside of the runner's control group, so a job that builds images for four minutes seemed to use 0.1 core-minutes.
- **Bytes written per process**, as systemd and `/proc/<pid>/io` give them, also count files that are deleted before they reach the disk, and count nothing for files in RAM. The disk's own counter is right for the sum.
- **Tests that fail only on the faster machine.** Some of ours had always passed and failed when the second, faster machine joined: they relied on something else being slower. More hardware finds such tests, it doesn't cause them.
- **A saving in the tests that costs a build.** Compiling our two calculating libraries with more optimisation saved 117 processor seconds in the tests and cost 82 more in every build of them, in several jobs. Always count both.
- **"Nothing uses it."** We stopped building a program that no later step used. It was the only place where it was linked for Windows at all. Before leaving something out, ask what would no longer be noticed.
- **Steps that only the main branch does.** A pull request can't show that they are broken. Ours packed a program for the release, and the packer skipped it without a word because it got a link to it; the check in pull requests had given it a plain file. All was green, and main could release nothing. Whatever only main does needs a check that hands it exactly what main hands it.
- **Old documents.** Ours said that the server looks for releases every 15 minutes. It was 3 already, and three models had proposed to shorten it. Look at the machine, not at what is written about it.
- **Minutes without red rounds.** A round that is two minutes faster and red once more in ten is slower. Always give both.
- **A sum that nobody checked.** "At least 23 GB of memory were free" went out in a report, and 13.8 was right: `sort -n` took the comma between two columns for part of the number. `sort -t, -k2,2n` ends the key where the column ends. A second look at the raw data, asked for by somebody else, found it.
- **The first commit's time.** "First commit to push" was 0 to 600 minutes. That is the work, not the checks.
- **A calm night taken for a result.** The first ten changes after our last step took 24 minutes from the push to the server, and so did the next morning. The afternoon took 39: the second machine was needed for something else 42 % of the time. Measure a whole ordinary day, say what was different in it, and give both numbers.
- **Faster rounds make the main branch test more.** We skip main's tests when a pull request passed on exactly the same files. With quicker rounds changes were merged closer together, so main more often had files that no pull request had been tested with: 26 of 37 releases tested everything again, where it had been 11 of 41. The step after the one you made faster needs a second look.
- **A second try looks like a cure.** Rounds that were red for nothing went from 14 to 21 % down to 5 %. In the same day another 14 % were green only because a failed test had a second try. The faults were still there.
- **A guard that can't speak.** Our budget had never compared one job on one machine, 20 rounds out of 20: a small check built a crate of its own in the runner's folder, and the rule "a job that had to build more is compared with nothing" held every time. Count how often a guard really compared something.
- **What a killed job leaves behind in RAM.** Six runs that were ended early left 4 GB in `/tmp` within a day, until another job's test found it full. Give each runner one folder for such files, and let the next job on that runner clear it before it begins: a job that is killed can't clean up.

- **One counter for a whole family of processes.** The kernel adds to a process what its finished children wrote. So the program that starts our agents seemed to write 100 GB a day by itself; it was their commands. To see names, watch the files: `inotify` tells when each is closed after writing, and its size by folder and kind, added up, came to within a tenth of the kernel's own count.

## 4. Finding the few that cost the most

1. **By program, in processor time.** One of our twelve test programs used 66 of 114 core-minutes.
2. **Then by function.** Run that program under a profiler, or stop it a few times and look where it is. Ours read the same text file ten times for each test session, with a parser compiled without optimisation. A few lines that keep what was read gave the largest single saving of the study.
3. **Look for growth by date.** Compare the same number a few days apart. Another program went from 0 to 105 s in three days, because nobody looked at it.
4. **For tests that wait more than they calculate,** look at the order and at how full the workers are. `browser-tests` prints how long the same run would take with the longest files first. The model was within 10 s of the real run each time.
5. **Count what a gain is worth before you build it.** Take the last 50 rounds, make one job three minutes shorter on paper, and look at the round and at the way after the merge. We were about to rebuild how the Rust tests run, for half a minute.
6. **What does the same work twice?** The same crates compiled in five or six jobs, main testing files a pull request has just tested, old rounds that go on after a new push.

## 5. The order to work in

1. **Fetch the history and start sampling** before any change. An hour of work, and the only way to show later that something helped.
2. **Fix the largest single cost** by processor time. It makes every later measurement calmer too.
3. **Stop work nobody needs:** old rounds after a new push, the same files tested twice. Only for exactly the same inputs, tools included.
4. **Put the longest first** and set the number at a time by trial, not by the number of threads. Raise it while the tests' own seconds, added up, stay the same: once they grow, the tests stand in each other's way. Then look at the memory. One run with everything beats two runs with half each: the first is done in half the time and the second no later.
5. **Compile other people's libraries with optimisation in test builds.** They are compiled once and used by every test.
6. **Say what goes first.** Whatever keeps time (browser tests, tests with real servers) goes before whatever only has to get done (compiling, image builds). With systemd that needs no root: `CPUWeight=idle` for a runner while it compiles, which leaves it the whole machine when nothing else wants it and nothing when something does. Among the jobs that compile, put those first that the round ends with: treated alike, our longest one compiled for 8.6 minutes instead of 2 to 5, beside three that nobody waited for.
7. **Keep throwaway files in RAM**, with a limit on how much, and tied to the life of the job.
   Look at caches too: does anybody read again what is written there? For `sccache`, compare when each file in its folder was made with when it was last changed (`stat -c '%W %Y'`; it sets the second at each hit), and the names in the file say which crate it is. `docker buildx du --verbose` says how often each layer was used.
8. **The tests that are red for nothing**, by name, most frequent first.
9. **The way after the merge**: main's own run, the release, how often the server looks for a new one.
10. **A budget** that CI checks by itself (part 6).

For each change: one trial that could show it is wrong, its numbers written down before the next one begins, and somebody else who attacks it. We ask two models of other makers for their own proposals before they see ours, put all of them into one table without names, and let them attack the choice. In the first loop that found five real faults in what we had chosen.

### A runner for one job

The last job of a release is short, comes rarely, and everybody waits for it. With us it waited for the same six runners as the long builds. Of 195 releases in four days 27 waited over a minute, 12 over three, the longest 13.2 minutes. On Dec 27 one release waited 5.7 of the 14.3 minutes from the merge to the server. So it has a runner of its own:

- **A label only it has, and without the label all other jobs ask for.** A small check reads the workflow and fails when another job could take it.
- **Nothing heavy in it.** Ours only copies, packs and uploads what other jobs built, so it has a small memory limit. A second machine isn't needed.
- **The price: this job now depends on one runner.** While that is away, the job shows "Queued" and nothing is released, without any error. So whoever looks after the project sees every hour whether it is online. If it is away: restart its service. If it can't come back: give another runner the label for as long (one API call, no change in the repo), and the waiting job begins there.
- **To undo it:** first the job's `runs-on` back, then the runner off. The other way round, the job waits for a label nobody has.

### How many at a time, for each machine

Memory decides how many jobs a machine takes, and the processor decides who goes first. The numbers per machine come from four measurements, in this order:

1. **One heavy job alone,** with its memory at its highest (what programs hold and files in RAM, without the cache). Browser tests on B: 6.5 GB with 14 files at a time, 8.0 with 18, 11.2 with 24. So half a gigabyte per file. The Rust job: up to 6.6 GB.
2. **More files at a time, as long as the tests' own seconds stay the same.** 7,531, 7,490 and 7,495 s added up with 14, 18 and 24 files: nobody stood in anybody's way, and the run went from 583 to 361 s. At 24, one for each thread of A, we stopped: more would no longer be decided by the longest test.
3. **Two runs side by side, or one after the other?** Two with half the files each were done after 760 and 962 s, two whole ones in turn after 361 and 722. So each machine has one place for browser tests.
4. **The heavy job with builds beside it.** On B: 11.6 GB alone, 13.5 with one Rust job, 16.8 with two, with the programs standing still for 0.13 s at worst. So it takes one browser run and five builds. Nine runners instead of six made them wait for memory 40 % of the worst 90 seconds, against 10.

GitHub gives a job to any free runner that has its labels. So the numbers become labels: `browsers` on one runner of each machine, `builds` on as many as may compile at the same time, and one more for what only one machine can do. A job that only waits then waits at GitHub and holds no runner. Before, that was 113 runner-minutes a day.

**To undo it:** first the jobs' `runs-on` back to the label all runners have, then take the labels off. The other way round, jobs wait for a label nobody has, without any error. The shares of the processor (`CPUWeight`) are set only until the machine starts again; without the script that sets them, a restart is enough.

### What a queue of pull requests costs

A pull request is tested merged into main as main is then. When five are ready together and each has to be green on its own newest commit, one that is red or clashes stays while main moves under it, and its next round has more new things in it than its own.

| Day | Merged | Rounds for each, on average (most) | Red rounds | Ended by a new push |
|---|---|---|---|---|
| Dec 25 | 48 | 2.1 (8) | 38 | 9 |
| Dec 26 | 57 | 1.9 (5) | 42 | 6 |
| Dec 27, until 08:30 UTC | 30 | 1.4 (3) | 6 | 5 |

Why, on the afternoon of Dec 26, with four of ours in the queue:

- One had four rounds. The first was green and then got one more commit. The second was red twice, for two tests that were wrong in themselves. The third was red because another one, merged nine minutes earlier, had added a file that broke a rule this one brought. Neither was wrong alone. The fourth went through.
- Two others were red on the second machine for a fault in a test, and the cure for it was in the first one, which was still waiting.
- The fourth needed one round, and then its release failed because an upload timed out.

So of eleven rounds one was red for a real clash, which is what the checks are for. What helped, in this order: tests that aren't red for nothing, since each such round lets main move once more; shorter rounds; and merging a cure for a red test before everything else.

## 6. Keeping it that way

Tests grow by themselves: one of our programs went from 2 to 72 core-minutes in four days, each step too small for anybody to notice. So CI compares, in every round, with a file in the repo (`scripts/ci-budget.sh`, `scripts/ci-budget.txt`):

- **Processor time, not minutes.** On a busy machine a job takes three times as long and nothing in it has grown. The kernel counts the time for the runner's own group, and for each test program when it ends. It costs nothing to read.
- **For the job and for each test program over a minute.** The job's log names the program's slowest tests, so nobody has to search.
- **Bytes written to the disk count too,** for the job and for each test program. The kernel adds them up: a process's `write_bytes` in `/proc/<pid>/io` takes in every child it waited for, so one look at the runner's worker at the beginning and one at the end say what the whole job wrote. No rights are needed.
- **The file has what a part usually takes, and a column for each kind of machine.** The same tests cost our older machine 1.5 to 2 times the processor time of the newer one, so one number for both would let the newer one double unseen.
- **A job that has to do more is compared with nothing.** After a change of a dependency each runner compiles other people's libraries once more, and a build that finds no room in RAM goes to the disk. Nothing has grown then, and two such rounds in a row would be red for it. The test programs are compared all the same.
- **A third more is allowed.** The same work costs more processor time while every thread of the machine is busy: up to 15 % in our browser tests.
- **The first time it is a warning, the second time in the same pull request it is red.** The message says which test program grew, from what to what, and what to do: make it cheaper, or change its line in this pull request. That is one line in the diff, where everybody sees it. On the main branch it is only said: a release never waits for it.
- **First only measured, then binding.** The numbers come from real rounds on both machines, not from one trial.

The numbers with which it began, in processor seconds, the most seen in three days (A is the older machine, B the newer): the Rust job 3,207 on A and 2,289 on B, the browser tests 7,498 and 3,888, the Windows and the Linux program 1,355 and 1,258 on A when compiled. While it only measured, one feature's tests had taken the largest test program from 787 to 980 on B, and a look at the list found them in a minute.
