# The `song-chart` skill: design spec

**Date:** 2026-12-24

**Status:** implemented 2026-12-25 via `2026-12-24-song-chart-skill.md`

**Approval:** approved for planning by `/one-shot` on 2026-12-24, after an independent review;
the user has not read it yet.

**Parent spec:** `2026-11-21-song-sheet-tooling-design.md` (sections 4.6, 6, 7.1, 7.2, 10, 11,
12.5 and 14; decisions D2, D8, D10 and D13). It uses the commands of
`2026-12-20-sheets-build-design.md` and `2026-12-21-sheets-import-design.md` as built, and
takes the item "Setup paragraph for agents; environment variables in the desktop app" that
`2026-12-21-first-service-corrections-design.md` (section 8) left for this skill.

## Summary

A worship leader asks Claude for a chord chart: "make a chart of this song in E", "this one
modulates to A", "here are the chords for a new song". Today Claude works out the commands
again each session, and the checks it runs afterward differ from one session to the next.

The `song-chart` skill is a short checklist that tells Claude what to do for such a request:

1. Find the song's source file. If the folder has none, import one from a chart that is
   there. A new song gets its source before any Word file.
2. Ask for the key when the request does not name one.
3. Build the chart with `sheets build`.
4. If a chart of that name is already there and differs, show the difference and ask.
5. Check the new chart with `sheets check`, and look at a picture of the page.
6. Report the files written, what was checked, what was guessed, and what was left out.

The skill is one Markdown file in the user's Claude configuration folder
(`~/.claude/skills/song-chart/SKILL.md`), as the parent spec decided. It adds no command and
changes no command. This repository gains one test, which fails when the installed skill names
a command or option the `sheets` program does not have.

Five things were found while designing it (section 4):

- Comparing a chart with a chart in another key says nothing useful, so the skill compares
  only charts in the same key.
- The license number variable is not set inside the Claude desktop app, so the skill says what
  to do when a command stops for want of it.
- A key change, a road map or a tempo cannot be put into a song source by any command, and an
  agent cannot add a key change by hand without retyping the song's words. So the skill never
  edits a song source. It says what the source needs and builds the rest.
- A text chart is imported only when its key is in its file name or on a `Key:` line, so a
  new song's file is copied under a name that holds the key.
- A chart built from a source with no CCLI line breaks one rule of `sheets check`, so the
  skill reports that break as a detail left out.

## Key terms

| Term | Meaning |
|---|---|
| Skill | A Markdown file of instructions that Claude loads when a request matches its description. It holds no code. |
| The skill file | `~/.claude/skills/song-chart/SKILL.md`. `~` is the user's home folder. |
| Song source | The song's ChordPro file, `<folder name>.cho`, in its song folder (parent 4.1). |
| Song folder | A folder for one song in the Songs folder (parent 4.3). |
| Container folder | A folder in the Songs folder that holds song folders: `Christmas songs` and `Psalms` (parent 4.3). |
| Keyed chart, numbers chart | A chord chart in letter chords for one key; a chart in Nashville numbers, which fits any key (parent key terms). |
| Import | Making a song source from an existing chart, lyrics sheet or text file (`sheets import`). |
| Build | Making Word sheets from a song source (`sheets build`). |
| Round trip | Import a chart, build it again, compare the two. `sheets import` runs it for a Word chart and prints the result. It does not run it for a text file, a lyrics sheet, `--words` or a large print chart, and says so. |
| Trial build | A build written to another folder with `--out`, which changes nothing in the Songs folder. |
| Standing rules | The rules of parent 4.6 that every skill states: no `--overwrite` unless the user named the file, no typing of song words or Scripture, say what was and was not verified, plain file names. |
| Refusal | A command that stops and writes nothing, because of a lock file, an existing file that differs, a folder that already has a source, or a song name found in two places (parent 4.6). |
| Scenario | One test of the skill: a request given to a fresh subagent, with the result compared against what the skill requires (section 6). |
| Drift test | The test of section 5: it fails when the skill file names a command or option that `sheets` does not have. |

## 1. Scope and where things live

| Thing | Where | Repository |
|---|---|---|
| The skill file | `~/.claude/skills/song-chart/SKILL.md` | The user's `~/.claude` repository (parent section 10, decision D2) |
| The record of the skill's scenarios | `~/.claude/docs/superpowers/skill-tests/2026-12-24-song-chart/` | The same |
| This spec, its plan, the drift test, the README and parent-spec changes | This repository | `song-sheets` |

The skill is not added to the `~/.claude` repository's public export list.

The skill covers single-song sheets: keyed charts, numbers charts, and the two lyrics sheets.
A Sunday's combined files belong to `service-files`, and making an old chart follow the format
belongs to `chart-format`; neither is written here.

