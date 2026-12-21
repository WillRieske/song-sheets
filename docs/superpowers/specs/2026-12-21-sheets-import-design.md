# `sheets import` and the round trip: design spec

**Date:** 2026-12-21

**Status:** design; not yet planned

**Parent spec:** `2026-11-21-song-sheet-tooling-design.md` (sections 4.1, 4.3, 4.5, 5 rule 8,
6, 7.2, 11, 12.3, 12.4, 14). It follows the decisions of `2026-12-20-sheets-build-design.md`
(B3, B11, B13).

## Summary

`sheets import <file>` reads one of the user's files (a house chart, a loosely formatted Word
chart, a lyrics sheet, an old `.doc` chart or a chords-over-words text file) and writes the
song's source, `<folder name>.cho`, in the same song folder. It never changes the file it
reads and never replaces a file. The reading itself is already built (`songsheets.importers`);
this spec adds the command around it:

1. **Where the source goes and when it is refused.** A folder that already has a source is
   left alone unless `--as` names a second file to write, for a person to merge by hand.
2. **What the folder adds to the file.** A numbers chart takes its reference key from the
   folder's newest plain keyed chart (parent decision D20). A lyrics sheet's kind comes from
   its name where the name settles it (decision B13). A chart is compared with the folder's
   lyrics sheet to report lines the slides divide in two.
3. **`--words`.** The chords come from `<file>` and the words from a lyrics sheet.
4. **The round trip.** A chart read from a Word file is built again from the new source and
   compared with the original, chord by chord. The result is printed; it never stops the
   import.
5. **Two corrections to the importer**, found by running the round trip on the Lorem Ipsum
   samples on 2026-12-21. A chart the toolkit built itself did not come back the same: chords
   after a line's last word moved up to 5.56 pt, and a cue at the end of a lyric line lost its
   caret and its place. Section 6 fixes both, so such a chart comes back with every chord
   where it was.

## Key terms

| Term | Meaning |
|---|---|
| Song source | The song's ChordPro file, `<folder name>.cho`, in its song folder (parent 4.1). |
| Song folder | A folder directly in the Songs folder or in a container folder, or a mashup folder inside one (parent 4.3; `service.songs.song_folders`). |
| Version subfolder | Any other folder inside a song folder: it holds a version of the same song (parent 4.3). |
| Reference key | The key a numbers chart's chords are written in when they become letters (parent decision D20). |
| Plain keyed chart | A chart named just `<Song> - <Key>` or `<Song> - <Key>,<Key>`, with no note (parent 4.5). |
| Older folder | A song folder that holds a `- PPT lyrics` sheet. There the plain `- lyrics` sheet is the congregation sheet (decision B13). |
| Round trip | Import a chart, build it again from the new source, and compare the two as drawn. |
| Mark past the words | A chord or bar line that stands after a line's last word. |
| End-of-line cue | Italic text, or text starting with `^` or `}`, after the words of a lyric line (`^one beat`, `} last time x3`). |
| Note | One thing the importer guessed, changed or left out (`importers.Note`). It names a place, never the words there. |

## 1. The command

```text
sheets import <file> [--words <lyrics.docx>] [--as <file name>]
```

`<file>` is a path to a `.docx`, `.doc` or `.txt` file (the file type in any letter case),
full or relative to where the command is run.

### Order of checks

The run stops at the first of these that fails, prints its message to standard error as
`sheets import: <message>` (the `CommandError` path of `cli.run`), writes nothing and exits 1:

1. `profile.songs_root()` and `profile.ccli_license()` (`ValueError`: a variable not set or
   not valid). The license number is needed so that a license number on the sheet never
   reaches the source (`importers.result.withhold_license`) and a different one is reported
   (decision I9).
2. `<file>`: it exists and is a file; its type is `.docx`, `.doc` or `.txt`; its folder is a
   song folder (compared as resolved paths). A file in a version subfolder is refused with a
   message of its own (decision I4); any other place is `<file>: not inside a song folder of
   the Songs folder`.
