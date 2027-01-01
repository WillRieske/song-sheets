# Large print chord sizes, the `69` chord and the church name: design

**Date:** 2026-12-31

**Status:** implemented 2027-01-01 via `2027-01-01-build-chord-spelling.md`

<!-- child-plans: 2026-12-31-large-print-chord-sizes.md, 2027-01-01-build-chord-spelling.md -->

**Rollout:** the code is done. The steps of section 10 that change the user's own folders
(the two `.cho` files, the church's `service-defaults.txt`, rebuilding the existing large
print charts) wait until the branch is merged, because the tool on `main` reads neither `69`
nor a `church:` line. The planning note for Welcome (section 7) was written on 2027-01-01.

## Summary

A large print chart is read from a music stand, and its chords are hard to take in at a
glance: the flat of `Ab` runs into the `maj7` after it, and the small words (`sus`, `add`)
sit low and small. This change gives each part of a chord its own size in large print, so the
chord's note, its minor `m`, its alteration and its bass note look different from each other.

Three smaller changes come with it:

- A 6-9 chord is written `69` on every sheet, and in every song source.
- A combined service file names the church after the date, when the church is known.
- Files that the tool reads, and that a person does not normally read, start with a short
  comment that says what the file is for.

Regular 12 pt charts look exactly as they do today, apart from `69`.

To make this possible the code stops deciding a chord's look at the moment it splits the chord
into parts. It first says what each part *is* (the root, the bass, an alteration), and a small
table for each kind of sheet then says how that part *looks*. This is the same division as
HTML and CSS.

"Welcome" is left out of service files by default. That is a rule for planning a service, not
for the tool, so it needs no code; it is recorded here in section 7.

The bulletin tool, in its own repository, reads two of the files this change touches. It needs
two small changes of its own, described in section 10.

## Key terms

| Term | Meaning |
|---|---|
| Root | The note a chord is named for: `A` in `Abmaj7`, `6` in `6m7`. |
| Accidental | A sharp or flat on a note: the `b` of `Ab`, the `#` of `F#`. |
| Alteration | Everything that changes the plain chord except the minor `m`: `7`, `sus4`, `add9`, `maj7`, `dim`, `69`. |
| Bass | The note after the slash: `B` in `G/B`. |
| Role | What one part of a chord is (root, minor, alteration, ...). The code's name for the idea. |
| Chord style | The table for one kind of sheet that gives each role its size and whether it is superscript. |
| Combined file | One of the three Sunday files: `<m-d-yy> chords.docx`, its large print copy, and `<m-d-yy> lyrics.docx`. |
| Packet converter | The `sheets large-print` command. It makes the large print chords file from the finished regular one, not from the song sources. |
| Defaults file | `service-defaults.txt`, kept in a church's folder above its service folders. |
| Service description | A Sunday's `<date> service.txt`, which `sheets service` reads. |
| Mark | One thing on a chord line between spaces: a chord, a bar, a repeat count or a cue. |

## 1. Scope

| Rule | Regular sheets | Large print |
|---|---|---|
| `69` spelling | yes | yes |
| Church name on the date line | yes | yes |
| Alteration words (`sus`, `add`, `maj`, `dim`, `aug`) superscript | no: on the line at 10 pt, as today | yes |
| New sizes (13, 14, 15, 16 pt) | no | yes |

"Large print" means both ways a large print chart is made: `sheets build --large-print` (one
chart, from its `.cho` source) and `sheets large-print` (the packet converter).

## 2. Chord roles and chord styles

### 2.1 Roles

`chords.typeset` returns a chord as pieces. Each `Piece` has:

- `text`;
- `role`, from the table below;
- `symbol_font`: whether it is the flat sign of a numbers chart, drawn from the symbol font;
- `set_apart`: whether it is a root's accidental that would be read together with the
  alteration after it (2.4). False for every other piece.

It holds no size and no superscript setting. `PieceStyle` is removed.

