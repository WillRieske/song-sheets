# `sheets catalog --dry-run`: design spec

**Date:** 2026-12-26

**Status:** design

**Parent spec:** `2026-11-21-song-sheet-tooling-design.md` (sections 4.3, 4.5, 7.2, 11 step 4,
12). It follows `2026-12-21-sheets-import-design.md` for how one file is read and for the
round trip.

## Summary

`sheets catalog --dry-run` walks every song folder in the Songs folder and reports what the
real catalog conversion (build step 10) would do there, without writing anything in the Songs
folder. It is build step 4: the report is reviewed with the user before the real run is
designed in detail.

For each song folder the dry run:

1. lists the folder's files by kind and picks the file the conversion would read, in the
   order of parent section 4.5;
2. reads that file with the importer already built, and reports its key, sections, section
   labels, header and CCLI details found, road map tokens, and everything the importer
   guessed, changed or left out;
3. builds the chart again from what was read and compares it with the original (the round
   trip);
4. reads every other chart in the folder (the variants) and says whether its chords are the
   same as the file read, or differ, in which case the real run would write an arrangement;
5. lists every subfolder and what the real run would do with it.

The report starts with totals (how many song sources and how many arrangements the real run
would write) and with tallies across the whole catalog: every section label, every road map
token, which header details are missing, and every kind of importer note. Those tallies are
"the labels and CCLI lines the importer must handle" of parent section 11.

Only `--dry-run` is built here. Without it the command refuses and says the real run is not
built yet.

## Key terms

| Term | Meaning |
|---|---|
| Song folder | A folder directly in the Songs folder or in a container folder, or a mashup folder inside one (parent 4.3; `service.songs.song_folders`). |
| Song source | The song's ChordPro file, `<folder name>.cho`, in its song folder (parent 4.1). |
| Chart by name | A `.docx` or `.doc` file whose name ends in `- #`, `- <key>` or `- <key>,<key>`, with or without a note (`importers.names.read_chart_name` gives a result). |
| Variant | A chart by name in a song folder other than the one read (parent 4.5). |
| Variant note | A note in parentheses just before the `- <key>` part of a chart's name: `Lorem (blues) - G.docx` (`importers.names.variant_note`). |
| Passed-over chart | A large print or partial chart (`importers.names.passed_over` gives a reason). It is read only when the folder has no better chart. |
| Arrangement | A second song source of the same song, `{x_arrangement: <name>}`: one per variant whose chords differ, and one per version subfolder. |
| Version subfolder | A folder inside a song folder that is not a mashup folder, is not on `profile.NEVER_READ_FOLDERS`, and holds a chart (parent 4.3). |
| Round trip | Import a chart, build it again from what was read, and compare the two as drawn (`commands.round_trip`). |
| Note | One thing the importer guessed, changed or left out (`importers.Note`). It names a place, never the words there. |
| Entry | A song folder's part of the report: one row in the table of folders and one block of detail. |

## 1. The command

```text
sheets catalog --dry-run [--report <file>]
```

- Without `--dry-run`: refused with "the catalog conversion itself is not built yet (build
  step 10); run `sheets catalog --dry-run` to see what it would do". Exit status 1. Nothing
  is read.
- With `--dry-run` and no `--report`: the report is printed to standard output and no file
  is written anywhere (parent 4.5).
- With `--dry-run --report <file>`: the report is written to that file and one line,
  `<file>: written`, is printed.

It needs `SONGSHEETS_SONGS` and `SONGSHEETS_CCLI_LICENSE`, as `sheets import` does (the
license number lets the importer report a CCLI line that names another license).

Exit status: 0 when the report was produced, whatever it says about single folders; 1 when
the command was refused or the report file could not be written.

While it runs it prints one line per song folder to standard error, `[12/236] <folder>`, so a
long run shows where it is. Standard output holds only the report or the `written` line.

### `--report` checks

They run before any folder is read, so a run of many minutes does not end in a refusal:

1. The path is resolved. A path inside the Songs folder is refused: "a dry run writes
   nothing in the Songs folder; name a report file outside it". (The real run's default
   report place, inside `__About, Other`, is for the real run.)
2. The path's folder must exist; a path that names a folder is refused.
3. A file that already exists must be a catalog report: its first line is the report's own
   first line (section 5). Any other existing file is refused, naming it, and nothing is
   written (parent 4.5).

