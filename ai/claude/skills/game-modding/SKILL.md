---
name: game-modding
description: How to mod a single-player game and let robots test it in the real game - own copy and backups, looking inside (Unity/Mono, decompiling), BepInEx/Harmony hooks that never hurt the game, an event stream with a recorder and a pretend game, and robots that play on a hidden screen. Use when asked to mod a game, read events or state out of one, find out how a game works inside, or test a mod automatically. A method with the lessons learned, not code.
---

# Mod a game, and let robots test it

Written from a real project, for the next one. The best part is Unity with Mono; what holds for any game is marked **(any game)**, and most of
it does. How to build the robots is in [robots.md](robots.md): read it when you get there. The repo around it, with board, gate and
release, comes from the `local-workshop` skill.

The idea in five steps:

1. Read the game's code and data without starting it: what exists, and what it is called.
2. Put a small listener in the game that reports what happens, as it happens.
3. Give a robot its own copy, on a screen nobody sees, with its own saves.
4. Let it play by what the listener and a second helper tell it, not by pictures.
5. Compare what the robot did with what was reported. A difference is a bug, in one or the other.

Step 5 makes it quick: a fix is tried in the real game within minutes, with nobody at the keyboard. So build the robot early, right after the
first listener works, not at the end.

## Limits (any game)

- Only games the owner has bought, and only single-player. Nothing that touches other players, ranks or anti-cheat, nothing
  that gets around copy protection or a purchase.
- The game's code, assets and text never go into git, nor decompiled code or recordings with dialogue in them. Names, counts and own notes
  may. Put the ignore rules in before the first look inside.
- Other people's mods have licences. From one under the GPL take facts (what an object is called), no code, unless ours is under it too.
- Mods stay on this machine until the owner says otherwise. Before sharing one: is any of the game in it, and does its maker allow mods?
- Never print the store client's tokens; search its config files narrowly.
- Leave saves, purchases and unlocks of the owner's copy alone. What a robot's copy may do with its own is for the owner to say, once.

## An own copy first (any game)

- Back up the game's folder and the saves, with a checksum for every file, and compare after copying.
- Mod a **second copy** outside the store's folder. The store's updates and our changes then never meet, and its Play button still starts the
  game as it was. On btrfs or xfs `cp -a --reflink=auto` costs no space.
- Write down what is in the folder before the first file of ours goes in, so that "remove" can prove that all is as before. "Off", "on", "remove"
  and "check" are worth an hour on the first day.
- Find out where saves live before testing anything. Two copies may share one save folder, and the store's cloud may only look when it starts the
  game itself. Keep a dated copy of the saves at every start.
- Only fully tested versions go into the owner's copy, with the game closed, and with a way back.

## Looking inside

- `file` and a look in the data folder tell the engine. Unity with `*_Data/Managed/*.dll` (Mono) is easy: the ILSpy command line gives nearly
  the original source of `Assembly-CSharp.dll`. With `il2cpp` names still come out, but code hardly does. Unreal and own engines are another craft.
- Decompile into an ignored folder or scratch, never into the repo.
- **Code says what can happen, the scene files say what does.** Read both: objects, their paths, scripts and first values.
  From that comes a catalogue of everything there is, before anybody has played it.
- Look for an engine within the game: a quest, dialogue or event system in the class names. One hook there beats a hundred elsewhere, and if it is
  a known library it even has documentation.
- Write every fact down as *seen* (happened in the running game) or *read* (is in the files). They differ more often than one thinks.
- Names are not unique and sometimes misspelled. Build keys from the full path plus a number, and keep them stable: other things will hang on them.

## A mod that never hurts the game

**(any game)** A mod is a guest. When it fails, the game goes on as if it were not there.

- With BepInEx a mod is one DLL, and Harmony lets it stand beside a function of the game. Fetch the loader at a fixed version, checked by checksum.
- **It never throws into the game.** All our code that the game calls goes through one guard: catch, report once, and switch the hook off after
  a few failures.
- **It never makes the game wait.** Sending and writing happen on a thread of their own, with a queue that drops the oldest instead of
  blocking. Measure the time the mod takes in each frame, and report it. The game clearing up its memory in the middle of our code looks like
  our fault; keep the two figures apart.