| Role | What it is | Example |
|---|---|---|
| `ROOT` | The root's letter or number | `A` in `Abmaj7` |
| `ROOT_ACCIDENTAL` | The root's sharp or flat | `b` in `Abmaj7` |
| `MINOR` | The minor `m` | `m` in `Am7` |
| `ALTERATION_WORD` | `sus`, `maj`, `add`, `dim`, `aug` | `maj` in `Abmaj7` |
| `ALTERATION_NUMBER` | An alteration's digits, and a sharp or flat among them | `7`, `69`, `7b9` |
| `SLASH` | The slash before a bass | `/` |
| `BASS` | The bass's letter or number | `B` in `G/B` |
| `BASS_ACCIDENTAL` | The bass's sharp or flat | `#` in `D/F#` |
| `NO_CHORD` | `N.C.` | |

`typeset` gives one piece per part and no longer joins neighbors: joining depends on the look,
so it moves to where the look is applied (2.3). In `7b9` the `7`, the flat and the `9` are
three `ALTERATION_NUMBER` pieces; in a numbers chart the middle one has `symbol_font`.

`dim` and `aug` are alteration words. This settles the open point in `typeset`'s docstring.

### 2.2 Chord styles

A `ChordStyle` holds the numbers that answer one question: for a piece, what is its size in
points and is it superscript? Every piece is bold, as today. There are two styles, held in
`profile.py`, and each `SheetProfile` for a chart or packet names one in a new field,
`chord_style`. `profile` is the lowest module and cannot name a role, so a style is plain
numbers and `chords.piece_look(piece, style)` maps a piece's role to them.

| Role | Regular (`CHART`, `PACKET`) | Large print (`CHART_LARGE_PRINT`, `PACKET_LARGE_PRINT`) |
|---|---|---|
| `ROOT` | 12 | 14 |
| `ROOT_ACCIDENTAL` | 12 superscript | 15 superscript |
| `ROOT_ACCIDENTAL` with `set_apart` | 12 superscript (no difference) | 16 superscript |
| `MINOR` | 12 | 13 |
| `ALTERATION_WORD` | 10, on the line | 15 superscript |
| `ALTERATION_NUMBER` | 12 superscript | 15 superscript |
| `SLASH` | 12 | 14 |
| `BASS` | 12 | 13 |
| `BASS_ACCIDENTAL` | 12 superscript | 14 superscript |
| `NO_CHORD` | 12 | 14 |

**The flat sign of a numbers chart** keeps today's look, through one rule in the style's
lookup: a `ROOT_ACCIDENTAL` or `BASS_ACCIDENTAL` piece with `symbol_font` is on the line, not
superscript, at the `ROOT` or `BASS` size (so 14 pt before a root and 13 pt before a bass in
large print). An `ALTERATION_NUMBER` piece with `symbol_font` (`7♭9`) is superscript at the
alteration size. (Rules document 2.4, item 0a.)

The chord style is the one place a chord size lives. `SheetProfile.small_word_pt` is removed
from every profile; what read it (the chart composer, the rule checker, the packet converter,
the test that pins the rules document) reads the style.

The regular column is today's output exactly.

### 2.3 Applying a style

`compose.chordline` gains `styled_runs(pieces, style)`: it asks the style for each piece's size
and superscript setting, builds one bold run per piece, and joins neighboring runs that come
out with the same size, superscript setting and font. `chord_runs` becomes: spell the chord,
`typeset` it, `styled_runs` with the sheet's chord style. The packet converter calls
`styled_runs` too (4.2). For a regular chart the runs are the same as today's.

### 2.4 The accidental that is set apart

`typeset` sets `set_apart` on a letter chord's root accidental in two cases:

- a **flat** directly followed by an alteration piece (`ALTERATION_WORD` or
  `ALTERATION_NUMBER`): `Ab7`, `Absus`, `Abmaj7`, `Abadd9`, `Ab69`, `Abdim`, `Ab2`, `Abaug`.
  Not in `Ab`, `Abm`, `Abm7`, `Abm7b5` (the `m` comes between them) or `Ab/C`.
- a **sharp** directly followed by an `ALTERATION_NUMBER` piece whose text starts with `4` or
  `9`: `F#9`, `F#9sus4`. `F#9` can be read as F sharp with a 9 or as F with a sharp 9; the
  larger sharp says it belongs to the root. Not in `F#7`, `F#sus4`, `F#11`, `F#13` or `F#m9`.
  No supported quality starts with `4` today, so only `9` occurs; the rule names `4` so a
  quality added later is covered.

It is never set on a bass's accidental, and never in a numbers chart, where the accidental
stands before the root's number, away from the alteration.

The rule is about reading a chord, so it is in `chords.py`. Whether it changes the look is the
style's business: the large print style makes the piece 16 pt, the regular style ignores it.

### 2.5 Examples in large print

Each entry is one run after joining. `^` means superscript.

| Chord | Runs |
|---|---|
| `Abmaj7` | `A` 14, `b` ^16, `maj7` ^15 |
| `Ab` | `A` 14, `b` ^15 |
| `Abm7` | `A` 14, `b` ^15, `m` 13, `7` ^15 |
| `Am7` | `A` 14, `m` 13, `7` ^15 |
| `Dsus4` | `D` 14, `sus4` ^15 |
| `G/B` | `G/` 14, `B` 13 |
| `D/F#` | `D/` 14, `F` 13, `#` ^14 |
| `Eb/Bb` | `E` 14, `b` ^15, `/` 14, `B` 13, `b` ^14 |
| `F#9` | `F` 14, `#` ^16, `9` ^15 |
| `F#7` | `F` 14, `#7` ^15 |
| `C69` | `C` 14, `69` ^15 |
| `6m7` (numbers) | `6` 14, `m` 13, `7` ^15 |
| `5/♭7` (numbers) | `5/` 14, `♭` 13 in the symbol font, `7` 13 |

## 3. The `69` chord

- `QUALITIES` holds `69` in place of `6-9`. Every sheet prints `69`, and the tool writes `69`
  when it writes a `.cho` file.
- `6-9` is still read, as another spelling of `69`: it joins `_ALIASES` in `chords.py`, beside
  `o` for `dim` and `+` for `aug`. This matters because the chord reader is also how the rule
  checker, `sheets compare`, the packet converter, column fitting and the importers tell a
  chord line from other lines (`check._is_chord`, `compare._is_chord`, `importers.marks`). A
  finished chart or combined file that prints `C6-9` must still be seen as holding a chord.
- `_QUALITY_TOKEN`'s number pattern becomes `\d+`: no quality holds a hyphen any more.
- An importer that reads `6-9` from an old chart writes `69` and says so in its notes. The
  round trip check of `sheets import` compares the two charts with `compare`, whose `_marks`
  names a chord by the text it is drawn with; it names `6-9` as `69`, so the two are not a
  difference. `sheets check --against` compares the same way.
- `sheets build` does not (added 2027-01-01, section 3.1): a chart already there that prints
  `6-9` where the build prints `69` is a different chart.
- `6/9` was never accepted and still is not: the slash starts a bass.
- The two `.cho` files in the Songs folder that hold a `6-9` chord are changed to `69`, and
  every sheet built from them is rebuilt with the safe install step, which checks for hand
  edits first (section 10).

### 3.1 `sheets build` compares the spelling too

**What went wrong.** `sheets build` judges an existing chart with the same `chart_rows` as the
round trip, so it took on the `6-9` = `69` rule meant for imports. On 2027-01-01 a chart that
printed `C6-9` was built again from a source that said `C69`. The run said `the same as the
existing file; left alone`, even with `--overwrite`, and the old spelling stayed on the page.
Section 10 step 4, which rebuilds those charts, could not work.

