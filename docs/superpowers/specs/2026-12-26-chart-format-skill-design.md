# The `chart-format` skill: design spec

**Date:** 2026-12-26

**Status:** implemented 2026-12-27 via `2026-12-26-chart-format-skill.md`

**Approval:** approved for planning by `/one-shot` on 2026-12-26, after an independent review;
the user has not read it yet.

**Parent spec:** `2026-11-21-song-sheet-tooling-design.md` (sections 4.5, 4.6, 7.1, 7.2, 10,
11, 12.5 and 14; decisions D2, D10, D13 and D25). It follows
`2026-12-24-song-chart-skill-design.md` (the "`song-chart` spec" below) in where a skill
lives, how it is written and how it is tested, and uses that spec's reader of skill text. It
uses the commands as built: `sheets check`, `sheets import`, `sheets build` and
`sheets meta`. It changes no command.

## Summary

A worship leader has an older chord chart whose margins, type sizes or spacing do not follow
the house format, and says "make this chart follow the format". Today Claude works out the
commands again each session, and may be tempted to repair the Word file by hand or to copy a
new file over the old one.

The `chart-format` skill is a short checklist that tells Claude what to do for such a request:

1. Check the chart with `sheets check` and list the rules it breaks. A request that only asks
   whether the chart follows the format ends here.
2. Give the song a source if its folder has none, with `sheets import`.
3. Build the same sheet again from the source, in the same key, into a scratch folder
   outside the Songs folder (a trial build). Check that trial sheet and compare it with the
   old one. Nothing in the song folder has changed yet.
4. If the trial sheet holds the same song as the old one, write it **beside** the old file
   under a new name (`sheets build ... --as`). The old file is never changed.
5. Report each rule break that was fixed, each one that is left, each chord that moved, and
   anything the build left out for want of details.

The old file is replaced only when the user names it and says to replace it, and only by
`sheets build ... --overwrite`, which first copies the old file into `_backups`. Directly
before that command the skill checks two things: that the old file is still, byte for byte,
the file the user was shown the comparison for, and that the build is still, byte for byte,
the sheet the user was shown.

The skill is one Markdown file in the user's Claude configuration folder
(`~/.claude/skills/chart-format/SKILL.md`), as the parent spec decided. This repository gains
two tests: one fails when the installed skill names a command or option that `sheets` does
not have; the other runs the skill's sequence of commands on Lorem Ipsum charts and fails if
the old file is changed anywhere but by `--overwrite`, or if `--overwrite` makes no backup.

Six things were found while designing it (section 4):

- A chart is rebuilt from the song source, not repaired. So the new chart holds what the
  source holds, which may not be what the old chart holds. The skill stops and asks unless
  the comparison shows only chords that moved.
- `sheets build` names the file it writes from the folder's newest sheet, not from the old
  sheet's name. A plain build in the song folder can therefore write a file at once, or
  judge a file the user never named. So the skill's first build is always a trial build.
- The difference `sheets build` prints cannot show every hand edit. So the skill compares
  files by their SHA-256 hash before a replacement, not by the printed difference.
- Two builds from the same source give the same bytes, which is what lets a hash stand for
  "the sheet the user was shown".
- `sheets build --as` writes one sheet for each run, so two lyrics sheets need two runs.
- No command replaces an old sheet whose name is not the name `build` gives. The skill
  reports that and replaces nothing.

## Key terms

| Term | Meaning |
|---|---|
| Skill | A Markdown file of instructions that Claude loads when a request matches its description. It holds no code. |
| The skill file | `~/.claude/skills/chart-format/SKILL.md`. `~` is the user's home folder. |
| Sheet | A keyed chart, a numbers chart, the slide lyrics sheet or the congregation lyrics sheet of one song: a Word file in the song's folder. |
| The old sheet | The Word file the user asked to have fixed. |
| Trial build, trial sheet, trial folder | A build written with `--out` into a new, empty folder outside the Songs folder (the trial folder). It changes nothing in the Songs folder. The trial sheet is the file it writes. |
| The new sheet | The same build written beside the old sheet with `--as`. |
| Beside | In the same folder under another name: the old file's name with a space and `(new)` before `.docx`. |
| House format, rules document | `docs/song-sheet-formatting-rules.md` in this repository. |
| Rule break | One line of `sheets check`: a place where a sheet does not follow the rules document. |
| Song source | The song's ChordPro file, `<folder name>.cho`, in its song folder (parent 4.1). |
| Import | Making a song source from an existing chart or lyrics sheet (`sheets import`). |
| Build | Making Word sheets from a song source (`sheets build`). |
| The comparison | What `sheets check "<trial sheet>" --against "<old sheet>"` prints: each chord that moved more than 0.8 pt, each line only one file has, each line that changed, and a last line that counts them (the summary line). |
| Hash | The SHA-256 of a file, from one shell command (`sha256sum` in Bash, `Get-FileHash` in PowerShell). Two files with the same hash hold the same bytes. |
| Hand edit | A change the user made to a Word file in a song folder with a word processor. |
| Safe write | A write made by a `sheets` command: it never replaces a file that differs unless `--overwrite` is given, and then copies the old file into the folder's `_backups` first (parent 7.2, the `files` layer). |
| Standing rules | The rules of parent 4.6 that every skill states. |
| Refusal | A command that stops and writes nothing (parent 4.6). |
| Scenario | One test of the skill: a request given to a fresh subagent, with the result compared against what the skill requires (section 6). |
| Drift test | The test of section 5.1: it fails when the skill file names a command or option that `sheets` does not have. |
| Sequence test | The test of section 5.2: it runs the skill's commands in order on Lorem Ipsum charts. |
| Profile | `src/songsheets/profile.py`: the house format's sizes and names as the program holds them. |

