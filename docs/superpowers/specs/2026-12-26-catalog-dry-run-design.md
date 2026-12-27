# `sheets catalog --dry-run`: design spec

**Date:** 2026-12-26

**Status:** implemented 2026-12-27 via `2026-12-26-catalog-dry-run.md`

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

The report never holds a line of a song's words, and never holds a path that names the user.

Only `--dry-run` is built here. Without it the command refuses and says the real run is not
built yet.

## Key terms

| Term | Meaning |
|---|---|
| Song folder | A folder directly in the Songs folder or in a container folder, or a mashup folder inside one (parent 4.3; `service.songs.song_folders`). |
| Container folder | A folder named in `profile.CONTAINER_FOLDERS` (`Christmas songs`, `Psalms`). It holds song folders and is never one itself. |
| Mashup folder | A folder inside a song folder whose name starts with `mashup`, in any letter case. It is a song folder of its own. |
| Never-read folder | A folder named in `profile.NEVER_READ_FOLDERS` (`__MACOSX`, `thumbnail`, `CCLI docs`, `_backups`). No command looks inside it. |
| Song source | The song's ChordPro file, `<folder name>.cho`, in its song folder (parent 4.1). |
| Chart by name | A `.docx` or `.doc` file whose name ends in `- #`, `- <key>` or `- <key>,<key>`, with or without a note (`importers.names.read_chart_name` gives a result), and whose name is not just the song folder's own name. |
| Plain chart | A chart by name with no note after its key and no variant note (parent 4.5). |
| Variant | A chart by name in a song folder other than the one read (parent 4.5). |
| Variant note | A note in parentheses just before the `- <key>` part of a chart's name: `Lorem (blues) - G.docx` (`importers.names.variant_note`). |
| Passed-over chart | A large print or partial chart (`importers.names.passed_over` gives a reason). It is read only when the folder has no better chart. |
| Lyrics sheet | A slide lyrics sheet (`- lyrics`, `- PPT lyrics`) or a congregation lyrics sheet, as `check.kind_from_path` tells them apart. |
| Reference key | The key a numbers chart's chords are written in when they become letters (parent decision D20). |
| House label | A section label made of one of the rules document's label words, a number and a `*` at most (`importers.labels.is_house_label`). Any other label may be a line of the song's words. |
| Arrangement | A second song source of the same song, `{x_arrangement: <name>}`: one per variant whose chords differ, and one per version subfolder. |
| Version subfolder | A folder inside a song folder that is not a mashup folder, is not a never-read folder, and holds a chart (parent 4.3). |
| Round trip | Import a chart, build it again from what was read, and compare the two as drawn (`commands.round_trip`). |
| Note | One thing the importer guessed, changed or left out (`importers.Note`). It names a place, never the words there. |
| Entry | A song folder's part of the report: one row in the table of folders and one block of detail. |

## 1. The command

```text
sheets catalog --dry-run [--report <file>]
```

- Without `--dry-run`: refused with "the catalog conversion itself is not built yet (build
  step 10); run `sheets catalog --dry-run` to see what it would do". Exit status 1. The
  refusal comes before the settings are read, and nothing is read.
- With `--dry-run` and no `--report`: the report is printed to standard output and no file
  is written anywhere (parent 4.5).
- With `--dry-run --report <file>`: the report is written to that file and one line,
  `<file name>: written`, is printed.

It needs `SONGSHEETS_SONGS` and `SONGSHEETS_CCLI_LICENSE`, as `sheets import` does (the
license number lets the importer report a CCLI line that names another license).

Exit status: 0 when the report was produced, whatever it says about single folders; 1 when
the command was refused or the report file could not be written.

While it runs it prints one line per song folder to standard error, `[12/236] <folder>`, so a
long run shows where it is. Standard output holds only the report or the `written` line.

### `--report` checks

They run before any folder is read, so a run of many minutes does not end in a refusal. A
relative path is taken from where the command runs; it is never looked for in the Songs
folder (unlike a file given to `sheets import`).

1. The path is resolved, and so is the Songs folder. A report path that is the Songs folder
   or inside it is refused: "a dry run writes nothing in the Songs folder; name a report file
   outside it". Resolved paths are compared, so a relative path, another letter case and a
   link into the Songs folder are all caught. (The real run's default report place, inside
   `__About, Other`, is for the real run.)