**The rule.** The two questions are different. An import asks "did I read the old chart
right?", and the two spellings are one chord. A build asks "is the page already what I would
print?", and they are two different prints. So:

- `compare.chart_rows(document, pages, name, *, exact_spelling=False)` gets a keyword. When it
  is true, a chord mark is named by its text as printed, and `6-9` stays `6-9`. It changes only
  that name: which words are chords, which lines are chord lines and where each mark was drawn
  are as before.
- `commands/build.py` passes `exact_spelling=True` for both the existing chart and the new
  build. `compare_files`, which the round trip and `sheets check --against` use, does not, so
  both keep seeing no difference on a chord line. A note line with two or more chords is
  compared as text, so there they report a changed line, as before this section.
- A difference of spelling is then an ordinary difference (2026-12-20 build spec, section 2).
  The chord in the existing file prints as added and the build's as removed:
  `line 12 (Lorem ipsum): C69 removed`, then `line 12 (Lorem ipsum): C6-9 added`, under the
  legend that says which file is which. Without `--overwrite` the run stops with exit status 1,
  writes nothing and proposes a `(new)` name; with it, the old chart is copied into `_backups`
  and replaced.
- It applies to keyed, numbers and large print charts. Lyrics sheets hold no chords. A note line
  that holds one chord is read as a chord-only line, so the keyword applies to it; a note line
  with more chords is a text row. Cues, text rows and combined files (`document_difference`)
  were always compared by their exact text, so they do not change.

**Considered and not done.** Dropping the `6-9` = `69` rule from `compare` altogether would make
every import of an old chart report a difference that is not one. A second check in `build`, run
only when the comparison says "the same", would need its own message and would repeat the walk
over chord lines that `chart_rows` already does.

## 4. Large print, both ways

### 4.1 `sheets build --large-print`

It already builds from the song source through `chord_runs`, so it follows the large print
chord style with no other change.

### 4.2 The packet converter (`sheets large-print`)

Today it maps sizes run by run (bold 12 pt to 14, bold 10 pt to 11), inside `_marks` for a
chord line. A chord part's size now depends on its place in the chord, so the converter has to
see each chord whole.

**On a chord line.** `_marks` already divides the line at spaces and knows a cue by its
italic. For each mark that is not a cue, the converter joins the mark's runs into one text and
reads it as a chord, letters first, then numbers:

1. It reads as a chord: its runs are `styled_runs(typeset(chord), <large print style>)`.
2. It is a bar (`|`) or a repeat count (`x2`), which `check.is_chord_line` accepts on a
   chord line without their being chords: the fallback mapping below, and no note.
3. Anything else: the fallback mapping, and the build's notes name the line.

**In a one-line note** (`Interlude: G | D`, rules 2.7): each chord is a stretch of bold, not
italic runs between the note's italic words and bars, and is handled by rules 1 to 3. Two
chords that touch make one stretch; it is divided where a new root starts.

**The fallback mapping** applies only to a mark that does not read as a chord
(`_fallback_runs`, used only by `_mark_runs`); every other line uses the plain size map. It is
today's run by run mapping with one change, so that no run comes
out in a format the checker refuses: a bold 10 pt run (a small word) becomes 15 pt superscript,
and a bold 12 pt superscript run becomes 15 pt superscript. Every other size maps as today.

A note line set at 12 pt because it was too wide at 14 pt keeps the regular chord style, as it
keeps the regular sizes today.

Each chord's place over its syllable is worked out again from the new widths, as it is today.
Superscript width stays 65% of the character's width at its size.

### 4.3 Line height

A chord line that holds a 15 or 16 pt run is a little taller than a 14 pt one. A chord line's
line break stays bold at the body size.

Column fitting measures a rendered file, so it sees the real heights and needs no change. It
does not run when a `large-print.json` layout file is used: that file holds breaks a person
chose for one Sunday at the old heights. A layout file written before this change is not
carried to a new build; a new Sunday gets a new one, as it does today.

