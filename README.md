# song-sheets

A small toolkit for a worship leader's song sheets. Each song gets one **ChordPro file**
(`.cho`), and every Word sheet for that song is built from it: chord charts (keyed and
Nashville numbers), lyrics sheets, large print, and a Sunday's combined files. It replaces
the throwaway scripts that earlier sessions wrote for each request.

## Status

Design approved, building in progress.

| Build step (spec section 11) | State |
|---|---|
| 1. Repository setup and pure library (`metrics`, `chords`, `chordpro`, `placement`, `profile`, `docx_io`) | Done |
| 2–10. File safety, building, importing, catalog dry run, services, column fitting, large print, rule checker, skills, real catalog run | In progress. Built so far, as libraries: file safety (`files`), rendering to PDF (`render`), building single-song charts and lyrics sheets (`compose`), importing one file (`importers`) and reading a service description (`service`), comparing two sheets (`compare`). Built as commands: `sheets check` (step 8, and step 2's `--against` and `--pages`), `sheets build` (step 2; the congregation lyrics sheet's chorus is now regular type, not bold), `sheets import` (step 3), `sheets meta` (step 2), `sheets paragraphs` (a piece of step 5), `sheets large-print` (a piece of step 7: the large print copy of a finished combined chords file) and `sheets build --large-print` (the rest of step 7: a large print chart laid out from a song source), `sheets service` and `sheets hymnal-index` (the rest of step 5 that needs no column fitting: the combined chords and lyrics files and the shortcuts). Column fitting (`fit`, 2026-12-27) is built: `sheets service` and `sheets large-print` draw the files and change their columns until songs sit whole in them. Then the corrections after the first real service (import puts chords on syllables and reads more of a chart; `build` and `service` can play a song in one key or print the chorus each time the road map comes to it). Then the `song-chart` skill (a piece of step 9). Then services that sing from two hymnals (2026-12-31). The design document's section 11 table lists each piece |

## How it works

- **Song source.** One ChordPro file per song, named `<song folder>.cho`, kept in the
  song's own folder. Chords go in square brackets inside the words, and details like title,
  key and CCLI number go in `{directive: ...}` lines.
- **Import** (Word to ChordPro) reads an existing chart, lyrics sheet or text file. It never
  changes the file it reads. `sheets import <file>` writes `<folder name>.cho` in the file's
  song folder. It never replaces a source: in a folder that has one, `--as` writes a second
  file to merge by hand. It prints what it found and the round trip. `<file>` may be a path
  relative to the Songs folder. See "What import changes" below.
- **Build** (ChordPro to Word) writes sheets in the house format described in the rules
  document ([`docs/song-sheet-formatting-rules.md`](docs/song-sheet-formatting-rules.md)). Chord placement
  is calculated from Arial's font widths, not adjusted by eye.
  A congregation lyrics sheet sets its chorus in regular type, as the rules document says
  since 2026-12-10; a lyrics sheet's file name may carry any note but `large print`.
  Two options change the song a chart is built from: `--no-key-change` plays a song that
  changes key in its first key throughout, and `--repeat-chorus` prints the chorus each time
  the road map comes to it. Neither needs a second source file. `--out <folder>` writes a trial build elsewhere.
  These options and `--out` are refused when no sheet is asked for, and `--repeat-chorus` when
  no chart is.
  A 6-9 chord is written `69` on every sheet (`6-9` is still read from a source or a chart;
  `sheets build` counts an existing chart that prints it as different).
  A 6#4 chord (`F6#4`) is read and printed as it is written, its `6#4` one superscript run.
  On lyrics sheets, a chord line whose only words are a repeat count (`[C] | [G] x2`) prints
  nothing.
  A verse that changes key half way is two sections of the same label in the source: a chart
  prints both (the second with the key-change cue), and the lyrics sheets and `--no-key-change`
  join them into one verse and say so.
- **Round trip.** An imported chart is built again and compared with the original. Every
  chord should land over the same letter, except the chords import corrects (a chord where no
  syllable can start moves to the nearest one).
- **Catalog conversion.** A one-time pass gives every song folder a song source and writes
  a report (see below).
- **Service.** `sheets service <service.txt>` builds a Sunday's combined chords file,
  combined lyrics file and song shortcuts. It will not replace a file you edited by hand
  unless you tell it to twice (`--overwrite --discard-edits`). A song line can give the
  song a road map for that Sunday (`roadmap V1-V1-C`) and a minor key (`key Em`); a song
  source marked `{meta: mode minor}` must be given a minor key. A song line can also take
  `no-key-change` and `repeat-chorus`, and a reading can be kept out of the lyrics file
  (`not-in-lyrics`); see "Service options added in December 2026" below.

