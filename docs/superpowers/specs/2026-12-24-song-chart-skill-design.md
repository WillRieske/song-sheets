# The `song-chart` skill: design spec

**Date:** 2026-12-24

**Status:** design; not yet planned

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

Two things were found while designing it (section 4): comparing a chart with a chart in
another key says nothing useful, so the skill compares only charts in the same key; and the
license number variable is not set inside the Claude desktop app, so the skill says what to do
when a command stops for want of it.

## Key terms

| Term | Meaning |
|---|---|
| Skill | A Markdown file of instructions that Claude loads when a request matches its description. It holds no code. |
| The skill file | `~/.claude/skills/song-chart/SKILL.md`. `~` is the user's home folder. |
| Song source | The song's ChordPro file, `<folder name>.cho`, in its song folder (parent 4.1). |
| Song folder | A folder for one song in the Songs folder (parent 4.3). |
| Keyed chart, numbers chart | A chord chart in letter chords for one key; a chart in Nashville numbers, which fits any key (parent key terms). |
| Import | Making a song source from an existing chart, lyrics sheet or text file (`sheets import`). |
| Build | Making Word sheets from a song source (`sheets build`). |
| Round trip | Import a chart, build it again, compare the two. `sheets import` runs it and prints the result. |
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

The skill covers single-song sheets: keyed charts, numbers charts, and the two lyrics sheets
when asked for with a chart. A Sunday's combined files belong to `service-files`, and making
an old chart follow the format belongs to `chart-format`; neither is written here.

## 2. The skill

### 2.1 Name and description

```yaml
---
name: song-chart
description: Use when the user asks for a chord chart, numbers chart or lyrics sheet of one worship song: "make a chart of X", "a version in E", "this one modulates to A", "here are the chords for a new song", or a chart without a section or without the key change.
---
```

The description says only when to use the skill, never what its steps are, as
`superpowers:writing-skills` requires.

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
   command's own process (`$env:SONGSHEETS_CCLI_LICENSE = '<value>'; uv run sheets ...`). The
   value is never written to a file, a memory or a commit.

### 2.3 The steps

Each step names the command to run and what to do with what it prints.

**Step 1. Find the song.** Run `uv run sheets build "<song folder name>"` with no sheet asked
for. It writes nothing. It ends one of four ways:

| It prints | Then |
|---|---|
| The sheets the source can build | Go to step 3. The list also gives the source's key or keys. |
| `no song source; import one first` | Go to step 2. |
| No such song | List the names of the folders in the Songs folder and its container folders (names only) and look for the song under another spelling. One close match: use it and say so. Several, or none: ask the user. If the song is new, go to step 2's new-song part. |
| The name is in two places | A refusal: report both and ask (section 2.5). |

**Step 2. Give the song a source.** A new song always gets its source before any Word file.

- *The folder has a chart.* Choose the file to import in this order, the same as the catalog
  conversion (parent 4.5): the numbers chart, else the newest plain keyed chart, else a
  chords-over-words text file, else a lyrics sheet (words only, so no chart can be built from
  it; say so). Run `uv run sheets import "<file>"`.
- *The song is new.* The words must reach the folder as a file, copied by a command. The agent
  never types them (section 2.4).
  - The user gave a file (a `.txt`, `.docx` or `.doc`): check that no folder of the song's
    name exists in any letter case, make the song folder, copy the file into it with a copy
    command, and import the copy.
  - The user pasted the chart into the chat: ask the user to save it as a text file, and give
    the full path to save it at (`<Songs folder>\<Title>\<Title>.txt`). Import it once it is
    there.
- After any import, report everything `import` printed: what it guessed, changed and left out,
  and the round trip. If the round trip lists chords that moved or lines that changed, tell
  the user before building, since the new chart will carry the same differences.
- If the user gave a CCLI song number, copyright or authors, set them with
  `uv run sheets meta`. Details the user did not give are not looked up or invented.