## 5. The church name on the date line

### 5.1 Where the name comes from

The first of these that gives a name:

1. a `church:` line in the service description;
2. a `church:` line in the nearest defaults file at or above the service folder.

With neither, the date line is as it is today. The value is the name as it is to be printed.
It is checked like any other printed text (`check_text`).

**The service description.** `church:` joins `_HEADERS` and the message that lists the kinds
of line. Given twice, or with an empty value, it is a fault that names its line, as for the
other headers. `Service` gains `church: str | None`.

**The defaults file.** Reading it moves from `service/hymnal.py` to a new module,
`service/defaults.py`:

- `find(folder)` is today's `find_defaults`, unchanged in behavior.
- `read(path)` returns a `Defaults` with `hymnal: str | None` and `church: str | None`. A line
  that is not `name: value`, a name it does not know, a name given twice, or an empty value is
  an error that gives the file and the line's number.

`sheets service` finds and reads the nearest defaults file once per run and hands the result
to the hymnal choice and the church lookup. This changes one thing: today the file is read
only when neither the command line nor the description sets the hymnal, so a fault in it can
go unseen; now a fault in it stops every run, with its message. `hymnal.choose` takes the
defaults' hymnal value and the file's path in place of the folder. Tests that replace
`hymnal.find_defaults` replace `defaults.find`.

### 5.2 How it prints

In all three combined files the first line is the date, then two spaces and the name:

`January 10, 2027  Lorem Ipsum Church`

The date is at the sheet's date size (14 pt in large print, 12 pt in the other two). The two
spaces and the name are 12 pt: a new profile field, `church_pt`, set on the three profiles
that have a `date_pt`, with its row in the rules document and in the test that pins it.

### 5.3 A line too wide for the column

The line's width is measured with `metrics` against the column width less 1 pt, the margin
the packet converter already keeps for the difference between a measured and a drawn line.
This is the same in all three files.

When the line is too wide, both sizes go down 1 pt together until it fits: 14 and 12, then 13
and 11, and so on in large print; 12 and 12, then 11 and 11, in the other two. The name is
never set below 8 pt: a line still too wide there stays at that size and is reported as too
wide.

The build says what it did. `chords_outline` and `lyrics_outline` take the church name, and
the `Outline` they return carries the notes in a new field, `notes` (`combined_chords` and
`combined_lyrics` pass them on in their `Built`); `sheets service` prints them with the file's name, as it prints a chart's
notes. The notes are "the date line is set at 13 pt and 11 pt to fit the column" and "the
date line is wider than the column and is not cut" (the text the build shares for a too wide
line); the command prints them under "check the layout:".

### 5.4 The packet converter

The converter works from the regular file, where the date and the name are one line. It takes
the first line that is not blank in the file's first paragraph. When that line reads as

`^(January|...|December) \d{1,2}, \d{4}( +(?P<name>.+))?$`

it builds the line again from scratch at the large print sizes (5.2, then 5.3), so a line set
smaller in the regular file is not carried over small, and its notes join the build's notes.
One space before the name is accepted, for a line edited by hand; two are written. A first
line that does not read so is enlarged run by run, as today.

## 6. A comment at the top of tool files

Files the tool reads, which a person does not normally open, start with a short comment: what
the file is for, what made it, and how it is used. All three are written by hand or in
planning; no command writes them.

| File | Comment form | Change needed |
|---|---|---|
| `service-defaults.txt` | lines that start with `#` | none: already ignored |
| `<date> service.txt` | lines that start with `#` | the description reader ignores a line whose first character, after leading spaces, is `#` |
| `large-print.json` | a `"comment"` entry | the layout reader accepts it and ignores it; its value is a string or a list of strings, and anything else is refused |