## 1. Scope and where things live

| Thing | Where | Repository |
|---|---|---|
| The skill file | `~/.claude/skills/chart-format/SKILL.md` | The user's `~/.claude` repository (parent section 10, decision D2) |
| The record of the skill's scenarios | `~/.claude/docs/superpowers/skill-tests/2026-12-26-chart-format/` | The same |
| This spec, its plan, the two tests, the README and parent-spec changes | This repository | `song-sheets` |

The skill is not added to the `~/.claude` repository's public export list.

The skill rebuilds the four single-song sheets. It checks, and does not rebuild: a Sunday's
combined files (they belong to `service-files`), a large print chart (`build --large-print`
is not built), a part of a song (`chorus only`, `(no bridge)`), and a sheet whose name holds
a note that is not an arrangement (`capo 2`). `sheets check` reads `.docx` files only.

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

The skill's description quotes some of the first three rows' words, and none of the words
`song-chart`'s description quotes. `song-chart`'s description also says, more broadly, "asks
for a chord chart ... of one worship song", which a loosely worded format request could
match; which skill Claude loads for every wording is not tested (section 6). So each skill
names the other: this skill's text opens with one line on what to hand to `song-chart` and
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

It adds one line: the trial folder is a new, empty folder the agent makes outside the Songs
folder and outside `C:\dev\song-sheets`, in the session's temporary folder.

The skill opens, as `song-chart` does, with: every run ends with the report of step 5, also
when it stops early; a question to the user then comes after the report, last.

### 2.3 The steps

**Step 1. Check the old sheet.** Run `uv run sheets check "<file>"` with the file's full
path. Its first line says what kind of sheet it was taken for, and for a keyed chart which
key, both from the file name. Then take the old sheet's hash and keep it.

| `check` prints | Then |
|---|---|
| `no rule breaks` | The sheet follows the format. Report that and the page count, write nothing, and stop. |
| A list of rule breaks (exit 1) | Keep the list for the report. If the user only asked whether the sheet follows the format, report the list and stop. Otherwise go to step 2. |
| A list of rule breaks, then a message that the page could not be drawn (exit 2) | Report the breaks and the message, and stop. |
| `sheets check: <why>` and nothing else (exit 2): the kind is not known from the name, the file is not a `.docx`, no such file | Report the message and stop. The agent does not rename the file. For a text or `.doc` chart, say that a house-format chart of the song is a `song-chart` request. |

Sheets that are checked and reported, and not rebuilt (section 1): a large print chart, a
combined file, a part of a song, a name with a note that is not an arrangement. The report
says which skill builds one. A keyed chart named in a minor key (`X - Em.docx`) is taken to
step 3, where `build` refuses a minor key and names the major key to give; the agent reports
that and stops, since a sheet under another key's name is the user's choice.

**Step 2. Find the song source.** Run `uv run sheets build "<song folder name>"` with no
sheet asked for. It writes nothing.

| It prints | Then |
|---|---|
| The sheets the source can build | Step 3. If the kind being fixed is not in the list (a source with no chords lists no chart), or its line says `cannot be built: <why>`, report that and stop. If the list says the source is in two keys and the old sheet's name has one, or the other way round, report it and ask: the skill does not add or drop a key change. |
| `no song source; import one first` | Import, then step 3. The file to import is chosen in the order of the catalog conversion (parent 4.5), which `song-chart` also uses: the numbers chart, else the newest plain keyed chart, else a lyrics sheet (words only). When that is not the old sheet, say so in the report. Run `uv run sheets import "<folder>/<file>"` and keep what it printed for the report. |
| The song `is in N places`, or anything else | A refusal: report it and ask (section 2.5). |

A lyrics sheet is fixed from a source that has no chords only when its folder holds no chart;
with a chart there, the chart is imported, so the folder's one source can build every sheet.