Of `sheets catalog` only the dry run is built (`sheets catalog --dry-run`, below); the real
conversion run is still planned. The built commands are in the table below. Three Claude
skills tell Claude which command to run and what to check afterward: `song-chart` and
`chart-format` are written (see "The `song-chart` skill" and "The `chart-format` skill"
below), and `service-files` is planned.

## Commands built so far

Run them with `uv run sheets <command>`; `uv run sheets --help` lists them.

| Command | What it does |
|---|---|
| `sheets check <file.docx> [--against <other.docx>] [--all] [--pages]` | Checks a chart or lyrics sheet against the rules document's section 6 and prints the kind of sheet assumed from the file name (a plain `- lyrics` beside a `- PPT lyrics` sheet is checked as a congregation sheet), the page count and each rule break, quoting at most two words of a line. With `--against`, also says how the sheet differs from another file: each chord that moved more than 0.8 pt, the largest move (of chords only; a cue's words that moved are listed and counted apart from chords), a count of the smaller moves (`--all` lists them), chords added or removed, and lines that changed. With `--pages`, also writes an image of each page into a new temporary folder and prints its path. Exit status 0 when it passes and is the same as the other file, 1 when it breaks a rule or differs, 2 when it cannot be checked or compared. A page header added by hand, or a footer beyond the one default footer, is reported as a rule 1.2 item 3 break. Reads the files and changes nothing in their folders |
| `sheets build <song> [--arrangement <name>] [--key G[,A]] [--numbers] [--lyrics] [--congregation] [--large-print] [--skip <sections>] [--as <file name>] [--no-key-change] [--repeat-chorus] [--out <folder>] [--overwrite]` | Writes the sheets asked for next to the song's source, named from the folder's own sheets (`<start> - G.docx`, `- #`, `- lyrics`, `- lyrics (congregation sheet)`, with notes such as `(blues, no bridge)`). In an older folder, one with a `- PPT lyrics` sheet, the slide sheet is the `PPT lyrics` one and a plain `- lyrics` is the congregation sheet, as the rules document says. With no sheet asked for, lists those the source can build. A sheet already there is compared with the new build (a chart as LibreOffice draws it; a difference of format counts, and so does a chord printed `6-9` where the build prints `69`): the same is left alone; a different one stops the run, prints how it differs (12 lines at most) and proposes a `(new)` name for `--as`, unless `--overwrite` is given, which backs it up into `_backups` and replaces it. `--as` with `--overwrite` replaces a file that `build --as` wrote and nobody has edited since (after a backup), and refuses any other. `--no-key-change` builds the charts in the song's first key throughout, with no cue and one column; `--repeat-chorus` prints the chorus each time the road map comes to it; each adds a note to the chart's name, and neither changes a lyrics sheet. `--out`, `--no-key-change` and `--repeat-chorus` are refused when no sheet is asked for, and `--repeat-chorus` when no chart is. `--out` writes the sheets in an existing folder outside the Songs folder, for a trial. A chart's layout warnings (a line wider than its column) print last, under `check the layout:`. Nothing is written unless every sheet can be. `--large-print` builds the keyed or numbers chart at 14 pt, laid out again from the song source, a line too wide for the column cut in two, named `(large print)`; it is refused with the lyrics options. Needs `SONGSHEETS_SONGS`. Exit status 0 when everything was written or the same, 1 when it stopped |
| `sheets import <file> [--words <lyrics.docx>] [--as <file name>]` | `<file>` and `--words` may be relative to the Songs folder (looked for where the command runs, then there). Reads a `.docx`, an old `.doc` (converted to a copy by LibreOffice) or a `.txt` file in a song folder and writes the song's source, `<folder name>.cho`, beside it (named as the Songs folder lists the folder). The file read is never changed and no file is replaced: a folder that already has a source is refused unless `--as` names a second `.cho` to write, for merging by hand, and a file outside a song folder or in a version subfolder is refused. A numbers chart takes its reference key from the folder's newest plain keyed chart (C when there is none); a lyrics sheet's kind (slide or congregation) comes from its name where the name settles it; a chart is compared with the folder's lyrics sheet for lines the sheet divides in two; a large print or partial chart is imported with a warning. With `--words`, the chords come from `<file>` and the words from that lyrics sheet. Prints what it guessed, changed and left out, then the round trip: the chart built again from the new source and compared with the original, which never stops the import and is not run for a text file, a lyrics sheet, `--words` or a large print chart. Needs `SONGSHEETS_SONGS` and `SONGSHEETS_CCLI_LICENSE`. Exit status 0 when the source was written, 1 when it was refused or the write failed. |
| `sheets catalog --dry-run [--report <file>]` | Walks every song folder and reports what converting the catalog to ChordPro would do. It writes nothing in the Songs folder. The report is printed, or written to `--report`, which must be outside the Songs folder. For each folder it gives the file the conversion would read and why, the key, the section labels, the road map tokens and how each was matched, what the importer guessed, changed or left out, the round trip, each other chart and whether its chords are the same or would become an arrangement, and every subfolder. It starts with totals: how many song sources and arrangements the real run would write. It never prints a line of a song's words. Without `--dry-run` it refuses: the real run is not built yet. Needs `SONGSHEETS_SONGS` and `SONGSHEETS_CCLI_LICENSE`. Details: `2026-12-26-catalog-dry-run-design.md`. |
| `sheets paragraphs <notes file> [4-6]` | Numbers the paragraphs of a service's notes file (`.docx`, `.md` or `.txt`; blank ones are skipped; Markdown is read as plain text) and prints each one's number, first two words and a short hash. With a paragraph number or range, prints the line a service description takes, such as `paragraphs 4-6 @3f9a`. Reads the file and changes nothing |
| `sheets meta <song> [--arrangement <name>] [--ccli N] [--copyright TEXT] [--composer TEXT] [--hymnal "CODE N"]` | Sets a song source's CCLI number, copyright, composer or hymnal number (`--hymnal "TWC 77"` changes that hymnal's `{meta: hymnal}` line, or adds one) after copying the source into `_backups`, changing only those lines; the song's arrangement files that hold a line get the same change. Built Word files are not changed: build again. |
| `sheets service <service.txt> [--overwrite] [--discard-edits] [--hymnal <code>[,<code>] \| --no-hymnal] [--no-fit]` | Reads a service description and writes the combined chords file, the combined lyrics file and one shortcut per song in the service's folder. Never imports a song, except that a `chart:` song needs no song source unless the lyrics file must print its words. Judges every file first and writes only when none is blocked: a file edited by hand stops the run unless both flags are given (`--discard-edits` without `--overwrite` is refused), a file it could not replace (Read-only) or a folder it cannot list for lock files stops the run before anything is written, and every replaced file is copied into `_backups` first. Prints the hymnal used and each Word file's page count as OnlyOffice draws it (LibreOffice if it is missing), and warns when neither gives one. Needs `SONGSHEETS_SONGS`, as a full path. Exit status 0 when it wrote or found everything the same, 1 when it stopped. A song line may set the song's road map for the service (`roadmap V1-V1-C`) and a minor key (`key Em`, `key C#m`), and take `no-key-change` and `repeat-chorus`. A service may use several hymnals; the number on a title then carries the hymnal's acronym, `(TWC 496)` (see "Hymnal numbers"). `words V2-C` on a song line prints those sections in the lyrics file, a hymnal song's too. A reading heading wider than its column gets its book name abbreviated (`1 Cor.`), with a note. Layout warnings print after every other note, under `check the layout:`. Fits the columns of both Word files (2026-12-27): it draws each file, then changes the layout and draws again. The first pass fixes a column that runs too long (it closes a heading up onto its text, trims blank lines at a song's edges, moves a song to the next column or divides it before a section label). It also moves a reading that would split to the next column. When the last page is less than half full, the second pass trims readings and blank lines if that saves a page. Otherwise a column planner (2026-12-31) looks for a layout with fewer pages: songs start under the item before them and run on into the next column, at most twice inside a section, and a chord line never parts from its words. When no layout saves a page, every song stays at the top of a column. After compacting, columns with room get blank lines above such songs, and road map lines and cues that wrap are named, so they can be shortened. The lone-last-column step moves a lone left column of the last page to the right. A chords file takes at most 45 renders and a lyrics file at most 29. A song of the lyrics file is never divided; it starts under the item before it only when it fits there whole and saves a page. It draws with OnlyOffice; when that is missing it uses LibreOffice and says so, and when neither works the files are written unfitted with a note. For each file it prints `column fitting, <file> (<n> renders):` and what it changed. Fitting never stops a build. `--no-fit` skips it. The pages still need a look. |
| `sheets large-print <chords.docx> [--layout <file.json>] [--overwrite] [--discard-edits] [--no-fit]` | Makes the large print copy of a regular combined chords file, beside it, as `<file> (large print).docx`. It works from the finished file, so a pasted chart or an edit made there carries over. Sizes follow the rules document (2.6); each chord is placed again over its syllable, a line too wide for its column is cut in two, and a reading heading too wide for it gets its book name abbreviated. A `large-print.json` beside the file says where columns break and which gaps close (see "The large print layout file"). With no `large-print.json` it fits the copy's columns as `sheets service` does and prints the same `column fitting, <file> (<n> renders):` lines; `--no-fit` builds the copy unfitted, and a layout file always wins. Fitting never stops the build, and the pages still need a look. Prints which lines it cut, moved or set smaller, then the page count as OnlyOffice draws it. A copy already there is handled as `sheets service` handles its files: replaced only with `--overwrite`, after a backup, and one edited by hand only with `--discard-edits` too. Refuses a file that holds what the copy would lose, such as a bulleted list. Exit status 0 when it wrote the copy or found it the same, 1 when it stopped |
| `sheets hymnal-index <CODE> --from <page>... [--overwrite]` | Makes a hymnal's index of hymn numbers from listing pages you saved from hymnary.org in a browser (never goes on line itself), in `<Songs>/__About, Other/Hymnals/<CODE>.tsv`. Replaces an index that differs only with `--overwrite`, after a backup. Needs `SONGSHEETS_SONGS`. `<CODE>` is a short word (a letter, then letters or digits, 12 in all at most; not `none`), and a saved page must be UTF-8. The listing parser was checked on 2026-12-18 against three real TWC pages saved from hymnary.org (all 300 hymns read, none skipped) |