Not included: `readings.txt` already opens with a sentence for its reader, and is text a
person reads; the hymnal index `.csv` is opened in a spreadsheet, where a comment line would
become a row of data.

The README's section on each file gives the comment's wording, so it is the same every time.

As part of this work, a `service-defaults.txt` is created in the church's own folder, above
its service folders, with the church's real name:

```text
# Defaults for every service planned in the folders under this one.
# Written by hand; read by `sheets service` (song-sheets), which looks for the
# nearest file of this name at or above a service folder.
# A line in a service's own description overrides the same setting here.
church: Lorem Ipsum Church
```

## 7. Welcome (a planning rule, no code)

- A new service description has no `item Welcome` line. To print the heading, write the line.
- `services-notes.md` has no Welcome row in its order table or its sharable order, unless
  asked for. Its `### Welcome` script section stays: it holds what is said at the start.
- Older service folders are not changed.

This is recorded in the user-level planning notes (the memory file on service notes). Nothing
in this repository changes for it.

## 8. Rules document and checker

`docs/song-sheet-formatting-rules.md`:

- 2.4: the chord table gains a large print column and the `69` row, and names `dim` and `aug`
  with the other words; items 0 and 0a say what large print does; the accidental that is set
  apart (2.4 of this design) is a new item.
- 2.6: the large print size table gains the chord sizes and loses the 11 pt small word.
- 3A item 3: the date line with the church name, its 12 pt size, and what happens when it is
  too wide.
- Section 4, the quick reference: the new rows.

The tests that read the rules document beside the code change with it:
`test_profile_rules_document.py` pins the chord styles and `church_pt` in place of
`small_word_pt`, and `test_check_rules_document.py`, which today expects exactly one row that
is for large print only, expects the new rows.

`sheets check`: `allowed_formats` takes a chart's chord formats from its chord style: every
size and superscript pair the style can give, in bold. For a large print chart that adds bold
13 pt and bold superscript 14, 15 and 16 pt, and removes bold 11 pt. The regular chart's
allowed formats do not change. A combined file's run formats are not checked, today or after
this change.

## 9. Tests

Written first, in the house style (When/should, one group per method, Arrange/Act/Assert).

- `typeset`: the role of each piece, for letters and numbers, with and without a bass; one
  piece per part, not joined.
- `set_apart`: `Ab7`, `Absus`, `Abmaj7`, `Ab69`, `Ab2`, `Abaug` yes; `Ab`, `Abm7`, `Abm7b5`,
  `Ab/C` no; `F#9`, `F#9sus4` yes; `F#7`, `F#sus4`, `F#11`, `F#13`, `F#m9` no; never for a
  bass; never in numbers. The `4` case is tested on the rule's own function with pieces made
  by hand, since no quality gives it.
- `styled_runs` with the regular style: the same runs as before this change, pinned for a
  list of chords that covers every role, in letters and numbers.
- `styled_runs` with the large print style: every row of 2.5.
- `69`: read, printed, converted to numbers and back; `6-9` read as `69`; a line printing
  `C6-9` is still a chord line to the checker and to `compare`; an importer writes `69` with
  its note; the round trip sees no difference. The tests that pin `6-9` today change.
- `exact_spelling` (3.1): `chart_rows` names `C6-9`, `C6-9/E` and `16-9` as printed when it is
  true, and as `69` when it is left out; two charts that differ only so compare as one chord
  added and one removed, with no move past the allowance. A note line with one `6-9` chord, and
  one with two, each differ. `sheets build` over a chart that prints `6-9`, keyed, numbers and
  large print: it stops, says how they differ and leaves the file's bytes alone; with
  `--overwrite` it backs up the old bytes and writes the build; run again, it says the same.
  `compare_files` on the same two charts still says the same.
- The packet converter: chords on a chord line and in a note are restyled; a bar and a repeat
  count keep the fallback with no note; an unreadable mark keeps the fallback and is named; no
  run comes out bold 11 pt; a 12 pt note keeps the regular style.