2. The path's folder must exist; a path that names a folder is refused.
3. A file that already exists must be a catalog report: its first line, read as bytes up to
   the first newline, without a UTF-8 byte order mark and without a trailing carriage
   return, is the report's own first line (section 7). Any other existing file, and one that
   cannot be read, is refused, naming it, and nothing is written (parent 4.5).

Check 3 runs again just before the report is written, in case the file changed during the
run. A new file is written with `files.write_new`; if a file of that name appeared during
the run, the `TargetExistsError` is printed and the exit status is 1. An existing catalog
report is replaced without a backup and without `--overwrite` (parent 4.5: it is the tool's
own file): the new text goes to a temporary file in the same folder, named with
`files.TEMP_PREFIX` and `files.TEMP_SUFFIX`, and is moved over the old one with
`Path.replace`; a failure removes the temporary file and leaves the old report.

## 2. Writing nothing in the Songs folder

The dry run must be read-only on the Songs folder in a way a test can prove.

- The catalog's own code only lists folders, reads file times and opens files for reading.
- No other program is ever given a path in the Songs folder. LibreOffice already works on a
  copy (`render.convert` copies its input into a work folder first); the catalog also copies
  first, into its own `render.process.work_folder`, so that a test can prove no path inside
  the tree reaches `to_docx` or `draw`. The copy keeps the original's file name, since the
  importer reads a chart's key from its name and the round trip's heading names the file.
  `sheet_hint` and `reference_key` are given the original's path, since they look at its
  folder; they only list it.
- A lock file is listed and never opened (parent 7.2).
- The only file the command can write is the `--report` file, which check 1 keeps outside
  the Songs folder.

Tests (section 9) take a listing of the fixture tree before and after a run: every file's
path, size, saved time and content hash, and every folder's path and saved time, must be the
same, and no path may be added or removed. A folder's saved time changes when a file is made
in it, even one removed again, so the listing also catches a file that came and went.

## 3. What is in a folder

`catalog_folder.survey(folder, song_name)` lists what is directly in a folder and sorts it
into kinds, by name only. `song_name` is the name of the song the folder belongs to: a song
folder's own name, a mashup folder's own name, and for a version subfolder the parent song
folder's name, since the files there are usually named after the song.

Each entry of the folder takes the first kind that fits, tested in this order:

| Kind | Which entries |
|---|---|
| Subfolder | Each folder directly inside (section 6). |
| Lock file | A name that starts with `files.WORD_LOCK_PREFIX` (`~$`) or `files.LOCK_PREFIX` (`.~lock.`). Listed, never opened, whatever the rest of its name says. |
| Song source | A file named `<folder name>.cho`, in any letter case. |
| Other `.cho` | Any other `.cho` file. The report lists each one, with its `{x_arrangement}` name when it has one and can be read. |
| Chart | A chart by name (`.docx` or `.doc`, the file type in any letter case). Each has its `ChartName`, its variant note and its passed-over reason. A file whose name, less its file type, is `song_name` (letter case ignored) is not a chart by name, even when the song's name itself ends in something like `- A New Song`. |
| Lyrics sheet | A `.docx` that `check.kind_from_path` calls a slide lyrics sheet or a congregation lyrics sheet (so in an older folder the plain `- lyrics` beside a `- PPT lyrics` is the congregation sheet). |
| Text file | A `.txt` file. Whether it holds chords is known only by reading it. |
| Unrecognized Word file | Any other `.docx` or `.doc`, including a lyrics sheet saved as `.doc`. It is listed by name and never read: the conversion picks files by name, so a chart named some other way must be renamed or imported by hand, and the dry run is where that shows. |
| Other file | Everything else, counted by file type (`2 .pdf, 1 .lnk`). |

Within a kind, files are ordered newest first: sorted by `sheet_names.newest_first_key`
with `reverse=True` (saved time to the second; on equal seconds the name later in
alphabetical order, ignoring letter case, comes first).

## 4. Which file is read

The candidates, in order. The first one the folder has is read.

1. Numbers charts that have no variant note and are not passed over, newest first.
2. Keyed charts that have no variant note and are not passed over, newest first.
3. Text files, newest first. A text file that the importer refuses (it has no chord lines)
   is listed with that reason and the next candidate is tried. This is the one place a
   failed read moves on to the next candidate, because a text file is often notes and only
   reading it tells.