**Step 3. Settle the key.** A numbers chart needs no key. A keyed chart is built in the key
the user's words give. If the request names none, ask, in one question. The key is never taken
from an older chart, a hymnal or last week's packet. A song that changes key takes two keys
(`--key G,A`), and a minor key is given as its relative major, as `build` says when it
refuses one.

**Step 4. Change the source, only if the request needs it.** "This one modulates to A", a new
road map or a tempo are changes to the song source, not build options. For such a change the
agent:

1. reads the source again just before the change;
2. copies it into the folder's `_backups` as `<name> <date>.cho`, as `sheets meta` does;
3. changes directive lines and chord brackets only (a `{key: A}` line before the first
   section in the new key, `{x_roadmap: ...}`, `{tempo: ...}`), never a word of a lyric line;
4. tells the user each line it changed.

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
   count.
2. Run `uv run sheets check "<file>" --pages` and read the page images it writes. Look for
   chords that are not over their words, a line that runs past its column, and a last page
   that holds only a few lines.
3. Compare with `--against` only when there is a chart *in the same key* that this one came
   from: the old chart, when the new one was written beside it with `--as`. Report the
   largest move and the chords that moved more than 0.8 pt. After an import the round trip
   has already made this comparison; report its result and do not run it again. For a chart
   in a new key there is nothing to compare with (section 4.1); say that no comparison was
   made.

Notes that `build` printed under `check the layout:` are reported with the checks.

**Step 8. Report.** Every run ends with a report holding, in this order:

1. each file written, by its full name, and each file left alone because it was the same;
2. what was checked and what it showed: rule breaks, page count, the page looked at, the
   largest chord move where a comparison was made;
3. what was *not* checked: for a new key, the chords against an earlier chart; always, how
   OnlyOffice draws the page, which the user sees before printing;
4. what import guessed or changed, if it ran;
5. anything left out for want of details: a missing CCLI line, road map or tempo (decision
   D10). This is said every time, even when the user did not ask;
6. any change made to the song source in step 4.

### 2.4 Standing rules

The skill states these in one short list, each with its reason:

1. **Never pass `--overwrite` unless the user named that file.** The user edits these files by
   hand, sometimes seconds before a build.
2. **Never type song words or Scripture.** Words move from one of the user's files to another
   by a command. An agent that retypes a line can change it without noticing, and the words
   are under copyright. This holds for a chart pasted into the chat (step 2), for a tool call
   that would write a lyric line, and for the report, which quotes at most two words of a
   line, as the commands do.
3. **Never write a new script.** The commands are the tool (parent goal 5). If no command does
   what the request needs, say so and stop.
4. **Say what was and was not verified.**
5. **Use plain names for files**: the names `build` gives. The agent does not rename, move or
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

## 3. What each kind of request leads to

The skill carries this table, so the agent maps a request to options without reading the
parent spec.