## The `song-chart` skill

A Claude skill is a short checklist Claude loads when a request matches it. `song-chart` is
the one for a single song's sheets: "make a chart of this song in E", "the numbers chart",
"here are the chords for a new song". It tells Claude to:

1. find the song's source, or import one from a chart in the folder (a new song's words must
   arrive as a file; Claude never types them);
2. ask for the key when the request names none;
3. run `sheets build`, and when a sheet is already there and differs, show the difference
   and ask before anything is replaced;
4. run `sheets check` on the new chart and look at a picture of the page;
5. report the files written, what was and was not checked, and what was left out for want
   of details (a missing CCLI line, road map or tempo).

It never passes `--overwrite` unasked, never edits a song source by hand and never writes a
script. Two things it cannot do yet, because no command does them: add a key change, road
map or tempo to a source, and compare a chart with a chart in another key.

The skill is not in this repository. It lives in the user's Claude configuration folder,
`~/.claude/skills/song-chart/SKILL.md`. `tests/integration/test_song_chart_skill.py` (a
`local` test, run at every commit on the user's machine and not in CI) reads it and fails
when it names a `sheets` command or option that does not exist, so the two cannot drift
apart unnoticed. The design is
[`2026-12-24-song-chart-skill-design.md`](docs/superpowers/specs/Done/2026-12-24-song-chart-skill-design.md).

## The `chart-format` skill

`chart-format` is the skill for an existing sheet that does not follow the house format:
"make this chart follow the format", "does this chart follow the rules". A request for a
sheet (a new key, a new song, a chart without a section) goes to `song-chart`. It tells
Claude to:

1. run `sheets check` on the old sheet and list the rules it breaks (a request that only
   asks whether the sheet follows the format ends here);
2. import a song source if the folder has none;
3. build the same sheet again, in the same key, into a scratch folder outside the Songs
   folder, check it, look at a picture of the page, and compare it with the old sheet;
4. write the new sheet beside the old one (`sheets build --as`) when the comparison shows
   the same song with only chords moved, and ask first when it shows anything else;
5. report each rule break fixed and each one left, each chord that moved, and what was left
   out for want of details.

The old sheet is never repaired and never copied over. It is replaced only when the user
names it and says to replace it, only by `sheets build --overwrite` (which backs it up
first), and only after the skill has checked, directly before, that the old file and the
build are byte for byte the ones the user was shown. One thing it cannot do, because no
command does: replace an old sheet whose name is not the name `sheets build` gives.

The skill lives in `~/.claude/skills/chart-format/SKILL.md`. Two tests go with it.
`tests/integration/test_chart_format_skill.py` (a `local` test) reads it and fails when it
names a `sheets` command or option that does not exist, or writes a sheet any other way
than by a trial build, `--as` or `--overwrite`.
`tests/integration/test_chart_format_sequence.py` (run in CI) runs the skill's commands in
order on Lorem Ipsum charts, so a change to a command that would make the skill unsafe is
caught here. The design is
[`2026-12-26-chart-format-skill-design.md`](docs/superpowers/specs/2026-12-26-chart-format-skill-design.md).

## Hymnal numbers

A service prints hymnal numbers, in either combined file, only when a hymnal is chosen, by
its short code. A service that sings from two books lists both, separated by commas
(`hymnal: TWC, GS`). `sheets service` takes the first place that says anything:

| Order | Where | Written as | Turns numbers off with |
|---|---|---|---|
| 1 | The command line | `--hymnal TWC`, or `--hymnal TWC,GS` | `--no-hymnal` |
| 2 | The service description | a line `hymnal: TWC`, or `hymnal: TWC, GS` | `hymnal: none` |
| 3 | The church's defaults file | `service-defaults.txt` in the service folder or any folder above it, holding `hymnal: TWC` | `hymnal: none` |
| 4 | Nothing says | | no numbers are printed |

The nearest defaults file wins: the one in the service folder before one in its parent.
Only one is read. `--hymnal` and `--no-hymnal` together are refused.

A `service-defaults.txt` is plain text, kept in the church's own folder, never in the
repository:

```text
# Defaults for every service planned in the folders under this one.
# Written by hand; read by `sheets service` (song-sheets), which looks for the
# nearest file of this name at or above a service folder.
# A line in a service's own description overrides the same setting here.
hymnal: TWC
# The code in song sources, then the acronym to print
hymnal-acronym: GSC GS
church: Lorem Ipsum Church
```

A `hymnal-acronym` line is needed only for a hymnal whose printed acronym is not its code.
Either word then names the hymnal wherever you write one. The file is read on every
`sheets service` run, whatever chose the hymnals, so a fault in it (a line that is not
`name: value`, a name other than `hymnal`, `hymnal-acronym` or `church`, a name given twice
(`hymnal-acronym` may repeat), an empty value, a faulty acronym line) stops the run and names
the file and the line. A line that starts with `#` is a comment, and so is one in a service
description.

A song's number comes from its song source, one line per hymnal the song is in:

```text
{meta: hymnal TWC 133}
{meta: hymnal GSC 311}
```

**With several hymnals,** a song takes its number from the first listed hymnal its source
has a number in, and a note says when it has more than one. To choose, name the hymnal on
the song's line: `song Lorem Ipsum | key G | hymnal GS 311`. A number with no hymnal
(`hymnal 311`) is taken only when the song source says which book it is in; otherwise the
run stops, since a guess could send people to the wrong page.

**What prints.** With one hymnal a title reads `Lorem Ipsum  (133)`. With two or more listed,
every number carries its acronym, `Lorem Ipsum  (TWC 133)`, in the chords file and so in the
large print copy. The lyrics file prints `Lorem Ipsum  #133` either way, because the bulletin
command reads that line.

A hymnal code is a short word: a letter, then letters or digits, up to 12 in all. A bad
`hymnal:` line in a service description is reported with its line number. A hymnal's index
(`sheets hymnal-index`) lets the run propose a number from a song's title; it never prints
one that only starts a hymn's first line, and a number in the index that is not plain digits
(`133a`) is not printed at all. The index parser was checked on 2026-12-18 against real TWC
pages saved from hymnary.org. Save the pages from a browser: the site's security check
refuses pages fetched by a script.

## The church name

A combined file's first line is the date. When a church name is known, two spaces and the name
follow the date on that line, in all three files (chords, lyrics and large print). The name
comes from the first place that gives one: a `church:` line in the service description, then a
`church:` line in the nearest `service-defaults.txt` (described under "Hymnal numbers"). With neither, the line is the date alone.
The date and the name are set in 12 pt type, apart from the large print file's date, which is
14 pt. A line too wide for its column is set 1 pt smaller, both parts together, down to 8 pt
for the name; `sheets service` says when it did, and when the line is still too wide.

A service description may open with a comment, and use `church:` like any other header:

```text
# The order of one service: its date, readings, songs and keys.
# Written when the service is planned; read by `sheets service` (song-sheets),
# which builds the chords and lyrics files beside it, and by the bulletin command.
date: 2027-01-10
church: Lorem Ipsum Church
```

A `#` starts a comment only at the start of a line (after any spaces); in
`song Lorem # Ipsum` the `#` is part of the name. Line numbers in a fault count the comment
lines.

## The large print layout file

[An example](docs/examples/large-print/README.md) shows a file before and after, with its layout.

Column breaks are a person's choice for one Sunday, so they live beside that Sunday's files, in
`large-print.json`, never in the repository. Every list may be left out:

```json
{
  "comment": "Column breaks and spacing chosen by hand for this Sunday's large print file. Read by sheets large-print (song-sheets), which then skips its own column fitting.",
  "column_breaks": [
    {"song": "Lorem Ipsum"},
    {"song": "Lorem Ipsum", "line": "Verse 3"},
    {"song": "Dolor Sit", "line": "Verse 2", "right_column": true}
  ],
  "small_spacer_above": [{"song": "Dolor Sit", "line": "Verse 4"}],
  "no_spacer_above": [{"song": "Dolor Sit", "line": "CCLI"}],
  "no_gap_after": [{"song": "Dolor Sit", "line": "Verse 4"}]
}
```

`comment` is text, or a list of texts, and is ignored; any other value stops the command.

`song` is the title without its hymnal number (`(311)` or `(GS 311)`), and `line` is how the
line starts; with no
`line`, the entry means the title. `right_column` skips one column, which puts a lone last column
on the right of its page (rules document 3A item 9e). `small_spacer_above` and `no_spacer_above`
shrink or remove the blank line above a line, and `no_gap_after` closes the gap after its
paragraph. An entry names a title, a label, a note or a CCLI line, never a line of words or
chords, so a break cannot part chords from their words. A song that is in the service twice
is marked in order: the first entry goes to the first line that fits it. An entry that fits no
line, or that names a blank line that is not there, stops the command.

## Service options added in December 2026

These go on a service description's lines, after the song or item, separated by ` | `:

| On | Option | What it does |
|---|---|---|
| `song` | `no-key-change` | Builds the chart in the song's first key throughout, as `build --no-key-change`: no cue, one column. It takes one key (`key A \| no-key-change`); `key A,A` is refused, and so is `key F#,Gb` |
| `song` | `words V2-C` | Prints only these sections, in this order, as the song's words in the lyrics file. A song with a hymnal number keeps its title-and-number line and has them under it, for a song sung partly from the hymnal and partly from the sheet. The chart is not changed. It is refused on a song that `lyrics-file:` leaves out, and a section that `skip` drops cannot be asked for |
| `song` | `hymnal 311`, `hymnal GS 311` | The song's number, and with several hymnals the book it is in (see "Hymnal numbers") |
| `song` | `repeat-chorus` | Prints the chorus each time the road map comes to it, as `build --repeat-chorus`. It is refused on a source with no road map, and on one that changes key unless `no-key-change` is given too |
| `item` with a reading, or `reading` | `not-in-lyrics` | Keeps the reading out of the combined lyrics file. The chords file still prints it. It cannot go with `lyrics-heading`, and an `item` with no reading cannot take it |

`no-key-change` and `repeat-chorus` are errors on a `chart:` line, which pastes an existing
chart. `words` is not: it chooses what the lyrics file prints from the song source.

## What import changes

`sheets import` makes a source as true to the chart as it can and says what it changed. Since
the first real service it also:

- **Moves a chord to a syllable.** A chord typed where no syllable can start (`r[D]ise`, the
  chord over the gap before a word) goes to the nearest place where one can, which may be inside
  the word. Every place where a syllable can start is left alone: it is never "moved to the start
  of the word". It notes each line it changed. A bar goes with its chord. A chord that comes
  after another on the same word (`[G]lor[D]m`: the vowel is held and the chord changes) stays
  where it is, even where no syllable can start. A passing bass chord falls on the next
  short syllable, and tight spacing draws it over the end of the word before: a slash chord over a
  word's last letter goes to the next word (unless punctuation comes between, or the next word has
  a chord); a plain chord there stays, with a note when it is drawn well into that letter. A word's
  first chord, when it stands before the first vowel, goes to the nearer of its own word's start
  and the next word's (if that word has no chord and no punctuation comes between); a chord over
  the end of the line's last word goes to its last syllable.