3. `--words`, when given: the file exists, is a file, and is a `.docx`.
4. The target (section 5): a folder that has a source and no `--as`; `--as` in a folder with
   no source; an `--as` name `files.check_as_name` refuses.
5. Reading: `importers.import_file` on `<file>` and on the `--words` sheet
   (`SongImportError`), the `.doc` conversion (`RenderError`), and joining the two files
   (`SongImportError`).

Steps 1 to 4 read no file's contents, so a refusal costs nothing. After step 5 the import
cannot be refused; the folder comparison and the round trip (sections 2 and 4) only add to
what is printed.

### What is read

- **`.docx` and `.txt`**: `importers.import_file(path, options)`, as built.
- **`.doc`** (decision I3): a copy is converted to `.docx` by LibreOffice in a temporary
  folder (`render.convert(path, folder, "docx")`), and the copy is imported under the
  original's name with `.docx`, so a key in the file name is still read. The `.doc` and its
  folder are not changed. A conversion that fails stops the run: `<name>: could not be
  converted from .doc: <reason>`.
- The options passed are `ImportOptions(numbers_key=..., ccli_license=..., sheet_kind=...)`,
  from section 2.

## 2. What the folder adds

Each of these reads the song folder of `<file>` and nothing outside it.

### The reference key of a numbers chart (parent decision D20)

`ImportOptions.numbers_key` is the key of the folder's most recently saved plain keyed
chart: the first sheet of `commands.sheet_names.folder_sheets(folder)` (newest first) whose
name `importers.names.read_chart_name` reads as plain, not numbers, with a key. Its first
key is used (`- D,E` gives D), turned into the major key it stands for
(`importers.names.major_key`: `- Bm` gives D). With no such chart the key is C, and the
importer's own note says so. Only `.docx` charts are looked at; an old `.doc` keyed chart
does not set the key. The folder is listed whatever the file's kind, but the key is used
only when the chart is in numbers.

The printed `key:` line names where the key came from: `key: D, from Lorem - Bm.docx (the
folder's newest plain keyed chart)`, `key: C (the folder has no plain keyed chart)`, or for
a keyed chart the importer's `key_origin` (`key: G, from the Key: line`).

### The kind of a lyrics sheet (decisions B3, B13)

The importer decides slide sheet or congregation sheet from the sheet's content. The name
is better evidence where it says anything, so the command passes a hint,
`ImportOptions.sheet_kind` (new, section 6), worked out with `check.kind_from_path`:

| The name and folder say | Hint |
|---|---|
| A congregation sheet: `- lyrics (congregation sheet)`, or a plain `- lyrics` beside a `- PPT lyrics` sheet (decision B13) | congregation sheet |
| `- PPT lyrics` | slide sheet |
| A plain `- lyrics` in a folder with no `- PPT lyrics` sheet (decision B3: nothing settles it) | none: the importer's own guess |
| A name `check.kind_from_name` refuses, or any chart name | none |

The hint is used only when the file holds no chord lines. The same rule gives the hint for
a `--words` sheet and for the folder's lyrics sheet below.

### Lines the lyrics sheet divides in two (parent 4.1, packed lines)

When `<file>` is a chart with words and `--words` is not given, the command looks for the
folder's lyrics sheet: among `folder_sheets(folder)`, newest first, with each sheet's kind
from `check.kind_from_path`, the first slide lyrics sheet, else the first congregation
lyrics sheet. It imports that sheet and prints each line
`importers.lines_divided_by(chart song, sheet song)` returns. A sheet that cannot be
imported is passed over with one line (`not compared with <name>: <reason>`). Slides are
what the report is for, so the slide sheet is preferred; in an older folder that is the
`PPT lyrics` one.

### A chart the catalog would pass over (parent 4.5)

A chart whose name carries `large print`, `chorus only`, `short`, `no bridge` or `compact`
is still imported, since the user named the file, with one warning line: a large print
chart puts its cut lines into the source, and a partial chart lacks sections. The test is a
new function in `importers.names`, `passed_over(name: ChartName) -> str | None`, returning
the reason (`a large print chart: its line cuts go into the source`, `a partial chart: the
source lacks the sections it leaves out`), so `sheets catalog` can use the same list.

