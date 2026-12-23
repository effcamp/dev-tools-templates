"""All that is particular to this project. The other files here need no changes."""

NAME = "my-project"  # also the folder of its board
COMMAND = "./work"   # what the one command is called; rename the file with it
MAIN = "main"

# --- the gate

# What can be tested. Each line of `run` is a bash command, started at the top of the joined copy; it passes when it ends with 0.
# `full`: what to run instead when everything is asked for (left out: the same). `minutes`: longer than this is a failure.
# A line with $REPORT in it has to leave a JSON file there: a round that tested nothing must not pass for a good one.
CHECKS = {
    "quick": dict(name="quick tests", run=["false  # TODO: this project's quick tests"], minutes=20),
    # "app": dict(name="the real app", run=["python3 tests/app.py short --report $REPORT"], full=["python3 tests/app.py all --report $REPORT"],
    #             minutes=60, full_minutes=600),
    "workshop": dict(name="the workshop's own tests", run=["python3 -m unittest discover -s workshop -t ."], minutes=10),
}
ALWAYS = "quick"  # this one is run for every change
# Which other checks a changed file needs. The first pattern that fits its path decides (from the start of the path).
# A file that fits none needs everything, so what somebody forgets here is tested too much, not too little.
RULES = [
    (r"docs/|[^/]*\.md$|\.gitignore$", ()),
    (r"workshop/|work$", ("workshop",)),
    # (r"src/", ("app",)),
]
# Files and folders git ignores that the tests need all the same, such as "node_modules". Copied from the main folder.
CARRY = ()

# --- the board

PORT = 6420  # of its page. Give each project another one, below 32768: from there on the system hands them out to any program
STATES = ("To Do", "In Progress", "Waiting for the owner", "Done")
DONE_MEANS = (
    "Each point above was checked; the notes say how, and whether on the real thing or on a stand-in",
    "Docs that were true before this are true again",
)

# --- the release: only for something the owner uses on this machine. None: there is no such thing here

RELEASE = None
# RELEASE = dict(
#     build=["make dist"],                           # run once, before all checks; the checks must use what it made and not build again
#     files={"dist/app": "~/apps/my-project/app"},   # made file or folder -> where the owner has it
#     in_use="pgrep -x app",                         # ends with 0 while the owner is using it; None: that does not matter
# )
