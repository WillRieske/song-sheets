# `sheets build`: design spec

**Date:** 2026-12-20

**Status:** implemented 2026-12-20 via `2026-12-20-song-sheets-build.md`

**Parent spec:** `2026-11-21-song-sheet-tooling-design.md` (sections 4.1, 4.3, 7.2, 9 (D7),
11, 12.3, 12.4, 13, 14)

## Summary

`sheets build <song>` writes one song's Word sheets from its song source, next to the
source: a keyed chart (`--key G`, or `--key G,A` for a song that changes key), the numbers
chart (`--numbers`), the slide lyrics sheet (`--lyrics`) and the congregation lyrics sheet
(`--congregation`). Most of what it needs is already built: finding the song and its source
(`service/songs.py`), building each sheet (`compose`), writing safely (`files`) and comparing
an existing sheet with a new build (`compare`). This spec joins them, names the few small
public functions that are missing (section 1, "New public functions"), and settles the
things the parent spec left to this plan (parent section 14, "What to do next", items 2
and 3):

1. **A format change counts as a difference.** Until now the comparison looked at chords and
   words only, so a file that differed from the new build only in a size, bold or the page
   setup was called "the same" and kept forever. A new format check closes that gap.
2. **A chord after a line's last word is not placed differently.** The two sample chords
   that sit 3.14 pt and 2.75 pt from the rebuild stay a named exception (decision B2).
3. **An existing `- lyrics.docx` is not sorted into "slide sheet" or "congregation sheet" by
   its content before it is compared.** A probe of the real lyrics sheets showed no reliable
   rule (decision B3). Its folder settles it instead: in an older folder, one that holds a
   `- PPT lyrics` sheet, `- lyrics.docx` is the congregation sheet, as the rules document
   says, and the slide sheet is the `PPT lyrics` one (decision B13). Elsewhere it is
   compared by its lines like any other lyrics sheet.
4. **The congregation lyrics sheet's chorus is no longer bold**, as the rules document has
   said since 2026-12-10 (3.2 rule 2). `build --congregation` must not write a sheet that
   breaks the final rules document, so the change is made here, with what it costs the
   lyrics sheet importer (section 5).
5. **A lyrics sheet's file name may carry any variant note** (other than `large print`), as
   a chart's already may, so every name `build` writes or proposes can be read back by
   `sheets check` (decision B10).

`--large-print` is refused for now ("large print is not built yet"), since large print is
build step 7 and has no layout code.

A build that would write over an existing file never does so silently. When the existing
file is the same, it is left alone. When it differs, the run prints how and proposes a
`(new)` name, unless `--overwrite` is given, which backs the old file up and replaces it.

## Key terms