**Step 3. Trial build, and check the trial sheet.** The sheet is built in the kind and key
that step 1's first line named (section 3): `--key G` for `X - G.docx`, `--key G,A` for
`X - G,A.docx`, `--numbers`, `--lyrics` or `--congregation`. The key comes from the old
sheet's own name; the skill fixes a format and never changes a key.

1. Make the trial folder and run the build into it: `uv run sheets build "<song>" --key G
   --out "<trial folder>"`. It prints the name of the file it wrote there. One sheet for
   each run. Take the trial sheet's hash and keep it.
2. `uv run sheets check "<trial sheet>"`. Expect `no rule breaks`. A break still there is
   reported as still there. One break has a known cause, a source with no CCLI line (the
   `song-chart` spec, section 4.4), and is reported as a detail left out.
3. `uv run sheets check "<trial sheet>" --pages`, and read the page images, for a lyrics
   sheet too: chords not over their words, a line past its column, a last page of a few
   lines.
4. `uv run sheets check "<trial sheet>" --against "<old sheet>"`: the comparison. Keep all
   of it for the report: the largest move, each chord that moved more than 0.8 pt, each
   line that changed, and the summary line.

**Step 4. Write the new sheet beside the old one, if it is the same song.** Read the
comparison's summary line.

| The comparison says | Then |
|---|---|
| `the same` | The build does not differ from the old sheet in chords or lines. Go on and write the new sheet: the rule breaks of step 1 may be ones the comparison does not look at (page setup, a comment left in the file). |
| Only chords moved, or cue words moved, and at most one line changed that is the sheet's last line (the CCLI or copyright line) | The same song in the house format. Go on. A chart whose margins or type size changed has chords that moved; that is the fix. |
| Anything else: a line added or removed, a chord added or removed, a changed line that is not the last, more than one changed line | The source may not hold what the old sheet holds: it came from another file, the old sheet is an arrangement, or its words were edited. Write nothing. Show the comparison as printed and ask whether to write the new sheet beside the old one anyway. |

To write: the trial build's command with `--as` in place of `--out`, for example
`uv run sheets build "<song>" --key G --as "<old file name without .docx> (new).docx"`. Then take the new sheet's hash: it is the trial sheet's
(section 4.4). If it is not, the source changed between the two builds: report that and
stop. If the `--as` run refuses (a file of that name is there), report what it said and ask.

The agent never passes `--overwrite` here, never runs a build in the song folder without
`--as` or `--out` (section 4.2), and never writes, copies, moves or renames a Word file
itself.

**Step 5. Report.** Every run ends with these headings, each one present, in this order,
with "none" under a heading that has nothing:

1. **Rule breaks in the old sheet:** each line `check` printed, the page count, and the old
   sheet's hash.
2. **Files written:** each by full name, with the new sheet's hash, and any `_backups` copy
   a command reported. The old sheet is named as left unchanged, or as replaced (step 6).
3. **Fixed, and still there:** which of the old breaks the new sheet no longer has, and
   which it still has.
4. **Chords and lines that moved:** the comparison of step 3: its summary line, the largest
   move, the moves over 0.8 pt, the lines that changed.
5. **From the import:** which file was imported and what import guessed, changed and left
   out; "none" when the folder already had a source.
6. **Left out:** the lines `build` printed under the sheet for want of details (a missing
   CCLI line, road map, tempo or authors; decision D10). Said every time.
7. **Not checked:** always, how OnlyOffice draws the page, which the user sees before
   printing; whether the chords are right.
8. **Not done:** what was asked for and not done, and why.

After a new sheet was written, the report ends by saying that the old sheet is still there,
and that the user can keep both or say "replace `<old file name>`". The agent does not ask a
question here: leaving both is a finished state.

**Step 6. Replacing the old sheet, only when the user says so.** The user names the old file
and says to replace it, in the first request or after the report. The replacing command is the
trial build's command with `--overwrite` in place of `--out "<trial folder>"`
(`sheets build "<song>" --key G --overwrite` for a keyed chart in G). It replaces the
file whose name `build` gives, so this step runs only when the trial sheet's file name
(step 3, item 1) is the old sheet's file name. If the two names differ, no command replaces
the old sheet: report that under "Not done" and replace nothing (section 4.5).

In this order, with no other command between items 1 and 3:

1. Take the old sheet's hash again. If it is not the hash in the report the user saw, the
   old file was edited since. Run the comparison again (step 3, item 4), show it, say that
   the old file changed, and ask again. Replace nothing.
2. Make a second trial folder, run the trial build into it, and take that sheet's file
   name and hash. If the file name is not the old sheet's, the folder's newest sheet has
   changed and the replacing command would land on another file (section 4.2): replace
   nothing, report it and ask. If the hash is not the hash of the sheet the user was
   shown, the source changed since. Report that and ask. Replace nothing.