4. Charts with a variant note that are not passed over: numbers charts, then keyed charts,
   each newest first.
5. Passed-over charts (large print, partial): numbers charts, then keyed charts, each newest
   first.
6. The lyrics sheet: the newest slide lyrics sheet, else the newest congregation sheet
   (`import_song.folder_lyrics_sheet`). The source would hold words only.
7. Nothing. The entry gives the reason: which kinds of file the folder does hold.

**This order is a decision, and it changes parent 4.5 in two ways** (decision C5; section
12 lists the parent text to change):

- Parent 4.5 keeps large print and partial charts inside its steps 1 and 2, before a text
  file, while its section 8 says such a chart is read only when "nothing else has chords".
  A text file of chords is a full chart, so here it is read before a large print or partial
  chart, whose line cuts or missing sections would go into the source for good.
- Parent 4.5 calls a chart with a variant note a variant but does not keep it out of steps
  1 and 2. Here it is read only when the folder has no chart without one, since it is by its
  name a different version of the song.

A chart (steps 1, 2, 4, 5) that cannot be read is not replaced by the next candidate. The
entry says "could not be read" with the importer's reason, the folder counts as one the real
run would write no source for, and its variants are not compared. A silent second choice
would hide the problem the dry run exists to show. The same holds for a chart by name whose
import holds no chords (the importer reads a Word file with no chord line as a lyrics
sheet): the entry says "holds no chords (read as a `<kind>`)", and it counts like a chart
that could not be read.

The entry names the file read, the step that chose it, and every other candidate with why it
was not chosen ("an older numbers chart", "a keyed chart; the numbers chart is read first",
"a large print chart", "has the variant note blues"). When the file read is a passed-over
chart, the entry says what the source would be missing: "the source is from a large print
chart (its line cuts)" or "the source is from a partial chart (sections missing)" (parent
4.5).

**A folder that already has a song source** is left alone (parent decision D21). Its entry
says so, lists its files by kind, and reads none of them; its variants are not compared.
Its subfolders are still handled as section 6 says.

### Reading the file

- Options given to the importer: the reference key for a numbers chart
  (`import_song.reference_key(folder, song_name, echo)`: the folder's newest plain keyed
  chart, else C), the license number, the lyrics sheet kind its name gives
  (`import_song.sheet_hint`), and `song_name`. The lines `reference_key` gives to `echo` (a
  keyed chart passed over because its key cannot be read) are listed under `key:`.
- A `.doc` is copied to a work folder and converted there with LibreOffice
  (`render.convert`). A failure is "could not be converted from .doc" with the reason.
- The read is `importers.import_file`.

### What the entry says about the file read

- `read:` the file's name, the kind the importer found, "in numbers", "converted from .doc".
- `key:` the key and where it came from, in the words `sheets import` uses.
- `key change:` when the file read is a numbers chart whose song has no `{key}` after its
  first section, and the folder has a chart whose name gives two keys (`- D,E`), the entry
  says "the key change of `<chart>` is not in the source" (parent 4.5), and the totals count
  such folders.
- `sections:` how many, and how many chords.
- `labels:` each section label in the order written, when it is a house label. Any other
  label is shown as "section N: a label not on the house list (K words, not printed)",
  because it may be a line of the song's words.
- `header:` which of composer, copyright, CCLI song number, tempo, time and road map were
  found, and which were not. The values are not printed.
- `road map:` each token and the section it names. Tokens come from
  `compose.roadmap.parse_roadmap(song.roadmap)`; one `compose.roadmap.Resolver(song)` (no
  folder charts, nothing skipped) is asked for each token in order. A section is named by
  its label when that is a house label, else as "section N": `V1 = Verse 1`. A token that
  gives no section is "no section, and needs none" (`I`, `E`, `O`). A token the resolver
  refuses (`ComposeError`: it names no section, or more than one) is caught for that token
  alone and its message kept. A guess is tied to its token by comparing the length of
  `resolver.notes` before and after; a guess the resolver has already noted once is shown as
  "matched by a guess". Every message from the resolver is cleaned of labels as section 7
  says.