- **Small mods, kept apart.** One that only listens and changes nothing. Whatever changes the game is another one, with its own switch. Then a
  fault is quickly found, and the listener stays trustworthy.
- **Everything has a switch, a time limit and a way out.** Change what is in memory, not what is saved. If the mod holds something still (a door, a
  shopkeeper, the controls), it lets go by itself after a while, also when its own code fails.
- **What was begun gets its end**, whatever happens: the scene changes, the player quits, our code fails. Go through one place that opens and
  closes, and test the interrupted cases on purpose.
- Three ways to notice something, best first: a function that is called when it happens; a value compared every frame; a list of live objects
  that is checked for ones that are gone, because much in Unity stops without telling anyone.
- A test that every game function and private field the mod uses exists in the installed game. It finds an update in seconds.
- Take time from the game's clock (`Time.time`), or from one place of your own. Never `DateTime` or `Stopwatch` for something in the game:
  robots will play it faster (see robots.md).

## A stream, a recorder, a pretend game (any game)

- The mod sends one JSON object per line to a recorder on `127.0.0.1`: a version, a running number, real time, the game's time, a name, a
  key, data. A gap in the numbers shows what got lost.
- The first line says who is talking and which hooks work. After every new connection the whole state follows, so anybody can join in the middle.
- The recorder keeps every run in a file and shows it live on a page. Those files are the best test data there is.
- **A hung or killed game says nothing.** Send a sign of life every second, from the game's own loop and not only from the sending thread, and let
  the recorder say "lost" when it stays away. Loading can stop a game for seconds; do not call that lost.
- Let it be a protocol that ignores what it does not know, with a version number, described in one document.
- **Build a pretend game**: a small program that sends made-up runs, also with a crash, a hang and a reconnect in them. Page and listeners are
  then built without the game. Always say what was tried only on it.
- First version: areas, conversations, choices, buttons. Play two minutes, read the recording, then add.

## What the owner must not be told

They may want to play the game themselves. Ask how far they are, and write it down with the date.

- What they have not met has a number everywhere they look: board, titles of threads and branches, commit messages, file names, reports, the
  live page, the output of commands. "Area 5", "12 kinds of weather", never what they are.
- One file, marked SPOILERS, says which number is what. Other documents that need names carry the mark in their first line.
- People forget, so let a program look: the board refuses a text with a name from that list, and commands replace it in what they print. Short
  names need whole-word matching, or they are found inside ordinary words.
- Reports of failed tests have two parts: which check failed, in neutral words, and the evidence, marked.

## When something looks wrong

1. Was the mod loaded? The loader's log lists it, and the first line of the stream lists the hooks with their errors.
2. Did it trip? Look for reported errors, gaps in the numbers and dropped events.
3. Does the game complain by itself? Compare with a run **without** the mod before blaming the mod. Games have faults of their own; write those down.
4. An event is missing: do the thing once, read those seconds, then find in the code who does it and whether it goes through a function we listen to.
5. "The game is stuck" is mostly a long pause or a click nobody knew about. Look at what it waits for.
6. "The button does not work" is mostly us: something lies over it, its middle is elsewhere, the mouse is not where we think. Let the game say
   what it sees before calling it a bug.

## Traps in Unity and Mono

- A patch on a very small function may never run: old Mono copies such a function into its callers, and nothing says so. Patch the caller. For a
  coroutine patch `MoveNext` of its iterator.
- `OnTriggerExit` and `OnCollisionExit` do not come when one of the two objects is switched off. Something reported as on then stays on for ever.
- What matters at the very end is often switched off in the same frame. Look at the value once more when its object goes.
- A title screen holds stand-in values (money, day, place). Do not report them as state.
- A conversation is not over when its text is, and several scripted events can run at once. One that is switched off has no end event.
- Stopping an animation is not all: a script may move the same object by itself, and it jumps when it is let go.
- An object's own point may be above its head or in its feet. Aim at the middle of what can be clicked.
- A counter that moves is no proof that the player moved it.
- Who switches something on? Look at every pointer in the scene files, also invisible buttons, not only at the scripted events.