Check 3 runs again just before the report is written, in case the file changed during the
run. A new file is written with `files.write_new`. An existing catalog report is replaced
without a backup and without `--overwrite` (parent 4.5: it is the tool's own file): the new
text goes to a temporary file in the same folder, named with `files.TEMP_PREFIX` and
`files.TEMP_SUFFIX`, and is moved over the old one with `os.replace`; a failure removes the
temporary file and leaves the old report.

## 2. Writing nothing in the Songs folder

The dry run must be read-only on the Songs folder in a way a test can prove.

- The catalog's own code only lists folders, reads file times and opens files for reading.
- No other program is ever pointed at a file in the Songs folder. An old `.doc` is copied
  into a temporary work folder (`render.process.work_folder`) and LibreOffice converts the
  copy. The round trip compares against a copy of the chart in a work folder too, since
  drawing a file opens it in LibreOffice, which can leave a lock file beside it.
- The only file the command can write is the `--report` file, which check 1 keeps outside
  the Songs folder.

Tests (section 8) take a listing of the fixture tree before and after a run: every path,
size, saved time and content hash must be the same, and no path may be added or removed.

## 3. What is in a folder

`catalog_folder.survey(folder, song_name)` lists what is directly in a folder and sorts it
into kinds, by name only. `song_name` is the song folder's name; for a version subfolder it
is the parent song folder's name, since the files there are usually named after the song.

| Kind | Which entries |
|---|---|
| Song source | A file named `<folder name>.cho`, in any letter case. |
| Other `.cho` | Any other `.cho` file. The report lists each one, with its `{x_arrangement}` name when it has one and can be read. |
| Chart | A chart by name (`.docx` or `.doc`, the file type in any letter case). Each has its `ChartName`, its variant note and its passed-over reason. |
| Text file | A `.txt` file. Whether it holds chords is known only by reading it. |
| Lyrics sheet | A `.docx` that `check.kind_from_path` calls a slide lyrics sheet or a congregation lyrics sheet (so in an older folder the plain `- lyrics` beside a `- PPT lyrics` is the congregation sheet). |
| Unrecognized Word file | Any other `.docx` or `.doc`. It is listed by name and never read: the conversion picks files by name, so a chart named some other way must be renamed or imported by hand, and the dry run is where that shows. |
| Lock file | A Word `~$` owner file or a LibreOffice `.~lock.…#` file. Listed, never opened. |
| Other file | Everything else, counted by file type (`2 .pdf, 1 .lnk`). |
| Subfolder | Each folder directly inside (section 6). |

Within a kind, files are ordered newest first by `sheet_names.newest_first_key` (saved time
to the second, then name).

## 4. Which file is read

The candidates, in order. The first one the folder has is read.

1. Numbers charts that have no variant note and are not passed over, newest first.
2. Keyed charts that have no variant note and are not passed over, newest first.
3. Text files, newest first. A text file that the importer refuses (it has no chord lines)
   is listed with that reason and the next candidate is tried. This is the one place a
   failed read moves on to the next candidate, because a text file is often notes and only
   reading it tells.
4. Charts with a variant note that are not passed over: numbers charts, then keyed charts.
5. Passed-over charts (large print, partial): numbers charts, then keyed charts.
6. The lyrics sheet: the newest slide lyrics sheet, else the newest congregation sheet
   (`import_song.folder_lyrics_sheet`). The source would hold words only.
7. Nothing. The entry gives the reason: which kinds of file the folder does hold.

Steps 4 and 5 put into an order what parent 4.5 says in words: a chart with a variant note
is a variant, and a large print or partial chart is read "only when the folder has no other
chart with chords".

A chart (steps 1, 2, 4, 5) that cannot be read is not replaced by the next candidate. The
entry says "could not be read" with the importer's reason, the folder counts as one the real
run would write no source for, and its variants are not compared. A silent second choice
would hide the problem the dry run exists to show.

The entry names the file read, the step that chose it, and every other candidate with why it
was not chosen ("an older numbers chart", "a keyed chart; the numbers chart is read first",
"a large print chart", "has the variant note blues").

**A folder that already has a song source** is left alone (parent decision D21). Its entry
says so, lists its files by kind, and reads none of them; its variants are not compared.
Its subfolders are still handled as section 6 says.

### Reading the file

- Options given to the importer: the reference key for a numbers chart
  (`import_song.reference_key`: the folder's newest plain keyed chart, else C), the license
  number, the lyrics sheet kind its name gives (`import_song.sheet_hint`), and the song
  folder's name.
- A `.doc` is copied to a work folder and converted there with LibreOffice
  (`render.convert`). A failure is "could not be converted from .doc" with the reason.
- The read is `importers.import_file`.

### What the entry says about the file read

- `read:` the file's name, the kind the importer found, "in numbers", "converted from .doc".
- `key:` the key and where it came from, in the words `sheets import` uses.
- `sections:` how many, and how many chords.
- `labels:` each section label in the order written. A label whose first word is not one of
  the rules document's labels (`importers.labels.read_label(...).known` is false) is marked
  "(not a house label)".
- `header:` which of composer, copyright, CCLI song number, tempo, time and road map were
  found, and which were not. The values are not printed.
- `road map:` each token and the section it names, found with `compose.roadmap.Resolver` as
  a build would: `V1 = Verse 1`; "no section, and needs none" for `I`, `E` or `O`; or the
  build's own message when the token names no section or more than one. A token the build
  matched by a guess is marked with the build's note.
- `notes:` every importer note, in full. Notes never hold a song's words.
- `left behind:` the counts of what the Word file holds that a song source cannot.
- `round trip:` its heading, its summary line and the largest move
  (`commands.round_trip.round_trip`, run on a copy). It is "not run", with the reason, for a
  words-only source, a text file and a large print chart, as in `sheets import`.
- `would write:` the song source's name.

## 5. Variants

Every other chart by name in the folder is a variant. Each is read the same way as the file
read (same reference key; no round trip) and its chords are compared with the file read.

`catalog_chords.compare(main, variant)` works on two songs:

- Each section's chords are taken in order, across its lines: a lyric line's lead-in chord
  and its chords, and a chord-only line's chords. Annotations, bar lines and repeat counts
  are left out. Where lines are cut does not matter.
- Each chord is turned into a number from the key its section is in
  (`compose.sections.section_keys`, which follows a key change), so charts in different
  keys compare equal when the chords are the same. A chord that cannot be read as a chord
  is compared as written.
- Sections are matched by label. A label that occurs again is counted (`Chorus`,
  `Chorus#2`), as `--skip` names them. A section only one side has is ignored.
- For each matched section, the number of chords that differ is counted with
  `difflib.SequenceMatcher`: for every stretch that is not equal, the longer side's length.

The outcome is one of:

| Outcome | When | What the real run would do |
|---|---|---|
| Same chords | Every matched section's chords are equal | Nothing: the variant is rebuilt from the one source when wanted. |
| Different chords | At least one matched section differs. The entry gives the count and the sections. | Write an arrangement. |
| No section in common | No label is on both sides | Write an arrangement. The chords cannot be shown to be the same, and an unwanted arrangement is a file to delete, while a missed one is lost work. The entry says why. |
| No chords | The variant holds no chords | Nothing. |
| Could not be read | The importer refused it; the entry gives the reason | Nothing. |

A variant whose name gives a capo (`- Bb (C capo 3)`) is tried in each key its name gives as
well as the key the importer chose, and is the same if any of them matches (parent 4.5).

**The arrangement's name.** `<folder name> - <note>.cho`, holding `{x_arrangement: <note>}`.
The note is the variant note before the key if there is one, else the note after the key
(`alt. 2`), else the keys as written (`G`, or `D,E`). Two variants that would get the same
name get a count from the second on (`blues 2`), in the order the variants are listed, and
the entry says so. The dry run lists each name; it writes none.

The folder's other lyrics sheets, text files and unrecognized Word files are listed in the
entry and not read.

## 6. Subfolders

Every folder directly inside a song folder is listed with one of these:

| Subfolder | Entry says |
|---|---|
| Name starts with `mashup` (any case), in a song folder that is not itself a mashup | "a song folder of its own": it has its own entry. |
| On `profile.NEVER_READ_FOLDERS` | "not read: on the never-read list". |
| Any folder inside a mashup folder | "not read: a folder inside a mashup folder" (mashups do not nest). |
| Has `<subfolder name>.cho` already | "version: already has its source". Nothing would be written. |
| Has a file steps 1 to 5 of section 4 can read | "version": the file that would be read, read as in section 4 (key, sections, labels, notes, round trip), and "would write `<subfolder name>.cho` as the arrangement `<subfolder name>`". Its other charts are listed, not compared. The reference key of a numbers chart comes from the subfolder's own plain keyed charts, else C. |
| Anything else | "not read: holds no chart", with its files counted by type, so a folder of charts named some other way shows. |

A version subfolder counts as one arrangement the real run would write. It is handled the
same whether or not the song folder has a source, since the arrangement is a file of its
own. Folders inside a subfolder are counted and not read.

## 7. The report

Markdown. Its first line is `# ChordPro catalog report`, which is how a later run knows the
file is its own. Folder names are relative to the Songs folder; the Songs folder's own path
is never printed, since it names the user.

1. **Heading.** The first line; then "Dry run of `<date>`. Nothing was written in the Songs
   folder."
2. **Totals.** Song folders; folders that already have a source; song sources the real run
   would write, by the kind of file read (numbers chart, keyed chart, text file, passed-over
   or variant-note chart, lyrics sheet); folders with nothing to import; folders whose file
   could not be read; arrangements the real run would write, with how many come from
   variants and how many from version subfolders; variants with the same chords; subfolders
   by what would be done.
3. **Tallies across the catalog**, each as a table with the number of folders, most common
   first:
   - section labels, marking those that are not house labels;
   - road map tokens, by their base (`C`, `V1`, `PC`) and how they were matched;
   - header details not found (no CCLI song number, no copyright, no composer, no tempo, no
     road map);
   - importer notes by wording, with every run of digits replaced by `N` so that the same
     note at different lines counts as one;
   - file types of the "other files".
4. **Folders.** A table with one row per song folder: folder, file read, kind, key, what the
   real run would write (source, arrangements, or the reason for nothing).
5. **Details.** One block per song folder, under a heading with the folder's relative path,
   holding everything sections 3 to 6 list.

A folder that cannot be listed (an operating system error) gets an entry with that error and
the run goes on.

The report holds file names, section labels, chord counts and notes. It holds no line of any
song's words: the importer's notes and the comparison's summary never quote them, and the
dry run prints nothing else that comes from a file's text except labels, road map tokens and
keys.

## 8. Code

Four new modules in `songsheets.commands`, each with one job:

| Module | Job | Depends on |
|---|---|---|
| `catalog_folder` | `survey`: what is in a folder, by kind (section 3); `candidates`: the order of section 4. | `importers.names`, `check`, `sheet_names`, `files`, `profile` |
| `catalog_chords` | `compare`: a variant's chords against the file read (section 5); `arrangement_names`. | `chordpro`, `chords`, `compose.sections` |
| `catalog_report` | The entry and report data classes; `render`: the Markdown text; the report file checks and the write (section 1). | `files` |
| `catalog` | `run_dry_run`: walk the song folders, read, compare, fill the entries; the command line. | the three above, `importers`, `import_song`, `round_trip`, `compose.roadmap`, `service.songs`, `render` |

`run_dry_run` takes the Songs folder, the license number, `draw` and `to_docx` (as
`run_import` does), `today`, and `progress`, so tests run it without LibreOffice and with a
fixed date. It returns the report text.

`sheets import` keeps a few helpers private that the catalog needs in the same form (reading
a file with the `.doc` conversion, counting chords, the wording of the `key:` line). This
piece may not change `import_song.py` (another session's work is in flight around it), so
`catalog` has its own small versions. Making them shared is a follow-up for build step 10.

`cli.py` gains the import and the `COMMANDS` entry, after `import_song`.

## 9. Tests

All on Lorem Ipsum fixtures built in a temporary folder with the helpers the import tests
use (`tests/import_helpers.py`, `tests/build_tree.py`), with `draw` and `to_docx` stood in
for, except where marked.

| Case | Expect |
|---|---|
| `catalog` without `--dry-run` | refused, exit status 1, the message names `--dry-run`; nothing is read |
| `--dry-run` with no `--report` | the report is printed; no file is written anywhere (the tree and the working folder are unchanged) |
| `--dry-run --report <file>` on a tree with one folder of each kind of section 4 | the report lists each folder's file read and outcome; the tree's listing (paths, sizes, saved times, content hashes) is unchanged |
| `--report` inside the Songs folder | refused before any folder is read; nothing is written |
| `--report` naming an existing file that is not a catalog report | refused, naming the file; the file is unchanged |
| `--report` naming a catalog report from an earlier run | replaced; no backup, no temporary file left |
| `--report` in a folder that does not exist, or naming a folder | refused |
| Folder with a numbers chart and an older and a newer keyed chart | the numbers chart is read; the key comes from the newer keyed chart; both keyed charts are variants with the same chords |
| Folder with keyed charts only | the newest is read |
| Folder with a large print chart and a plain chart; with a large print chart only | the plain chart is read; the large print chart is read and the entry says why |
| Folder with only a chart that has a variant note | it is read |
| Folder with a text file of notes and a lyrics sheet | the text file is listed as refused; the lyrics sheet is read; "words only" |
| Folder with a `- PPT lyrics` and a `- lyrics` sheet and no chart | the `PPT lyrics` sheet is read; the other is listed as the congregation sheet |
| Folder with a PDF and a shortcut only; an empty folder | no source, with the reason and the file type counts |
| Folder with `<name>.cho` and charts | "already has a song source"; no file is read |
| Folder with `X - Copy.cho` and an arrangement `.cho` | both listed as other `.cho` files, the second with its arrangement name |
| A `.doc` chart | `to_docx` is given a copy outside the tree, never the original's path |
| The round trip | `draw` is never given a path inside the tree |
| A chart the importer refuses | "could not be read", with the reason; the next chart is not read; counted in the totals |
| Two variants with different chords and one version subfolder (parent row) | the totals say three arrangements would be written; none is |
| A variant in another key with the same chords; a capo variant | same chords |
| A variant with one chord changed in the chorus | different: 1 chord, in Chorus; arrangement named by its note, else its key |
| Two variants that would get the same arrangement name | the second gets a `2` after a space |
| A variant with no section label in common | an arrangement would be written; the entry says why |
| Subfolders `mashup- Lorem + Ipsum`, `Mashup of Dolor`, `__MACOSX`, `thumbnail` (pictures only), `Dolor version` (one chart) (parent row) | two mashup entries of their own; `Dolor version` a version with an arrangement; the other two not read; all five listed |
| A folder inside a mashup folder | not read |
| A container folder; top-level `__About` | no entry for either; one entry for each song folder inside the container |
| Road map tokens `PC` and `X` (parent row) | `PC` is matched to `Pre-Chorus`; `X` is reported as matching no section; both are in the tally |
| Labels | the entry lists the labels in order; the tally counts folders per label |
| The report text | starts with the first line; holds the date given; never holds the Songs folder's path |
| Chord comparison, unit | flattening across lines; a key change; a repeated label; a section on one side only; the count for a replaced, an added and a removed chord |
| Real Songs folder (`local` marker) | with `draw` and `to_docx` stood in for, the run ends without error, the report has one entry per song folder, and the Songs folder's listing (paths, sizes, saved times) is the same before and after |

## 10. Documentation

- Parent spec: the `sheets catalog --dry-run` row of the section 11 table names this spec's
  plan and its state.
- README: the sentence that says `sheets catalog` is still planned, and the section
  "Converting the existing Songs folder to ChordPro", say that the dry run is built and how
  to run it.

## 11. Left for build step 10

The real run decides these; the dry run's report is the evidence for them.

- Whether a folder that already has a source should have its variants compared with that
  source.
- Whether an unreadable chart should fall back to the next candidate.
- Resuming a stopped run, and adding entries to the report as each folder finishes.
- The default report place in `__About, Other`.

## 12. Decisions

| # | Question | Decision |
|---|---|---|
| C1 | Does the dry run read files, or only list names? | It reads them. Labels, CCLI details, notes and the arrangement count can only come from reading. |
| C2 | Does the dry run run the round trip? | Yes, on a copy. It is the best single measure of how well the importer handles the real charts, and it is slow only once. |
| C3 | May a dry run's report go inside the Songs folder? | No. "Writes nothing in the song folders" is then true without exception and can be tested. |
| C4 | A chart that cannot be read | No second choice (section 4). Text files are the exception. |
| C5 | Charts with a variant note, and passed-over charts, as the file read | Only when nothing better exists: variant-note charts before passed-over ones (section 4). |
| C6 | A variant with no section in common | Counts as different (section 5). |
| C7 | A Word file whose name is not a chart or lyrics sheet name | Listed, never read (section 3). |
| C8 | Version subfolders of a folder that has a source | Handled like any other (section 6). |
| C9 | Song words in the report | None. File names, labels, tokens, keys, counts and notes only (section 7). |