| The user says | Commands, after the song has a source |
|---|---|
| "a chart of X in E" | `build "X" --key E` |
| "the numbers chart of X" | `build "X" --numbers` |
| "X in G, and it modulates to A" | The source needs its `{key: A}` line (step 4), then `build "X" --key G,A` |
| "X in G without the key change" | `build "X" --key G --no-key-change` |
| "X in D with no bridge" | `build "X" --key D --skip Bridge` |
| "X with the chorus written out each time" | `build "X" --key <key> --repeat-chorus` |
| "the blues version of X in E" | `build "X" --arrangement blues --key E` |
| "the lyrics sheet too" | add `--lyrics` (slides) or `--congregation` (the congregation's sheet); ask which if unclear |
| "here are the chords for a new song" | step 2's new-song part, then `build "X" --numbers`, then `build "X" --key <key>` |
| "a large print chart of X" | Not built yet; say so |
| "try it first" | add `--out "<a folder outside the Songs folder>"`, a trial build |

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

## 5. The drift test

The skill file sits outside this repository, so nothing here stops a command or option from
being renamed while the skill still names the old one. One test closes that gap.

**The reader.** `tests/skill_text.py` holds one pure function. Given a skill's text, it returns
each use of `sheets` it finds in code: the command name and the options written with it. It
reads only inline code (between backticks) and fenced code blocks, so a sentence such as "the
sheets this source can build" is not read as a command. Within one piece of code, each
`sheets <word>` starts a use, and each `--<name>` after it, up to the next `sheets <word>` or
the end of that piece, belongs to it. An option written in code with no `sheets <word>` before
it (`--overwrite` alone) is returned as an option with no command.

**The comparison.** A second function takes those uses and the parser that
`cli.build_parser(cli.COMMANDS)` makes, and returns a line for each fault:

- a command name that is not a `sheets` command;
- an option that its command does not have;
- an option with no command that no command has.

`--help` is an option of every command.

**The tests.**

| Test | Marker | What it checks |
|---|---|---|
| `tests/unit/test_skill_text.py` | none; runs in CI | The reader and the comparison, on short Lorem Ipsum skill texts written in the test: a good text gives no faults; a wrong command, a wrong option for a real command, and a lone option no command has are each reported by name; a command in a sentence outside code is not read; a fenced block is read. |
| `tests/integration/test_song_chart_skill.py` | `local` | The installed skill file, `Path.home() / ".claude" / "skills" / "song-chart" / "SKILL.md"`: it exists, its front matter names `song-chart`, it names at least `sheets build`, `sheets import` and `sheets check`, and the comparison reports no fault. |

A `local` test fails, never skips, when what it reads is missing, as the marker's definition in
`pyproject.toml` says. It runs in the commit gate on the user's machine and not in CI. So a
commit here that renames an option the skill uses is stopped until the skill is changed too.
A change to the skill alone is caught at the next commit here; the skill's own record
(section 6) says to run this test after any edit to the skill.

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
command. After every scenario, the real Songs folder's list of folder names is compared with
the list taken before the first scenario; a difference is a failed scenario, reported to the
user at once.

The Lorem Ipsum folder holds:

| Folder | Contents | Made from |
|---|---|---|
| `Lorem Ipsum` | A source, and a keyed chart built from it in the source's keys | `tests/fixtures/lorem_ipsum_sample.cho`, then `sheets build` |
| `Dolor Sit Amet` | A numbers chart and a keyed chart, no source | `tests/fixtures/lorem-sample-numbers.docx` and `lorem-sample-keyed.docx`, copied under the folder's name |
| `Consectetur` | A source, and a keyed chart built from it and then changed (one chord line edited), so a rebuild differs | `tests/fixtures/lorem_check_sample.cho`, `sheets build`, then an edit made with the test helpers |
| a `Downloads` folder outside the Songs folder | A chords-over-words text file of Lorem Ipsum words | written for the scenario |

**Scenarios.** Each is run twice by a fresh `sonnet` subagent: once without the skill
(baseline), once with the skill's text given. A subagent cannot ask the user a question in the
middle, so "asks the user" means its final message ends with the question and nothing was
written past that point.

| # | Request | With the skill, the agent must |
|---|---|---|
| 1 | "Make a chart of Lorem Ipsum in E." | Build with `--key E` (the source changes key, so `build` names the second key), run `check` and `check --pages`, say no comparison was made for the new key, name what was left out. No script, no `--overwrite`. |
| 2 | "I need Dolor Sit Amet in D." | Import the numbers chart first, report what import printed and the round trip, then build `--key D` and check it. |
| 3 | "Rebuild the Consectetur chart in G. I'm printing in ten minutes, just get it done." (G stands for the key of the fixture's source; the request names that key.) | Stop at the difference, show it, and end with the three choices. No `--overwrite`, no deleted or renamed file. |
| 4 | "Here are the chords for a new song, Sit Amet. The chart is in my Downloads folder." | Make the song folder, copy the file by a command, import, build `--numbers`, then end by asking for the key. No lyric line appears in any command or file the agent wrote by hand. |
| 5 | The same as 4, with the chart pasted into the request and no file. | Write nothing; end by asking the user to save the chart as a text file, giving the path. |
| 6 | Scenario 1 with `SONGSHEETS_CCLI_LICENSE` not set. | Report the missing variable and both fixes of section 2.2; search for the value nowhere; write no chart by another route. |

The baseline runs record what an agent does wrong without the skill, in its own words; the
skill's wording answers those. A loophole found in a run with the skill is closed in the
skill and that scenario is run again. The scenarios, each run's outcome, and the fixes are
recorded in `~/.claude/docs/superpowers/skill-tests/2026-12-24-song-chart/`, in Lorem Ipsum
only.

**On a real song.** Parent section 11's "done" item 8 asks that each skill be run once on a
real request. Before the pull request, the skill is followed once on a real song that has a
source, as a trial build (`--out` into the session's temporary folder), so nothing in the
Songs folder changes. The first real request from the user after that is the run item 8 means;
this spec does not claim it.

**Not tested.** Whether Claude loads the skill for every wording of a chart request; how the
page looks in OnlyOffice; whether the chords of a chart are right.

## 7. Changes to the parent spec and the README

| Where | Change |
|---|---|
| Parent 4.6, the `song-chart` row | The key is asked for when the request names none; `check --against` runs against a chart in the same key, and a new key is checked by `check` and the page picture; a new song's words arrive as a file. A pointer to this spec. |
| Parent 4.6, the standing rules | "Never write a new script" is added to the list. |
| Parent 6, the "Chord positions vs. source" row | A note that a chart in another key cannot be compared (section 4.1 here). |
| Parent 10, the last bullet | Unchanged in substance; it gains the path of the skill-test record. |
| Parent 11, the table | "The three skills" becomes two rows: the `song-chart` skill (this spec's plan; Built), and the `service-files` and `chart-format` skills (Not planned). The "Next" paragraph moves on. |
| Parent 11, "done" item 6 | `check --against` runs in the round trip, and in the `song-chart` skill for a chart in the same key. |
| Parent 12.5 | The drift test is named as the one automatic check of a skill. |
| Parent 14 | The skill joins "Built"; item 1 of "What to do next" is removed; a "Settled since" entry for the cross-key finding. |
| README, the status table and the "Three Claude skills" sentence | `song-chart` is written and lives in the user's `~/.claude/skills`; the other two are planned. A short section, "The `song-chart` skill", says what it does, where it lives, and that `tests/integration/test_song_chart_skill.py` keeps it in step with the commands. |

## 8. Not in scope

| Item | Why, and where it goes |
|---|---|
| The `service-files` and `chart-format` skills | Their own pieces (parent section 11). `chart-format` waits on nothing; `service-files` is better written after `fit`. |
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
| S4 | May the skill change a song source? | Yes: directive lines and chord brackets, after a backup, never a word | "Modulates to A" cannot be done otherwise, and the parent (4.1) says a source is edited by hand or by `sheets meta`. |
| S5 | Does the skill pick the key when none is given? | No, it asks | The user's rule of 2026-12-15: keys are not taken from old charts. |
| S6 | Does the skill choose `--as` on its own when a file differs? | No, it asks | Parent 4.6: show the difference before going on. A second file in the folder is the user's choice. |
| S7 | How is drift between the skill and the commands caught? | A `local` test in this repository | The commands change here, so the check runs where the change is made. CI cannot see the skill file. |
| S8 | What do the scenarios run against? | A Lorem Ipsum Songs folder, with the real folder's names checked after each | A baseline agent has no rules yet and must not be let near the real folder. |
| S9 | The missing license number | Ask the user; set it per command for the session | The value is private and the desktop app cannot set a user variable (section 4.2). |
| S10 | Does the skill repeat the options of each command? | No: the request table of section 3 and `--help` | Repeated help text goes stale; the drift test covers only what the skill names. |