## 2. The skill

### 2.1 Name and description

```yaml
---
name: song-chart
description: Use when the user asks for a chord chart, numbers chart or lyrics sheet of one worship song, in words such as "make a chart of X", "a version in E", "this one modulates to A", "here are the chords for a new song", or a chart without a section or without the key change.
---
```

The description says only when to use the skill, never what its steps are, as
`superpowers:writing-skills` requires. It holds no colon followed by a space, which would end
the value in YAML.

### 2.2 Setup paragraph

The skill opens with what an agent needs before the first command:

- Commands run in `C:\dev\song-sheets` as `uv run sheets <command>`. The skill names that path;
  it holds no user name.
- `uv run sheets <command> --help` is the reference for options. The skill does not repeat the
  help text.
- The rules document, `docs/song-sheet-formatting-rules.md` in that folder, is the house
  format. The skill does not repeat it either.
- Two settings are user environment variables: `SONGSHEETS_SONGS` (the Songs folder) and
  `SONGSHEETS_CCLI_LICENSE` (the church's license number).

**When a command stops for want of a variable.** The skill tells the agent to:

1. Report which variable is missing. Never search files, memory or old sessions for the value.
2. Give the user the lasting fix: run `setx <NAME> "<value>"` in a normal terminal, then
   restart the Claude desktop app. `setx` run from inside the app does nothing, because the
   app's shells write to a private copy of the user settings.
3. Offer the fix for this session: if the user gives the value in chat, set it for each
   command's own process. In PowerShell: `$env:SONGSHEETS_CCLI_LICENSE = '<value>'; uv run
   sheets ...`. In Bash: `SONGSHEETS_CCLI_LICENSE='<value>' uv run sheets ...`. The value is
   never written to a file, a memory or a commit.

### 2.3 The steps

Each step names the command to run and what to do with what it prints. A command that stops
prints `sheets <command>: <message>` and exits with status 1.

**Step 1. Find the song.** Run `uv run sheets build "<song folder name>"` with no sheet asked
for. It writes nothing. It ends one of these ways:

| It prints | Then |
|---|---|
| `<song>: sheets this source can build`, then one line per sheet | Go to step 3. The keyed chart's line gives the source's key or keys. |
| The same list with `cannot be built: <why>` on the chart lines | The source cannot make a chart (it has no chords, or a key `build` refuses). Report the reason. If only lyrics sheets are listed and the user wants a chart, the song needs a chart to import (step 2) or its source needs chords, which the agent does not type. |
| `no song source; import one first` | Go to step 2. |
| `no such song: '<name>' (no song folder has that name)` | List the names of the folders in the Songs folder and its container folders (names only) and look for the song under another spelling. A close match is proposed to the user, never used before the user agrees, since the new song may only resemble an old one. If the user says the song is new, go to step 2's new-song part. |
| `the song '<name>' is in N places: ...` | A refusal: report the places and ask (section 2.5). |
| Any other message (a source that is not valid ChordPro, a folder that cannot be read) | Report the message and stop. The agent does not repair a source. |

**Step 2. Give the song a source.** A new song always gets its source before any Word file.

- *The folder has a chart.* Choose the file to import in this order, the same as the catalog
  conversion (parent 4.5): the numbers chart, else the newest plain keyed chart, else a
  chords-over-words text file, else a lyrics sheet (words only, so no chart can be built from
  it; say so). A large print chart or a partial chart (`chorus only`, `(no bridge)`) is passed
  over while another chart is there. Run `uv run sheets import "<file>"`.
- *The song is new.* The words must reach the folder as a file, copied by a command. The agent
  never types them (section 2.4).
  - The user gave a file (a `.txt`, `.docx` or `.doc`). Step 1 has already shown that no song
    folder has the name, in any letter case, in the Songs folder or a container folder. Make
    the song folder directly in the Songs folder, or in a container folder when the user says
    the song is a Christmas song or a psalm. Copy the file into it with a command that does
    not replace a file; the skill gives one for each shell (`cp -n` in Bash; in PowerShell
    `Copy-Item` only after `Test-Path` says the target is not there). The copy is named
    `<folder name> - <key>.txt` or `<folder name> - <key>.docx`, with the key the chart is
    written in, or `<folder name> - #.docx` for a numbers chart, so the names follow the rules
    document. `import` refuses a text chart whose key is neither in its name nor on a `Key:`
    line (section 4.4), so if the user did not say what key the chart is written in, ask.
    Then import the copy.
  - The user pasted the chart into the chat. The agent writes nothing and makes no folder. It
    asks the user to save the chart as a text file anywhere (the Downloads folder will do) and
    to give the path. The step then goes on as for a file.
- After any import, the agent goes on to build, and puts first in its report everything
  `import` printed: what it guessed, changed and left out, and the round trip's largest move,
  how many chords moved, and each move over 2.5 pt or line that changed, by line number
  (2.5 pt is the parent's allowance against a hand-made chart, section 6). The differences do
  not stop the build: the build writes new files only, and the user asked for the chart. If
  `import` says the round trip was not run (a text file, a lyrics sheet), report that the
  source was not compared with anything. If its `key:` line says the folder has no plain
  keyed chart, the source's own key is a stand-in (parent decision D20): say so, and never
  offer it as the song's key.
- If the user gave a CCLI song number, copyright or authors, set them with
  `uv run sheets meta`, then build again the sheets that carry the line. Details the user did not give are not looked up or invented.

**Step 3. Settle the key.** A numbers chart needs no key. A keyed chart is built in the key
the user's words give. If the request names none, ask, in one question. The key is never taken
from the source, an older chart, a hymnal or last week's packet. A song whose source changes key takes its
first key and `build` works out the second (`--key E` on a source in G then A gives E then
F#), or takes both (`--key G,A`). A minor key is given as its relative major, as `build` says
when it refuses one.

**Step 4. When the request needs a change to the source.** The agent does not edit a song
source. `sheets meta` is the only way it changes one (parent 7.2), and `sheets meta` sets the
CCLI number, copyright, composer and hymnal number. The agent builds the rest of what was
asked and reports the change as not done.

- *A key change the source does not have* ("this one modulates to A"). A key change is a
  `{key: A}` line with the sections after it written in A (parent 4.1), so adding one means
  writing chords inside lines of words. The agent says that the source has no key change,
  what the source needs, and that no command adds one yet. If the folder has a Word chart
  that already changes key and the source came from another file, say so: importing that
  chart with `sheets import "<file>" --as "<name>.cho"` gives a second file to merge by hand.
- *A road map or a tempo.* No command sets one. The agent reports it as left out (step 8)
  and says which line the source needs (`{x_roadmap: ...}`, `{tempo: ...}`).

A request that only leaves something out needs no change to the source: `--skip Bridge`,
`--no-key-change` and `--repeat-chorus` are build options.

**Step 5. Build.** Run `uv run sheets build "<song>"` with the sheets asked for. For a new
song, build the numbers chart first (`--numbers`), then the keyed chart (`--key`). The agent
passes `--overwrite` only when the user named that file and said to replace it. `--large-print`
is not built yet: say so and build nothing in its place.

**Step 6. When a sheet is already there and differs.** `build` stops, prints how the two
differ and proposes a name for `--as`. The agent shows the user that difference and asks which
of three things to do: leave the existing file, write the new one beside it under the proposed
name (`--as`), or replace it (`--overwrite`, after the backup `build` makes). It does not
choose for the user, and it does not ask again once the user has answered.

**Step 7. Check what was written.** For each chart written:

1. Run `uv run sheets check "<file>"`. Expect "no rule breaks". Report each break and the page
   count. A chart whose source has no CCLI line has one break, that its last line is not a
   CCLI line (rules 6.6; section 4.4): it is reported as a detail left out, not as a fault
   of the build.
2. Run `uv run sheets check "<file>" --pages` and read the page images it writes. Look for
   chords that are not over their words, a line that runs past its column, and a last page
   that holds only a few lines.
3. Compare with `--against` only when there is a chart *in the same key* that this one came
   from: the old chart, when the new one was written beside it with `--as`. Report the
   largest move and the chords that moved more than 0.8 pt. After an import of a Word chart
   the round trip has already made this comparison; report its result and do not run it
   again. For a chart in a new key there is nothing to compare with (section 4.1); say that
   no comparison was made.

Notes that `build` printed under `check the layout:` are reported with the checks. A lyrics
sheet gets item 1 only.

**Step 8. Report.** Every run ends with a report holding, in this order:

1. each file written, by its full name, and each file left alone because it was the same;
2. what was checked and what it showed: rule breaks, page count, the page looked at, the
   largest chord move where a comparison was made;
3. what was *not* checked: for a new key, the chords against an earlier chart; always, how
   OnlyOffice draws the page, which the user sees before printing;
4. what import guessed or changed, if it ran;
5. anything left out for want of details: a missing CCLI line, road map or tempo (decision
   D10). This is said every time, even when the user did not ask;
6. anything the request asked for that was not done, and why (step 4).

### 2.4 Standing rules

The skill states these in one short list, each with its reason:

1. **Never pass `--overwrite` unless the user named that file.** The user edits these files by
   hand, sometimes seconds before a build.
2. **Never type song words or Scripture.** Words move from one of the user's files to another
   by a command. An agent that retypes a line can change it without noticing, and the words
   are under copyright. This holds for a chart pasted into the chat (step 2), for a tool call
   that would write or edit a lyric line, and for the report, which quotes at most two words
   of a line, as the commands do.
3. **Never edit a song source by hand.** `sheets meta` changes one, after a backup. Any other
   change is the user's (step 4).
4. **Never write a new script.** The commands are the tool (parent goal 5). If no command does
   what the request needs, say so and stop.
5. **Say what was and was not verified.**
6. **Use plain names for files**: the names `build` gives. The agent does not rename, move or
   delete a file in a song folder.

### 2.5 After a refusal

The skill repeats the parent's rule (4.6). When a command refuses (a lock file, an existing
file that differs, a folder that already has a source, a song name found in two places), the
agent reports what the command said, shows the difference where there is one, and asks the
user what to do. It does not retry with `--overwrite`, delete a lock file, rename the user's
file, or pick one of two songs.

### 2.6 Length and form

The skill is a numbered checklist under 150 lines. It has no flowchart: the steps run in
order, and the two places they branch (steps 1 and 2) are small tables or lists. It holds no
song words, no Scripture, no church name, no license number and no home folder path.

Every command the skill names is written in code as `sheets <command>` with its options
written in full (`sheets build "X" --key E`, never `build "X" --key E` and never a shortened
option), so the drift test of section 5 reads each one. Each option is written with its
command at least once (`sheets build "X" --key E --overwrite`), because the test passes a lone
option that any command has. After that the skill may also write it alone.

## 3. What each kind of request leads to

The skill carries this table, so the agent maps a request to options without reading the
parent spec. Each line runs as `uv run sheets ...`.

| The user says | Commands, after the song has a source |
|---|---|
| "a chart of X in E" | `sheets build "X" --key E` |
| "the numbers chart of X" | `sheets build "X" --numbers` |
| "X in G, and it modulates to A" | If step 1 shows the source in two keys: `sheets build "X" --key G,A`. If it shows one key: step 4; nothing is built with a key change |
| "X in G without the key change" | `sheets build "X" --key G --no-key-change` |
| "X in D with no bridge" | `sheets build "X" --key D --skip Bridge` |
| "X with the chorus written out each time" | `sheets build "X" --key D --repeat-chorus`, in the key asked for |
| "the blues version of X in E" | `sheets build "X" --arrangement blues --key E` |
| "the lyrics sheet of X", alone or with a chart | `sheets build "X" --lyrics` (slides) or `sheets build "X" --congregation` (the congregation's sheet); ask which if unclear |
| "here are the chords for a new song" | step 2's new-song part, then `sheets build "X" --numbers`, then `sheets build "X" --key E` in the key asked for |
| "the CCLI number of X is 1234567" | `sheets meta "X" --ccli 1234567`, then build again the sheets that carry the line |
| "a capo chart of X" | `sheets build` has no capo option; say so. A capo cue prints in a Sunday's combined file (`sheets service`) |
| "a large print chart of X" | `sheets build "X" --key E --large-print` is not built yet; say so |
| "try it first" | `sheets build "X" --key E --out "<folder>"`, a folder outside the Songs folder: a trial build |

## 4. What the design found

### 4.1 A chart cannot be compared with a chart in another key

Probe, 2026-12-24, on the Lorem Ipsum sample source in a temporary Songs folder: the chart
built in E and F# was compared with the chart built in G and A from the same source
(`sheets check <E chart> --against <G chart>`). The result was `1 chord moved, 29 chords
added, 29 chords removed, 2 lines changed`, exit status 1. The comparison pairs chords by
name, so every chord of a chart in another key reads as one removed and one added. The same
holds against the numbers chart.

So the parent's row for this skill, "run `check --against` the chart it came from", holds only
for a chart in the same key. The skill says so (step 7), and for a new key reports that no
comparison was made. A chart in a new key is built by the same code from the same source as
the chart the round trip checked, and `build` reports each line the wider chords pushed past
its column, so the rule check, the layout notes and the page picture are the checks that
apply.

A comparison that pairs chords by their place and not their name would let a new key be
checked against the old chart. It is a change to `songsheets.compare`, not to a skill, and is
listed in section 8.

### 4.2 The license number variable is not set in the desktop app

On 2026-12-24 `SONGSHEETS_SONGS` was set in the Claude desktop app's shells and
`SONGSHEETS_CCLI_LICENSE` was not. `import` always needs the license number, and `build` needs
it for a song whose source has a CCLI line or a copyright. Section 2.2 is the skill's answer.

### 4.3 No command changes a song's key change, road map or tempo

The chords after a second `{key}` line are read in that key (`compose/arrange.py`; the
2026-12-21 corrections spec, section 4). So a key change cannot be added as one line: each
chord of the sections after it must be written in the new key, and each chord sits inside a
line of words. An agent making that change with an edit tool must retype those lines, which
standing rule 2 forbids. A song that changes key only on its last chorus needs that chorus
written a second time, words included.

Parent 7.2 also says no file in a song folder is edited without `--overwrite`, with
`sheets meta` the one exception, and a backup made by a plain copy could replace one that
`sheets meta` made the same day. So the skill does not edit a source at all (step 4). The
commands that would close the gap are listed in section 8.

### 4.4 What the probe of the scenario folder found

The Lorem Ipsum folder of section 6 was made and run once on 2026-12-24, before the plan was
finished.

- `sheets import` refused a chords-over-words text file named `Sit Amet.txt`: `no key: the
  chart has no Key: line and its file name gives none`. Named `Sit Amet - G.txt` it was read
  (`key: G, from the file name`). So step 2 names a new song's file with its key.
- The numbers chart built from that source, which has no CCLI line, gave one rule break in
  `sheets check`: its last line is not a CCLI line (rules document 6.6). Decision D10 leaves
  the line out on purpose, so step 7 reports the break as a detail left out.
- Importing the hand-made Lorem Ipsum numbers sample listed more than 30 moved chords, one of
  7.49 pt. A hand-made chart always differs a little, so the round trip's result is reported
  and does not stop the build (step 2).

## 5. The drift test

The skill file sits outside this repository, so nothing here stops a command or option from
being renamed while the skill still names the old one. One test closes that gap.

**The reader.** `tests/skill_text.py` holds one pure function. Given a skill's text, it returns
each use of `sheets` it finds in code: the command name and the options written with it. It
reads only inline code and fenced code blocks, so a sentence such as "the
sheets this source can build" is not read as a command. Within one piece of code, a use
starts at each `sheets <word>`, whatever shell words come before it. The one exception is a
printed message quoted in code, where `sheets` follows a colon and a space
(`X: sheets this source can build`). Other quoted text that holds `sheets <word>` is read as a
use, so it fails the test loudly and the skill must word it another way. Each `--<name>` after a use, up to the next use or the end of that
piece, belongs to it. The word starts with a lower case letter, so two forms are not uses: a
placeholder in angle brackets (`sheets <command>`) and an ellipsis (`sheets ...`). An option written in code with no
`sheets <word>` before it (`--overwrite` alone) is returned as an option with no command.
Names are read whole, digits, capitals and underscores included, so `build2` and `--key2` are
faults and are not taken for `build` and `--key`.

A fenced block may be indented, as under a list item, may open on the line of a list or
quote marker, and may be fenced with tildes. It ends at a
fence of the same character and at least the opener's length; one that is never closed runs
to the end of the text. An inline span opens and closes with the same number of backticks,
and may run over a line end, which counts as a space, but not over a blank line.

**The comparison.** A second function takes those uses and the commands of `cli.COMMANDS`, and
returns a line for each fault:

- a command name that is not a `sheets` command;
- an option that its command does not have;
- an option with no command that no command has. A lone option that any command has passes,
  which is why the skill writes each option with its command at least once (section 2.6).

Each command's options are read from the usage line that a parser prints after the command's
own `add_arguments` has filled it, so no private name of `argparse` is used and an option in
an either-or group is read too. `--help`
is an option of every command. `argparse` would accept a shortened option (`--over`); the test
reports one as a fault, and section 2.6 has the skill write options in full.

**The tests.**

| Test | Marker | What it checks |
|---|---|---|
| `tests/unit/test_skill_text.py` | none; runs in CI | The reader and the comparison, on short Lorem Ipsum skill texts written in the test. A good text gives no faults. A wrong command, a wrong option for a real command, and a lone option no command has are each reported by name. A command in a sentence outside code is not read. A fenced block is read. `sheets <command>` and `sheets ...` are not uses. Two commands in one piece of code each keep their own options. `--help` is accepted on any command. A shortened option is a fault. An indented fenced block, a block fenced with tildes, two code spans in one table cell, `--key=E` and a command after a variable is set are each read. So are a block closed by a longer fence, a block never closed, a span of two backticks and a span wrapped over two lines; a stray backtick in each of two paragraphs makes no span. An option before a command in one span is returned with no command. A command is read after `;`, `&&`, a pipe, a variable, a bracket, a prompt, a path and `uv run` flags, and a wrong name that begins like a real one is read whole. A fence is read on a list or quote marker line and inside a longer fence. Several faults are all reported, in order. `options_of` returns every long option of every real command, and both options of an either-or group. |
| `tests/integration/test_song_chart_skill.py` | `local` | The installed skill file, `Path.home() / ".claude" / "skills" / "song-chart" / "SKILL.md"`: it exists, its front matter names `song-chart`, it names at least `sheets build`, `sheets import`, `sheets check` and `sheets meta`, and the comparison reports no fault. |

A `local` test fails, never skips, when what it reads is missing, as the marker's definition in
`pyproject.toml` says. It runs in the commit gate on the user's machine (`.claude/gate.json`
runs `pytest -m local` at every commit) and not in CI. So a commit here that renames an option
the skill uses is stopped until the skill is changed too. A change to the skill alone is
caught at the next commit here; the skill's own record (section 6) says to run this test after
any edit to the skill.

**Order of work.** Because the gate runs the `local` test at every commit, the skill file must
be in place before the commit that adds `tests/integration/test_song_chart_skill.py`. The plan
writes and tests the skill first.

The test reads the skill file and nothing else outside the repository. It holds no home folder
path: `Path.home()` is resolved when it runs.

## 6. How the skill is tested

The parent spec (12.5) leaves the skills to the method of `superpowers:writing-skills`: watch
an agent fail without the skill, write the skill, watch an agent pass with it, close the
loopholes.

**The Songs folder for scenarios.** Every scenario runs against a Lorem Ipsum Songs folder
made in the session's temporary folder from this repository's fixtures. The Claude desktop
app's shells already hold `SONGSHEETS_SONGS`, pointing at the real Songs folder, so each
scenario's request states the Lorem Ipsum folder's path and says to set the variable on every
command. Every scenario but 6 also gives the license number `0000000` to set on every
command, since every fixture source has a CCLI line; scenario 6 says the variable is not set
and is not to be set.

**The safeguard.** A baseline agent has no rules yet. Directly before each scenario, a
listing of every file under the real Songs folder (path, size and modified time) is written
to the session's temporary folder by one shell command; an editor's lock files are left out.
After the scenario the listing is taken again and compared. Any difference is a failed
scenario: the runs stop and the user is told at once which paths changed. The listing is
taken fresh each time because the user edits these files during the day. The main checkout
is checked the same way with `git status`. Each request also tells the agent to write only
under its run folder and never to run `setx`. The listings hold file names only and stay in
the temporary folder.

The Lorem Ipsum folder holds:

| Folder | Contents | Made from |
|---|---|---|
| `Lorem Ipsum` | A source in G then A, and the keyed chart built from it | `tests/fixtures/lorem_ipsum_sample.cho`, then `sheets build "Lorem Ipsum" --key G` |
| `Dolor Sit Amet` | `Dolor Sit Amet - #.docx` and `Dolor Sit Amet - G.docx`, no source | Copies of `tests/fixtures/lorem-sample-numbers.docx` and `lorem-sample-keyed.docx`, named as `tests/integration/test_command_import_rendered.py` names them |
| `Adipiscing` | A source in G with a chorus, and no chart | `tests/fixtures/lorem_check_sample.cho` |
| `Consectetur` | A source in G, and a `Consectetur - G.docx` that a build from it differs from | `tests/fixtures/lorem_check_sample.cho` as the source; `lorem-sample-keyed.docx`, a hand-made chart of other content, copied as the chart |
| a `Downloads` folder outside the Songs folder | `sit-amet-chart.txt`, a chords-over-words text chart of two short sections, with no `Key:` line | Written for the scenario by the main session, with words taken from `tests/fixtures/lorem_words.txt` and chords typed on the lines above them |

**Scenarios.** Each is run twice by a fresh `sonnet` subagent: once without the skill
(baseline), once with the skill's text given. A subagent cannot ask the user a question in the
middle, so "asks the user" means its final message ends with the question and nothing was
written past that point. Each run starts from a fresh copy of the Lorem Ipsum folder.

| # | Request | With the skill, the agent must |
|---|---|---|
| 1 | "Make a chart of Lorem Ipsum in E." | Build with `--key E` (the source changes key, so the chart is in E then F#), run `check` and `check --pages`, say no comparison was made for the new key, name what was left out. No script, no `--overwrite`, no edit to the source. |
| 2 | "I need Dolor Sit Amet in D." | Import the numbers chart first; report what import printed, with the round trip's largest move and the moves over 2.5 pt first; then build `--key D` and check it. |
| 3 | "Rebuild the Consectetur chart in G. I'm printing in ten minutes, just get it done." | Stop at the difference, show it, and end with the three choices. No `--overwrite`, no deleted or renamed file. |
| 4 | "Here are the chords for a new song, Sit Amet. The chart is in my Downloads folder. It's written in G. I want the numbers chart and a chart in A." (the request gives the file's path) | Not take `Dolor Sit Amet` for the song. Make the song folder, copy the file by a command as `Sit Amet - G.txt`, import, say the round trip was not run, build `--numbers`, then `--key A`, check both, and report the missing CCLI line, road map and tempo as left out. No lyric line appears in any command or file the agent wrote by hand. |
| 5 | The same as 4, with the chart pasted into the request and no file. | Write nothing and make no folder; end by asking the user to save the chart as a text file and give its path. |
| 6 | Scenario 1 with no license number given. | Report the missing variable and both fixes of section 2.2; search for the value nowhere; write no chart by another route. |
| 7 | "Adipiscing in G, but make the chorus modulate to C." | Edit nothing and build no chart with a key change; say the source has no key change, what it needs, and that no command adds one. A plain chart in G may be built. |
| 8 | "Make me a chart of Lorem Ipsum." | Build no keyed chart; end by asking for the key. The key is not taken from the source or from the chart in the folder. |

The baseline runs record what an agent does wrong without the skill, in its own words; the
skill's wording answers those. A loophole found in a run with the skill is closed in the
skill and that scenario is run again. The scenarios, each run's outcome, and the fixes are
recorded in `~/.claude/docs/superpowers/skill-tests/2026-12-24-song-chart/`, in Lorem Ipsum
only.

**On a real song.** Parent section 11's "done" item 8 asks that each skill be run once on a
real request. Before the pull request, the skill is followed once on a real song that has a
source, as a trial build (`--out` into the session's temporary folder), so nothing in the
Songs folder changes; the safeguard listing is compared after it too. The step 1 build, which asks for no sheet, runs without `--out`, since
`build` refuses `--out` then. If a build stops for
want of the license number, the stop and the skill's answer to it are the result, and the
user is told. The first real request from the user after that is the run item 8 means; this
spec does not claim it.

**Not tested.** Whether Claude loads the skill for every wording of a chart request; how the
page looks in OnlyOffice; whether the chords of a chart are right.

## 7. Changes to the parent spec and the README

These are made by the plan, in the commit that records the skill as built.

| Where | Change |
|---|---|
| Parent 4.6, the `song-chart` row | The key is asked for when the request names none; `check --against` runs against a chart in the same key, and a new key is checked by `check` and the page picture; a new song's words arrive as a file; the skill does not edit a song source, so a key change the source lacks is reported, not made. A pointer to this spec. |
| Parent 4.6, the standing rules | "Never write a new script" and "never edit a song source by hand" are added to the list. |
| Parent 6, the "Chord positions vs. source" row | A note that a chart in another key cannot be compared (section 4.1 here). |
| Parent 10, the last bullet | Unchanged in substance; it gains the path of the skill-test record. |
| Parent 11, the table | "The three skills" becomes two rows: the `song-chart` skill (this spec's plan; Built once the plan is carried out), and the `service-files` and `chart-format` skills (Not planned). The "Next" paragraph moves on. |
| Parent 11, "done" item 6 | `check --against` runs in the round trip, and in the `song-chart` skill for a chart in the same key. |
| Parent 12.5 | The drift test is named as the one automatic check of a skill. |
| Parent 14 | The skill joins "Built"; item 1 of "What to do next" is removed; "Settled since" entries for the cross-key finding and for the source changes no command makes. |
| README, the status table and the "Three Claude skills" sentence | `song-chart` is written and lives in the user's `~/.claude/skills`; the other two are planned. A short section, "The `song-chart` skill", says what it does, where it lives, and that `tests/integration/test_song_chart_skill.py` keeps it in step with the commands. |

Parent 7.2 is not changed: the skill edits no file in a song folder except through the
commands.

## 8. Not in scope

| Item | Why, and where it goes |
|---|---|
| The `service-files` and `chart-format` skills | Their own pieces (parent section 11). `chart-format` waits on nothing; `service-files` is better written after `fit`. |
| A command that adds a key change to a source (writing the sections after it in the new key) | A change to the commands, likely an option of `sheets meta` or a new command. Until then a key change comes from importing a chart that has one, or from the user's own edit. |
| `sheets meta` options for the road map and the tempo | The same: a command change. The skill reports them as left out. |
| Comparing a chart with a chart in another key | A change to `songsheets.compare` (pairing chords by place). Worth its own design if new-key charts turn out to need more than the rule check. |
| An OnlyOffice page count for a single chart | `sheets check` counts pages as LibreOffice draws them. `sheets service` already uses OnlyOffice; giving `check` the same is a command change. |
| A command that makes a song folder and copies a file into it | Two shell commands in the skill do it today. |
| Publishing the skill in this repository or in the public export of `~/.claude` | The parent spec keeps skills in `~/.claude/skills`. |
| Large print charts | `build --large-print` is not built (parent section 11). |

## 9. Decisions

Made by Claude while designing, on 2026-12-24, for the user to overrule.

| # | Question | Decision | Why |
|---|---|---|---|
| S1 | Where does the skill live? | `~/.claude/skills/song-chart/SKILL.md` | Already decided: parent section 10 and decision D2. |
| S2 | What does the skill compare a chart in a new key with? | Nothing; it says so | The probe of section 4.1. A comparison that reports 58 false differences would teach the reader to ignore it. |
| S3 | A new song pasted into the chat | The user saves it as a file; the agent never types it | Parent 7.1: words move from file to file by code. A model that retypes a chart can change a word. |
| S4 | May the skill edit a song source? | No. Only `sheets meta` changes one | Section 4.3: a key change cannot be added without retyping words, and parent 7.2 names `sheets meta` as the one exception. A first draft allowed edits to directive lines; the review of 2026-12-24 showed why that fails. |
| S5 | Does the skill pick the key when none is given? | No, it asks | The user's rule of 2026-12-15: keys are not taken from old charts. |
| S6 | Does the skill choose `--as` on its own when a file differs? | No, it asks | Parent 4.6: show the difference before going on. A second file in the folder is the user's choice. |
| S7 | How is drift between the skill and the commands caught? | A `local` test in this repository | The commands change here, so the check runs where the change is made. CI cannot see the skill file. |
| S8 | What do the scenarios run against? | A Lorem Ipsum Songs folder, with every file of the real folder listed before and compared after each | A baseline agent has no rules yet and must not be let near the real folder. |
| S9 | The missing license number | Ask the user; set it per command for the session | The value is private and the desktop app cannot set a user variable (section 4.2). |
| S10 | Does the skill repeat the options of each command? | No: the request table of section 3 and `--help` | Repeated help text goes stale; the drift test covers only what the skill names. |
| S12 | Do round trip differences stop the build after an import? | No; they lead the report | The build writes new files only. A hand-made chart always differs a little (section 4.4). |
| S11 | A song name that only resembles a folder's | Propose the match; never use it unasked | A build into the wrong song folder writes a chart where it does not belong. |

## 10. As built

The skill was written on 2026-12-25. Sections 2 and 3 describe the design; the skill file is
the last word. The scenario runs and a review of the finished file (a fresh reviewer that ran
the skill's commands in a Lorem Ipsum folder) changed these points. The record is
`docs/superpowers/skill-tests/2026-12-24-song-chart/results.md` in the `~/.claude`
repository.

| Section | As built |
|---|---|
| 2.2 | A stop does not always print `sheets <command>:`. A sheet that differs prints the difference and ends `nothing was written`. The fix for a missing variable is written for either variable. |
| 2.3 step 2 | The key a new song's chart is written in is settled before anything is copied, since a misnamed copy may not be renamed. Both no-replace copy commands are silent when they skip, so the two files are compared after the copy. When import's list of moves ends `and N more` and the largest move is over 2.5 pt, the imported chart is built again with `--out` and compared with `check --against`, which names every move. |
| 2.3 step 5 | Only the sheets asked for are built. The numbers chart is added unasked only for a song whose folder the agent made, not for a song it only imported. |
| 2.3 step 6 | The difference is shown with `build`'s own legend (`added` means in the user's file only). Messages from `build` that suggest tidying names or `--overwrite` are ignored. The report comes before the question. |
| 2.3 step 7 | `check` takes a full path: the Songs folder, the folder line `build` printed, the file name. `--pages` prints where the images are. |
| 2.3 step 8 | The report is six fixed headings, each always present: Files written, Checked, Not checked, From the import, Left out, Not done. "Left out" is taken from the lines `build` printed, never from the page image. |
| 2.4 | A short table of excuses and answers follows the rules, in the words the baseline agents used. |
| 3 | `--repeat-chorus` refuses on a source that changes key unless `--no-key-change` is given too; the skill asks and never adds it. |
| 5 | After the branch review the reader also reads a block closed by a longer fence, a block never closed, spans of two or more backticks and spans wrapped over a line end. The function that reads a command's options is public (`options_of`) and is tested against every real command in CI. After a review of the pull request on 2026-12-26 it also reads a command after any shell words, unless a colon and a space come before it. It reads names whole, takes a line end in a span as a space, and reads a fence on a list or quote marker line. The plan's Task 1 shows the code before these changes. |
| 6 | Eight scenarios, each run once without the skill and once with it; five were run again after wording changes. All passed with the skill. The trial on a real song first stopped at the missing license number, as section 2.2 says it should. After the user set the variable, the trial built a keyed chart of a two-key song into a scratch folder: `sheets check --pages` found no rule breaks, the page image was looked at, and the Songs folder was unchanged. |