- **Reads a key change written as a distance**, such as `modulate up a step`, on keyed and
  numbers charts, and writes the `{key}` it gives. A cue that names neither a key nor a
  distance stays a comment, with a note. A verse that changes key half way is written as two
  sections with one label; import cannot read one from a chart, and says how to write it.
- **Reads more headers**: authors on the same line as the tempo, road map tokens and labels
  with a star (`Chorus*`), a verse that starts `3. ...`, `5^7` as a chord, trailing dots, and
  the credits at the foot of a text file (a later credits line that names a second song number,
  copyright or authors is noted, not kept). The title takes the spelling with more punctuation
  when it and the folder name agree letter for letter.
- **Says what it cannot read**: a line that looks like chords but was kept as words, and a
  title in Title Case that may need its capitals tidied.

## When a command stops for want of the Songs folder or the license number

`sheets build`, `import`, `meta`, `service` and `hymnal-index` need `SONGSHEETS_SONGS`, and `import` and `service` also need
`SONGSHEETS_CCLI_LICENSE` (`service` whatever its songs hold), and `build` needs it only for a
song whose source has a CCLI line or a copyright. When one stops because a variable is not set, set
it from a normal terminal, not from inside the Claude desktop app, then open a new terminal so
it is read:

```powershell
setx SONGSHEETS_SONGS "D:\Lorem\Songs"
setx SONGSHEETS_CCLI_LICENSE "0000000"
```

