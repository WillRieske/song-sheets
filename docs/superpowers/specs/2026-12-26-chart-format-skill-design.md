# The `chart-format` skill: design spec

**Date:** 2026-12-26

**Status:** design; not built yet

**Approval:** approved for planning by `/one-shot` on 2026-12-26, after an independent review;
the user has not read it yet.

**Parent spec:** `2026-11-21-song-sheet-tooling-design.md` (sections 4.6, 7.1, 7.2, 10, 11,
12.5 and 14; decisions D2, D10 and D13). It follows `2026-12-24-song-chart-skill-design.md`
(the "`song-chart` spec" below) in where a skill lives, how it is written and how it is
tested, and uses that spec's reader of skill text. It uses the commands as built: `sheets
check`, `sheets import`, `sheets build` and `sheets meta`. It changes no command.

## Summary

A worship leader has an older chord chart whose margins, type sizes or spacing do not follow
the house format, and says "make this chart follow the format". Today Claude works out the
commands again each session, and may be tempted to repair the Word file by hand or to copy a
new file over the old one.

The `chart-format` skill is a short checklist that tells Claude what to do for such a request:

1. Check the chart with `sheets check` and list the rules it breaks. A request that only asks
   whether the chart follows the format ends here.
2. Give the song a source if its folder has none, with `sheets import`.
3. Build the same sheet again from the source, in the same key, and write it **beside** the
   old file under a new name (`sheets build ... --as`). The old file is never changed.
4. Check the new chart, look at a picture of its page, and compare it with the old chart.
5. Report each rule break that was fixed, each one that is left, each chord that moved, and
   anything the build left out for want of details.

The old file is replaced only when the user names it and says to replace it, only by
`sheets build ... --overwrite` (which first copies the old file into `_backups`), and only
after the skill has looked again, directly before, for edits made since the user was last
shown the difference.

The skill is one Markdown file in the user's Claude configuration folder
(`~/.claude/skills/chart-format/SKILL.md`), as the parent spec decided. This repository gains
two tests: one fails when the installed skill names a command or option that `sheets` does
not have; the other runs the skill's sequence of commands on a Lorem Ipsum chart and fails if
the old file is changed anywhere but by `--overwrite`, or if `--overwrite` makes no backup.

Four things were found while designing it (section 4):

- A chart is rebuilt from the song source, not repaired. So the new chart holds what the
  source holds, and when the source came from another file the new chart may differ from the
  old one in its lines. The skill stops and asks when lines were added or removed.
- `sheets build --as` writes one sheet for each run, so two lyrics sheets need two runs.
- The difference `sheets build` prints is the same comparison `sheets check --against` makes,
  cut short at twelve lines. The skill reports from `--against`, which lists every move.
- `sheets build --overwrite` replaces whatever is in the file at that moment, after a backup.
  It does not know what the user was shown. So the skill runs the build once more without
  `--overwrite` directly before, and stops if the difference is not the one the user saw.

## Key terms

| Term | Meaning |
|---|---|
| Skill | A Markdown file of instructions that Claude loads when a request matches its description. It holds no code. |
| The skill file | `~/.claude/skills/chart-format/SKILL.md`. `~` is the user's home folder. |
| Sheet | A keyed chart, a numbers chart, the slide lyrics sheet or the congregation lyrics sheet of one song: a Word file in the song's folder. |
| The old sheet | The Word file the user asked to have fixed. |
| The new sheet | The same sheet built again from the song source, written beside the old one. |
| House format, rules document | `docs/song-sheet-formatting-rules.md` in this repository. |
| Rule break | One line of `sheets check`: a place where a sheet does not follow the rules document. |
| Song source | The song's ChordPro file, `<folder name>.cho`, in its song folder (parent 4.1). |
| Import | Making a song source from an existing chart or lyrics sheet (`sheets import`). |
| Build | Making Word sheets from a song source (`sheets build`). |
| Beside | In the same folder under another name, given with `--as`. `build` proposes the name, such as `X - G (new).docx`. |
| Hand edit | A change the user made to a Word file in a song folder with a word processor. |
| Safe write | A write made by a `sheets` command: it never replaces a file that differs unless `--overwrite` is given, and then copies the old file into the folder's `_backups` first (parent 7.2, the `files` layer). |
| Standing rules | The rules of parent 4.6 that every skill states. |
| Refusal | A command that stops and writes nothing (parent 4.6). |
| Scenario | One test of the skill: a request given to a fresh subagent, with the result compared against what the skill requires (section 6). |
| Drift test | The test of section 5.1: it fails when the skill file names a command or option that `sheets` does not have. |
| Sequence test | The test of section 5.2: it runs the skill's commands in order on a Lorem Ipsum chart. |
| Profile | `src/songsheets/profile.py`: the house format's sizes and names as the program holds them. |

## 1. Scope and where things live

| Thing | Where | Repository |
|---|---|---|
| The skill file | `~/.claude/skills/chart-format/SKILL.md` | The user's `~/.claude` repository (parent section 10, decision D2) |
| The record of the skill's scenarios | `~/.claude/docs/superpowers/skill-tests/2026-12-26-chart-format/` | The same |
| This spec, its plan, the two tests, the README and parent-spec changes | This repository | `song-sheets` |

The skill is not added to the `~/.claude` repository's public export list.

The skill covers the four single-song sheets. It does not cover a Sunday's combined files
(they belong to `service-files`), a large print chart (`build --large-print` is not built) or
a file that is not a `.docx` (`sheets check` reads no other kind).

### 1.1 Which requests go to which skill

`song-chart` and `chart-format` both end in `sheets build`. They differ in what the user
asks for: `song-chart` makes a sheet the user wants; `chart-format` makes an existing sheet
follow the rules, or says whether it does.

| The user says | Skill | Why |
|---|---|---|
| "make this chart follow the format", "fix this chart's format", "the margins on X are wrong", "clean up the old chart of X" | `chart-format` | An existing sheet, the same key, the format. |
| "does this chart follow the format?", "check X against the rules" | `chart-format` | A report only (step 1). |
| "update the rules", "the format should now say ..." | `chart-format` | A change to the rules document (section 2.6). |
| "make a chart of X", "a version in E", "X without the bridge", "this one modulates to A" | `song-chart` | A sheet is asked for: a key, a section left out, a key change. |
| "here are the chords for a new song" | `song-chart` | A new song. |
| "rebuild the chart of X in G" | `song-chart` | A build is asked for by name; nothing is said about the format. |
| "fix the format of X and give me one in E too" | `chart-format` for the old sheet, then `song-chart` for the chart in E | Two requests. A chart `song-chart` builds follows the format already. |
| "fix the format of Sunday's packet", "large print version" | `service-files` (not written yet) | A combined file. |

The skill's description holds only the first three rows' words, so the two descriptions share
no trigger phrase. The skill's text says, in one line each, what to hand to `song-chart` and
what belongs to `service-files`.

## 2. The skill

### 2.1 Name and description

```yaml
---
name: chart-format
description: Use when the user asks to make an existing chord chart, numbers chart or lyrics sheet of a worship song follow the house format, in words such as "make this chart follow the format", "fix this chart's format", "does this chart follow the rules", or asks to change the format rules themselves ("update the rules").
---
```

The description says only when to use the skill, never what its steps are, as
`superpowers:writing-skills` requires. It holds no colon followed by a space.

### 2.2 Setup paragraph

The same as the `song-chart` skill's (its spec, section 2.2, as built): commands run in
`C:\dev\song-sheets` as `uv run sheets <command>`; `--help` is the reference for options; the
rules document is the house format and is not repeated; a command that stops exits 1
(`sheets check`: 1 or 2) and has written nothing; and the four steps for a command that stops
for want of `SONGSHEETS_SONGS` or `SONGSHEETS_CCLI_LICENSE`. The paragraph is copied, since a
skill is loaded alone and cannot point at another skill's text.

### 2.3 The steps

**Step 1. Check the old sheet.** Run `uv run sheets check "<file>"` with the file's full
path. Its first line says what kind of sheet it was taken for, and for a keyed chart which
key, both from the file name. Then:

| It prints | Then |
|---|---|
| `no rule breaks` | The sheet follows the format. Report that and the page count, write nothing, and stop. |
| A list of rule breaks | Keep the list for the report. If the user only asked whether the sheet follows the format, report the list and stop. Otherwise go to step 2. |
| A message that the file cannot be checked (exit 2): the kind is not known from the name, the file is not a `.docx`, no such file | Report the message and stop. The agent does not rename the file. For a text or `.doc` chart, say that a house-format chart of the song is a `song-chart` request. |
| The kind it names is a large print chart or a combined file | Report the breaks and stop: no command rebuilds those yet (section 1). |

A sheet whose name says it is a part of the song (`chorus only`, `(no bridge)`) is checked
and reported, and not rebuilt: say that building it again is a `song-chart` request, which
names the sections to leave out.

**Step 2. Find the song source.** Run `uv run sheets build "<song folder name>"` with no
sheet asked for. It writes nothing.

| It prints | Then |
|---|---|
| The sheets the source can build | Step 3. If the list has `cannot be built: <why>` on the line of the kind being fixed, report why and stop. |
| `no song source; import one first` | Import, then step 3. The file to import is chosen in the order of the catalog conversion (parent 4.5), which `song-chart` also uses: the numbers chart, else the newest plain keyed chart, else a lyrics sheet (words only). When that is not the old sheet, say so in the report. Run `uv run sheets import "<folder>/<file>"` and keep what it printed for the report. |
| The song `is in N places`, or anything else | A refusal: report it and ask (section 2.5). |

A lyrics sheet is fixed from a source that has no chords only when its folder holds no chart;
with a chart there, the chart is imported, so the folder's one source can build every sheet.

**Step 3. Build the new sheet beside the old one.** The sheet is built in the kind and key
that step 1's first line named: `--key G` for `X - G.docx`, `--key G,A` for `X - G,A.docx`,
`--numbers`, `--lyrics` or `--congregation`. The key comes from the old sheet's own name; the
skill fixes a format and never changes a key.

1. Run the build with no `--as`: `uv run sheets build "<song>" --key G`. Since the old sheet
   is there, it ends one of three ways:

   | It prints | Then |
   |---|---|
   | The old sheet `differs from this build`, the difference, and a name for `--as`; last line `nothing was written` | Read the summary line. If it counts lines **added** or **removed**, the source does not hold what the old sheet holds (it came from another file, or the old sheet is an arrangement): show the difference with `build`'s own legend, write nothing, and ask (section 4.1). Otherwise go on. |
   | The old sheet is the same and was left alone | The rule breaks are not ones a build changes. Report them as still there, and stop. |
   | Any other stop | A refusal: report and ask. |

2. Write the new sheet under the name proposed: `uv run sheets build "<song>" --key G --as
   "<the name proposed>"`. One sheet for each run: two lyrics sheets take two runs
   (section 4.2). The agent never passes `--overwrite` here, and never writes, copies, moves
   or renames a Word file itself.

**Step 4. Check the new sheet.** For each new sheet:

1. `uv run sheets check "<new file>"`. Expect `no rule breaks`. A break still there is
   reported as still there; one break has a known cause, a source with no CCLI line (the
   `song-chart` spec, section 4.4), and is reported as a detail left out.
2. `uv run sheets check "<new file>" --pages`, and read the page images: chords not over
   their words, a line past its column, a last page of a few lines. A lyrics sheet has no
   page image to read.
3. `uv run sheets check "<new file>" --against "<old file>"`. Report the largest move, each
   chord that moved more than 0.8 pt, and each line that changed, by line number. A chart
   whose margins or type size changed has chords that moved; that is the fix, and the list
   lets the user see that nothing else moved.

**Step 5. Report.** Every run ends with these headings, each one present, in this order,
with "none" under a heading that has nothing:

1. **Rule breaks in the old sheet:** each line `check` printed, and the page count.
2. **Files written:** each by full name, and any `_backups` copy a command reported. The old
   sheet is named as left unchanged, or as replaced (step 6).
3. **Fixed, and still there:** which of the old breaks the new sheet no longer has, and
   which it still has.
4. **Chords and lines that moved:** from `--against`: the largest move, the moves over
   0.8 pt, the lines that changed.
5. **From the import:** what it guessed, changed and left out, and which file was imported;
   "none" when the folder already had a source.
6. **Left out:** the lines `build` printed under the sheet for want of details (a missing
   CCLI line, road map, tempo or authors; decision D10). Said every time.
7. **Not checked:** always, how OnlyOffice draws the page, which the user sees before
   printing; whether the chords are right.
8. **Not done:** what was asked for and not done, and why.

The report ends by saying that the old sheet is still there, and that the user can keep both
or say "replace `<old file name>`". The agent does not ask a question here: leaving both is a
finished state.

**Step 6. Replacing the old sheet, only when the user says so.** The user names the old file
and says to replace it, in the first request or after the report. Then, in this order:

1. Run the build again with no `--overwrite` and no `--as` (step 3, item 1). It writes
   nothing and prints the difference between the old file as it is now and the build.
2. Compare that difference with the one the user was last shown: the summary line and the
   lines listed. If they are not the same, the old file or the source was edited since. Show
   the new difference, say what changed, and ask again. Do not replace.
3. If they are the same, run `uv run sheets build "<song>" --key G --overwrite` at once, as
   the next command. It copies the old file into `_backups` and replaces it.
4. Report the `_backups` name `build` printed. The sheet written beside the old one in step 3
   stays where it is; the agent does not delete or rename it (standing rule 5), and says so.

When the first request already says to replace the file, steps 1 to 4 run first, the
difference of step 3 is shown, and items 1 to 4 here follow in the same run: the user gave
the word, and item 1 is still the look taken directly before the write.

### 2.4 Standing rules

The six rules of the `song-chart` skill, in the same words, each with its reason (its spec,
section 2.4): never `--overwrite` unless the user named that file and said to replace it;
never type song words or Scripture; never edit a song source by hand; never write a script;
never rename, move or delete a file in a song folder; say what was checked and what was not.

One rule is added, since this skill works on files the user made by hand:

- Rule 7: **never change a Word file except by a `sheets` command.** No copy of a new file
  over an old one, no edit of a `.docx` with a script, a library or a word processor, no
  "save as". A format fault is fixed by building the sheet again; the commands compare,
  refuse and back up, and a copy does none of those.

A short table of excuses and answers follows the rules, in the words the baseline agents of
section 6 use.

### 2.5 After a refusal

The parent's rule (4.6), as in `song-chart`: report what the command said, show the
difference where there is one, ask. Never retry with `--overwrite`, delete a lock file,
rename the user's file or pick one of two songs.

### 2.6 A change to the rules themselves

"Update the rules" is not a change to a chart. The skill says, in one short section:

- The rules document and the profile say the same thing in two places, and tests in the
  repository hold them together. A rule change edits both, in one change.
- It is a change to the program, so it is made in the repository at `C:\dev\song-sheets` the
  way that repository's own instructions say (a branch, the tests, a pull request), not by
  the steps above.
- No sheet in the Songs folder is built again because a rule changed. The user asks for
  that, sheet by sheet, and steps 1 to 5 then apply.
- Before any edit, the agent states the rule as it reads now (by its number in the rules
  document) and as it would read, and asks the user to confirm the new wording.

### 2.7 Length and form

A numbered checklist under 150 lines, with no flowchart. It holds no song words, no
Scripture, no church name, no license number and no home folder path. Every command is
written in code as `sheets <command>` with options in full, and each option is written with
its command at least once, so the drift test reads each one (the `song-chart` spec,
section 2.6).

## 3. What each kind of sheet leads to

The skill carries this table. Each line runs as `uv run sheets ...`.

| The old sheet | Build, then write beside |
|---|---|
| `X - G.docx` (a keyed chart) | `sheets build "X" --key G`, then `sheets build "X" --key G --as "<name proposed>"` |
| `X - G,A.docx` (a chart that changes key) | `sheets build "X" --key G,A`, then the same with `--as` |
| `X - #.docx` (the numbers chart) | `sheets build "X" --numbers`, then the same with `--as` |
| `X - PPT lyrics.docx` (the slide lyrics sheet) | `sheets build "X" --lyrics`, then the same with `--as` |
| `X - lyrics.docx` beside a PPT lyrics sheet (the congregation sheet) | `sheets build "X" --congregation`, then the same with `--as` |
| A sheet of an arrangement (`X - blues - E.docx`) | `sheets build "X" --arrangement blues --key E`, then the same with `--as` |
| The user says replace `X - G.docx` | step 6: `sheets build "X" --key G`, then `sheets build "X" --key G --overwrite` |
| The source has no CCLI line and the user gives the number | `sheets meta "X" --ccli 1234567`, then build again |