| Term | Meaning |
|---|---|
| Sheet | One Word file `build` writes: a keyed chart, the numbers chart, a slide lyrics sheet or a congregation lyrics sheet. |
| Target | The path a sheet would be written to: the folder of the song source it is built from, and the name of section 1, "Names". |
| Name start | The part of a sheet's file name before its last ` - `: `Lorem Ipsum` in `Lorem Ipsum - G.docx`. Taken from the folder's existing sheets, else the folder's name. |
| Variant note | The words in parentheses after the key, `#` or `lyrics`: congregation sheet, arrangement, skipped sections (parent 4.3). |
| Judging | Deciding, for each target before anything is written, whether it is missing, there and the same, there and different, or blocked (section 2). |
| Format difference | A difference between two Word files in how their text is set (size, bold, italic, superscript, font, a line's break size), in paragraph spacing, or in the page setup or footer, with the words and chords the same. |
| Own syllable | The letter of the lyric the song source puts a chord on. "Within 0.8 pt of its own syllable" is measured on the rendered page (parent 12.4). |

## 1. The command

```text
sheets build <song> [--arrangement <name>] [--key G | --key G,A] [--numbers] [--lyrics]
                    [--congregation] [--large-print] [--skip <names>] [--as <file name>]
                    [--no-key-change] [--repeat-chorus] [--out <folder>] [--overwrite]
```

### Order of checks

The run stops at the first of these that fails, prints its message to standard error as
`sheets build: <message>` (the `CommandError` path of `cli.run`), writes nothing and exits 1:

1. Options alone: `--large-print` (`--large-print: large print is not built yet`); `--key`
   with no key once empty parts are dropped (`--key: give a key`; `--key G,` is `G`, and
   `--skip` drops empty parts the same way); `--key`
   with three or more keys (`--key G,A,B: give one key, or two for a song that changes
   key`); the same key twice, under any two spellings of one key (`--key G,G`, `--key F#,Gb`;
   the message gives the fix, `--key G --no-key-change`); `--no-key-change` with two keys;
   `--out`, `--no-key-change` and `--repeat-chorus` with no sheet asked for, and
   `--repeat-chorus` with no chart asked for (it changes charts only); `--as` with more than
   one sheet asked for, or with none (`--as: names one sheet; ask for exactly one`).
   `--overwrite` together with `--as` is allowed (see `--as` below).
2. `profile.songs_root()` (`ValueError`: the variable not set, not a full path, not a
   folder). No second reader is added.
3. `service.songs.find_song_folder(root, song)` and `song_source(folder, arrangement)`
   (`SongLookupError`, `NoSongSourceError`: "no such song", a name found in two places,
   "no song source; import one first", an arrangement not found with the arrangements
   found listed, a `.cho` that cannot be read while looking).
4. `chordpro.read_file(source)` (`ChordProError`, `OSError`), the message naming the file.
   Then the `--out` check (an existing folder, not the Songs folder or inside it, not the
   song's own folder), so a bad `--out` stops the run before the listing or any build.
5. With no sheet flag: the listing below, status 0.
6. Building every sheet (`ComposeError`), then the `--as` name (`files.AsNameError`), then
   judging (section 2), then writing (section 3).

`--overwrite` with no sheet flag is harmless: the listing is printed and nothing is written.
`--out`, `--no-key-change` and `--repeat-chorus` with no sheet flag are refused, not ignored.

### The options

- **Where sheets go.** Next to the source: the song folder, or the version subfolder that
  holds an arrangement's source.
- **Which sheets.** One run builds every sheet asked for: at most one keyed chart, the
  numbers chart, the slide lyrics sheet and the congregation lyrics sheet. `--key` takes one
  key or two, comma-separated. A minor key in `--key` is refused as `compose` refuses it
  today (parent 4.1; minor keys are a service-line feature only).
- **No sheet flag.** With none of `--key`, `--numbers`, `--lyrics`, `--congregation` it
  prints the sheets it could build and the flag for each, and writes nothing (status 0):

  ```text
  Lorem Ipsum: sheets this source can build
    keyed chart: --key <key> (the source is in G)
    numbers chart: --numbers
    slide lyrics sheet: --lyrics
    congregation lyrics sheet: --congregation
  ```

  A source with no chords (`compose.has_chords`) lists only the two lyrics sheets; a source
  with no words (`compose.has_words`, new) lists only the two charts. The keyed chart's line
  names the source's key or keys (`G`, or `D then E`, from `compose.source_keys`, new). A
  source whose `{key}` is missing or minor lists the two charts as `cannot be built: <the
  ComposeError message>`, so the listing never stops on a bad key.
- **`--skip`** takes section names, comma-separated, in the `Chorus#2` form (decision D27),
  and passes them to every builder. A name that matches nothing, and a skip that leaves no
  section, are the errors `compose` already raises; nothing is written.
- **`--large-print`** stops the run (step 1 above). The large print plan (build step 7)
  replaces this.
- **`--as <file name>`** writes the one sheet asked for under that name, in the folder the
  sheet would go in. It is checked by `files.check_as_name(name, folder=..., suffix=".docx")`:
  a name with a folder, a name not ending in `.docx`, and a name that exists are refused.
  Only the `--as` target is judged: a lock file beside it stops the run (`files.find_lock`);
  the usual target is never read, so `--as` works beside a chart that cannot be compared
  (section 2). Every refusal names the option. Since 2026-12-21 a name that exists is not
  refused when `--overwrite` is given and the file is one `build --as` wrote earlier and nobody
  has edited since: `build --as` records each file it writes in `_backups/written.json` (and a file that is the
  build byte for byte but has no matching entry, after a record that failed to save, on the next
  run), and such a file is judged, backed up and replaced like any sheet. A file edited since, or not
  written by the tool, is refused, and the message says which. Without `--overwrite` a name
  that exists is refused as before.
- **`--no-key-change`** builds the charts from the song written in its first key throughout:
  no later `{key}`, no cue, one column. It is refused with two keys and on a source with no key
  change, whatever sheets are asked for, and when none is asked for. Lyrics sheets are the same
  with it as without.
- **`--repeat-chorus`** prints a section of the chorus kind each time the road map comes to it
  and every other section once, in the charts only. It is refused when no chart is asked for
  (no sheet, or lyrics sheets alone), on a source with no road map, or that changes key unless
  `--no-key-change` is given too.
- **`--out <folder>`** writes the sheets in that existing folder, outside the Songs folder,
  instead of beside the source, for a trial. It is refused when it cannot be read, is not an
  existing folder, is the Songs folder or inside it, or is the song's own folder, and when no
  sheet is asked for.
- **`--overwrite`** replaces a target that differs from the new build, after a dated backup
  (section 3).

### Building

The source is read with `chordpro.read_file`. Each sheet is built by the existing
`compose` call: `keyed_chart(song, keys, skip=...)`, `numbers_chart(song, skip=...)`,
`slide_lyrics(song, skip=..., folder_charts=...)`, `congregation_lyrics(song, skip=...,
folder_charts=...)`. A `ComposeError` stops the run with its message, before anything is
written, so a lyrics sheet that cannot be built does not leave the charts of the same run
written either.

`folder_charts` (for the lyrics sheets' road map message, parent 4.1 step 2) is built only
when a lyrics sheet is asked for: each `.docx` in the source's folder that the folder scan
below reads as a chart (keyed or numbers, any variant note), most recently saved first
(ties: the later name in alphabetical order, parent 4.3), each as `FolderChart(name,
labels)` from the section labels of `importers.import_file(path).song`. A chart that raises
`SongImportError` is passed over, and the run prints the error's message (which already
starts with the file name) after the words "not read for the road map lookup:"; it never stops the
build. Any other exception is not caught.

**The folder scan** (one helper, used for the name start and for `folder_charts`): the
`.docx` files directly in a folder, Word's `~$` owner files passed over, each read with
`check.kind_from_name`; a name it refuses (`CheckError`) and a combined file are passed
over. It returns the sheets with their kind, most recently saved first, ties by the later
name.

### Names

The target names follow parent section 4.3, "Names for new files":

| Sheet | Name |
|---|---|
| Keyed chart, one key | `<start> - G.docx` |
| Keyed chart, two keys (from `--key G,A`, or `--key G` on a source with two `{key}`) | `<start> - G,A.docx` |
| Numbers chart | `<start> - #.docx` |
| Slide lyrics sheet | `<start> - lyrics.docx` |
| Congregation lyrics sheet | `<start> - lyrics (congregation sheet).docx` |

The keys in a keyed chart's name are the keys the chart is built in: `--key G,A` gives
`G,A`; `--key G` on a source in D then E gives `G,A` (`compose.chart_keys`, new).

Variant notes go in one pair of parentheses, separated by commas, in the order congregation
sheet, arrangement, `no key change`, `chorus repeated`, skipped sections (the two notes in the
middle are a chart's only; a lyrics sheet never carries them): `- G (blues, no bridge).docx`,
`- lyrics (congregation sheet, blues, no bridge).docx`. A skipped section's note is "no",
a space and its name in lower case with `#` read as a space: `Bridge` gives `no bridge`,
`Chorus#2` gives `no chorus 2`. The arrangement's note is its `{x_arrangement}` value as
written in the source. Large print would come last, which this plan does not reach.

**The name start.** The part before the last ` - ` (as `check.kind_from_name` splits) of the
most recently saved sheet the folder scan finds in the target folder, chart or lyrics sheet.
Parent 4.3 takes it from charts only; lyrics sheets count here too, since a folder with only
a lyrics sheet still names the song (a widening recorded in section 8). Where the scan finds
none: for the song's own source, the song folder's name; for an arrangement in a version
subfolder, the name start of the parent song folder, found the same way there, or the song
folder's name (decision B7). A version subfolder's own name (`Karen version`) is never a
name start.

**Older folders (decision B13).** A target folder is an older folder when it holds a sheet
whose name ends in `- PPT lyrics`, notes in parentheses aside (`check.kind_from_name` reads
such a name as a slide lyrics sheet). The rules document (section 5) says those folders
name the slide sheet `- PPT lyrics` and the congregation sheet `- lyrics`, so in an older
folder the lyrics targets change:

| Sheet | Target in an older folder |
|---|---|
| Slide lyrics sheet | `<start> - PPT lyrics.docx`, with the usual notes |
| Congregation lyrics sheet | `<start> - lyrics.docx` with the usual notes but no `congregation sheet` note, when that file is there; otherwise the usual `- lyrics (congregation sheet).docx` name |

An existing file is matched ignoring letter case and repeated spaces, and keeps its own name:
`--overwrite` replaces `- PPT Lyrics.docx` under that name, and the proposed name is made
from it (`- PPT Lyrics (new).docx`). The slide sheet is never named `- lyrics.docx` in an
older folder, since there that name means a congregation sheet. Charts, and folders with no
`PPT lyrics` sheet, are unchanged.

`sheets check` reads the kind the same way: a sheet whose name reads as a slide lyrics sheet
with the plain `- lyrics` tail is checked as a congregation lyrics sheet when its folder holds
a `- PPT lyrics` sheet, and its first line says so (`checked as a congregation lyrics sheet,
from the file name and the PPT lyrics sheet beside it`). A folder it cannot list stops the
check with a message naming the folder.

### New public functions

| Function | Does | From |
|---|---|---|
| `compose.chart_keys(song, keys: tuple[str, ...] \| None) -> tuple[str, ...]` | The keys a keyed chart of `song` is built in (`keys` None: the source's own); raises `ComposeError` as `keyed_chart` would | `chart._source_keys`, `_targets` made public through one function |
| `compose.source_keys(song) -> tuple[str, ...]` | The source's `{key}` values in order; `ComposeError` for none or a minor one | `chart._source_keys` |
| `compose.has_chords(song) -> bool` | exported as it is | `compose/sections.py:159` |
| `compose.has_words(song) -> bool` | Whether any lyric line, in a section or loose in the body, holds words | new |
| `check.strip_notes(stem) -> tuple[str, list[str]]` | A file name's stem without its trailing notes in parentheses, and those notes (lower case, spaces collapsed): the loop `kind_from_name` already runs, made public so the folder scan reads names the same way | `check.kind_from_name` |
| `compose.chart._check_key_count(keys)` (private) | The one rule "one key, or two", used by `keyed_chart` and `chart_keys` | new |
| `compare.format_difference(existing, built)` | Section 4 | new |
| `compare.refuse_footer(document, name)` | Refuses a file with a page footer before anything is drawn, so `build` can check that before it starts LibreOffice | `compare._refuse_footer`, made public |
| `songsheets.commands.drawings` | `Drawn`, `draw_file` and `Drawings` (decision B9) | moved from `commands/check.py` |
| `songsheets.commands.build` | the command, registered in `cli.COMMANDS` after `check` | new |

## 2. Judging the targets

Every sheet is built in memory first. Then each target is judged, and nothing is written
until every target has been judged:

| State | How it is found | Without `--overwrite` | With `--overwrite` |
|---|---|---|---|
| missing | no file of that name | written | written |
| the same | section 2.1 says same | left alone; said to be the same | the same |
| different | section 2.1 says different | not written; the difference and a proposed name are printed; the run stops | printed the same way, then replaced after a backup (section 3) |
| blocked | a lock file beside a target that would be written (a missing one, or a different one under `--overwrite`); under `--overwrite`, `files.refusal(target)` for a different one (Read-only, `_backups` a file) | the run stops | the run stops |

A target that is the same is never blocked: nothing is written to it, so its lock file or
Read-only flag does not matter (as `sheets service` judges, `commands/service.py`).

If any target is different (without `--overwrite`) or blocked, the run writes nothing at all,
prints `nothing was written`, and exits 1. A run with everything missing or the same writes
the missing ones and exits 0. This mirrors `sheets service` (parent 4.3): one run never
leaves half its sheets written by its own refusal, and running it again finishes it.

These stop the run during judging, each printing its message, writing nothing, exiting 1:

| Raised | When | What the user does next (said in the message) |
|---|---|---|
| `OSError` reading a target, or listing its folder for lock files (`find_lock`) | permissions, a file held open | clear the cause and run again |
| `compare.CompareError` | the existing file is not a Word file, is too large, or a chart cannot be compared (`chart_rows`: a footer, a chart its row reader refuses) | `cannot be compared; to write this build beside it: --as "<proposed name>"` |
| `render.RenderError` | LibreOffice or Ghostscript missing, failed or timed out | install or repair it and run again; or `--as` |
| `files.FileSafetyError` from `proposed_name` | no free `(new N)` name | tidy the `(new)` copies |

A chart is never written over an existing one that could not be compared.

### 2.1 When an existing file is the same

The existing file's bytes are read once, when it is judged. Everything below uses those
bytes, and `replace_with_backup` gets them as `expected` (section 3):

1. Equal bytes to the new build: the same, with nothing drawn.
2. Both are parsed with `docx_io.from_bytes(data, <full path>, tab_text=" ")`, as
   `compare._read` does; the new build from its own `to_bytes` bytes, so its spacing is
   numbers as read from a file, not the `None` a composed document may hold.
3. A chart: the existing bytes and the new build are written under the target's own name
   into two subfolders of one work folder (`render.process.work_folder(quiet_removal=True)`),
   each copy is drawn (`drawings.draw(copy).pages`, one `Drawings`, so one LibreOffice
   profile, for the whole run, closed in a `finally`), and `compare.chart_rows` reads each
   document of step 2 with its own drawing, named by the target's full path (so an error
   names the user's file, not the copy). Both are read with `exact_spelling=True` (added
   2027-01-01): a chart that prints `6-9` where the build prints `69` is different
   (2026-12-31 chord sizes spec, section 3.1). The rows are compared with
   `compare.compare_rows(built_rows, existing_rows)`: the reference is the new build, as in
   `compare.document_difference`, so a line number counts your file's lines and "added" means
   in your file only. A lyrics sheet: `compare.compare_rows(text_rows(built),
   text_rows(existing))` on the documents of step 2, with no drawing.
4. If the comparison says the same, `compare.format_difference(existing, built)` (section 4)
   runs on the two documents of step 2. Any format difference makes the file different.

### 2.2 What is printed

Standard output, one block per sheet, in the order keyed chart, numbers chart, slide lyrics
sheet, congregation lyrics sheet, after one line naming the folder relative to the Songs
folder:

```text
Lorem Ipsum/
  Lorem Ipsum - G.docx: written
    no road map in the source, so none is printed
  Lorem Ipsum - #.docx: the same as the existing file; left alone
  Lorem Ipsum - lyrics.docx: the existing file differs from this build: 1 line changed
    added: in your file only; removed: in this build only
    line 7 (Lorem ipsum): the line changed
    to write this build beside it: --as "Lorem Ipsum - lyrics (new).docx"
nothing was written
```

- The notes each `compose` call returns (`Built.notes`: things left out, dropped sections
  with their first two words, chords not placed within the allowance) print under the
  sheet's line, every run, whether the sheet is written, the same or different.
- A difference prints "the existing file differs from this build:" and
  `Comparison.summary()` on the sheet's line (for a format difference alone: `the words and
  chords are the same; the formatting differs`). Then the detail lines:
  `Comparison.notes(changed=...)` (for a chart the default text; for a lyrics sheet `the line
  changed`, since it has no chords), then the lines of section 4, together at most 12, then
  `and N more`, as `sheets service` caps them. `--all` does not exist here, so the "smaller
  moves not listed; --all lists them" line is left out of what is printed. When a chord or
  line was added or removed, the legend line comes first, before the detail lines, so the
  reader knows which way "added" and "removed" read.
- The proposed name is `files.proposed_name(target)`, printed as the `--as` line, with its
  warning on the next line when it has one.
- With `--overwrite`, a different sheet prints its difference, then `replaced; the old file
  is in _backups as <backup name>`. A `replace_with_backup` that returns None (the file
  became equal in the meantime) prints `the same as the existing file; left alone`.
- The final line is `nothing was written` when the run stopped, and nothing when it did not.
- No line quotes more than two words of a lyric (parent 7.1): the comparison's `place`
  (`line 7 (Lorem ipsum)`) already holds at most two, and format lines name lines by number
  only.

## 3. Writing

After judging, each missing target is written with `files.write_new(target, data)`, and
each different target, under `--overwrite` only, with
`files.replace_with_backup(target, data, expected=<the bytes read when judging>)`, which
makes the dated backup in `_backups` first and refuses a file that changed since it was
judged (parent 7.2). `--as` writes a new name with `write_new`; a name that exists is replaced the
same way only under `--overwrite`, when it is a file `build --as` wrote and nobody has edited since
(section 1, the `--as` option).

A failure during the writes (a lock that appeared, a file changed since judging, a rename
Windows refused: `FileSafetyError` or `OSError`) stops the run there. The message names the
sheets already written and those not written; status 1.

`build` records in `_backups/written.json` each `--as` sheet it writes, and also one that is
already the build byte for byte (decision B6). A sheet under its own name is recorded when it is
written or replaced and the record already names it (a deleted sheet built again included); the
entry is then kept under the name the file has after the write, as the platform compares names,
so the record stays true. Otherwise the record is for combined files, whose hand edits
`--discard-edits` guards (parent 7.2). A single sheet's hand edit is seen by the
comparison, and `--overwrite` is the user's answer to it (decision D25).

## 4. The format check

`compare.format_difference(existing: Document, built: Document) -> tuple[str, ...]`, pure
(no drawing), returns one line per format difference, empty when there is none. It is
called only after the words (and for a chart the chords) are found the same. That does not
make the two documents line for line equal: the comparison leaves out empty lines and
spacing, so the line structure is checked first.

What it compares, in this order:

- **Lines.** Every line of each document, blank lines included, paired in order by
  `check.numbered_lines` (numbered from 1). If the two have different numbers of lines,
  it says `the lines are split differently (N lines in your file, M in this build)` once and
  compares no line one by one. Otherwise each pair is compared by: the formats of its runs
  that hold any character other than a space, in order, neighbouring runs of the same
  format merged; and the line's break size, bold and italic. A line with no such run (a
  blank or spacer line) is described by its break alone, `blank line (7 pt)`. A run of
  spaces only is left out, because spaces only position text: on a chart the drawn
  comparison has already judged where every chord sits, and on a lyrics sheet the words
  start at the line's left edge, so a space's size moves nothing a reader sees. A differing
  pair prints `line N: <formats in your file> in your file, <formats in this build> in this
  build`, `N` counting the existing file's lines, formats named as `check.Format.describe()`
  names them (`bold 12 pt`, `regular 14 pt`), with `in <font>` added for a font other than
  Arial (`regular 14 pt in Segoe UI Symbol`).
- **Paragraphs.** Compared only when the two have the same number of paragraphs (otherwise
  `the paragraphs are split differently`, once): each one's line spacing, space after and
  column break; one line per differing paragraph, `paragraph N: the spacing differs`
  or `paragraph N: a column break differs`, numbered from 1.
- **Page setup** (`PageSetup`, every field) and **footer**: `the page setup differs`,
  `the page footer differs`.

`Document.default_size` is not compared: every run's size is already resolved.

`document_difference` (used by `sheets service`) is unchanged.

## 5. The congregation lyrics sheet's chorus

`compose.congregation_lyrics` prints a chorus in regular type like every other section
(rules document 3.2 rule 2, changed 2026-12-10). The slide lyrics sheet still bolds a
chorus.

**Fixtures.** `tests/fixtures/lorem-sample-congregation.docx` is the oracle for the new
format: its chorus lines lose bold and nothing else changes, and
`tests/unit/test_compose_samples.py` (which already compares a fresh build with it) holds
the build to it. The old file, with its bold chorus, is kept as
`tests/fixtures/lorem-sample-congregation-bold.docx`: it stands for the congregation sheets
made before 2026-12-10, which still exist and must still import with a chorus. The Template
sample the fixture was copied from (`Songs/__About, Other/Template/Lorem Ipsum Sample -
lyrics (congregation sheet).docx`) is the user's file and is not edited by this plan; the
final report hands the user that change.

**What the importer loses.** The lyrics sheet importer decides slide sheet or congregation
sheet from repeat markers and block length (`importers/lyrics_sheet.py`, the `slide` flag
and `SourceKind`), and it finds a chorus only as a block whose every line is bold
(`Block.bold`). A congregation sheet prints each section once, so a chorus there cannot be
found by repetition either. Decided (B11): the importer does not guess. On a congregation
sheet with no bold block it imports every block as a verse, as it already does, and adds
one note: `no chorus found: a congregation sheet made since 2026-12-10 does not bold its
chorus; label the chorus in the song source by hand`. A bold block on an older sheet is
still read as a chorus. Tests: the existing congregation import test
(`tests/unit/test_importers.py`, labels `Verse 1, Chorus, Verse 2, Verse 3`) moves to the
`-bold` fixture unchanged; a new test imports the new fixture and expects four verse-kind
sections and the note; the fixture-parametrized importer tests take whichever fixture keeps
their assertion true, named in the plan.

**`check`.** `check.allowed_formats` holds body text in both bold and regular type for every
lyrics sheet, so a congregation sheet with or without a bold chorus passes. It does not
change; a test pins that the new fixture passes `sheets check`.

## 6. Placement and acceptance

- **Own-syllable test (parent 12.4, "Rendered positions").** An integration test that needs
  LibreOffice (in the `render` xdist group, like `tests/integration/test_compare_rendered.py`;
  not `local`, which marks tests that read the user's own files) builds the Lorem keyed and
  numbers charts from `tests/fixtures/lorem_sample_source.cho`, renders each, and checks every
  chord over words against its own syllable:
  - The rendered rows of kind `WORDS` from `compare.chart_rows` are paired, in order, with the
    source's lyric lines that carry at least one chord over words (the chart prints a chord
    line only for those, and in the order written, sections skipped by none).
  - For each such source line, the chords over words in order are its chord items whose
    letter position is inside the words; annotations (`[*cresc.]`), bars and chords after
    the last word are left out. On the rendered row, `marks` in order, with marks after the
    row's last letter and marks that are bars (`|`) or repeat counts left out, must pair
    one to one with them; a count that does not match fails the test, naming the line.
  - Chord `k`'s letter index `n` is the number of characters other than spaces in the
    source line's text before the chord (counted from 0), so the syllable's left edge is
    `row.letters[n]`. The chord passes when `abs(mark.left - row.letters[n]) <=
    profile.ALLOWANCE`.
  - Chords the build's own notes report as not placed within the allowance (crowded,
    decisions D9 and D24) are not compared. As built (2026-12-20), neither tested source
    builds such a note, so the test asserts `notes == ()` instead of leaving chords out and
    listing them; a later source with crowded chords needs the test changed to skip the
    chords its notes list, matched by lyric line (section and line number).
  - The key-change chart of parent 12.4 (`--key G,A`, only the last chorus after
    `{key: A}`) is checked the same way.
- **Chords after the last word (decision B2).** Not placed differently. The known exception
  in the samples row (parent 12.4: line 31, chord `4`; line 67, chord `1/3`), pinned in
  `tests/integration/test_compare_rendered.py`, stays as it is.
- **Chords the drawn page puts just past the allowance (decision B12).** The plan review
  measured, on the drawn sample charts, 10 keyed and 2 numbers chords over words that sit
  0.81 to 0.97 pt left of their syllable, though `compose`'s own metrics place them within
  0.8 pt and report nothing. The plan's acceptance task first looks for the cause (where
  LibreOffice draws the letters and chords against where `metrics` puts them). A cause that
  is clear and small (in `compose`, `metrics` or `docx_io`) is fixed there and the test then
  holds every chord to 0.8 pt. Otherwise the measured chords are pinned by name, each with
  its measured distance as its bound, like the two chords after the last word, every other
  chord is held to 0.8 pt, and the cause is recorded as a follow-up. Either way the parent
  spec's samples row says which happened; it never claims every chord is within 0.8 pt while
  some are pinned. Changed 2026-12-26: OnlyOffice, where the sheets are printed, draws all of
  them within 0.8 pt, so the pinned list is gone; a `local` test holds the samples to 0.8 pt
  in OnlyOffice and the LibreOffice test holds them to 1.0 pt (parent 12.4, samples row).
  CI does not run the `local` test: it has no OnlyOffice, whose converter needs a font index
  that only the desktop program writes.

## 7. Decisions

| # | Question | Decided | Why |
|---|---|---|---|
| B1 | Does a format-only difference make an existing file "different"? | Yes, through `format_difference` (section 4), run only after the words and chords match | Otherwise a rules change of format (the congregation chorus, a size) never reaches an existing file: a rebuild calls it "the same" and leaves it. Spaces are left out because they only position text (section 4) |
| B2 | Place a chord after the last word differently? | No | `compose` places it as many spaces past the words as the source has characters past them: the first at least two spaces after the chord before it, each later one in a run played together at least one space after the one before (rules 2.3 chord line item 5, D28). That is the rule; the two sample chords were spaced by hand in whole spaces at a distance a character count in the source cannot express. The rebuild follows the rule, so the sample stays a named exception |
| B3 | Tell an old congregation sheet named `- lyrics.docx` from a slide sheet by its content before comparing it (parent decision D7)? | No; compare it by its lines like any lyrics sheet, detail capped at 12 lines | Probe of 2026-12-20 over the real Songs folder: of 13 sheets named `(congregation sheet)`, 1 has repeat markers and 4 have no bold chorus; most slide sheets (`PPT lyrics`, `- lyrics`) have no repeat marker, long blocks appear in both kinds, and line spacing (1.0, 1.08, 1.15) and body size (11 to 24 pt) are mixed in both. Since 2026-12-10 a new congregation sheet has no bold chorus either. No content rule separates them, and a wrong guess would hide a real difference. The old file is never written over without `--overwrite`, whatever its kind. The importer keeps its own guess (section 5), since it only names a kind in its report. Narrowed by B13: in a folder with a `PPT lyrics` sheet the name settles the kind, so this applies only to folders without one. Narrowed again on 2026-12-21: `sheets import` gives the importer the kind where the name settles it (`ImportOptions.sheet_kind`; 2026-12-21 spec, section 2) |
| B4 | Does one stopped sheet stop the whole run? | Yes: all targets are judged first; any different or blocked one means nothing is written | As `sheets service`: a run is all or nothing, and running it again finishes it |
| B5 | `--large-print` before large print exists | Refused with a message; nothing written | A chart scaled up is not a large print chart (rules 3A item 10: laid out again at 14 pt); writing a wrong one is worse than none |
| B6 | Record built sheets in `written.json`? | `--as` files, and a sheet under its own name that the record already names (changed 2026-12-21, corrections spec decision S7) | Parent 7.2 keeps that record for combined files; a sheet under its usual name has `--overwrite`, which compares and backs up, so recording it would add a `_backups` folder to every song folder; a sheet that already had an entry stays recorded, under its on-disk name. An `--as` name has no such comparison with a usual file, so the record is what lets `--as --overwrite` tell a file the tool wrote and nobody edited from any other |
| B7 | Name start for an arrangement in a version subfolder with no sheets | The parent song folder's name start | The subfolder's name (`Karen version`) is not the song's name |
| B8 | Print page counts? | No | `sheets check` gives them and the `song-chart` skill runs it after a build; a build with no existing file draws nothing, so a page count would add a render to every build |
| B9 | Where the shared drawing helper lives | `Drawn`, `draw_file` and the private `_Drawings` move together from `commands/check.py` to `songsheets/commands/drawings.py`, the class public as `Drawings`. `commands/check.py` imports them; tests that patch `draw_file` patch it where it is looked up, and the plan moves those patches | The comparison plan's "For sibling plans" allows this when a second command needs the class; `_Drawings.draw` calls `draw_file` in the same module, so they move together |
| B10 | A lyrics sheet's name with an arrangement, `no <section>` or `(new)` note | `check.kind_from_name` accepts any note on a lyrics name except `large print`, as it already does on a chart name; `_LYRICS_NOTES` goes. `congregation sheet` still makes it a congregation sheet | Every name `build` writes (`- lyrics (blues, no chorus 2).docx`) or proposes (`- lyrics (new).docx`) must be readable by `sheets check`, by the folder scan and by `sheets service`'s lookups. A chart name never had the limit; refusing unknown notes on lyrics names protected nothing |
| B11 | Importing a congregation sheet with no bold chorus | Every block a verse, plus one note asking for the chorus to be labeled by hand | A congregation sheet prints each section once and, since 2026-12-10, marks no chorus; nothing on the page says which block it is. A wrong guess puts a verse's words under `C` on every slide. Import reads the folder's chart before its lyrics sheet anyway (parent 4.5), so this case is rare |
| B13 | Which old file a lyrics sheet is compared with in a folder from before the current names | In a folder holding a `- PPT lyrics` sheet, the slide sheet's target is `- PPT lyrics` and the congregation sheet's is the plain `- lyrics.docx` when there; the slide sheet is never named `- lyrics` there (section 1, "Older folders"); `sheets check` checks such a plain `- lyrics` as a congregation sheet | The rules document (section 5) gives the naming: older folders call the slide sheet `- PPT lyrics` and the congregation sheet `- lyrics`. Count of 2026-12-20: 23 of the 32 plain `- lyrics.docx` files sit beside a `PPT lyrics` sheet, and the newer ones checked by name (2019, 2020 and the rules document's own Template set) fit. Without this, `--lyrics` compared a new slide sheet with the old congregation sheet (a long, misleading difference) and never with the real slide sheet, and `--congregation` wrote a second congregation sheet beside the old one. Found after the plan was done; the user asked for it |
| B12 | Chords the drawn page puts 0.81 to 0.97 pt from their syllable (measured by the plan review) | Find the cause first; fix it when clear and small, else pin the measured chords by name with their distances and record a follow-up (section 6) | The 0.8 pt allowance is the toolkit's promise (goal 7); loosening it hides drift, and claiming it while chords miss would be false. Pinning by name keeps every other chord held and makes any new miss fail. Decided 2026-12-21: after comparing renders of the 12 chords with and without a 0.5 pt placement target, the user kept today's placement; the pinned list stayed. Changed 2026-12-26: the misses are LibreOffice's alone (OnlyOffice draws the worst chord 0.70 pt off), so the pinned list is replaced by a 0.8 pt test in OnlyOffice, marked `local` because CI has no OnlyOffice font index, and a 1.0 pt bound in LibreOffice; the placement is unchanged |

## 8. Changes to the parent spec

- Status line and section 14: `sheets build` built; the congregation sheet change done;
  next is `sheets meta`, then `sheets import`.
- Key terms, "Congregation lyrics sheet": every section once, chorus not bold.
- 4.1: the Chorus row (bold on the slide lyrics sheet only) and the "Congregation lyrics
  sheet" row (no bold chorus).
- 4.3: the `build` row (`--large-print` refused until build step 7; `--congregation`
  without bold choruses); "When the file already exists": a format difference counts
  (section 4 here), and the lyrics-sheet paragraph (lines 519-528) says a `- lyrics.docx` is
  compared by its lines whatever its kind (decision B3); the importer still names the kind it
  found, by repeat markers and block length, and finds a chorus only by bold (decision B11).
  "Names for new files": the name start may come from a lyrics sheet, and from the last
  ` - `.
- 9, D7: a note that B3 here replaces the content rule for `build`; the importer's guess
  stays.
- 4.3, "When the file already exists", and the 12.4 row for an old congregation sheet:
  in a folder with a `PPT lyrics` sheet the names settle the kinds (decision B13); the
  sentence on a folder with "`PPT lyrics` and `- lyrics`" both slide sheets, and the
  catalog row built on it, follow the rules document instead.
- 11: the table's rows for `sheets build` and the congregation change say Built, with this
  spec and its plan; the child-plans comment gains the plan.
- 12.3: row 1996 (a `Refrain` printed bold) says on the slide lyrics sheet only; row 1997
  (`--congregation`) expects the chorus in regular type; row 1981 (a slide sheet's bold
  chorus) is unchanged; a row for B11 is added (a congregation sheet with no bold block and a
  block longer than six lines, so the importer reads it as a congregation sheet, and one with
  a bold block, the `-bold` fixture). A sheet of short blocks with no markers is read as a
  slide sheet first, and then gets no note; B11 accepts that as rare.
- 12.4: row 2083 and row 2123 take the changed fixture, not the Template sample, as the
  oracle, and drop "choruses bold"; row 2172 now expects the old congregation sheet to be
  compared by its lines (difference printed, capped at 12 lines, `(new)` proposed, bytes
  unchanged), per B3; row 2173 keeps "the report names the kind"; the `--large-print` rows
  (2174's last case, 2181, 2193, 2252's large print cases) say they wait for build step 7;
  the samples row (2082) records decision B2.
- 13: the `Refrain` row (bold on the slide lyrics sheet only).
- 4.2 or 4.3 wherever modules are listed: `compare.format_difference`,
  `songsheets.commands.drawings`, `songsheets.commands.build` and its `cli.COMMANDS` entry.
- README: `sheets build` joins "Commands built so far"; the status table and the planned
  commands sentence change; the lyrics-name notes.

## 9. Testing

Unit tests (no LibreOffice) cover, with Lorem Ipsum sources in a temporary Songs tree and
`SONGSHEETS_SONGS` set to it:

- **Names:** every row of the names table, `--key G` on a source with two `{key}`
  (`- G,A.docx`), variant-note order, `Chorus#2` to `no chorus 2`, the name start from an
  existing chart, from a lyrics sheet, from the most recent of two, the alphabetical tie,
  split at the last ` - ` (`Lorem - Ipsum - G.docx` gives `Lorem - Ipsum`), none (folder
  name), `~$` files and combined files passed over, a version subfolder target with and
  without sheets (decision B7).
- **Older folders** (B13): `--lyrics` in a folder with `- PPT lyrics.docx` and
  `- lyrics.docx` compares with the `PPT lyrics` file (same: left alone; different: its
  `(new)` name proposed, the plain `- lyrics.docx` untouched); `--lyrics` with no matching
  `PPT lyrics` file for the notes asked writes `- PPT lyrics (<notes>).docx`;
  `--congregation` there compares with `- lyrics.docx`, and with none writes
  `- lyrics (congregation sheet).docx`; `--overwrite` replaces `- PPT Lyrics.docx` (letter
  case as found) with a backup; a folder with no `PPT lyrics` file keeps today's names.
  `sheets check` on a plain `- lyrics.docx` beside a `PPT lyrics` sheet checks it as a
  congregation sheet and says why; beside none, as a slide sheet; a `PPT lyrics` sheet and a
  `- lyrics (congregation sheet)` sheet keep their kinds; a `~$` lock file alone does not
  count; an unlistable folder is a `CheckError` naming it.
- **`check.kind_from_name`** (B10): `- lyrics (blues, no chorus 2).docx`,
  `- lyrics (new).docx`, `- lyrics (congregation sheet, new 2).docx` accepted with their
  kinds; `- lyrics (large print).docx` still refused.
- **Every parent 12.4 `build` row except those that render** (the render rows are listed
  under integration tests): 2078, 2101, 2105, 2106, 2109, 2110, 2111, 2112 (lyrics sheet),
  2118 (lyrics sheet), 2121, 2125, 2126, 2127, 2130, 2131, 2138, 2140, 2141, 2142, 2172
  (as changed), 2174 (less large print), 2175, 2176, 2181, 2186, 2187, 2188, 2189, 2190,
  2191, 2204, 2205, 2244, 2245, 2252 (less large print).
- **Judging and printing:** a missing target with a lock beside it (stops); a same target
  that is Read-only or has a lock (left alone, run succeeds); `--overwrite` with everything
  the same (no backup, exit 0); one blocked sheet stopping a two-sheet run with nothing
  written; an unreadable target; a target that is not a Word file (`CompareError`, the
  `--as` hint); no free `(new N)` name; a lyrics `ComposeError` leaving the charts of the run
  unwritten; the partial-write message (a write that fails after one sheet was written);
  `Built.notes` printed for written, same and different sheets; the 12-line cap and
  `and N more`; no printed line holding more than two words of any lyric; `--as` beside an
  existing target that is not a Word file (written; the target never read).
- **The listing:** a full source; a words-only source; a chords-only source; a source with
  two `{key}`; a source with `{key: Bm}` (`cannot be built`).
- **Option checks:** `--large-print`, `--key G,A,B`, the same key twice (`G,G`, `F#,Gb`),
  `--no-key-change` with two keys, `--out`, `--no-key-change` and `--repeat-chorus` with no
  sheet asked for, `--repeat-chorus` with lyrics sheets only, `--as` with two sheets and with
  none, each before the Songs folder is read. `--as` with `--overwrite` is allowed: it is judged later, by
  the record of what `build --as` wrote (section 1).
- **`folder_charts`:** built from the folder's charts, newest first; a chart that cannot be
  imported prints its note and the build goes on.
- **`format_difference`:** same documents; a bold change; an italic change; a size change; a
  font change; a break size change; a blank line added (split differently); runs split
  differently with the same formats (no difference); spaces of another size (no difference);
  paragraph spacing; a column break; paragraphs split differently; page setup; footer.
- **The congregation sheet:** chorus regular, verse regular, the fixture equal to a fresh
  build (`test_compose_samples.py`, already there); `check` passes the new fixture; the
  slide sheet still bolds its chorus; the importer on the new fixture (B11) and on the
  `-bold` fixture.
- **`Drawings`** moved without a change in `check`'s behaviour (its existing tests pass,
  with their patches pointing at the new module).

Integration tests (LibreOffice, in the `render` xdist group) cover the render rows: 2082 (the
own-syllable half), 2111 and 2112 and 2118 for a chart, 2119 (one chord moved 3 pt by hand:
that chord named, `(new)` proposed, nothing written), 2120 (the same build with `--as`),
2122 (a pre-toolkit Template-style chart, the fixture samples), 2124 (the key-change chart),
a chart differing only by a format change (a title size) called different, and a chart the
row reader refuses (the `--as` hint).

A local run against the real Songs folder (the one-shot's "local installation" check)
builds one real song into a scratch copy of its folder, never into the real folder, and runs
`sheets check` on the result.

## 10. Not in scope

- Large print (build step 7), column fitting (`fit`, step 6).
- `sheets meta`, `sheets import`, `sheets catalog`.
- Minor keys in `--key`.
- The Template sample's change (handed to the user, section 5).