The folder must be a full path. The values above are examples; use your own.

## The CCLI line

A song's CCLI line prints as `CCLI Song # <number> © <year> <copyright>`. A `©` or `(c)`
that the copyright starts with is not doubled, and a `{year: YYYY}` the copyright lacks is put
in front of it. A whole CCLI line pasted into `{copyright}` is read apart: its number is used
when there is no `{meta: ccli}`, and its `CCLI License #` part is left out of the song's line
(the page footer holds the license). Sizes of a reading's translation and of the date line
come from the sheet's profile: a large print packet keeps the 10 pt translation and sets the
date at 14 pt (rules document 2.6).

## Rules the toolkit keeps

- **No song words or Scripture in the repository.** Tests and fixtures use only Lorem
  Ipsum. A pre-commit check compares staged files against the user's song folders, which
  are listed in `.songwords-paths` (untracked). CI checks that fixtures hold only Lorem
  Ipsum.
- **No personal details in the repository.** A pre-commit check rejects any staged file or
  commit message holding a term from `.private-terms` (untracked: names, user name, church
  names, license numbers) or a home folder path naming a user (`C:/Users/<name>`), in a
  file's contents or its name. At push it checks every commit the remote does not have yet,
  on any local branch or tag: each commit's message, author and committer, and every file
  it adds or changes. A first push to an empty remote checks the whole history, which takes
  a few minutes. CI checks every tracked file for home folder paths.