## 3. `--words`

`sheets import <file> --words <lyrics.docx>` takes the chords from `<file>` and the words
and lines from the sheet (`importers.merge_words(chords song, words song)`, as built; the
Emmanuel case of parent 4.3).

- `<file>` may be any file with chords: a text file, a house chart or a loose chart. A
  `<file>` with no chord lines is refused: `<name>: holds no chords; --words takes the
  chords from <file> and the words from the lyrics sheet`.
- The `--words` file must import as a lyrics sheet. One with chord lines is refused:
  `--words <name>: holds chord lines; it must be a lyrics sheet`. It may be anywhere; it is
  only read.
- A numbers chart as `<file>` gets its reference key as in section 2.
- `merge_words` keeps the header of the words sheet and the key of the chords file. The
  command then fills each header field the words sheet lacks (title, composer, copyright,
  CCLI number, tempo, time, road map) from the chords file, and prints one line naming the
  fields it filled (decision I7).
- Words that do not match stop the run with `merge_words`'s message, which names the
  section and line number and never the words.
- The notes of the two imports and of the join are printed in three groups, each under the
  name of the file it is about (section 4, "What is printed").
- No round trip is run and no folder lyrics sheet is compared.

## 4. The round trip, and what is printed

### The round trip

Run when `<file>` is a Word chart (`.docx` or `.doc`) and `--words` is not given:

1. Build the chart again from the imported song: `compose.numbers_chart(song)` when the
   chart was in numbers, else `compose.keyed_chart(song, compose.chart_keys(song, None))`,
   which is the source's own key or keys.
2. Write the build into a temporary work folder (`render.process.work_folder`) under the
   original's name. Nothing is written in the song folder.
3. `compare.compare_files(reference=<the original>, sheet=<the build>, chart=True,
   draw=...)`, drawing both with LibreOffice through `commands.drawings.Drawings`, as
   `sheets check --against` does. For a `.doc` the reference is the converted copy.
4. Print the result: the summary, the largest move, and the detail lines of
   `Comparison.notes()`, 12 at most, then `and N more` (the cap `sheets build` uses). The
   line about `--all` is left out, as in `build`.

A round trip that cannot run is said in one line, `round trip: not run: <reason>`, and the
import goes on: a build `compose` refuses (`ComposeError`), a chart that cannot be compared
(`CompareError`: a page footer, a file that is not a chart), LibreOffice or Ghostscript
missing or failing (`RenderError`), or the disk (`OSError`). The other cases print the same
line with their own reason: `a text file has no drawn chart to compare with`, `the source
has no chords` (a lyrics sheet), `the chords and the words came from two files`
(`--words`).

The round trip never stops the import and never changes the exit status (decision I5). It
is a report: a hand-made chart can sit up to half a space from its syllables, so moves of
up to 2.5 pt are expected there (parent section 5 rule 7), and `sheets check --against` is
the command whose status says "the same".

### What is printed

Everything goes to standard output, in this order. Nothing printed holds more of the file
than a note does (rule 7.1).

```text
Lorem Ipsum/
  read: Lorem Ipsum - #.docx (house chart, in numbers)
  key: G, from Lorem Ipsum - G.docx (the folder's newest plain keyed chart)
  sections: 4; chords: 61
  notes:
    guessed: ...
    changed: ...
    left out: ...
  left behind: pictures 1, comments 2
  compared with Lorem Ipsum - lyrics.docx:
    Verse 2, line 3: the lyrics sheet divides this line in two
  round trip: built again as a numbers chart and compared with Lorem Ipsum - #.docx
    2 chords moved
    line 31 (Dolor sit): 4 moved 1.67 pt right
    largest move: 1.67 pt
  Lorem Ipsum.cho: written
```