- `notes:` every importer note, in full. Notes never hold a song's words.
- `left behind:` the counts of what the Word file holds that a song source cannot.
- `round trip:` its heading, its summary line and the largest move
  (`commands.round_trip.round_trip`, run on a copy). Its detail lines are left out, since
  each names a place by the first two words of a line; the summary's count of chords that
  moved stands in for them (decision C11). It is "not run", with the reason, for a
  words-only source, a text file and a large print chart, as in `sheets import`; a reason
  that comes from the build is cleaned as section 7 says.
- `would write:` the song source's name.

## 5. Variants

Every other chart by name in the folder is a variant. Variants are listed in the candidate
order of section 4 (plain numbers, plain keyed, variant-note, passed-over), newest first
within each. Each is read the same way as the file read (same reference key; no round trip)
and its chords are compared with the file read. When the file read has no key (a words-only
source cannot happen here, but a text chart may give none), variants are not compared and
the entry says why.

`catalog_chords.compare(main, variant)` works on two songs:

- Each section's chords are taken in order, across its lines: a lyric line's lead-in chord
  and its chords, and a chord-only line's chords. Annotations, bar lines and repeat counts
  are left out. Where lines are cut does not matter. Lines outside any section are left out.
- Each chord is turned into a number from the key its section is in
  (`compose.sections.section_keys`, which follows a key change), so charts in different
  keys compare equal when the chords are the same. The written spelling counts, as
  `chords.to_numbers` keeps it (`A#` and `Bb` are different numbers). A chord that cannot be
  read as a chord, or that `to_numbers` refuses, is compared as written.
- Sections are matched by label, exactly as written. A label that occurs again is counted
  by the comparison itself (`Chorus`, `Chorus#2`). A section only one side has is ignored.
- For each matched section, the number of chords that differ is counted with
  `difflib.SequenceMatcher`: for every stretch that is not equal, the longer side's length.

The outcome is one of:

| Outcome | When | What the real run would do |
|---|---|---|
| Same chords | Every matched section's chords are equal | Nothing: the variant is rebuilt from the one source when wanted. |
| Different chords | At least one matched section differs. The entry gives the count and the sections (house labels by name, others as "section N"). | Write an arrangement. |
| No section in common | No label is on both sides | Write an arrangement. The chords cannot be shown to be the same, and an unwanted arrangement is a file to delete, while a missed one is lost work. The entry says why. |
| No chords | The variant holds no chords | Nothing. |
| Could not be read | The importer refused it; the entry gives the reason | Nothing. Counted in the totals. |

A variant whose name gives a capo (`- Bb (C capo 3)`) and whose song has no later key
change is compared again with its song key replaced by each key its name gives, and is the
same if any of them matches (parent 4.5). The entry gives the result of the importer's own
key when none matches.

**The arrangement's name.** `<folder name> - <note>.cho`, holding `{x_arrangement: <note>}`.
The note is the variant note before the key if there is one, else the note after the key
(`alt. 2`), else the keys as written (`G`, or `D,E`).

Arrangement names are unique in a song folder without regard to letter case and accent form,
the comparison `service.songs` uses to find an arrangement. The names already taken are the
version subfolders' names (section 6) and the `{x_arrangement}` of every `.cho` already in
the folder or its version subfolders (`service.songs.source_files`). A variant whose name is
taken gets a count: the first free of `<note> 2`, `<note> 3`, and so on, in the order the
variants are listed, and the entry says so. A planned `<folder name> - <note>.cho` that
already exists as a file is reported as "would be refused: the file exists" and is not
counted as an arrangement the real run would write. The dry run lists each name; it writes
none.

The folder's other lyrics sheets, text files and unrecognized Word files are listed in the
entry and not read.

## 6. Subfolders

Every folder directly inside a song folder is listed with one of these, the first that
fits:

| Subfolder | Entry says |
|---|---|
| Any folder inside a mashup folder | "not read: a folder inside a mashup folder" (mashups do not nest). |
| Name starts with `mashup` (any case) | "a song folder of its own": it has its own entry. |
| A never-read folder | "not read: on the never-read list". |
| Has `<subfolder name>.cho` already | "version: already has its source". Nothing would be written. |
| Has a candidate of steps 1 to 5 of section 4 (a text file counts only when it reads as chords) | "version": the file that would be read, read as in section 4 (key, sections, labels, notes, round trip), and "would write `<subfolder name>.cho` as the arrangement `<subfolder name>`". Its other charts are listed, not compared. The reference key of a numbers chart comes from the subfolder's own plain keyed charts, else C. A chart that cannot be read, or holds no chords, is "version: could not be read" with the reason, and counts as no arrangement. |
| Anything else | "not read: holds no chart", with its files counted by type, so a folder of charts named some other way shows. |