- **The user's files are never overwritten without asking.** Nothing replaces or edits a
  user's file unless `--overwrite` is given. Even then, a dated backup is made first. A file
  you edited by hand is not replaced even then unless you also give `--discard-edits`.
- **No Word documents in git.** `*.docx`, `*.pdf` and `*.lnk` are ignored. The only
  exceptions are the Lorem Ipsum files under `tests/fixtures` and `docs/examples`.
- `prototype/` (the session scripts, some of which contain song words) and `reviews/`
  (local review notes) are untracked.

## Repository layout

| Path | What it is |
|---|---|
| `docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md` | The design spec. Start here: it has a summary, key terms, every decision (D1–D29) and the build order |
| `docs/song-sheet-formatting-rules.md` | The rules document: the house format every sheet follows. The tests compare `profile` and `check` with it |
| `docs/examples/` | A Lorem Ipsum example of `sheets large-print`: input, layout, output and a picture |
| `docs/superpowers/plans/` | One plan per piece of the build order; finished plans are in `Implemented/` |
| `src/songsheets/` | The library |
| `tests/` | Unit and fitness tests. Fixtures hold only Lorem Ipsum |
| `scripts/check_no_song_words.py` | The pre-commit check that keeps song words out of the repository |
| `scripts/check_no_private_terms.py` | The pre-commit check that keeps personal details out of the repository |
| `scripts/mutation_run.py` | Mutation testing of the pure core, on pull requests and on demand (see *Mutation testing*) |
| `docs/mutation/` | The known mutation survivors of each pure-core module |
| `examples/` | Untracked reference images and documents |
| `prototype/` | Untracked session scripts the toolkit replaces (decision D17) |