- The first line is the song folder, relative to the Songs folder, as `build` prints it.
- `read:` names the file and the importer's `SourceKind`, with `in numbers` for a numbers
  chart. A `.doc` adds `, converted from .doc by LibreOffice`. A lyrics sheet whose kind
  came from the hint adds `, by its name`.
- `sections:` counts the sections of the song; `chords:` counts every chord in it (lead-ins
  and chord-only lines included, annotations and bars not). A words-only source prints
  `sections: 4; no chords`.
- `notes:` lists every `Note` as the importer words it. With none, the line is `notes:
  none`. With `--words` there are three groups, headed `notes on <chords file>:`, `notes on
  <words file>:` and `notes on joining them:`.
- `left behind:` lists each count in `Imported.left_behind` that is not zero, by the name
  `docx_io` gives it, except `tabs`, which a note already covers. With none, the line is
  left out.
- The passed-over warning of section 2, when there is one, comes right after `read:`.
- The last line is `<name>: written`.

Exit status: 0 when the source was written; 1 when the run was refused or the write failed.

## 5. Writing

- **The target** is `<song folder>/<folder name>.cho`. A folder "has a source" when that
  path is a file (parent 4.5).
- **A folder that has a source, with no `--as`**, is refused before anything is read:
  `<folder>: already has a song source, <folder name>.cho, which was not changed; to write
  this import beside it for merging by hand, give --as <file name>.cho`.
- **`--as <file name>`** writes that name in the song folder instead. It is checked by
  `files.check_as_name(name, folder=..., suffix=".cho")`: a name with a folder in it, a name
  not ending in `.cho`, a name Windows cannot hold, and a name that exists are refused.
  `--as` in a folder with no source is refused too: `--as: <folder> has no song source yet;
  leave out --as and the import becomes its source`. The file written is not a source or an
  arrangement until a person renames or marks it (parent 4.3); the command adds no
  `{x_arrangement}`.
- **The bytes** are `chordpro.write(song)` as UTF-8, with no byte order mark and `\n` line
  ends, as `chordpro.write` gives them.
- **The write** is `files.write_new(target, data)`: a temporary name, then a rename, and it
  never replaces a file. A `FileSafetyError` (a file that appeared since the check, a lock
  file, a failed write) or `OSError` stops the run with its message and exit status 1.
  There is no `--overwrite`: import never replaces a source (parent 7.2).
- The write is the last step, after the round trip, so everything printed above it is about
  the source that is then written.

## 6. Corrections to the importer

Found on 2026-12-21 by building the Lorem keyed and numbers charts from
`tests/fixtures/lorem_sample_source.cho`, importing each and building again: four chords
moved 2.23 to 5.56 pt in each chart, all of them after a line's last word, and the cue
`^unus ictus` came back as `unus ictus` two spaces nearer the words.

### Marks past the words keep their distance from the last letter

Parent section 5 rule 8 says a chord past the end of the words keeps its distance from the
last letter, in whole spaces, and the build reads the source that way
(`compose/chordline.py`: a mark at index `i` past the words is wanted `(i - len(words))`
spaces after them). The importer (`importers/marks.py`, `pair_line`) measures only the
first such mark from the last letter. Each later one it measures from the end of the mark
before it, so the widths of the marks between are lost: `nisi[Am7]  [G/B]` is rebuilt with
`G/B` one space left of where it was.

Corrected rule, for every chord and bar past the words:

- Its index is the end of the words plus its distance from the last letter's right edge to
  its own left edge, in whole spaces.
- The count is the nearest whole number of spaces, a half rounding down, as today. The one
  exception keeps a rebuilt chart exact: a mark that stands no more than the build's
  minimum gap after the mark before it takes the largest whole count that does not put it
  right of where it is. The build then pushes it out to its minimum gap, which is where it
  was. The minimum gaps are the build's own (`placement`): two spaces between the first
  mark past the words and a chord before it, one space between two marks past the words.
- A later mark is always at least one character after the mark before it, and a bar at
  least one space after the words, so order and the bar's own character survive.
