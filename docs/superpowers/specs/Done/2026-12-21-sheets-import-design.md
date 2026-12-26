# `sheets import` and the round trip: design spec

**Date:** 2026-12-21

**Status:** implemented 2026-12-21 via `2026-12-21-sheets-import.md`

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
5. **Corrections to the importer and one new option**, found by running the round trip on the Lorem Ipsum
   samples on 2026-12-21. A chart the toolkit built itself did not come back the same: chords
   after a line's last word moved up to 5.56 pt, and a cue at the end of a lyric line lost its
   caret and its place. Section 6 fixes both, so such a chart comes back with every chord
   where it was, bar the chords section 6 now corrects.

## Key terms

| Term | Meaning |
|---|---|
| Song source | The song's ChordPro file, `<folder name>.cho`, in its song folder (parent 4.1). |
| Song folder | A folder directly in the Songs folder or in a container folder, or a mashup folder inside one (parent 4.3; `service.songs.song_folders`). |
| Version subfolder | A folder inside a song folder that is not a mashup folder and not on `profile.NEVER_READ_FOLDERS`: it holds a version of the same song (parent 4.3; `service.songs.source_files`). A folder inside a mashup folder is not one. |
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
2. `<file>`: it exists and is a file (a relative path is looked for where the command runs, then
   in the Songs folder; when neither has it, the message says both places were tried); its type is `.docx`, `.doc` or `.txt`; its folder is a
   song folder (compared as resolved paths). A file in a version subfolder is refused with a
   message of its own (decision I4); any other place (a folder inside a mashup folder and
   `_backups` included) is `<file>: not inside a song folder of the Songs folder`. A folder
   that cannot be listed here or in section 2 stops the run: `<folder>: could not be listed:
   <reason>`.
3. `--words`, when given, which may be relative the same way: the file exists, is a file (a folder is refused), and is a `.docx`.
4. The target (section 5): a folder that has a source and no `--as`; `--as` in a folder with
   no source; an `--as` name `files.check_as_name` refuses.
5. Reading: `importers.import_file` on `<file>` and on the `--words` sheet
   (`SongImportError`), the `.doc` conversion (`RenderError`, `OSError`), and joining the
   two files (`SongImportError`).

A path the operating system cannot resolve is refused as `<path>: cannot be read: <reason>`.
Steps 1 to 4 read no file's contents, so a refusal costs nothing. After step 5 the import
cannot be refused; the folder comparison and the round trip (sections 2 and 4) only add to
what is printed.

### What is read

- **`.docx` and `.txt`**: `importers.import_file(path, options)`, as built.
- **`.doc`** (decision I3): a copy is converted to `.docx` by LibreOffice in a temporary
  folder (`render.convert(path, folder, "docx")`), and the copy is imported under the
  original's name with `.docx`, so a key in the file name is still read. The `.doc` and its
  folder are not changed. A conversion that fails (`RenderError`, or an `OSError` from the
  copy) stops the run: `<name>: could not be converted from .doc: <reason>`. A message the
  importer starts with the copy's `.docx` name is printed with the `.doc` name instead. The
  copy is kept until the round trip is over, then removed with its folder. The conversion
  and the round trip's drawings each make a LibreOffice profile of their own; a `.doc`
  import is rare, so the extra start-up time is accepted.
- The options passed are `ImportOptions(numbers_key=..., ccli_license=..., sheet_kind=...,
  song_name=...)`, from section 2. `song_name` is the song folder's name as the Songs folder lists
  it; the importer uses it to choose between the title the chart gives and the folder's spelling,
  and to name a text file's title when the first line is a remark (corrections spec, section 3).
  With none given nothing changes.

## 2. What the folder adds

Each of these reads the song folder of `<file>` and nothing outside it.

### The reference key of a numbers chart (parent decision D20)

`ImportOptions.numbers_key` is the key of the folder's most recently saved plain keyed
chart. The command lists the folder's `.docx` and `.doc` files itself (an old `.doc` chart
counts like any other, parent 4.5; only its name is read), leaving out Word's `~$` owner
files, newest first: saved times compared to the second, and of two saved in the same
second the later name in alphabetical order first, ignoring letter case (the order of
`commands.sheet_names.folder_sheets`). The first file that passes all of these gives the
key:

- `importers.names.read_chart_name` reads its name as a keyed chart (not numbers) with no
  note after the key;
- it has no variant note before the key either: `importers.names.variant_note(file name,
  folder name)` (new) returns the note in parentheses that stands just before the `- <key>` part
  when those parentheses are not part of the folder's own name (`Lorem (blues) - G.docx` in
  the folder `Lorem` gives `blues`; `Forever (Johnson) - G.docx` in `Forever (Johnson)`
  gives none; parent 4.5), and a chart with one is a variant, which decision D20 does not
  use;
- `importers.names.source_key(written)` (new) can turn its first key (`- D,E` gives D) into
  the key a source holds: the major key it stands for (`Bm` gives D), respelled where the
  importer respells it (`G#` gives `Ab`). `importers.chart` uses the same function for
  every key it reads, so the two cannot disagree. A key it refuses (`ChordError`) passes
  the chart over with one printed line, `not used for the key: <name>: <reason>`, and the
  next chart is tried.

The command passes the key as written (`Bm`) and the importer converts it, so the
importer's own note and `key_origin` say "D, from Bm". With no such chart the key is C, and
the importer's note says so. The folder is listed whatever the file's kind, but the key is
used only when the chart is in numbers.
A distance cue in a numbers chart (`modulate up a whole step`) is carried into the source as
a `{key}`, counted from this reference key (corrections spec, section 2).

The printed `key:` line names where the key came from: `key: D, from Bm, the key of Lorem -
Bm.docx (the folder's newest plain keyed chart)`, `key: C (the folder has no plain keyed
chart)`, for a keyed chart the importer's `key_origin` (`key: G, from the Key: line`), and
for a words-only source `key: none (words only)`.

### The kind of a lyrics sheet (decisions B3, B13)

The importer decides slide sheet or congregation sheet from the sheet's content. The name
is better evidence where it says anything, so the command passes a hint,
`ImportOptions.sheet_kind` (new, section 6), worked out with `check.kind_from_path` and
`check.is_ppt_lyrics_name`:

| The name and folder say | Hint |
|---|---|
| `kind_from_path` gives a congregation lyrics sheet: `- lyrics (congregation sheet)`, or a plain `- lyrics` beside a `- PPT lyrics` sheet (decision B13) | congregation sheet |
| It gives a slide lyrics sheet and `is_ppt_lyrics_name(name)` is true: `- PPT lyrics` | slide sheet |
| It gives a slide lyrics sheet otherwise: a plain `- lyrics` in a folder with no `- PPT lyrics` sheet (decision B3: nothing settles it) | none: the importer's own guess |
| It gives a chart or a combined file, or raises `CheckError` (a name it refuses) | none |

The hint is used only when the file holds no chord lines. The same rule gives the hint for
a `--words` sheet and for the folder's lyrics sheet below.

### Lines the lyrics sheet divides in two (parent 4.1, packed lines)

When `<file>` is a chart with words and `--words` is not given, the command looks for the
folder's lyrics sheet: among `folder_sheets(folder)`, newest first, with each sheet's kind
from `check.kind_from_path`, the first slide lyrics sheet, else the first congregation
lyrics sheet. It imports that sheet and prints each line
`importers.lines_divided_by(chart song, sheet song)` returns, or `compared with <name>: no
line divided` when there is none. That import's own notes are not printed. A sheet that
cannot be imported gets one line (`not compared with <name>: <reason>`), and no other
sheet is tried. Slides are
what the report is for, so the slide sheet is preferred; in an older folder that is the
`PPT lyrics` one.

### A chart the catalog would pass over (parent 4.5)

