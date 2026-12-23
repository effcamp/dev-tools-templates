# Robots that play the real game

For Linux, a Windows game through Proton, and Unity with a helper mod. The method holds for any game that can be started twice; the
commands may have changed since, so try each by hand once.

## The parts

| Part | Job |
|---|---|
| a copy of the game and of its Proton folder, for each robot | nothing it does can reach the owner's game or saves |
| a hidden screen | the game believes in a display; nobody sees it |
| keys and mouse for that screen only | real input, as from a person |
| a helper mod | the robot's eyes: where am I, what is in reach, which buttons can be clicked and where |
| a player | walks, clicks, talks; plays on from any save |
| a judge | compares what the mods reported with what the helper saw |
| a suite | shares the work out over all free robots, writes one report |

## Starting it without anybody noticing

**Without the store's launcher.** A game that needs nothing from it can be started with Proton directly; if it does need it, start it through the
launcher and leave it at that. Never get around a protection.

```bash
STEAM_COMPAT_DATA_PATH="<proton folder>" STEAM_COMPAT_CLIENT_INSTALL_PATH="<steam folder>" WINEDLLOVERRIDES="winhttp=n,b" \
  "<runtime>/_v2-entry-point" --verb=waitforexitandrun -- "<proton>/proton" waitforexitandrun "<copy>/game.exe"
```

`STEAM_COMPAT_DATA_PATH` decides where the saves are, so each robot gets its own. The DLL override lets BepInEx in. The runtime is the one
that version of Proton asks for.

**A hidden screen:** `gamescope --backend headless -W 1280 -H 720 -w 1280 -h 720 -r 60 -- <command>`. Its log names the X display it made.
Unset `WAYLAND_DISPLAY` for the game. Pictures: `gamescopectl screenshot <file>` with `GAMESCOPE_WAYLAND_DISPLAY` set.

**Input that can't reach the real desktop:** send keys and mouse with XTEST to that display only, and let the code refuse `:0`, an empty name and
whatever `DISPLAY` is. No tool that types "wherever the focus is".

**No sound:** `PULSE_SERVER=unix:/nonexistent`, and the helper turns the volume to zero.

**Old Unity games show a settings window first.** On a hidden screen that waits for ever: press Return.

**The helper** listens on a port of its own on `127.0.0.1` and refuses to run in any folder that is not a robot's, so it can't end up with the
owner. It answers questions and may do a few things a person can't: go to an area at once, set the clock, give an item. Keep those for getting to
the starting point; what is tested is done with real input.

## Several at once

- **A claim is a lock, not a note.** One lock file for each robot, held (`flock`) by the program that plays. When it dies, however it dies, the
  robot is free. Beside it stands who has it and what for. By hand it is given back after a while without a command.
- Each robot has its own game, Proton folder, saves, log, recordings and ports. Take ports below 32768: from there on the system lends them to
  any program, and one day a robot does not start.
- Find a robot's processes by something only they have (an environment variable, the full path), and clear up what a killed one left behind
  before starting. `pkill -f <word>` also hits the shell that runs it, and other robots.
- **The owner comes first.** When they start their game the robots stop within seconds and go on afterwards. A setting says "here" or "away".
- Limits that hold: put all robots into one systemd slice with `CPUQuota` and a low `CPUWeight` (`systemd-run --user --scope --slice=…`).
  `nice` alone may not do it, since desktop systems raise the rank of games. For the graphics card let each robot look how busy it is and make fewer
  pictures: down quickly, up slowly. Start no robot when too little memory would stay free.
- Measure how many are worth it: rounds in an hour with 1, 2, 4, 6. After some number one more brings nothing.
- Build the mods once into a folder for the round, so that later changes in the repo do not reach a running test.

## Faster than the clock

Two different things:

- **Longer steps** (`Time.timeScale = 4`): quick to do, but the game sees something it never sees with a person. Things pass through each other.
- **The same steps, sooner** (`Time.captureFramerate = 60`, no vsync): every picture moves the game on by exactly 1/60 s, and they come as fast as the
  machine can. This is the one to test with. Turn off shadows and effects, which changes no step.

What then goes wrong:

- Everything that asks the real clock: waits in our mods become many times too long. All mods ask one clock, and the helper gives them the game's.
- The robot's own waiting. It counts in the game's time too, never with `sleep`.
- Menus that slide and walking that swings: the click lands on the next button. Menus and walking at normal speed.
- Timeouts, "is it hanging?" and everything else that watches from outside.

Play some rounds at normal speed, with the settings the owner has, before a release. Only there one sees what drags: a silence of half a minute is
nothing for a robot and a fault for a person.

## Playing

- Every test starts from the same saves in a game started anew. Keep numbered saves from all through the game: any moment can then be played
  again, and both answers to a question tried.
- Go by what the game says it waits for. As long as the player can't walk: listen, click, answer. Then go to whatever is new, and when all is used up
  let time pass.
- Being curious has to be told to it: the first answer in a list is often "never mind".
- A place made up for a test has to be looked at again after half a second. The player may have fallen through the floor.
- Leaving a conversation by jumping elsewhere leaves things behind. Go through the title screen.
- Nothing new for some minutes: back to an earlier save, another way.
- **Chance has a seed**, and the report names it. Random moments find most of the faults, and the seed brings the same moment again.

## Judging

**By signals, not pictures.** Compare things that know nothing of each other: what the mods reported, what the helper saw in the game (positions, what is
lit, what is dark, is the text in front), and what the logs say. It is exact, quick, says when something went wrong, and does not depend on light
or size. A picture is for a person who wants to see why the robot is stuck in a menu.

- **It must know what has to happen**, not only what must not. A check that only looks for faults passes a round in which nothing happened.
- Every start has its end, nothing is lost in the stream, no errors in any log, the player can walk afterwards, a save can be made and opens as
  it was, and the game can be played on from there.
- Limits come from measuring many good rounds. If something harmless trips one (a rope that still swings), change the limit for that thing only,
  and write down the figure it comes from.
- Compare with the same round with the mod switched off: that is what the game itself does.

**Whose fault is it?** Keep these apart from the first day, in the code and in the report:

- *The robot's*: it did not get to the starting point, its own program failed, no robot was free. One second try, and the report says so.
- *The mod's or the game's*: a crash, a hang, a wrong signal. A failure at once, never a second try: a fault in one of twenty rounds is a fault.
- A hang: when the signs of life have stopped, the game hangs. If they go on, the robot does.

Many of the first "bugs" are the robot's own. Look at the evidence before changing the mod.

## Rounds

- `smoke`: every part once, in minutes. The gate runs it for each change to a mod or a robot.
- `full`: every part in every outcome. Before a release.
- The suite ends with 0 only when everything asked for really happened, and tells "failed" (1) from "could not be played" (3). It writes a report as
  JSON: what was expected, passed, failed, played twice and not played, the seed, the commit, checksums of the mods.
- For each failure, in the report itself: which check, the signals of some seconds around the moment, what was running, the logs of that time.
  Whoever repairs it should need no other file. Keep the recordings of the last rounds.

**A fix has a before and an after.** Play the case that fails, with its seed, on the old version and see it fail. Then on the new one, often
enough: a fault seen in one of ten rounds needs dozens of good ones. Four good rounds by luck have fooled us. If it can't be made to fail,
say that.

**Say what was tried on what**: the pretend game, a robot at high speed, a robot at normal speed, a person. A robot is not a person, and only the
last one says whether it is any good.