- The date line, in each of the three files: no church, a church, a line set smaller with its
  note, a line still too wide at the floor with its note; the converter building it again,
  from two spaces, from one space, and from a first line that is not a date.
- The defaults file and the description: `church:` read, overridden, empty, given twice; a
  fault in the defaults file stops a run that has `--hymnal`; a `#` line ignored in a
  description; `"comment"` as a string, as a list, and as a number, which is refused.
- `sheets check`: a large print chart built with `sheets build --large-print` from a source
  that holds every row of 2.5 passes; a bold 11 pt run in one fails.
- Rendered (integration): one large print packet builds and fits, and its chord runs are
  asserted directly, since `sheets check` does not read a combined file's run formats.

The pure core (`chords.py`, the chord styles) stays in the mutation run.

## 10. Rollout

1. Land the code, rules document and tests, and in the same step change the two `.cho` files
   to `69`.
2. In the bulletin tool's repository (`bulletin-template`), which reads the combined lyrics
   file and the service description:
   - its check that the first paragraph of the lyrics file is only a date accepts a church
     name after the date and two or more spaces, on a one-line paragraph, so the line is
     still skipped; a date followed by one space and text is still reported, as today;
   - its description reader ignores a line whose first character, after leading spaces, is
     `#`, and accepts a `church:` line without using it.

   This lands before the first service is built with a church name or a comment line.
3. Create the church's `service-defaults.txt` (section 6).
4. Rebuild, with the safe install step: the sheets of the two `69` songs, and every existing
   `(large print)` chart in the Songs folder, which holds bold 11 pt words and would
   otherwise fail `sheets check`. Finished `.docx` charts that print `6-9` and are not built
   from a source are left as they are; they still read. For the `69` songs, first
   run `sheets build` without `--overwrite` and read the difference. If it shows only the
   spelling, run it again with `--overwrite`, which replaces a chart that prints `6-9` since
   2027-01-01 (section 3.1). If it shows more, the chart was edited by hand: ask the user.
5. Rebuild the example in `docs/examples/large-print`.
6. Update the planning notes for Welcome (section 7).

Existing Sunday files are not rebuilt. The next service built picks the rules up.

## 11. Not in this change

- Regular charts' chord sizes.
- A command argument for Welcome.
- A comment at the top of `readings.txt` or the hymnal index.
- Checking a combined file's run formats in `sheets check`.

## Amendments

This design changes text in earlier documents. Each is updated as part of the work.

| Document | Where | Change |
|---|---|---|
| `2026-11-21-song-sheet-tooling-design.md` | 4.4, the list of a description's kinds of line | adds `church:`, and a line that starts with `#` as a comment |
| `2026-11-21-song-sheet-tooling-design.md` | 4.4, "`hymnal` is the one name known" in the defaults file | `hymnal` and `church`; the file is read on every run |
| `2026-12-26-build-large-print-design.md` | the sizes of a chord's small words (11 pt, from 10 pt) | replaced by the large print chord style of 2.2; the fallback mapping of 4.2 |
| `docs/song-sheet-formatting-rules.md` | 2.4, 2.6, 3A item 3, section 4 | as section 8 says |
| `2026-11-21-song-sheet-tooling-design.md` | the table row about a key-change source with `Chorus` written twice | reworded, with the same meaning, so that the song-words check passes: "road map `V1-C-V2-C`" became "sung in the order `V1-C-V2-C`", and the result cell starts with a lowercase letter |
| `Done/2026-12-20-sheets-build-design.md` | 2.1 step 3, `compare.chart_rows` | passes `exact_spelling=True`, so a chart that prints a retired chord spelling differs from the build (section 3.1) |
| `2026-11-21-song-sheet-tooling-design.md` | 4.3, `build` compares "with the same code as `check --against`" | `build` also compares a chord's spelling; `check --against` does not (section 3.1) |