- The words and the chords over them are not touched.

### An end-of-line cue keeps its caret and its place

Today a cue on the lyric line is sorted in among the chords above it by its position, which
puts a lyric-line position into the chord line's spacing, and its leading `^` is removed.
Corrected (decision I8):

- An end-of-line cue is written after every chord and bar of its line.
- Its index is the index of the last chord past the words (or one past the last bar, or the
  end of the words, whichever is furthest right) plus the number of spaces between the
  words and the cue on the chart's lyric line. That is the count the build prints back
  (`compose/chordline.py`, `_lyric_runs`).
- It keeps a leading `^`, as it already keeps `}`: `[*^unus ictus]`. The caret points at
  the chord above it, and the build prints an annotation's text as written.
- A cue on a chord line is unchanged: it goes to the letter under it, without a caret
  (parent 12.3, the `^one beat` row).

### A lyrics sheet's kind may be given

`ImportOptions` gets `sheet_kind: SourceKind | None = None`. `read_lyrics_sheet` reads the
sheet as that kind when it is `SLIDE_SHEET` or `CONGREGATION_SHEET`, and guesses as today
when it is `None`. When the kind given differs from the guess, one note says so (`read as a
congregation sheet, as its name says; its blocks and repeat markers look like a slide
sheet`, or the other way around). Any other value is a `ValueError`.

## 7. Decisions