A chart whose name carries `large print`, `chorus only`, `short`, `no bridge` or `compact`
is still imported, since the user named the file, with one warning line: a large print
chart puts its cut lines into the source, and a partial chart lacks sections. The words are
looked for in the note after the key and in the variant note before it (`variant_note`,
above), in any letter case. The test is a new function in `importers.names`,
`passed_over(file name, folder name) -> str | None`, returning the reason (`a large print chart: its line cuts go into the source`, `a partial chart: the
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
  name of the file it is about (section 4, "What is printed"). Each file's `left behind:`
  line follows its own group. The `key:` line is the chords file's.
- No round trip is run and no folder lyrics sheet is compared.

## 4. The round trip, and what is printed

### The round trip

Run when `<file>` is a Word chart (`.docx` or `.doc`), `--words` is not given, and the
chart is not large print:

1. Build the chart again from the imported song: `compose.numbers_chart(song)` when the
   chart was in numbers, else `compose.keyed_chart(song, compose.chart_keys(song, None))`,
   which is the source's own key or keys.
2. Write the build into a temporary work folder (`render.process.work_folder`), in a
   subfolder of its own, under the compared file's name (the `.docx` name), as
   `commands.build._rows` does. Nothing is written in the song folder.
3. `compare.compare_files(reference=<the build>, sheet=<the original>, chart=True,
   draw=...)`, drawing both with LibreOffice through `commands.drawings.Drawings`. With the
   original as the sheet, every line number printed is the original's, as in `sheets
   build`, and a move is how far the original's chord sits from the rebuilt one. For a
   `.doc` the original is the converted copy.
4. Print the summary, then the largest move (always the second line, so the cap never
   hides it; `0.00 pt` when no chord moved), then the legend `added: in your file only;
   removed: in this build only` when a chord or line is added or removed, then the other
   lines of `Comparison.notes()` (each moved chord, then chords and lines only one file
   has), 12 at most, then `and N more` (the cap `sheets build` uses). The line about
   `--all` is left out, as in `build`. Found in the local try of 2026-12-21: with the
   largest move among the capped lines, a real chart's 20 moved chords hid it. The largest
   move is of chords and bars only; a cue's words that moved are listed as `cue word ...
   moved` and counted apart in the summary.

A round trip that cannot run is said in one line, `round trip: not run: <reason>`, and the
import goes on: a build `compose` refuses (`ComposeError`), a chart that cannot be compared
(`CompareError`: a page footer, a file that is not a chart), LibreOffice or Ghostscript
missing or failing (`RenderError`), or the disk (`OSError`). The other cases print the same
line with their own reason (a reason that names a file names it by its file name, never its
folder): `a text file has no drawn chart to compare with`, `the source
has no chords` (a lyrics sheet), `the chords and the words came from two files`
(`--words`), and `a large print chart is laid out at 14 pt, which is not built yet` (a
chart whose name carries `large print`, by `passed_over`).

The round trip never stops the import and never changes the exit status (decision I5). It
is a report: a hand-made chart can sit up to half a space from its syllables, so moves of
up to 2.5 pt are expected there (parent section 5 rule 7), and `sheets check --against` is
the command whose status says "the same". A hand-made chart's header lines can show as `the line changed` or as lines
added (in the local try of 2026-12-21, a road map line typed with its tempo, and CCLI lines
the importer could not read).

### What is printed

Everything goes to standard output, as `sheets build` prints, in this order. Nothing
printed holds more of the file than a note does (rule 7.1).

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
    largest move: 1.67 pt
    line 31 (Dolor sit): 4 moved 1.67 pt right
  Lorem Ipsum.cho: written
```

- The first line is the song folder, relative to the Songs folder, as `build` prints it.
- `read:` names the file and the importer's `SourceKind`, with `in numbers` for a numbers
  chart. A `.doc` adds `, converted from .doc by LibreOffice`. A lyrics sheet whose kind
  came from the hint adds `, by its name`.
- `sections:` counts the sections of the song; `chords:` counts every chord in it (lead-ins
  and chord-only lines included; annotations, bars and chords written inside a note such as
  `intro: [G] [C]` are not). A words-only source prints
  `sections: 4; no chords`.
- `notes:` lists every `Note` as the importer words it. With none, the line is `notes:
  none`. With `--words` there are three groups, headed `notes on <chords file>:`, `notes on
  <words file>:` and `notes on joining them:`.
- `left behind:` lists each count in `Imported.left_behind` that is not zero, by the name
  `docx_io` gives it, except `tabs`, which a note already covers. With none, the line is
  left out.
- The passed-over warning of section 2, when there is one, comes right after `read:`.
- The last line is `<name>: written`. After a write that fails it is the failure's message,
  then `nothing was written`.
- `import` comes after `build` in `cli.COMMANDS`, so `sheets --help` lists it there.

Exit status: 0 when the source was written; 1 when the run was refused or the write failed.

## 5. Writing

- **The target** is `<song folder>/<folder name>.cho`, where the folder name is the song
  folder as the Songs folder lists it (`Place.entry`; the folder the file is in is the
  resolved one, and the source is written there). A folder "has a source" when an entry of
  that name, in any letter case, is a file (parent 4.5); an entry of that name that is a
  folder is refused: `<folder name>.cho: is a folder, not a song source`.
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
  ends, as `chordpro.write` gives them. They are made before anything is printed: a song
  that cannot be written out (`ChordProError`, `UnicodeEncodeError`) is refused as
  `<name>.cho: the song source could not be written: <reason>`, with no report and no file.
  The joined song of `--words` is checked (`importers.result.checked_song`) in the same way.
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
before it, so the widths of the marks between are lost: a chart line with `Am7` at the end
of the words and `G/B` two spaces after `Am7` is rebuilt with `G/B` one space left of where
it was.

Corrected rule, for every chord, bar and chord-line cue past the words:

- Its index is the end of the words plus its distance from the last letter's right edge to
  its own left edge, in whole spaces: the nearest whole count, a half rounding down, as
  today, and never below zero (a bar: one). The lyric is padded with spaces to each new
  index, as today, since `chordpro.write` refuses a mark outside the lyric.
- The one exception keeps a rebuilt chart exact. A mark that stands no more than the
  build's minimum gap after the mark before it is written as close as the source allows:
  the first mark past the words takes the largest whole count that does not put it right of
  where it is; a later mark goes one character after a chord or cue before it, or two after
  a bar (`[A] [E] | [D]`, the form parent section 5 rule 3 gives for such a run). The build
  then pushes it out to its minimum gap, which is where it was.
- The minimum gaps are the build's own (`placement`): two spaces between the first mark
  past the words and the chord before it, which is a chord or cue over the words, or the
  line's lead-in chord when nothing else stands before it; one space between two marks past
  the words. The importer therefore keeps the lead-in chord's right edge as the edge of
  "the mark before".
- A later mark is always at least one character after the mark before it, so order
  survives.
- A double bar typed `||` is written as two bars, as today; the build draws them one space
  apart, and the import notes it (`<where>: a double bar is rebuilt as two bars a space
  apart`).
- A cue on the chord line past the words (a repeat `x2`, italic text after the last chord)
  is placed by the same rule. The build prints any annotation past the words at the end of
  the lyric line, so the import notes it (`<where>: a cue after the last chord moves to the
  end of the lyric line`).
- The words and the chords over them are not touched.

Checked on 2026-12-21 with a scratch copy of `pair_line` holding this rule: the Lorem keyed
and numbers charts came back with no line different (5 each today) and gave back every
lyric line of `lorem_sample_source.cho`; 4,500 random Lorem lines with one to four marks
past the words, lead-ins and cues came back exact; without the minimum-gap exception 208
of 1,500 did not. `compose` never cuts a line in two or moves chords to a chord-only line
(it reports a wide line and leaves it), so a toolkit-built chart holds neither.

### An end-of-line cue keeps its caret and its place

Today a cue on the lyric line is sorted in among the chords above it by its position, which
puts a lyric-line position into the chord line's spacing, and its leading `^` is removed.
Corrected (decision I8):

- An end-of-line cue is written after every chord, bar and cue of its line.
- Its index counts from the furthest right of the end of the words, the last mark past the
  words (chord or annotation) and one past the last bar, plus the number of spaces between
  the words and the cue on the chart's lyric line. The build prints that many spaces back,
  and at least two (`compose/chordline.py`, `_lyric_runs`).
- It keeps a leading `^`, as it already keeps `}`: `[*^unus ictus]`. The caret points at
  the chord above it, and the build prints an annotation's text as written.
- A cue on a chord line over the words is unchanged: it goes to the letter under it,
  without a caret (parent 12.3, the `^one beat` row).

### A superscript in a cue is noted

An italic cue's text is flattened, so a superscript in it (the `nd` of `2nd`) is put on the
line like the rest. A cue on a chord line, on a chord-only line or at the end of a lyric line
that holds a superscript character adds one note for the line, `a superscript in a cue was put
on the line` (a change). A superscript inside a chord (the `7` of `A7`) is not a cue and
gets no note.

### A key named `C#`

`importers.names.source_key` (section 2) holds the importer's respellings, moved from
`importers/chart.py` (`_RESPELLED`), and adds `C#`, written `Db`. Today a keyed chart
named `- C#` cannot be imported at all.

### A lyrics sheet's kind may be given

`ImportOptions` gets `sheet_kind: SourceKind | None = None`. `read_lyrics_sheet` reads the
sheet as that kind when it is `SLIDE_SHEET` or `CONGREGATION_SHEET`, and guesses as today
when it is `None`. With a kind given, the notes that explain the guess are left out; when
the kind given differs from the guess, one note says so (`read as a congregation lyrics
sheet, as its name says; its blocks and repeat markers look like a slide sheet`, and the
reverse, `read as a slide lyrics sheet, as its name says; it has no repeat markers and a
block longer than a slide`). `ImportOptions.__post_init__` raises `ValueError` for any
other value.

### Corrections after the first real service (2026-12-21)

The first real service showed that every imported source needed edits by hand. The
`2026-12-21-first-service-corrections-design.md` spec changes the importer, and these changes
belong to this section:

- A chord moves to the nearest syllable start when it stands where none can start, and a bar
  goes with its chord (that spec's section 1). A chart the toolkit built comes back with those
  four chords of the Lorem sample moved. The chord after a corrected one on the same line can shift
  by up to about half a point (under 0.6 pt), since the build spaces it from the one before; every
  other chord is where it was.
- A key-change cue that gives a distance is read, on keyed and numbers charts (section 2).
- Authors beside the tempo, starred road map tokens and labels, numbered verse lines, trailing
  dots, the title's spelling and the credits at the foot of a chart are read (section 3).
- `5^7` is a chord, a line that looks like chords but was kept as words is noted, `<file>` and
  `--words` may be relative, and a Title Case title is noted (section 4).
- A key change inside a verse is noted with the way to write it: end the section there, add
  `{key: ...}`, and give the rest the same label.

## 7. Decisions

| # | Question | Decided | Why |
|---|---|---|---|
| I1 | How is the song named? | By the file's path. The song folder is the file's own folder, which must be a song folder under `SONGSHEETS_SONGS` | The parent's command row takes `<file>` and says a file outside a song folder is an error. One path names both the song and the file to read |
| I2 | Which module holds the command? | `songsheets/commands/import_song.py` (the command) and `songsheets/commands/round_trip.py` (build again and compare) | `import` is a Python keyword. The round trip is its own unit because `sheets catalog` runs it for every folder |
| I3 | An old `.doc` | Converted to a `.docx` copy by LibreOffice in a temporary folder, then imported; the round trip compares with the copy | Parent 4.5 tested all 19 `.doc` charts this way, and 8 folders have nothing else. `render.convert` already does it. The importer's own refusal of `.doc` stays, for callers that have not converted |
| I4 | A file in a version subfolder | Refused: `<file>: in a version subfolder of <song>; importing an arrangement is not built yet`. A folder inside a mashup folder is not a version subfolder and gets the general message | Its source would be an arrangement (`{x_arrangement}`, its own name rules, parent 4.5), which belongs with the catalog conversion. Writing a plain source there would make a file no command reads |
| I5 | Does a round trip with differences stop the import? | No. It is printed; the source is written; exit status 0 | The source never replaces anything and the differences are the report the user wants. A hand-made chart nearly always differs a little. `check --against` is the command with a "same" status |
| I6 | Is a lyrics sheet or a text file round-tripped? | No | The parent defines the round trip for charts as drawn. A text file has no drawn chart, and a hand-made lyrics sheet rebuilt in blocks of four differs by design |
| I7 | `--words`: header fields the lyrics sheet lacks | Filled from the chords file, and said | A chart given as the chords file holds the road map and tempo, which a congregation sheet never has. Nothing the words sheet has is replaced |
| I8 | Does an end-of-line cue keep its `^`? | Yes | The caret says which chord the cue belongs to. The Lorem sample source writes `[*^unus ictus]`, the build prints it as written, and a brace cue already keeps its `}`. This changes what the importer was built to do for a lyric-line cue; the chord-line `^one beat` row is unchanged |
| I9 | Is the CCLI license number needed? | Yes: `profile.ccli_license()` must be set, or the run is refused | Without it a license number that got past the CCLI line reader could reach the source (rule 7.1a's backstop), and every chart build needs it anyway |
| I10 | Which lyrics sheet is a chart compared with? | The newest slide sheet, else the newest congregation sheet, kinds by `check.kind_from_path` | The report is about slides (parent 4.1). In an older folder the slide sheet is the `PPT lyrics` one (decision B13) |
| I11 | Is a large print or partial chart refused? | No: imported with a warning | The user named the file. The catalog passes such charts over because it picks for itself |
| I12 | Rounding a mark past the words | Nearest whole space, except at the build's minimum gap: the first such mark rounds down, a later one is written one character on (two after a bar) | Nearest is the best reading of a hand-made chart. At the minimum gap rounding up would move the rebuilt chord right by up to half a space; the closest form lets the build's minimum gap restore it exactly, and keeps the source form `[A] [E] \| [D]` of parent section 5 rule 3 |
| I13 | A large print chart's round trip | Not run | `compose` has no large print yet (build step 7), so the rebuild would be a 12 pt chart and nearly every row would differ |
| I14 | The round trip's direction | The build is the reference and the original the sheet | Line numbers are then the user's file's, as in `sheets build`; the temporary build is gone by the time the report is read |

## 8. Changes to the parent spec

- **4.1**, the row "Cue at the end of a lyric line": the annotation is written after every
  chord and bar of the line and keeps a leading `^` or `}`. The row "Cue at a point in a
  chord line, or `^one beat`" says "on a chord line".
- **2026-12-20 build spec, decision B3**: "the importer keeps its own guess" is narrowed:
  `sheets import` gives the kind where the name settles it (`ImportOptions.sheet_kind`).
- **4.5 and decision D20**: an old `.doc` keyed chart's name can set the reference key; a
  chart with a variant note before the key is not plain.
- **4.3**, the `sheets import` row: `<file>` is a path; `.doc` is converted; the reference
  key, the kind hint, the lyrics sheet comparison, the passed-over warning and the round
  trip are named; it needs `SONGSHEETS_SONGS` and the license number; a version subfolder is
  refused; exit statuses. The paragraph above the table names `commands.import_song` and
  `commands.round_trip`.
- **5, rule 8**: the distance of a mark past the words is from the last letter to the
  mark's own left edge, for every such mark, with the rounding of decision I12. A cue on
  the chord line past the words is placed the same way.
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
- A run of chords and bars one space apart after the words (`A E | D`): the source line
  ends `[A] [E] | [D]`; built and imported again it is the same line.
- A first mark past the words at the minimum gap whose nearest count would round up:
  imported at the lower count, and the rebuilt chord line is the same run for run. The same
  with a lead-in chord as the only chord before it (`[Am7] nisi[D]`).
- A property test (`hypothesis`): for a Lorem line with one to four chords and bars past
  the words, at gaps of zero to twelve spaces, with and without a lead-in chord, with and
  without a wide chord over the last word, and with and without an end-of-line cue:
  building, importing and building again gives the same chord line and lyric line, run for
  run.
- An end-of-line cue with a caret, under chords past the words: imported after them, the
  caret kept, as many spaces on as the chart has; one with no chord past the words; one
  after a bar; a brace cue the same; a chord-line cue over the words still loses its caret
  and goes to its letter.
- An italic `x2` on the chord line after the last chord: placed by its distance, and noted
  as moving to the end of the lyric line. A `||` past the words: two bars and the note.
- The Lorem keyed and numbers charts built by the toolkit, imported: every lyric line of
  the song equals the line in `lorem_sample_source.cho`.
- `source_key`: `Bm` gives D, `G#` gives `Ab`, `C#` gives `Db`, a name that is no key is a
  `ChordError`; a keyed chart named `- C#` imports with `{key: Db}`.
- `variant_note`: `Lorem (blues) - G.docx` in `Lorem`, `Forever (Johnson) - G.docx` in
  `Forever (Johnson)`, and a name with no parentheses.
- The Lorem sample source built as a keyed chart, a numbers chart and (with the key-change
  source of `tests/integration/test_command_build_rendered.py`) a key-change chart; each
  imported and built again: the second build is the same document as the first, run for
  run, and importing that again gives the same song (the import has settled).
- `ImportOptions.sheet_kind`: a sheet the guess reads as a slide sheet, given as a
  congregation sheet, has each block as its own verse, no road map, and the note; the
  reverse; `None` is today's behavior; a chart kind is a `ValueError`.
- `importers.names.passed_over`: each of the five notes, in any letter case, after the key
  and before it (`Lorem (large print) - G.docx`), and plain names.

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
- The reference key: the newest plain keyed chart's key; `- Bm` gives D; `- G#` gives `Ab`;
  `- D,E` gives D; a `.doc` keyed chart counts; a chart with a note after the key or a
  variant note before it is not used; a chart whose key cannot be read is passed over with
  its line and the next is used; no keyed chart gives C; a keyed chart ignores it. The
  `key:` line for each, and for a words-only source.
- The kind hint: a plain `- lyrics` beside a `- PPT lyrics` sheet is read as a congregation
  sheet; a `- PPT lyrics` sheet as a slide sheet; a plain `- lyrics` alone by the guess.
- The folder's lyrics sheet: a chart with a packed line beside a slide sheet that divides
  it prints the line's place; one that divides none prints `no line divided`; the slide
  sheet is preferred to a newer congregation sheet; a sheet that cannot be imported prints
  `not compared with`.
- `--words`: the Emmanuel shape (short fragments in a text file, longer lines on the sheet)
  writes the merged source; words that do not match are refused by section and line number;
  a `<file>` with no chords and a `--words` file with chords are each refused; a header
  field the sheet lacks is filled and said; three note groups are printed.
- The round trip with the font-width drawing: a toolkit-built chart prints `the same` and
  no moved chord; a chart with one chord moved by one 12 pt space prints that chord and no
  other, by the original's line number, with status 0 (parent 12.3); a chart with a line
  the build lacks prints the legend; a chart with a page footer, and a draw that raises
  `RenderError`, each print `round trip: not run:` and the source is still written with
  status 0; a text file, a lyrics sheet, `--words` and a large print chart print their own
  reasons.
- A `.doc` whose conversion fails (the converter made to raise `RenderError`, and
  `OSError`): refused, naming the `.doc`; nothing written. One that converts (the converter
  stood in for by a copy of a `.docx` fixture): `read:` says `converted from .doc by
  LibreOffice`.
- The `read:` line for each kind (`in numbers`, `by its name`), the `sections:` and
  `chords:` counts (a chord inside an intro note is not counted), and `left behind:` with
  and without counts.
- A chart named `(large print)` and one named `chorus only` print the warning and are
  imported.
- A write that fails (`files.write_new` made to raise) exits 1, prints `nothing was
  written` and leaves no file.
- What is printed: every line of every case above holds no more than the first two words of
  any line of its fixture (rule 7.1), tested as the other commands test it.
- `sheets --help` lists `import`; `cli.COMMANDS` holds it.

**Drawn by LibreOffice** (`tests/integration/test_command_import_rendered.py`):

- The Lorem keyed, numbers and key-change charts built by the toolkit, each imported with
  `sheets import` in a Lorem Songs folder: the keyed and numbers charts come back with the four
  corrected chords moved and listed (the chord after one on its line within 0.6 pt); the
  key-change chart prints a largest move of 0.00 pt and lists no chord (parent 12.3).
- A toolkit-built chart with one chord moved right by one 12 pt space (3.34 pt): the
  round trip lists that chord with its move and no other.
- The two hand-made samples (`lorem-sample-numbers.docx`, `lorem-sample-keyed.docx`, copied
  in as `Lorem Ipsum - #.docx` and `Lorem Ipsum - G.docx`): the largest move is at most
  2.5 pt, and, as measured, no line is reported as changed (the compare treats the
  CCLI line as the same). A chord
  measured further than that is not accepted silently: the plan's acceptance task finds the
  cause, and either fixes it or pins the chord by name with its measured distance and the
  cause, as parent 12.4 does for the chords of decisions B2 and B12.
  Measured on 2026-12-21, as LibreOffice draws them: the numbers sample's largest move is
  1.65 pt, with 39 chords more than 0.8 pt from the sample; the keyed sample's is 1.43 pt,
  with 25; neither shows a changed line. The toolkit-built keyed and numbers charts
  come back with the four corrected chords moved (the chord after one on its line within 0.6 pt)
  and the rest at 0.00 pt; the key change chart comes back at 0.00 pt.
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