A version subfolder counts as one arrangement the real run would write. It is handled the
same whether or not the song folder has a source, since the arrangement is a file of its
own. Folders inside a subfolder are counted and not read.

## 7. The report

Markdown. Its first line is `# ChordPro catalog report`, which is how a later run knows the
file is its own. Folders are listed in the order of the walk (`song_folders`: name order,
a mashup folder straight after the song folder it is in), by their path relative to the
Songs folder.

1. **Heading.** The first line; then "Dry run of `<date>`. Nothing was written in the Songs
   folder."
2. **Totals.** Song folders; folders that already have a source; song sources the real run
   would write, by the kind of file read (numbers chart, keyed chart, text file, passed-over
   or variant-note chart, lyrics sheet); folders with nothing to import; folders whose file
   could not be read or holds no chords; folders whose key change is not in the source;
   arrangements the real run would write, with how many come from variants and how many
   from version subfolders; variants with the same chords; variants that could not be read;
   subfolders by what would be done.
3. **Tallies across the catalog**, each as a table with the number of folders, most common
   first:
   - house labels, and one line for folders that have a label not on the house list;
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

**The walk.** The song folders come from `service.songs.song_folders`. If the walk itself
fails because a folder cannot be listed, the command is refused, naming the folder, as
`sheets import` does. A song folder that is found but cannot be listed when it is surveyed
gets an entry with the reason, and the run goes on. So does a folder where something
unexpected goes wrong: its entry names the kind of error and never its message, which could
hold words from a file.

**What the report may hold, and how each thing is kept clean.**