| # | Question | Decided | Why |
|---|---|---|---|
| I1 | How is the song named? | By the file's path. The song folder is the file's own folder, which must be a song folder under `SONGSHEETS_SONGS` | The parent's command row takes `<file>` and says a file outside a song folder is an error. One path names both the song and the file to read |
| I2 | Which module holds the command? | `songsheets/commands/import_song.py` (the command) and `songsheets/commands/round_trip.py` (build again and compare) | `import` is a Python keyword. The round trip is its own unit because `sheets catalog` runs it for every folder |
| I3 | An old `.doc` | Converted to a `.docx` copy by LibreOffice in a temporary folder, then imported; the round trip compares with the copy | Parent 4.5 tested all 19 `.doc` charts this way, and 8 folders have nothing else. `render.convert` already does it. The importer's own refusal of `.doc` stays, for callers that have not converted |
| I4 | A file in a version subfolder | Refused: `<file>: in a version subfolder of <song>; importing an arrangement is not built yet` | Its source would be an arrangement (`{x_arrangement}`, its own name rules, parent 4.5), which belongs with the catalog conversion. Writing a plain source there would make a file no command reads |
| I5 | Does a round trip with differences stop the import? | No. It is printed; the source is written; exit status 0 | The source never replaces anything and the differences are the report the user wants. A hand-made chart nearly always differs a little. `check --against` is the command with a "same" status |
| I6 | Is a lyrics sheet or a text file round-tripped? | No | The parent defines the round trip for charts as drawn. A text file has no drawn chart, and a hand-made lyrics sheet rebuilt in blocks of four differs by design |
| I7 | `--words`: header fields the lyrics sheet lacks | Filled from the chords file, and said | A chart given as the chords file holds the road map and tempo, which a congregation sheet never has. Nothing the words sheet has is replaced |
| I8 | Does an end-of-line cue keep its `^`? | Yes | The caret says which chord the cue belongs to. The Lorem sample source writes `[*^unus ictus]`, the build prints it as written, and a brace cue already keeps its `}`. This changes what the importer was built to do for a lyric-line cue; the chord-line `^one beat` row is unchanged |
| I9 | Is the CCLI license number needed? | Yes: `profile.ccli_license()` must be set, or the run is refused | Without it a license number that got past the CCLI line reader could reach the source (rule 7.1a's backstop), and every chart build needs it anyway |
| I10 | Which lyrics sheet is a chart compared with? | The newest slide sheet, else the newest congregation sheet, kinds by `check.kind_from_path` | The report is about slides (parent 4.1). In an older folder the slide sheet is the `PPT lyrics` one (decision B13) |
| I11 | Is a large print or partial chart refused? | No: imported with a warning | The user named the file. The catalog passes such charts over because it picks for itself |
| I12 | Rounding a mark past the words | Nearest whole space, except at the build's minimum gap, where it rounds down | Nearest is the best reading of a hand-made chart. At the minimum gap rounding up would move the rebuilt chord right by up to half a space, and rounding down lets the build's minimum gap restore it exactly |

## 8. Changes to the parent spec

- **4.1**, the row "Cue at the end of a lyric line": the annotation is written after every
  chord and bar of the line and keeps a leading `^` or `}`.
- **4.3**, the `sheets import` row: `<file>` is a path; `.doc` is converted; the reference
  key, the kind hint, the lyrics sheet comparison, the passed-over warning and the round
  trip are named; it needs `SONGSHEETS_SONGS` and the license number; a version subfolder is
  refused; exit statuses. The paragraph above the table names `commands.import_song` and
  `commands.round_trip`.
- **5, rule 8**: the distance of a mark past the words is from the last letter to the
  mark's own left edge, for every such mark, with the rounding of decision I12.
- **6**, the "Round trip" row: built, with `sheets import`.
- **11**: the plans table row for `sheets import` names its plan and state; the "Next"
  paragraph moves on to the `song-chart` skill.
- **12.3**: the `^one beat` row is split in two (a cue on a chord line, unchanged; an
  end-of-line cue, which keeps its caret and its place); a new row for marks past the
  words; the two round-trip rows (one chord moved about 2 pt, and a toolkit-built chart)
  name the tests that hold them.
- **12.4**: the two `import` rows name their tests; new rows for `--words`, `.doc`, the
  version subfolder refusal, the round trip that cannot run, and the hand-made samples'
  round trip.
- **14**: `sheets import` joins "Built"; seven commands run; next is the `song-chart` skill.
- **README**: `sheets import` moves from "still planned" to the commands table.

## 9. Testing

Fixtures hold only Lorem Ipsum. Unit tests draw with the font widths
(`tests.build_tree.font_width_draw`), never LibreOffice; tests that need LibreOffice are in
the `render` xdist group under `tests/integration`.

**The importer corrections** (`tests/unit/test_importers_marks.py`, and a build-import
test):

- A chord line `Am7  G/B` after the words: both marks at their distance from the last
  letter; the existing tests of a single mark past the words still pass.
- A run of chords and bars one space apart after the words (`A E | D`): imported, built and
  imported again gives the same line.
- A mark at the minimum gap whose nearest count would round up: imported at the lower
  count, and the rebuilt chord line is the same run for run.
- A property test (`hypothesis`): for a Lorem line with one to four chords and bars past
  the words, at gaps of zero to twelve spaces, building, importing and building again gives
  the same chord line and lyric line, run for run.
- An end-of-line cue with a caret, under chords past the words: imported after them, the
  caret kept, as many spaces on as the chart has; a brace cue the same; a chord-line cue
  still loses its caret and goes to its letter.
- The Lorem sample source built as a keyed chart, a numbers chart and (with the key-change
  source of `tests/integration/test_command_build_rendered.py`) a key-change chart; each
  imported and built again: the second build is the same document as the first, run for
  run, and importing that again gives the same song (the import has settled).
- `ImportOptions.sheet_kind`: a sheet the guess reads as a slide sheet, given as a
  congregation sheet, has each block as its own verse, no road map, and the note; the
  reverse; `None` is today's behavior; a chart kind is a `ValueError`.
- `importers.names.passed_over`: each of the five notes, in any letter case, and plain
  names.

**The command** (`tests/unit/test_command_import.py`, on a Lorem Songs folder in
`tmp_path`):

- Each refusal of section 1 steps 1 to 4, with nothing written and the message naming the
  option, the file or the variable: no Songs folder; no license number; a missing file; a
  folder as `<file>`; a `.pdf`; a file outside the Songs folder; a file in a container
  folder itself; a file in a version subfolder; a file in `_backups`; `--words` missing or
  not a `.docx`; a folder with a source and no `--as`; `--as` with no source; an `--as`
  name with a folder, without `.cho`, or that exists.
- A numbers chart in a folder with no source: `<folder name>.cho` is written, reads back as
  the imported song, and the input file's bytes are unchanged (parent 12.4). A mashup folder
  and a folder in a container folder work the same way.
- A folder whose source has words, with `--as`: the second file is written, the source's
  bytes are unchanged, and the new file holds no `{x_arrangement}`.
- The reference key: the newest plain keyed chart's key; `- Bm` gives D; `- D,E` gives D; a
  chart with a note is not used; no keyed chart gives C; a keyed chart ignores it. The
  `key:` line for each.
- The kind hint: a plain `- lyrics` beside a `- PPT lyrics` sheet is read as a congregation
  sheet; a `- PPT lyrics` sheet as a slide sheet; a plain `- lyrics` alone by the guess.
- The folder's lyrics sheet: a chart with a packed line beside a slide sheet that divides
  it prints the line's place; the slide sheet is preferred to a newer congregation sheet;
  a sheet that cannot be imported prints `not compared with`.
- `--words`: the Emmanuel shape (short fragments in a text file, longer lines on the sheet)
  writes the merged source; words that do not match are refused by section and line number;
  a `<file>` with no chords and a `--words` file with chords are each refused; a header
  field the sheet lacks is filled and said; three note groups are printed.
- The round trip with the font-width drawing: a toolkit-built chart prints `the same` and
  no moved chord; a chart with one chord moved by one fine space prints that chord and no
  other (parent 12.3); a chart with a page footer, and a draw that raises `RenderError`,
  each print `round trip: not run:` and the source is still written with status 0; a text
  file, a lyrics sheet and `--words` print their own reasons.
- A chart named `(large print)` and one named `chorus only` print the warning and are
  imported.
- A write that fails (`files.write_new` made to raise) exits 1 and leaves no file.
- What is printed: every line of every case above holds no more than the first two words of
  any line of its fixture (rule 7.1), tested as the other commands test it.
- `sheets --help` lists `import`; `cli.COMMANDS` holds it.

**Drawn by LibreOffice** (`tests/integration/test_command_import_rendered.py`):

- The Lorem keyed, numbers and key-change charts built by the toolkit, each imported with
  `sheets import` in a Lorem Songs folder: the round trip prints a largest move of 0.00 pt
  and lists no chord (parent 12.3).
- A toolkit-built chart with one chord moved right by one 8 pt space (about 2.2 pt): the
  round trip lists that chord with its move and no other.
- The two hand-made samples (`lorem-sample-numbers.docx`, `lorem-sample-keyed.docx`, copied
  in as `Lorem Ipsum - #.docx` and `Lorem Ipsum - G.docx`): every chord the round trip
  lists is more than 0.8 pt from the sample, and every move is at most 2.5 pt. A chord
  measured further than that is not accepted silently: the plan's acceptance task finds the
  cause, and either fixes it or pins the chord by name with its measured distance and the
  cause, as parent 12.4 does for the chords of decisions B2 and B12.
- A `.doc` made from the Lorem keyed sample with `render.convert`: imported, the `.doc`'s
  bytes and its folder's listing unchanged apart from the new `.cho`.

**A real song, by hand** (not a test in the repository): one real song folder is copied to
a scratch folder outside the repository and outside the Songs folder, `SONGSHEETS_SONGS` is
pointed at the scratch folder for that run only, and `sheets import`, `sheets build` and
`sheets check --against` are run there. The real Songs folder is never written to.

## 10. Not in scope

- `sheets catalog`: choosing which file of a folder to read, variants, arrangements and the
  report (parent 4.5, build step 4).
- Importing an arrangement (a file in a version subfolder).
- The `song-chart` skill (build step 9), which comes next as its own piece.
- Large print, and any change to where the build places chords (decision B12 is settled).
- A way to give the reference key or the sheet kind on the command line.