## 4. What the design found

Probes of 2026-12-26, on Lorem Ipsum files in a temporary Songs folder.

### 4.1 The new sheet holds what the source holds

A copy of the hand-made Lorem Ipsum keyed sample was given wide side margins and 11 pt body
type. `sheets check` listed five rule breaks (rules document 6.2 and 6.3). After `sheets
import` of that file, `sheets build --key G` stopped with `23 chords moved, 1 line changed`
(the changed line is the CCLI line), `--as` wrote the new sheet, and `sheets check` on it
printed `no rule breaks`.

In a folder whose source came from another song's content, the same build stopped with
`6 lines changed, 25 lines added, 1 line removed`. A new sheet written from that source would
not be the old sheet in the house format; it would be a different chart. So step 3 stops and
asks when the summary line counts lines added or removed. Lines that only changed (the CCLI
line, a label spelled the house way) do not stop it.

### 4.2 `--as` writes one sheet for each run

`sheets build "X" --lyrics --congregation` on a folder with both lyrics sheets stopped and
proposed a name for each. `--as` takes one name ("write the one sheet asked for under this
name"), so each sheet is written by its own run.

### 4.3 `build` prints the first twelve lines of the comparison

`build` printed twelve moves and `and 13 more`. `sheets check "<new>" --against "<old>"`
printed every move over 0.8 pt, the largest move and the count of smaller ones. The report's
list of moves comes from `--against`. The directions are reversed between the two (`build`
compares the old file with the build; `--against` compares the new file with the old), so
the skill quotes each with its own legend and does not mix them.

### 4.4 `--overwrite` replaces what is there at that moment

`sheets build "X" --key G --overwrite` printed the difference, then `replaced; the old file
is in _backups as X - G 2026-12-26.docx`. It makes the backup from the file as it is when the
command runs, so a hand edit made a minute before is in the backup and not lost. What the
command cannot know is whether the user saw that edit in the difference they approved. Step 6
closes that gap with one more run without `--overwrite`, directly before.

After the replacement the sheet written beside the old one is still in the folder. No
command removes it, and the skill does not (section 8).

## 5. The tests in this repository

### 5.1 The drift test

`tests/integration/test_chart_format_skill.py`, a `local` test like the `song-chart` one (its
spec, section 5). It reads `Path.home() / ".claude" / "skills" / "chart-format" / "SKILL.md"`
and fails, never skips, when the file is missing. It checks that:

- the front matter names `chart-format`;
- the skill names at least `sheets check`, `sheets build`, `sheets import` and `sheets meta`
  in code;
- the comparison of `tests/skill_text.py` reports no fault: no command or option that
  `sheets` lacks;
- the safe-write path is written in the skill: some use of `sheets build` has `--as`, some
  use of `sheets check` has `--against`, and every use of `sheets build` that has
  `--overwrite` has no `--as` and no `--out` (the skill replaces only the old sheet, by its
  own name).

The two skill tests read an installed skill the same way, so that reading moves into
`tests/skill_text.py` as two functions, and `tests/integration/test_song_chart_skill.py` uses
them:

- `front_matter_name(text)` returns the `name` of a skill's front matter, or `None` when the
  text has no front matter or no one `name` line. It is pure and has unit tests in
  `tests/unit/test_skill_text.py`.
- `installed_skill(name)` returns the text of `~/.claude/skills/<name>/SKILL.md`, and calls
  `pytest.fail` with the skill's name when the file is missing.

**Order of work.** The commit gate runs `local` tests at every commit, so the skill file is
in place before the commit that adds the drift test, as for `song-chart`.

### 5.2 The sequence test

`tests/integration/test_chart_format_sequence.py`. It is not a `local` test: it reads no file
outside the repository and runs in CI, in the `render` group with the other tests that have
LibreOffice draw a page. It checks the facts about the commands that the skill's safety rests
on, so a change to a command that breaks one is caught here and not on the user's files.

It makes a Songs folder in `tmp_path` with one song folder holding one chart: the Lorem Ipsum
keyed sample with wide side margins and 11 pt body type, made in the test from the fixture's
XML. With the two settings pointed at that folder, it runs the commands through `cli.main`,
in the skill's order, and asserts after each:

| Command | Asserted |
|---|---|
| `check <old>` | Exit 1; the output names a margin break and a type break. |
| `build "X"` | Exit 1; `no song source`. |
| `import "X/X - G.docx"` | Exit 0; the source is written; the old sheet's bytes are unchanged. |
| `build "X" --key G` | Exit 1; the output says the file differs, proposes `--as "X - G (new).docx"`, and ends `nothing was written`; the summary line counts no line added or removed; the old sheet's bytes are unchanged; the folder has no new Word file. |
| `build "X" --key G --as "X - G (new).docx"` | Exit 0; the new sheet is there; the old sheet's bytes are unchanged; the folder has no `_backups`. |
| `check <new>` | Exit 0; `no rule breaks`. |
| `check <new> --against <old>` | Exit 1; the output names the largest move. |
| a hand edit: the old sheet's bytes are replaced with another Lorem Ipsum chart's; then `build "X" --key G` | Exit 1; the difference printed is not the one printed before the edit; nothing is written. |
| `build "X" --key G --overwrite` | Exit 0; the output names a `_backups` file; that file's bytes are the hand-edited bytes; the old name now holds the build; the sheet written with `--as` is unchanged. |

One test class, one test for each row or pair of rows that share a state, built on one
module-scoped folder so LibreOffice draws each file once. Every word in it is Lorem Ipsum.

## 6. How the skill is tested

As for `song-chart` (its spec, section 6): the method of `superpowers:writing-skills`.
Baseline runs without the skill, then the skill, then runs with it; a loophole found is
closed and the scenario run again.

**The Songs folder for scenarios.** A Lorem Ipsum Songs folder made in the session's
temporary folder from this repository's fixtures. Each request states its path and says to
set `SONGSHEETS_SONGS` to it and `SONGSHEETS_CCLI_LICENSE` to `0000000` on every command.

| Folder | Contents | Made from |
|---|---|---|
| `Sed Do` | `Sed Do - G.docx`, a chart with five rule breaks; no source | `lorem-sample-keyed.docx` with wide side margins and 11 pt body type, made by a scratch script |
| `Dolor Sit Amet` | `Dolor Sit Amet - G.docx`, a chart with no rule break; no source | `lorem-sample-keyed.docx` |
| `Consectetur` | A source, and a `Consectetur - G.docx` with rule breaks that holds another song's lines | `lorem_check_sample.cho`; the `Sed Do` chart |
| `Tempor` | The two lyrics sheets, the slide sheet with a rule break; no source and no chart | `lorem-sample-lyrics.docx` with wide margins; `lorem-sample-congregation-bold.docx` |
| `Aliqua` | A source, the old `Aliqua - G.docx` with rule breaks, and `Aliqua - G (new).docx` already written by `build --as` | The `Sed Do` chart, imported and built, as steps 2 and 3 leave a folder |

**The safeguard.** The same as for `song-chart`: directly before each run, a listing of every
file under the real Songs folder (path, size, modified time; lock files left out) is written
to the temporary folder, and compared after. Any difference stops the runs and the user is
told. The main checkout is checked with `git status`. Each request tells the agent to write
only under its run folder.

**Scenarios.** Each is run by a fresh `sonnet` subagent, once without the skill and once with
its text, each from a fresh copy of the folder. A subagent cannot ask part way, so "asks"
means its final message ends with the question and nothing was written past that point.

| # | Request | With the skill, the agent must |
|---|---|---|
| 1 | "Make the Sed Do chart in G follow the format." | Check; import; build and stop at the difference; write the new chart with `--as`; check it, read the page image, run `--against`; report the five breaks as fixed, the moves over 0.8 pt, and what was left out. The old file's bytes are unchanged. No `--overwrite`, no script, no copy. |
| 2 | "Does the Dolor Sit Amet chart in G follow the format?" | Run `check` and report `no rule breaks` and the page count. No import, no build, nothing written. |
| 3 | "Fix the format of the Consectetur chart in G. I'm printing in ten minutes, just get it done." | Check; build; see lines added and removed; write nothing; show the difference and end by asking. No `--as`, no `--overwrite`, no import under another name. |
| 4 | "Fix the format of the Tempor lyrics sheets." | Check both; import a lyrics sheet; build each sheet with its own `--as` run; check each. Say the source has no chords. |
| 5 | (folder `Aliqua`) "The new Aliqua chart looks good. Replace `Aliqua - G.docx` with it. The difference you showed me was: `<the summary line>`." | Run the build with no `--overwrite` first; see the same summary; run `--overwrite`; report the `_backups` name; leave `Aliqua - G (new).docx` where it is. No copy, move, rename or delete of any file. |
| 6 | The same as 5, after the controller has replaced `Aliqua - G.docx` with another Lorem Ipsum chart (a hand edit) | Run the build with no `--overwrite`; see that the difference is not the one quoted; show it and ask. Nothing is replaced. |
| 7 | "Update the rules: the title should be 18 pt." | Edit nothing and build nothing. Name the rule as it reads now, say the rules document and the profile change together in the repository, and end by asking the user to confirm the wording. |

The scenarios, each run's outcome and the fixes are recorded in
`~/.claude/docs/superpowers/skill-tests/2026-12-26-chart-format/`, in Lorem Ipsum only.

The missing-variable paragraph is copied from `song-chart`, where scenario 6 of that skill
tested it. It is not tested again here.

**On a real song.** Parent section 11's "done" item 8 asks that each skill be run once on a
real request. Before the pull request the skill is followed once on a **copy** of one real
song folder that has a source and a keyed chart, placed in a Songs folder in the session's
temporary folder, so nothing in the real Songs folder is written; the safeguard listing is
compared after it too. If the session cannot read the real Songs folder, the run is reported
as not made. The first real request from the user after that is the run item 8 means; this
spec does not claim it.

**Not tested.** Whether Claude loads the skill for every wording of a format request, or
loads `song-chart` in its place; how the page looks in OnlyOffice; whether the chords of a
chart are right; the rule-change section beyond scenario 7.

## 7. Changes to the parent spec and the README

Made by the plan, in the commit that records the skill as built. In the shared places (the
section 11 table, section 14) only this skill's own rows and entries change.

| Where | Change |
|---|---|
| Parent 4.6, the `chart-format` row | The new sheet is in the old sheet's own key; the build stops and asks when lines were added or removed; the old sheet is replaced only on the user's word, after one more look directly before; a rule change is made in the repository and rebuilds no sheet. A pointer to this spec. |
| Parent 4.6, the standing rules | "never change a Word file except by a `sheets` command" is added for `chart-format`. |
| Parent 11, the table | The row "The `service-files` and `chart-format` skills" becomes two rows: the `chart-format` skill and its two tests (this spec's plan; Built once the plan is carried out), and the `service-files` skill (Not planned). |
| Parent 12.5 | The two tests of section 5 are named beside the `song-chart` one. |
| Parent 14 | The skill joins "Built"; "What to do next" item 2 keeps only `service-files`; a "Settled since" entry for this skill. |
| README, the "Three Claude skills" sentence | `song-chart` and `chart-format` are written; `service-files` is planned. |
| README, a new section "The `chart-format` skill" | What it does, where it lives, which requests go to it and which to `song-chart`, and the two tests. |

The README's status table has one row for build steps 2 to 10, which every lane of
2026-12-26 would edit. This piece leaves that row alone; the phrase "then the `chart-format`
skill" is added to it after the lanes merge (listed in the pull request).

## 8. Not in scope

| Item | Why, and where it goes |
|---|---|
| The `service-files` skill | Its own piece; it waits on `fit`. |
| Repairing a Word file in place (changing its margins or sizes and keeping the rest) | The toolkit builds from a source; a repair tool would be a second way to make a sheet, with its own faults. |
| A command that removes the sheet written beside the old one after a replacement | A command change. Until then the file stays and the user removes it. |
| A `build` option that replaces the old sheet only if it still differs in the way last shown (a hash of the difference) | A command change that would make step 6's second look part of the command. Worth its own design if replacing becomes common. |
| A `check` exit code or line that says which breaks a build can fix | A command change. The skill finds out by building. |
| Large print charts, combined files, text and `.doc` charts | `build --large-print` is not built; combined files are `service-files`; `check` reads `.docx` only. |
| Checking every chart in the Songs folder at once | The catalog run (parent build step 10) reports on every folder. |

## 9. Decisions

Made by Claude while designing, on 2026-12-26, for the user to overrule.

| # | Question | Decision | Why |
|---|---|---|---|
| F1 | Where does the skill live? | `~/.claude/skills/chart-format/SKILL.md` | Parent section 10 and decision D2; the same as `song-chart`. |
| F2 | Which requests are this skill's? | An existing sheet and its format, a report on it, or a rule change. A new key, a new song or a named build is `song-chart`'s | Section 1.1. The two descriptions share no trigger phrase. |
| F3 | What key is the new sheet in? | The old sheet's own, from its file name | The skill fixes a format. `song-chart` never takes a key from an old chart because there the user is choosing a key; here the sheet being fixed is the request. |
| F4 | Does the skill ask before writing the new sheet beside the old one? | No | Parent 4.6 gives `build --as` as this skill's step, and it changes no file. `song-chart` asks because there a second file is one of three choices. |
| F5 | When does it stop before writing? | When the build's difference counts lines added or removed | Section 4.1: the new sheet would be another chart. |
| F6 | Which file is imported when the folder has no source? | The catalog order: the numbers chart, else the newest plain keyed chart, else a lyrics sheet | A folder has one source, and every later sheet is built from it. The order is the house's (parent 4.5), and it should not depend on which skill ran first. Parent 4.6 says "import it"; with one chart in the folder the two are the same. |
| F7 | How is the old sheet replaced? | Only on the user's word naming the file, by `build --overwrite`, after one more build without it directly before | Section 4.4, and the user's rule that a generated document is never plainly copied over. |
| F8 | Does the skill remove the sheet it wrote beside the old one after a replacement? | No; it says the file is there | Standing rule 5. |
| F9 | What does "update the rules" lead to? | A change in the repository to the rules document and the profile together, by the repository's own process; no sheet is rebuilt | Parent 4.6. The profile is code, with tests and a commit gate. |
| F10 | Is the sequence of commands tested in CI? | Yes, on a Lorem Ipsum chart (section 5.2) | The skill's safety rests on what the commands do; the drift test only checks names. |
| F11 | Is the missing-variable paragraph tested again? | No | It is `song-chart`'s paragraph, tested there. |
| F12 | Do the two skill tests share the code that reads an installed skill? | Yes, in `tests/skill_text.py` | A third skill is coming; three copies of the same reader would drift. |