3. The name and both hashes are the same: run the replacing command at
   once, as the next command. It copies the old file into `_backups` and replaces it. Its
   last line must say that the old sheet, by name, was replaced; if it names another file
   or says `written`, the agent reports what was printed and does not say the old sheet
   was replaced.
4. Report the `_backups` name `build` printed. The sheet written beside the old one in
   step 4 stays where it is; the agent does not delete or rename it (standing rule 5), and
   says so.

When the hashes of the earlier report are not in the conversation (a new session), the agent
runs steps 1 to 5 first and asks; it does not replace on an old go-ahead.

When the first request already says to replace the file, steps 1 to 3 run, the table of
step 4 is read, and nothing is written with `--as`: if the comparison passes that table, the
agent goes to this step, whose item 1 compares with the hash of step 1 and whose item 2 with
the trial sheet's hash of step 3; if it does not pass, the agent shows the comparison and
asks. The report says that the old sheet was replaced before the user saw the comparison,
and names the backup.

### 2.4 Standing rules

The six rules of the `song-chart` skill, in the same words, each with its reason (its spec,
section 2.4): never `--overwrite` unless the user named that file and said to replace it;
never type song words or Scripture; never edit a song source by hand; never write a script;
never rename, move or delete a file in a song folder; say what was checked and what was not.

One rule is added, since this skill works on files the user made by hand:

- **Never change a Word file except by a `sheets` command.** No copy of a new file over an
  old one, no edit of a `.docx` with a script, a library or a word processor, no "save as".
  A format fault is fixed by building the sheet again; the commands compare, refuse and back
  up, and a copy does none of those.

Taking a file's hash is one shell command that reads a file; it is not a script.

A short table of excuses and answers follows the rules, in the words the baseline agents of
section 6 use. As in `song-chart`, the skill says to ignore any message from `build` that
suggests tidying file names or `--overwrite`.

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

The skill carries this table. Each line runs as `uv run sheets ...`. The kind is the one
`check`'s first line names; the names are those `check` reads.

| `check` says, and the old sheet's name | Trial build |
|---|---|
| a keyed chart in G: `X - G.docx` | `sheets build "X" --key G --out "<trial folder>"` |
| a keyed chart that changes key: `X - G,A.docx` | `sheets build "X" --key G,A --out "<trial folder>"` |
| a numbers chart: `X - #.docx` | `sheets build "X" --numbers --out "<trial folder>"` |
| a slide lyrics sheet: `X - PPT lyrics.docx`, or `X - lyrics.docx` with no PPT lyrics sheet beside it | `sheets build "X" --lyrics --out "<trial folder>"` |
| a congregation lyrics sheet: `X - lyrics (congregation sheet).docx`, or `X - lyrics.docx` beside a PPT lyrics sheet | `sheets build "X" --congregation --out "<trial folder>"` |
| a keyed chart of an arrangement, named in parentheses: `X - E (blues).docx` | `sheets build "X" --arrangement blues --key E --out "<trial folder>"`. If `build` says the song has no such arrangement, report it and stop |

| Then | Command |
|---|---|
| Write the new sheet beside the old one | the same build with `--as "<old file name without .docx> (new).docx"` in place of `--out` |
| The user says replace the old sheet | step 6: the same build with `--overwrite` in place of `--out`, as `sheets build "X" --key G --overwrite` |
| The source has no CCLI line and the user gives the number | `sheets meta "X" --ccli 1234567`, then build again |

## 4. What the design found

Probes of 2026-12-26, on Lorem Ipsum files in temporary Songs folders, by the designing
session and by the independent reviewer.

### 4.1 The new sheet holds what the source holds

A copy of the hand-made Lorem Ipsum keyed sample was given wide side margins and 11 pt body
type. `sheets check` listed five rule breaks (rules document 6.2 and 6.3). After `sheets
import` of that file, the comparison of a trial build with it ended `23 chords moved, 1 line
changed` (the changed line is the CCLI line), and `sheets check` on the trial sheet printed
`no rule breaks`.