## Development

You need Python 3.12 and [uv](https://docs.astral.sh/uv/). The pure library modules use
only the standard library. Building and checking sheets later will also need
LibreOffice and Ghostscript, and runs on Windows only.

```powershell
uv sync
uv run pre-commit install
uv run pytest -m "not local"
```

The full gate (format, lint, import rules, mypy, tests) is listed in `.claude/gate.json`.
It leaves out the one test that reads the whole real Songs folder, which takes about
eight minutes; run that one on demand, and before the real catalog run, with
`uv run pytest -m songs_folder --no-testmon`.

Install the hooks from this folder, not from a worktree. The hooks are shared by every
worktree and run with the Python environment of the folder they were installed from, so
removing that worktree would break them.

Some values stay on this machine and are never committed:

| Setting | What it holds |
|---|---|
| `.songwords-paths` (untracked file) | The song and service folders the song-word check compares against |
| `.private-terms` (untracked file) | The personal terms the private-terms check looks for, one per line. `case:` before a term matches only its own capitals |
| `SONGSHEETS_CCLI_LICENSE` (user environment variable) | The church's CCLI license number, read by `profile.ccli_license()` |
| `SONGSHEETS_SONGS` (user environment variable) | The full path of the Songs folder (a relative path is refused), read by `profile.songs_root()` |

Set the environment variables with `setx` from a normal terminal, not from inside the
Claude desktop app.

### Mutation testing

Mutation testing runs on every pull request, on the changed lines, and by hand on whole
modules. It is not in the gate. `scripts/mutation_run.py` runs
[pytest-gremlins](https://pypi.org/project/pytest-gremlins/) on the pure core only:
`songsheets.chords`, `songsheets.chordpro`, `songsheets.compose.*`,
`songsheets.service.model` and `songsheets.service.description`:

```powershell
uv run python scripts/mutation_run.py songsheets.chords
```

On a machine that has the shared test lock, put the lock's wrapper in front:

```powershell
python "$HOME/.claude/hooks/run_lock.py" -- uv run python scripts/mutation_run.py songsheets.chords
```

- With no module it runs the whole pure core; `"songsheets.compose.*"` runs one package.
- `--tests "tests/unit/test_chords*.py"` (repeatable) replaces one module's default tests.
- `--function transpose` (repeatable, or `Class.method`) tries only the mutants in those
  functions.
- `--changed-since origin/main` tries only the mutants on lines changed since then, in one
  run, with every pure-core test file. It cannot be combined with `--function` or `--tests`.
- `--list` shows each module's default tests.

| Exit code | Meaning |
|---|---|
| 0 | Every mutant was killed or pardoned, or there was nothing to check |
| 3 | At least one survived |
| 2 | The run cannot be trusted, or was refused |
| 1 | The script crashed |

A run with the default tests and no `--function`, in which every mutant was scored, writes
its counts and every mutant not killed to `docs/mutation/<module>.json`, the record of known
survivors: commit it with the change it reflects. The record holds as of that run. Tests
catch a recorded line or pardon that has gone, not new code, so run the module again after a
real change to it. Do not edit files or switch branches during a run: the script refuses a
run whose tests no longer pass at the end, but it misses a break that was undone by then.
Mark a survivor that no test can kill in the source with
`# gremlin: pardon[equivalent] <why>`, on its line or the line above. The reason code
(`equivalent`, `untestable` or `out_of_scope`) and the explanation are both required, and a
pardon covers every mutant on its line, so give the expression a line of its own.

The script passes the test names to pytest in a file, because they are too long for a Windows
command line. It runs every mutant with full pytest (`scripts/gremlins_full_pytest.py`), so
fixtures and parametrized tests really run, and it checks itself on a small known project
first.

**On a pull request**, the `mutation` job shows each survivor as a warning on its line. The job
stays green, so read its summary page before merging. For each survivor, write a test that
fails on the mistake, or pardon it with a reason. A mutant that makes a loop endless runs out
of time and fails the job: pardon it with `untestable`. A survivor blocks a merge only once the
conditions in decision 4 of `docs/superpowers/specs/2026-12-23-mutation-pr-check-design.md` are
met. The summary page counts the modules whose record has no survivors, which is the first
condition.

Every pure-core module has a record with no survivors. To keep it that way without a long
run for each new test, check the test by hand first: make the mutant's change in the source,
see the new test fail, and undo the change. Then run the module once, at the end.
`tests/unit/test_frozen_dataclasses.py` is the one test of every `@dataclass(frozen=True)` in
the pure core. `docs/mutation/hidden-by-pardons.md` lists the killed mutants that share a
line with a pardon, which mutation testing therefore no longer tries.

Known gap: pytest-gremlins mutates comparisons, arithmetic, booleans, boundaries and return
values. It does not delete statements or change string literals, so tests that miss those
bugs go unnoticed.

### Rendering

`songsheets.render` runs LibreOffice and Ghostscript to turn a `.docx` into a PDF, a page
count, page images and the position of every character. Each program runs with a time
limit, in a Windows job object, so nothing it starts is left running. It finds them in
this order:

| Program | First, if set | Then |
|---|---|---|
| LibreOffice (`soffice.com`) | `SONGSHEETS_SOFFICE`, the full path | `PATH`, then `C:\Program Files\LibreOffice\program` |
| Ghostscript (`gswin64c.exe`) | `SONGSHEETS_GHOSTSCRIPT`, the full path | `PATH`, then the newest `C:\Program Files\gs\gs*\bin` |
| OnlyOffice (`x2t.exe`) | `SONGSHEETS_X2T`, the full path | `PATH`, then `C:\Program Files\ONLYOFFICE\DesktopEditors\converter`, then the `Program Files (x86)` one |

OnlyOffice is optional: `sheets service` takes each file's page count from it when it is
installed.

Word is optional: `render` can use it for a second look at a layout, but no command needs
it. Rendering tests start real programs and fail, never skip, when one is missing.

## Converting the existing Songs folder to ChordPro

The plan is for ChordPro to become the base file type for the whole catalog, not only for
new songs (goal 6, section 4.5, decision D14). `sheets catalog` will:

- give each song folder one `.cho`, read from the folder's numbers chart, else its newest
  keyed chart, else a text chart, else a lyrics sheet (words only);
- write an arrangement `.cho` for each version subfolder and each variant chart whose chords
  differ;
- never edit or delete a Word file, and never replace a `.cho` that already exists;
- record each folder in `Songs/__About, Other/ChordPro catalog report.md`: what was read,
  the round-trip result, or why the folder has no source.

It runs late on purpose. First a dry run is reviewed with you (build step 4). The dry run is built:
`sheets catalog --dry-run --report <file outside the Songs folder>`. The real run
comes last (step 10), after the importer has been used on real services for a few weeks.

## License

GNU General Public License, version 3. The full text is in [LICENSE](LICENSE).