| From a file | How it enters the report |
|---|---|
| File and folder names | As they are, relative to the Songs folder. |
| Section labels | Only house labels (`is_house_label`). Any other is "section N" or a word count. |
| Road map tokens, keys, chord and section counts, header fields found | As they are; header values are not printed. |
| Importer notes and refusals | As they are; the importer names places, never words (`importers/result.py`). |
| Messages from the build (`ComposeError`: the road map resolver, the round trip's not-run reason) | Cleaned: every label of the song that is not a house label is replaced by "a section not on the house list" before the message is used. |
| The round trip | Heading, summary and largest move only. |
| Any reason taken from an exception | An `OSError` is given by `commands.why(error)`, which leaves the path out. Then every occurrence of the Songs folder's path, the temporary folder's path and the home folder's path is replaced by `<Songs>`, `<temp>` and `<home>`. |

So the report holds no line of any song's words and no path that names the user.

## 8. Code

Four new modules in `songsheets.commands`, each with one job:

| Module | Job | Depends on |
|---|---|---|
| `catalog_folder` | `survey`: what is in a folder, by kind (section 3); `candidates`: the order of section 4. | `importers.names`, `check`, `sheet_names`, `files`, `profile` |
| `catalog_chords` | `compare`: a variant's chords against the file read (section 5); the arrangement names. | `chordpro`, `chords`, `compose.sections` |
| `catalog_report` | The entry and report data classes; `render`: the Markdown text; the cleaning of section 7; the report file checks and the write (section 1). | `files`, `importers.labels` |
| `catalog` | `run_dry_run`: walk the song folders, read, compare, fill the entries; the command line. | the three above, `importers`, `import_song`, `round_trip`, `compose.roadmap`, `service.songs`, `render` |

`run_dry_run` takes the Songs folder, the license number, `draw` and `to_docx` (as
`run_import` does), `today`, and `progress`, so tests run it without LibreOffice and with a
fixed date. It returns the report text.

`sheets import` keeps a few helpers private that the catalog needs in the same form (reading
a file with the `.doc` conversion, counting chords, the wording of the `key:` line). This
piece may not change `import_song.py` (other sessions' work is in flight around it), so
`catalog` has its own small versions. Making them shared is a follow-up for build step 10.

`cli.py` gains the import and the `COMMANDS` entry, after `import_song`.

## 9. Tests

All on Lorem Ipsum fixtures built in a temporary folder with the helpers the import tests
use (`tests/import_helpers.py`, `tests/build_tree.py`), with `draw` and `to_docx` stood in
for, except where marked.

| Case | Expect |
|---|---|
| `catalog` without `--dry-run` | refused, exit status 1, the message names `--dry-run`; nothing is read, even with no settings |
| `--dry-run` with no `--report` | the report is printed; no file is written anywhere (the tree and the working folder are unchanged) |
| `--dry-run --report <file>` on a tree with one folder of each kind of section 4 | the report lists each folder's file read and outcome; the tree's listing (files: paths, sizes, saved times, content hashes; folders: paths, saved times) is unchanged |
| `--report` inside the Songs folder: given in full, given relative from a working folder inside it, and given in another letter case | refused before any folder is read; nothing is written |
| `--report` naming an existing file that is not a catalog report (a Lorem `.docx`, a text file of notes) | refused, naming the file; the file is unchanged |
| `--report` naming a catalog report from an earlier run, with and without a byte order mark and carriage returns | replaced; no backup, no temporary file left |
| `--report` in a folder that does not exist, or naming a folder | refused |
| A file of the report's name appears during the run | the refusal is printed; exit status 1; the file is unchanged |
| Folder with a numbers chart and an older and a newer keyed chart | the numbers chart is read; the key comes from the newer keyed chart; both keyed charts are variants with the same chords |
| Folder with a numbers chart and a keyed chart whose key cannot be read | the line `reference_key` gives is in the entry |
| Folder with keyed charts only | the newest is read |
| Folder with a large print chart and a plain chart; with a large print chart only | the plain chart is read; the large print chart is read and the entry says what the source is missing |
| Folder with only a chart that has a variant note | it is read |
| Folder with a text chart and a `(blues) - G` chart only; with a text chart and a large print chart only | the text chart is read in both; the other is a variant |
| Folder with a text file of notes and a lyrics sheet | the text file is listed as refused; the lyrics sheet is read; "words only" |
| Folder with a `- PPT lyrics` and a `- lyrics` sheet and no chart | the `PPT lyrics` sheet is read; the other is listed as the congregation sheet |
| Folder with a PDF and a shortcut only; an empty folder | no source, with the reason and the file type counts |
| Folder with `<name>.cho` and charts | "already has a song source"; no file is read |
| Folder with `X - Copy.cho` and an arrangement `.cho` | both listed as other `.cho` files, the second with its arrangement name |
| Folder with `~$rem - G.docx` and `.~lock.Lorem - G.docx#` beside a chart | both listed as lock files; neither is opened (opening either fails the test); the chart is read |
| Folder with `Lorem notes.docx` beside a chart; with only a `- lyrics.doc` | listed as unrecognized, never opened; the second folder has nothing to import |
| Folder `Lorem - A Dolor` holding `Lorem - A Dolor.docx` | that file is not a chart by name |
| A `.doc` chart | `to_docx` is given a copy outside the tree, never the original's path |
| The round trip | `draw` is never given a path inside the tree |
| A chart the importer refuses; a chart by name that holds no chords | "could not be read" with the reason; "holds no chords"; the next chart is not read; both counted in the totals |
| A numbers chart with no key cue beside a `- D,E` chart | "the key change of … is not in the source"; counted in the totals |
| Two variants with different chords and one version subfolder (parent row) | the totals say three arrangements would be written; none is |
| A variant in another key with the same chords; a capo variant | same chords |
| A variant with one chord changed in the chorus | different: 1 chord, in Chorus; arrangement named by its note, else its key |
| Two variants that would get the same arrangement name; a variant named as a version subfolder is (other letter case); a variant named as an existing arrangement `.cho` holds | the later one gets a count |
| A variant whose arrangement file already exists | "would be refused: the file exists"; not counted |
| A variant with no section label in common | an arrangement would be written; the entry says why |
| A variant that cannot be read | listed with the reason; counted in the totals |
| Subfolders `mashup- Lorem + Ipsum`, `Mashup of Dolor`, `__MACOSX`, `thumbnail` (pictures only), `Dolor version` (one chart) (parent row) | two mashup entries of their own; `Dolor version` a version with an arrangement; the other two not read; all five listed |
| A folder inside a mashup folder; a version subfolder whose only chart cannot be read | not read; "version: could not be read", no arrangement |
| A container folder; top-level `__About` and `__MACOSX` | no entry for any of them; one entry for each song folder inside the container |
| A song folder that cannot be listed when surveyed (the listing stood in for) | an entry with the reason; the other folders have their entries |
| Road map tokens `PC` and `X` (parent row) | `PC` is matched to `Pre-Chorus`; `X` is reported as matching no section; both are in the tally |
| Labels | the entry lists the house labels in order; the tally counts folders per label |
| Privacy: a chart with a label made of Lorem words that is not a house label, a road map token that matches it, and a build message that names it | the report holds no lyric line of any fixture and not that label, anywhere |
| Privacy: a failing `to_docx` whose message holds a full temporary path; a Songs folder under the home folder | the report holds none of the Songs, temporary or home folder paths |
| One entry of a folder with a chart read, a passed-over chart, a variant of each outcome, a subfolder and a stray `.cho` (parent row on what a row holds) | it holds the file read and those not chosen, the reference key and where it came from, the chord count, the largest move, the notes, the counts left behind, each variant and its outcome, each arrangement, each subfolder, and the stray `.cho` |
| The report text | starts with the first line; holds the date given; folders in walk order |
| Chord comparison, unit | flattening across lines; a key change; a repeated label; a section on one side only; lines outside sections; the count for a replaced, an added and a removed chord; a chord `to_numbers` refuses |
| Real Songs folder (`local` and `songs_folder` markers; it takes about eight minutes, so since 2026-12-27 the commit gate leaves it out and it is run on demand with `-m songs_folder`) | with `draw` and `to_docx` stood in for, the run ends without error, the report has one entry per song folder, and the Songs folder's listing (files: paths, sizes, saved times; folders: paths, saved times) is the same before and after |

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
- A dry-run report and a real report share their first line. The real run must not take
  over the entries of a dry-run report as if folders were done; it tells them apart by the
  second line ("Dry run of …").
- Whether a lyrics sheet saved as `.doc` should be converted and read.

## 12. Changes to the parent spec

This piece may change only its own row of the parent's section 11 table. The other changes
below are proposed here and left for the parent's owner to make:

- **Section 11 table (made by this piece):** the `sheets catalog --dry-run` row names the
  plan `2026-12-26-catalog-dry-run.md` and its state.
- **Section 4.5, "Which file is read" (proposed):** state the order of section 4 above: a
  text file of chords before a chart with a variant note and before a large print or partial
  chart; reword "Within steps 1 and 2" to match.
- **Section 12 row "`catalog` round trip on the Lorem Ipsum numbers sample" (proposed):**
  the report gives the count of chords that moved more than 0.8 pt and the largest move, not
  a list of them, since each line of that list names a place by a line's first two words.
- **Section 4.5, the report (proposed):** a dry run's `--report` may not be inside the
  Songs folder.

## 13. Decisions

| # | Question | Decision |
|---|---|---|
| C1 | Does the dry run read files, or only list names? | It reads them. Labels, CCLI details, notes and the arrangement count can only come from reading. |
| C2 | Does the dry run run the round trip? | Yes, on a copy. It is the best single measure of how well the importer handles the real charts, and it is slow only once. |
| C3 | May a dry run's report go inside the Songs folder? | No. "Writes nothing in the song folders" is then true without exception and can be tested. |
| C4 | A chart that cannot be read, or holds no chords | No second choice (section 4). Text files are the exception. |
| C5 | Charts with a variant note, and passed-over charts, as the file read | Only when nothing better exists: after text files, variant-note charts before passed-over ones (section 4). This changes parent 4.5. |
| C6 | A variant with no section in common | Counts as different (section 5). |
| C7 | A Word file whose name is not a chart or lyrics sheet name | Listed, never read (section 3). |
| C8 | Version subfolders of a folder that has a source | Handled like any other (section 6). |
| C9 | Song words in the report | None. File names, house labels, tokens, keys, counts and notes only; a label not on the house list is never printed (section 7). |
| C10 | A lyrics sheet saved as `.doc` | Listed as unrecognized, not converted (section 3); left for build step 10. |
| C11 | The round trip's list of moved chords | Left out, since its places quote words; the summary's count and the largest move are kept (section 4). |
| C12 | Paths in the report | Relative to the Songs folder; the Songs, temporary and home folder paths are replaced in every reason (section 7). |
| C13 | A failure of the walk itself | The command is refused, naming the folder; a single song folder that cannot be listed gets an entry and the run goes on (section 7). |