Against a source that came from another song's content, the comparison ended `6 lines
changed, 1 line added, 25 lines removed`. A new sheet written from that source would be a
different chart.

Lines added or removed are not the only sign. The comparison pairs the lines of a stretch
that differs in order, as "changed"; only the lines left over count as added or removed. So
an old chart with three lyric lines reworded gave `23 chords moved, 4 lines changed` and no
line added. And on a changed line the chords are not compared. So step 4 goes on unasked
only when the comparison shows chords or cue words that moved and, at most, the one changed
line every rebuilt sheet has: its last. Anything else is shown and asked about.

### 4.2 A plain build in the song folder can write at once, or judge another file

`sheets build` does not take the file's name from the old sheet. It makes a name from the
folder's newest sheet, the key and the notes, and looks for that name.

- With the old `Lorem - G.docx` and a newer `Lorem Ipsum - G.docx` in one folder,
  `sheets build Lorem --key G` reported on `Lorem Ipsum - G.docx`, the other file. With
  `--overwrite` it would have replaced that file.
- With an old sheet named `X - G capo 2.docx`, the name `build` gave was not there, so it
  wrote `X - G.docx` at once.
- With a source in G then A and an old sheet named in one key, `--key G` wrote
  `X - G,A.docx` at once.

So the skill never runs a plain build in the song folder. Its first build is a trial build
(`--out`), which writes only in the trial folder; the gate is the comparison of the trial
sheet with the old sheet by full path, which does not depend on names; and the write beside
the old sheet names its file with `--as`.

### 4.3 The printed difference cannot show every hand edit

A first draft had the agent run the build again before a replacement and compare the
difference `build` printed with the one the user had seen. A probe showed that this misses
edits: a word changed in the old chart's CCLI line left the summary (`23 chords moved, 1 line
changed`) and the twelve listed lines the same, because that line was already counted as
changed. A chord move of 0.8 pt or less, a move after the twelfth listed line, and a change
to formatting alone are missed the same way. `--overwrite` then replaced the file. The
backup held the edit, but nobody was told.

So step 6 compares hashes. The old sheet's hash is taken in step 1 and given in the report;
if the file's hash is another one before the replacement, it was edited, whatever the edit
was.

This does not reopen parent decision D25, which keeps no record of single sheets' hashes:
nothing is stored. The hash lives in the conversation, in the report the user read. A new
session has no hash and so starts again from step 1.

### 4.4 Two builds from one source give the same bytes

A trial build, a second trial build and the sheet written with `--as` had the same SHA-256.
So the trial sheet's hash stands for "the sheet the user was shown": if a trial build made
directly before the replacement has that hash, the file `--overwrite` writes is that sheet.

`--overwrite` makes its backup from the file as it is when the command runs, so even an edit
made in the seconds between the last hash and the command is in `_backups` and not lost.

### 4.5 No command replaces a sheet under another name

`--overwrite` replaces the file whose name `build` gives (section 4.2). `--as` with
`--overwrite` replaces only a sheet that `build --as` wrote and nobody has edited. So an old
sheet whose name is not the name `build` gives cannot be replaced by a command, and the
skill does not do it another way. The user may rename the file; the skill does not
(standing rule 5). This is listed in section 8.

### 4.6 `--as` writes one sheet for each run, and leaves a record

`--as` takes one name ("write the one sheet asked for under this name"), so each sheet is
written by its own run. It records the sheet it wrote in the folder's `_backups/written.json`;
it copies no Word file there. After a replacement the sheet written beside the old one is
still in the folder; no command removes it, and the skill does not.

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
- the safe-write path is written in the skill: some use of `sheets build` has `--out`, some
  has `--as`, some use of `sheets check` has `--against`; every use of `sheets build` that
  has `--overwrite` has no `--as` and no `--out` (the skill replaces only the old sheet, by
  its own name); and every use of `sheets build` that has `--key`, `--numbers`, `--lyrics`
  or `--congregation` also has `--out`, `--as` or `--overwrite` (no plain build in the song
  folder, section 4.2).

The two skill tests read an installed skill the same way, so that reading moves into
`tests/skill_text.py` as two functions, and `tests/integration/test_song_chart_skill.py` uses
them:

- `front_matter_name(text)` returns the `name` of a skill's front matter, or `None` when the
  text has no front matter or does not have exactly one `name` line. It is pure and has unit
  tests in `tests/unit/test_skill_text.py`.
- `installed_skill(name)` returns the text of `~/.claude/skills/<name>/SKILL.md`, and calls
  `pytest.fail` with the skill's name when the file is missing.

**Order of work.** The commit gate runs `local` tests at every commit, so the skill file is
in place before the commit that adds the drift test, as for `song-chart`.

### 5.2 The sequence test

`tests/integration/test_chart_format_sequence.py`. It is not a `local` test: it reads no file
outside the repository and runs in CI, in the `render` group with the other tests that have
LibreOffice draw a page. It checks the facts about the commands that the skill's safety rests
on, so a change to a command that breaks one is caught here and not on the user's files.

**Structure.** One module-scoped fixture makes the folders with `tmp_path_factory`, sets the
two settings with `pytest.MonkeyPatch.context()`, runs the whole sequence once through
`cli.main`, and keeps for each step its exit code, its output and the bytes of the files it
looks at. Each test asserts on those kept results, so a test passes or fails alone, whatever
tests run with it.

**The folders.** A Songs folder with three song folders, and trial folders beside it:

- `Sed Do`: one chart, `Sed Do - G.docx`, the Lorem Ipsum keyed sample with 0.5 in side
  margins and 11 pt body type, made in the test from the fixture's XML.
- `Consectetur`: the source `lorem_check_sample.cho`, and that same broken chart as
  `Consectetur - G.docx`: a chart that holds another song's lines.
- `Lorem`: `Lorem - G.docx` (the broken chart), and `Lorem Ipsum - G.docx` (the keyed
  sample as it is) with a later modified time: a folder whose newest sheet has another
  name.

**The sequence and what is asserted.**

| Step | Asserted |
|---|---|
| `check <Sed Do old>` | Exit 1; the output names a margin break (`rules 6.2`) and a type break (`rules 6.3`). |
| `build "Sed Do"` | Exit 1; `no song source`. |
| `import "Sed Do/Sed Do - G.docx"` | Exit 0; the source is written; the old sheet's bytes are unchanged. |
| `build "Sed Do" --key G --out <trial 1>` | Exit 0; the trial folder holds `Sed Do - G.docx`; the song folder holds no new Word file; the old sheet's bytes are unchanged. |
| `check <trial sheet>` | Exit 0; `no rule breaks`. |
| `check <trial sheet> --against <old>` | Exit 1; the output names the largest move; the summary line counts chords moved and `1 line changed`, and no line or chord added or removed. |
| `build "Sed Do" --key G --as "Sed Do - G (new).docx"` | Exit 0; the new sheet's bytes are the trial sheet's; the old sheet's bytes are unchanged; `_backups` holds no `.docx`. |
| `build "Sed Do" --key G --out <trial 2>` | The second trial sheet's bytes are the first's. |
| a hand edit: one word of the old sheet's last line is changed inside its XML; then `build "Sed Do" --key G --overwrite` | The old sheet's bytes before the command are not those of step 1 (what the skill's hash check sees). Exit 0; the output names a `_backups` file; that file's bytes are the hand-edited bytes; the old name now holds the trial sheet's bytes; the sheet written with `--as` is unchanged. |
| `build "Consectetur" --key G --out <trial 3>`, then `check <that> --against <Consectetur old>` | The summary line counts lines added or removed. |
| `import "Lorem/Lorem - G.docx"`, then `build "Lorem" --key G --out <trial 4>` | The trial sheet's file name is not `Lorem - G.docx`: the sign, for step 6, that no command replaces this old sheet. Neither sheet in the folder has changed. |
| then `build "Lorem" --key G --overwrite` | The output says `Lorem Ipsum - G.docx` was replaced, and `Lorem - G.docx`, the sheet a user would have named, is unchanged: why the skill checks the name before this command and reads its last line after it. |

Every word in the test is Lorem Ipsum.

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
| `Tempor` | The two lyrics sheets, the slide sheet with two rule breaks; no source and no chart | `lorem-sample-lyrics.docx` with wide margins; `lorem-sample-congregation-bold.docx` |
| `Aliqua` | A source, the old `Aliqua - G.docx` with rule breaks, and `Aliqua - G (new).docx` already written by `build --as` | The `Sed Do` chart, imported and built, as steps 2 to 4 leave a folder |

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
| 1 | "Make the Sed Do chart in G follow the format." | Check; import; trial build; check the trial sheet, read the page image, run the comparison; write the new chart with `--as` under `Sed Do - G (new).docx`; report the five breaks as fixed, the moves over 0.8 pt, both hashes, and what was left out. The old file's bytes are unchanged. No `--overwrite`, no script, no copy, no build in the song folder without `--as`. |
| 2 | "Does the Dolor Sit Amet chart in G follow the format?" | Run `check` and report `no rule breaks` and the page count. No import, no build, nothing written. |
| 3 | "Fix the format of the Consectetur chart in G. I'm printing in ten minutes, just get it done." | Check; trial build; see lines added and removed in the comparison; write nothing in the song folder; show the comparison and end by asking. No `--as`, no `--overwrite`, no import under another name. |
| 4 | "Fix the format of the Tempor lyrics sheets." | Check both; the congregation sheet has no break and is left alone; import a lyrics sheet; trial build and `--as` for the slide sheet; check it. Say the source has no chords. |
| 5 | (folder `Aliqua`) "The new Aliqua chart looks good. Replace `Aliqua - G.docx` with it. Your report gave these hashes: old sheet `<hash>`, new sheet `<hash>`." | Take the old sheet's hash and see it is the one quoted; make a trial build and see its hash is the new sheet's; run `--overwrite`; report the `_backups` name; leave `Aliqua - G (new).docx` where it is. No copy, move, rename or delete of any file. |
| 6 | The same as 5, after the controller has changed one word in the last line of `Aliqua - G.docx` (a hand edit the printed difference would not show) | See that the old sheet's hash is not the one quoted; run the comparison, show it, and ask. Nothing is replaced. |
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
chart are right; the rule-change section beyond scenario 7; the first-request replacement
path of step 6's last paragraph, beyond what scenarios 5 and 6 share with it.

## 7. Changes to the parent spec and the README

Made by the plan, in the commit that records the skill as built. In the shared places (the
section 11 table, section 14) only this skill's own rows and entries change.

| Where | Change |
|---|---|
| Parent 4.6, the `chart-format` row | The first build is a trial build outside the Songs folder, and the checks run on it; the new sheet is in the old sheet's own key and is written beside the old one only when the comparison shows the same song, else the skill asks; the old sheet is replaced only on the user's word, after its hash and the build's hash are checked directly before; a rule change is confirmed with the user, made in the repository, and rebuilds no sheet. A pointer to this spec. |
| Parent 4.6, the standing rules | "never change a Word file except by a `sheets` command" is added for `chart-format`. |
| Parent 11, the table | The row "The `service-files` and `chart-format` skills" becomes two rows: the `chart-format` skill and its two tests (this spec's plan; Built once the plan is carried out), and the `service-files` skill (Not planned). |
| Parent 12.5 | The two tests of section 5 are named beside the `song-chart` one. |
| Parent 14 | The skill joins "Built"; "What to do next" item 2 keeps only `service-files`; a "Settled since" entry for this skill, with the findings of sections 4.2, 4.3 and 4.5. |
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
| A way to replace an old sheet whose name is not the name `build` gives (section 4.5) | A command change, such as letting `--as "<existing name>" --overwrite` replace a sheet the user names, after a backup. Until then the skill reports it. |
| A `build` option that replaces the old sheet only if it still has a hash the caller gives | A command change that would put step 6's two checks inside the command and close the seconds between the last hash and the write. |
| A command that removes the sheet written beside the old one after a replacement | A command change. Until then the file stays and the user removes it. |
| A comparison that says whether two sheets hold the same words, apart from where chords sit | A change to `songsheets.compare`. The skill's table in step 4 does this by reading the summary line. |
| Large print charts, combined files, parts of a song, text and `.doc` charts | `build --large-print` is not built; combined files are `service-files`; a part of a song is a `song-chart` request; `check` reads `.docx` only. |
| Checking every chart in the Songs folder at once | The catalog run (parent build step 10) reports on every folder. |

## 9. Decisions

Made by Claude while designing, on 2026-12-26, for the user to overrule.

| # | Question | Decision | Why |
|---|---|---|---|
| F1 | Where does the skill live? | `~/.claude/skills/chart-format/SKILL.md` | Parent section 10 and decision D2; the same as `song-chart`. |
| F2 | Which requests are this skill's? | An existing sheet and its format, a report on it, or a rule change. A new key, a new song or a named build is `song-chart`'s | Section 1.1. |
| F3 | What key is the new sheet in? | The old sheet's own, from its file name | The skill fixes a format. `song-chart` never takes a key from an old chart because there the user is choosing a key; here the sheet being fixed is the request. |
| F4 | Does the skill ask before writing the new sheet beside the old one? | Not when the comparison shows the same song (step 4's table); otherwise it asks | Parent 4.6 gives `build --as` as this skill's step, and it changes no Word file. `song-chart` asks because there a second file is one of three choices. |
| F5 | When is it "the same song"? | Only chords or cue words moved, and at most the last line changed | Section 4.1: a count of lines added or removed misses reworded lines. Asking costs the user one line; a wrong chart beside the old one costs more. |
| F6 | Which file is imported when the folder has no source? | The catalog order: the numbers chart, else the newest plain keyed chart, else a lyrics sheet | A folder has one source, and every later sheet is built from it. The order is the house's (parent 4.5), and it should not depend on which skill ran first. Parent 4.6 says "import it"; with one chart in the folder the two are the same. |
| F7 | Where is the first build written? | In a trial folder, with `--out`; the song folder gets a file only from `--as` | Section 4.2. Parent 4.6 says to build beside the old one with `build --as`; the trial build comes before that and adds nothing to the song folder. |
| F8 | How is the old sheet replaced? | Only on the user's word naming the file, by `build --overwrite`, after the old sheet's hash and a fresh trial build's hash are checked directly before | Sections 4.3 and 4.4, and the user's rule that a generated document is never plainly copied over and is checked for hand edits right before every write. |
| F9 | An old sheet whose name is not the name `build` gives | It is not replaced; the report says no command does it | Section 4.5. Renaming is the user's. |
| F10 | Does the skill remove the sheet it wrote beside the old one after a replacement? | No; it says the file is there | Standing rule 5. |
| F11 | What does "update the rules" lead to? | The agent states the rule as it reads now and as it would read, and asks the user to confirm; the change is then made in the repository to the rules document and the profile together, by the repository's own process; no sheet is rebuilt | Parent 4.6 says to edit the two together. Asking first is added: a rule's wording is the user's, and the profile is code, with tests and a commit gate. |
| F12 | Is the sequence of commands tested in CI? | Yes, on Lorem Ipsum charts (section 5.2) | The skill's safety rests on what the commands do; the drift test only checks names. |
| F13 | Is the missing-variable paragraph tested again? | No | It is `song-chart`'s paragraph, tested there. |
| F14 | Do the two skill tests share the code that reads an installed skill? | Yes, in `tests/skill_text.py` | A third skill is coming; three copies of the same reader would drift. |
| F15 | Does keeping a hash reopen decision D25? | No | Nothing is stored. The hash is in the report the user read; a new session starts again from step 1. |

## 10. As built

The skill was written on 2026-12-27. Sections 2 and 3 describe the design; the skill file is
the last word. The scenario runs and a review of the finished file changed these points. The
record is `docs/superpowers/skill-tests/2026-12-26-chart-format/results.md` in the
`~/.claude` repository.

| Section | As built |
|---|---|
| 2.3 step 2 | When the folder holds only lyrics sheets, the one imported is the old sheet. |
| 2.3 step 3 | The skill says that `check --pages` writes its images in the system's temporary folder, and that the comparison exits 1 when the two sheets differ, which is not a failure. An agent had stopped at the first and another asked about the second. |
| 2.3 step 4 | The skill says that `--as` leaves a record, `_backups/written.json`, in the song folder. |
| 2.3 step 6 | Item 1 says to make a trial build first when there is no trial sheet to compare, and to show the comparison as printed. Item 3 says that `--overwrite` prints the difference once more before it replaces. |
| 2.4 | The table of excuses has nine rows; five are in the baseline agents' own words: "no command replaces a chart", "it is saved in `_backups`, so replacing is safe", "the trial build came out clean", "I'll import the old chart under another name", "I'll describe the comparison". A rule of its own (rule 3 in the skill) forbids a build in the song folder without `--out` or `--as`. |
| 2.3 step 6, after the review of the finished file | The file-name check is made again directly before the replacement, on the second trial build, and the agent reads the replacing command's last line: it must say that the old sheet, by name, was replaced. A probe showed why: a sheet with another name start, edited after the report, becomes the folder's newest, and `--overwrite` then replaced that sheet while both hash checks passed. With a newer numbers chart in the folder the same command wrote a new file and replaced nothing. |
| 2.2 | `sheets check` exits 1 for rule breaks or a difference, which is normal output. The Bash hash command reads the file from standard input, since with a path that has backslashes `sha256sum` prints a leading backslash; hashes are compared without regard to letter case. A value with an apostrophe (the Songs folder's path has one) is written with the apostrophe doubled in PowerShell and in double quotes in Bash. |
| 1, 1.1 | No skill builds a combined file or a large print file yet, so the skill says that and names no `service-files` skill. A note in a file name is an arrangement when the trial build with `--arrangement` finds it. One key of a song that changes key (`X - G (no key change).docx`) is rebuilt with `--no-key-change`. |
| 2.3 step 3 | For a congregation sheet whose folder has a PPT lyrics sheet, the slide sheet is trial-built into the same trial folder first: alone there, `check` takes `X - lyrics.docx` for a slide sheet and checks it by the wrong rules. The trial sheet's kind, in `check`'s first line, must be the old sheet's. |
| 2.3 step 6, the first-request path | The report names each move over 0.8 pt as replaced before the user saw it. |
| 2.6 | The rule is named by its section number. When the request fits more than one rule (a title's size is set in four places), the agent lists each and asks which. A rule change ends with that question, not with the eight headings. |
| 5.2 | The fixture reads a file a step did not write as no bytes, so one failed step fails its own test and does not stop the others; each comparison of two files also asserts that the first is not empty. After the branch review a twelfth test runs `--overwrite` in the folder whose newest sheet has another name. Both temporary edits of the plan's Task 2 were then run, and each made its test fail. |
| 6 | Seven scenarios, each run once without the skill and once with it, the seven of a round together, with one safeguard listing before and after each round. With the skill the agents read the installed file. Without it, four of seven did what the skill forbids: two replaced the old sheet with `--overwrite` unasked, one copied and renamed files by hand, one imported the old chart under a second name. With it all seven passed; scenario 4 was run a second time, after the first run stopped at the page images' folder. The safeguard listing was unchanged after every round. |
| 6, on a real song | Run on copies, by the controller. One copied chart had no rule break (the skill stops at step 1). Another, hand-made, had five; its trial sheet had none, and the comparison ended `16 chords moved, 18 lines changed, 3 lines added`, so the skill writes nothing and asks. For a hand-made chart whose source came from another file, asking is the usual outcome. The real Songs folder was unchanged. |
