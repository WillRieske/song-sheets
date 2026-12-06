# Song sheet tooling: design spec

**Status:** approved

## Summary

On 2026-11-21 one long session produced chord charts, lyrics sheets and a Sunday's combined
files by writing a new throwaway script for almost every request. The results were good, but
each script retyped the same logic, some had song words typed into them, and a lot of time
went to problems that will recur (Word hanging, chord alignment, files that already existed).
A second session on 2026-12-05 built the 2026-12-06 service the same way, with one more
throwaway script (`build_1206.py`).

This spec describes a small, permanent toolkit that turns those one-off scripts into
repeatable commands and Claude skills:

- one **ChordPro file per song**, in the song's folder, that every sheet is generated from.
  ChordPro is the new base format: every song folder with something to import gets one,
  and every new song starts as one (decided 2026-12-05);
- **two-way conversion**: Word charts and lyrics sheets are imported into ChordPro, and
  ChordPro files are built into Word sheets in the house format;
- one **library** that knows the house format and how to place chords;
- a handful of **commands** (import, build a chart, change key, build a Sunday's files,
  convert the whole catalog, check a file);
- three **skills** that tell Claude which command to run and what to check afterwards.

The free ChordPro program (chordpro.org, version 6.101.0 installed 2026-12-05) was used to
test that these song sources are valid ChordPro (section 10.1). The toolkit itself does not
use it (decided 2026-12-05, decision D22): it cannot write Word files, and every sheet that
is printed is a Word file built by this toolkit's own code.

Nothing here is built yet. Section 9 records every decision, with the options considered
and what each one leads to; all were approved on 2026-12-05. Section 10.1 records
what the ChordPro program actually does with our files (probes run 2026-12-05).

## Key terms

| Term | Meaning |
|---|---|
| **Chart** | A chord chart for one song: chords on a line above each line of words. |
| **Numbers chart** | A chart written in Nashville numbers (1, 4, 5, 6m) instead of letter chords, so it works in any key. |
| **Keyed chart** | A chart in letter chords for one key, or two keys when the song changes key. |
| **Lyrics sheet** | Words only, cut into slide-sized blocks, for whoever builds the slides (`- lyrics.docx`; older files say "PPT lyrics"). |
| **Combined chords file** | One document for a service: readings and every song's chart in order (`11-22-26 chords.docx`). |
| **Combined lyrics file** | The same for the slides: readings and every song's words, no chords. |
| **Large print** | The same chart or combined file at 14 pt instead of 12 pt. |
| **Rules document** | `Songs/__About, Other/Template/Song Sheet Formatting Rules.md`, the written house format. |
| **ChordPro file** | A plain text song file (`.cho`) with chords in square brackets inside the words, `[G]Amazing [C]grace`, and directives in braces, `{title: ...}`. An open standard read by many apps. |
| **Song source** | The song's ChordPro file. All of a song's sheets are generated from it (section 4.1). |
| **ChordPro program** | The free reference program for the format (chordpro.org). It reads ChordPro and writes PDF, text, HTML or ChordPro; it has no Word output. |
| **Import** | Making a song source from an existing Word chart, lyrics sheet or text file. The input file is never changed. |
| **Build** | Making Word sheets in the house format from a song source. |
| **Round trip** | Import a Word chart, then build it again; every chord should land where it was. |
| **Catalog conversion** | The one-time import of every song folder (section 4.5). |
| **Song folder** | A folder directly inside `Songs` or inside a container folder (`Christmas songs`, `Psalms`). A folder inside a song folder is a song folder only if its name starts with `mashup` (section 4.3). |
| **Plain chart** | A chart whose file name ends in just `- #`, `- G` or `- D,E`, with no variant note such as `(large print)`, `capo`, `chorus only` or `alt.` (section 4.5). |
| **Arrangement** | A second song source for the same song with different chords or structure, marked inside the file with `{x_arrangement: <name>}` (section 4.1). |
| **Reference key** | The key a song source's letter chords are written in. Numbers charts are built relative to it. |
| **Chord placement** | Where a chord sits horizontally. Charts position chords with space characters only. |
| **Fine space** | One smaller-font space added before a chord when whole spaces land it visibly off. |
| **Column fitting** | Making each song start at the top of a column and not straddle columns or pages. |

## 1. What the session did, and what was repeated

| Workflow | Times done | What was rebuilt each time |
|---|---|---|
| Describe the format from existing files | 1 (+4 revisions) | Survey scripts over 510 files |
| Lorem Ipsum samples | 4 files | Generator |
| Keyed chart from a numbers chart | 2 songs | Parser, transposer, chord placement |
| Chart that changes key | 3 songs | Same, plus two-column layout |
| Reformat an old chart to the house format | 1 song | Parser, symbol mapping |
| New song from a text file of chords over words | 2 songs | Parser, numbers/keyed/lyrics output |
| Chart from a loosely formatted Word file | 1 song | Syllable mapping from font widths |
| Combined chords file | 1 | Readings layout, pasting charts |
| Combined lyrics file | 1 | Pulling words from existing files |
| Large print combined file | 1 | Scaling, splitting wide lines, column fitting |
| Copyright line fixes | 2 | Find-and-replace inside .docx |
| Song folder shortcuts | 1 | Shortcut creation |
| Checking the output | every time | Rendering, measuring chord positions |

The prototypes are in `C:\dev\song-sheets\prototype\`. Two of them hold text typed in from the
user's files: `build_songs.py` (words of four songs and the Scripture readings for
2026-11-22) and `build_hosanna.py` (one song's words). `build_hie.py` imports
`build_songs.py`. These are reference only and must not be committed or reused as they are
(see 7.1). The other prototypes read all words from the user's files at run time.

The 2026-12-05 session added `build_1206.py`, which reads all words at run time. It holds the
most general prototypes so far:

- `parse` and `read_chord_line`: a reader for any house chart, numbers or letters, at any
  body size. It resolves text with no size of its own to the document's default from
  `styles.xml`, which the older readers did not (`build_nbtb.source_lines` assumes 11 pt).
  It replaces `build_gitf.sections`, which knows only five labels and the keys G and A.
- `transpose`: letters in one key to letters in another, through numbers.
- `emmanuel_segments`: matches a chords-over-words text file to the words of a lyrics sheet
  letter by letter, so chords typed over short fragments land on the right syllables of the
  sheet's longer lines.
- Per-song options the service needed: a hymnal number after the title, a capo cue, dropping
  a section ("no bridge"), and dividing a song too long for one column at a section label.

## 2. Goals

1. Any sheet for a song can be regenerated from one source with one command.
2. Chord placement is computed, not eyeballed, and checked automatically.
3. A Sunday's three files and its shortcuts come from one short service description.
4. No command ever overwrites a file the user made, or contains song words or Scripture text.
5. Claude can do all of the above by following a skill, without writing new scripts.
6. Every song folder holds a ChordPro song source or is listed in the catalog report with
   the reason it has none, and every new song starts as a song source.
7. Conversion works both ways: Word to ChordPro (import) and ChordPro to Word (build). After a
   round trip every chord sits over the same letter it was over, and the build lists any
   chord that moved more than 0.8 pt. (ChordPro records a chord's place as a letter, not a
   distance, so a chord typed between two letters snaps to the nearer one.)

## 3. Not in scope

- Looking up chords, lyrics or copyright details online.
- Music notation, audio, or MuseScore files.
- Reading chords out of PDF lead sheets. A folder whose only chart is a PDF gets no song
  source and is listed in the catalog report (section 4.5) for a person to fill in.
- Slide (PowerPoint) generation.
- PDF output in the ChordPro program's layout, and any other use of that program by the
  toolkit (decision D22). House-format sheets are always Word files built by this toolkit.
- Large print line cuts chosen by hand and remembered in the song source (decision D11). The
  automatic rule is used; a cut that reads badly is fixed in the large print file by hand.

## 4. Components

### 4.1 Song source file

One UTF-8 ChordPro file per song, kept in the song's folder and named exactly after the
folder (`<folder name>.cho`, as the 2021 file `In Christ Alone/In Christ Alone.cho` already
is). That exact name is the only thing that makes a file the song's source.

An **arrangement** with different chords or structure is its own file in the same folder,
marked by a directive inside it, `{x_arrangement: blues}`; its file name is free
(`<folder name> - blues.cho` is the suggested form). The file name is never parsed for an
arrangement, because parentheses already mean other things here: 13 song folders end in
one (`Forever` and `Forever (Johnson)` are two different songs), and chart names use them
for notes (`(large print)`, `(no bridge)`). A difference that is only key, size or a
dropped section is not an arrangement; those are build options (decision D23). Any other
`.cho` in the folder (`In Christ Alone - Copy.cho`) is ignored and listed in the catalog
report.

The file is **standard ChordPro**, so the ChordPro program and other apps can open it. House
details with no standard directive use `x_` directives, which the format reserves for
programs' own extensions; other programs ignore them without a warning (confirmed for the
ChordPro program, probe P2). `ccli` is not one of that program's known metadata names:
anyone who runs our files through it in strict mode needs the config line
`metadata.keys : [ append ccli ]` (probe P2). The toolkit does not run the program, so it
carries no config file.

```text
{title: Lorem Ipsum Dolor Sit}
{composer: Consectetur Adipiscing, Tempor Incididunt}
{copyright: 0000 Lorem Ipsum Publishing}
{meta: ccli 0000000}
{key: G}
{tempo: 60}
{x_roadmap: I-V1-C-V2-C}

{comment_italic: intro: last line of Verse 1}

{start_of_verse: Verse 1}
{comment_italic: lorem solum}
[G]Lorem ipsum dolor [G/B]sit am[C]et
[C]Dolor [D]sit amet [G]lorem [*cresc.]
{end_of_verse}

{start_of_chorus}
[C]Dolor [D]sit amet [Em]lorem
{end_of_chorus}
```

How each part of the house format is written:

| House chart | ChordPro |
|---|---|
| Title | `{title}` |
| Authors line | `{composer: A, B}`, one directive, comma-separated, printed as written |
| CCLI line | `{meta: ccli N}`, `{copyright}`; the line is assembled from these and the license number in `profile`, exactly as `CCLI Song # <ccli> © <copyright as written> CCLI License # <license>` (rules document 1.5). With no CCLI number or copyright in the source the CCLI line is left out; a missing road map or tempo is left out the same way. Nothing is printed in their place. The build's output names each thing left out, and the skill tells the user in chat (decision D10). Import reads the shapes the catalog really has: `CCLI License # N`, `CCLI License: #N` and `CCLI License No. N` for the license; `CCLI Song # N` followed by the copyright, with authors sometimes in the same line (`w. by ...`, or after a colon), which go to `{composer}`. A line it cannot split is left out of the source whole and reported as "CCLI line not read"; a chart with no CCLI line (107 of 652 files) is reported the same way. In a combined file, chords or lyrics, the line stops before `CCLI License #`, and the number is printed once in the page footer (rules document 1.5). The source never holds a license number: import drops it, and reports one that differs from `profile` (the 2026-11-22 Dolor Sit Amet lyrics sheet shows `#99999`, not the `00000` on every other song) |
| Road map | `{x_roadmap}` (no standard directive exists). It also sets the order of the slide lyrics sheet (below) |
| Tempo, time | `{tempo}`, `{time}` |
| Capo | Not in the source: a capo belongs to a Sunday, so it is the `capo N` option of the service description (section 4.4). A `{capo}` already in a file is kept for other apps and changes no build |
| Chorus | `{start_of_chorus}` ... `{end_of_chorus}`; bold on lyrics sheets. Labels of the chorus family (`Chorus 1`, `Chorus 2`, `Chorus*`) keep their label: `{start_of_chorus: Chorus 2}` |
| Bridge | `{start_of_bridge}` ... `{end_of_bridge}`; `Bridge 2` keeps its label the same way |
| Verse 1, Intro, Ending, Pre-Chorus, Interlude, Outro, Tag, Instrumental | `{start_of_verse: <label>}` ... `{end_of_verse}`; the label is printed as written. A label outside the rules document's list (2.3), such as `Refrain`, is imported and printed as written, and `check` reports it |
| Which kind a label is (import) | By its first word, ignoring case, digits, a trailing `*` and anything in parentheses: `Chorus...` is a chorus, `Bridge...` a bridge, everything else a verse-kind section. `Prechorus` is read as `Pre-Chorus`, and `End:` as `Ending`. A first word the importer does not know becomes a verse-kind section and is reported. The label's own spelling is kept in the source |
| A label line with a cue after it (`Verse 2  piano only`) | Split at the run of two or more spaces: the label, then `{comment_italic: piano only}` as the section's first line |
| A first line holding road map, tempo and key together (`V1-C-V2-C  72 bpm  Key: G`) | Split into `{x_roadmap}`, `{tempo}` and `{key}`; a part that cannot be read is reported, not guessed |
| Cue after a section label | `{comment_italic}` as the section's first line |
| Cue at a point in a chord line, or `^one beat` | an annotation, `[*cresc.]`, placed like a chord |
| Cue at the end of a lyric line | an annotation after the last word |
| Instrumental or intro note (rules 2.7) | `{comment_italic: instrumental: piano, first two lines of Bridge}`; the build bolds the label before the colon and any section name |
| Chord-only line | a line of chords and bars only: `[A] [E] | [D]` |
| Key change | `{key: A}` before the section that changes; the build adds the `modulate to A` cue. Only the sections played in the new key are written after it, which need not be the whole song (decision D12). The ChordPro program accepts a second `{key}` in strict mode and numbers each section from its own key (probe P7) |
| Congregation lyrics sheet (rules 3.2) | nothing extra: every section once, in the order written, choruses bold |
| Order of slides on the lyrics sheet | Worked out from the road map; nothing extra is written (below) |
| Arrangement | `{x_arrangement: blues}` in the arrangement's own file |
| Things a Word chart holds that ChordPro cannot (pictures, comments, highlights, colored or underlined text, links) | Not carried over. Import counts each kind it left behind and reports the counts; the Word file stays as the only copy |
| Repeat brace (`}` plus `last time x3`) | an annotation at the end of the block's last line: `[*} last time x3]` |

**Chords are letters in a reference key**, not numbers. `{key}` names the reference key. The
ChordPro program and other apps can then transpose and show the song, and numbers charts are
computed from it. Three rules keep that consistent with the house numbers charts:

- `{key}` is always the major key whose 1 the numbers chart counts from, even for a song in a
  minor mode. A source that says `{key: Bm}` does not build: the message names the relative
  major to write instead. "O Come O Come Emmanuel" in B minor is `{key: D}`, so its tonic is `6m`, as on
  the existing numbers chart. The ChordPro program numbers chords from the `{key}` root when
  it converts to Nashville numbers (`--transcode=nashville`), so `{key: Bm}` prints that chord
  as `1m` and disagrees with the house charts (probe P4).
- A chord keeps the spelling it was written with. `C#` in C is `#1`, `Db` in C is `b2`. Spelling
  never comes from a table of preferred notes; the prototype's table spelled `A7/C#` in C as
  `A7/Db` (`songkit.DEGREES`, `songkit.py:39`). The ChordPro program does not keep spelling
  either: it numbers `F` in D as `#2`, and when transposing it writes sharps going up and flats
  going down (`Db` up a whole step is `D#`). So numbers charts and key changes always come
  from our `chords` module, never from the program's `--transcode` or `--transpose` (probe P4).
- A diminished chord is written `dim` (`Cdim`). The program rejects the degree sign (`C°`)
  as an unknown chord (probe P3).

**Slide order comes from the road map.** The source holds each section once; the road map
says what is sung in what order, so the slide lyrics sheet is built from it and there is no
separate slide-order line to keep in step. Each token of the road map names a section:

| Token | Section |
|---|---|
| `V1`, `V2` | `Verse 1`, `Verse 2` |
| `V` | the verse, in a song whose one verse is labelled `Verse` with no number |
| `C` | the chorus (`C1`, `C2`: `Chorus 1`, `Chorus 2`) |
| `P` | the pre-chorus, labelled `Pre-Chorus` or `Prechorus` (`P1`, `P2`: `Pre-Chorus 1`, `Pre-Chorus 2`) |
| `B` | the bridge |
| `E` | `Ending` |
| `O` | `Outro` |
| `I` | an intro or instrumental: no words, so no slide |
| `R` | a reading placed inside the song: a section labelled `Reading`. Each `R` takes the next `Reading` section in the order written, since a reading is not repeated. Its text is printed on a slide of its own, in regular type, and on the chart under its label |

A token repeated means that many times: `CC` twice, `BBB` three times, `BBBB` four; the
marker is `(Bridge x3)`, or the words with `(x3)` under them the first time.

The table lives in `profile` and matches the rules document (2.2). It was filled in from a
survey of the catalog on 2026-12-05: 231 of 431 chart files have a road map line, and these
tokens cover every one of them. `R` is used in one chart, a version of "It Is Well With My
Soul" with readings from Ephesians between its sections. No chart
uses a token for `Tag`, `Turn` or `Interlude`, though two charts have a `Turn` label; the
label lookup below covers those. Walking the road map:

- The first time a section comes up, its words are printed in blocks of four lines (rules
  3.1). A remainder of one or two lines joins the block before it, so no slide has fewer
  than three lines unless the whole section does: five or six lines stay one block, seven
  are four and three, eight are four and four, nine are four and five.
- When it comes up again, a repeat marker is printed instead: `(Chorus)`. On the lyrics
  sheet this holds for any section, not only the chorus: `(Verse 1)`, `(Bridge)`.
- A doubled token means twice: `CC` is `(Chorus x2)`, or, where it is the first time the
  chorus is sung, the chorus's words with `(x2)` under them. `BB` works the same way:
  `(Bridge x2)`, or the bridge's words with `(x2)`.
- A section with no words makes no slide and no marker, whatever its token: an Intro, an
  Interlude or an Instrumental.
- A section written out twice because the key changes (`Chorus`, then `Chorus` again in A)
  is one section here: its words are printed once.
- `--skip Bridge` removes the bridge's tokens first.

A token that is not in the table is looked up in the song itself, because the section it
stands for is normally spelled out as a label on a chord chart:

1. In the song source: a section whose label has the token as its initials (`PC` is
   `Pre-Chorus`, `T` is `Tag`, `O` is `Outro`) or starts with it (`Int` is `Interlude`). One
   match is used, and reported.
2. If the source has no such section, in the folder's chord charts, most recently saved
   first. A match there means the source is missing a section the road map sings: the
   lyrics sheet stops and names the token, the label and the chart it was found in, so the
   section can be added to the source. Words are never pulled into a lyrics sheet from a
   chart that is not the source.
3. No match anywhere, or two different matches in the source: the lyrics sheet stops and
   names the token. It is never guessed, because a wrong guess puts the wrong words on a
   slide.

Charts still build in every case. The catalog dry run lists every road map token and how
it was matched. A source with no road map prints each section that has words once, in the
order written.

**Syllable hyphens.** Old charts spread a word to fit its chords: `Is - ra - el`. Only a
hyphen with a space on each side is such a spread: import removes it and joins the parts,
and reports each word it joined. This applies to lyric lines only, never to the CCLI line,
where ` - ` separates names (`1982 Universal Music - Brentwood Benson`; 7 of the 251
existing lyrics sheets have one, and none has a spread word). A hyphen with no spaces (`lorem-ipsum`) is part of the
word and is kept. The song
source holds the plain word with chords inside it, `Is[Em]ra[F#m]el`, and the build decides
how to show crowded chords (decision D24): a chord sheet gets spaced hyphens where its chords
need them; a lyrics sheet, either kind, and the combined lyrics file always print the whole
word, `Israel`, since they are projected and have no chords to make room for.

**What the file must not hold:** hymnal numbers and service keys (they belong to a church or
a Sunday, in the service description), and anything only one program understands except as an
`x_` directive.

The file holds the user's own licensed words. It lives beside the user's charts, never in the
code repository.

### 4.2 Library

A Python package with these modules. Each exists in prototype form.

| Module | Job | Prototype |
|---|---|---|
| `metrics` | Arial character widths read from the font files. A character in neither Arial nor Segoe UI Symbol is an error naming the character and its line, never a width of zero | `build_samples.load_widths` |
| `chords` | Parse a chord name; letters to numbers and back in any of the 12 major keys, keeping the written spelling; typesetting rules (superscripts, small words, flats) | `songkit.to_number`, `to_letters`, `build_1206.transpose` (partial, see below); `build_1205b.to_number` takes the degree from the letter name, so it keeps the written spelling (`A7/C#` in C is `6⁷/#1`) |
| `chordpro` | Read and write ChordPro: directives, sections, chords at letter positions, annotations, the `x_` directives of section 4.1. Writing then reading gives the same song back | none |
| `placement` | Turn "chord at this syllable" into spaces, with fine spaces and a minimum gap | `build_nbtb.gap_runs`, `songkit.chord_line` |
| `profile` | The sizes and page setup for regular, large print, lyrics, combined files, and the CCLI license number | hard-coded constants today |
| `docx_io` | Read a .docx into paragraphs, lines and formatted runs, resolving text with no size of its own from `styles.xml`; write one back | `build_large_print.read`, `run_xml`, `build_1206.source_lines`, `default_size` |
| `compose` | Chart, lyrics sheet, combined chords, combined lyrics, large print, from a song source | `songkit`, `build_songs.packet`, `build_large_print`, `build_1206.chart_segments` |
| `importers` | House chart (numbers or letters), loosely spaced Word chart, lyrics sheet, chords-over-words text; each produces a song source | `build_1206.parse`, `build_songs.spaced`, `songkit.mono`, `build_1206.emmanuel_segments` |
| `fit` | Split lines too wide for the column; plan which column each song starts in | `build_large_print.split_wide`, `apply_breaks` |
| `check` | Compare a file with the rules; compare chord positions between two files | `verify_pdf.py`, section 6 of the rules |

`profile` is the one place that sizes and placement constants live (the 0.8 pt allowance,
the two-space minimum, the fine space sizes, the 65% superscript width). The rules
document and the code must agree; a test reads both and fails if they differ.

What the prototypes do **not** yet cover, so the modules must add it (each has a test in
section 12):

- Keys: `songkit.SCALES` (`songkit.py:53`) has only C, D, E, G and A, and `build_gitf.SCALES`
  only G and A. F, Bb and Eb charts are common in the catalog.
- Spelling: `songkit.DEGREES` (`songkit.py:39`) picks one spelling per pitch, so a sharp bass
  comes out as a flat (`A7/C#` in C became `A7/Db`).
- Qualities: `songkit.QUALITY` (`songkit.py:60`) knows eight; `to_number` fails on anything
  else, for example `m7b5`, `dim`, `aug`, `6`.
- Labels: `build_nbtb.LABELS` (`build_nbtb.py:66`) has only Verse 1-4 and Chorus;
  `verify_pdf.py:77` matches only Verse, Chorus, Bridge, Ending and Intro. The rules document
  (2.3) lists eleven labels.
- `verify_pdf.py` reads only 12 and 14 pt text (`BODY_SIZES`) and splits columns at a fixed
  306 pt. It pairs each chord line with the next text line, so a chord line left at the
  bottom of column one is compared with the lyric at the top of column two. On 2026-12-05
  that showed as a 295 pt "shift". It also merges pages, so it works only on one-page files.

**The ChordPro program** is not used by the library or any command (decision D22). Its
probes (section 10.1) settled the file format once; a PDF command can be added the first
time a PDF in its layout is wanted. `importers` does not call its `--a2crd` import: probe P5 showed it places chords
by character column only, leaves `Key: C` as a lyric line, keeps `by <author>` inside the
title, and pushes a chord past the end of a line onto the line's last letter, so our own
importer (`songkit.mono` today) is needed for all of that anyway.

### 4.3 Commands

| Command | What it does |
|---|---|
| `sheets import <file> [--words <lyrics.docx>] [--as <file name>]` | Make a song source (`.cho`) from a house chart, a loose Word chart, a lyrics sheet, or a chords-over-words text file. With `--words`, the words come from that sheet and the chords from the file (the Emmanuel case). Prints anything it guessed and a count of anything it left behind (section 4.1). Where the folder already has a source (words only, say), import refuses unless `--as` names a second `.cho` to write, for a person to merge by hand; that file is not a source or an arrangement until it is renamed or marked. |
| `sheets build <song> [--arrangement blues] [--key G,A] [--numbers] [--lyrics] [--congregation] [--large-print] [--skip Bridge]` | Write the requested Word sheets next to the source. `--key` takes one key, or two for a song that changes key. `--arrangement` picks the `.cho` in the folder that holds `{x_arrangement: blues}`; without it the song's own source is used. `--lyrics` is the slide lyrics sheet (rules document 3.1); `--congregation` is the congregation lyrics sheet (3.2): every section once in singing order, choruses bold, no slide-sized blocks and no repeat markers, so it ignores the road map's order and repeats. `--skip` drops sections and adds the variant note to the name: `- G (no bridge).docx`. In a folder with no source it says "no song source; import one first". With none of `--key`, `--numbers`, `--lyrics` or `--congregation` it lists the sheets it could build and writes nothing. A `--skip` that leaves no section is an error. |
| `sheets catalog [--dry-run] [--report <file>]` | Catalog conversion (section 4.5): give every song folder that has something importable a song source, and write a report. |
| `sheets service <service.txt>` | Build the combined chords file, the large print file, the combined lyrics file and the shortcuts. |
| `sheets check <file.docx> [--against <other.docx>] [--pages]` | Report rule breaks; with `--against`, list each chord that moved more than 0.8 pt, give the largest move, and count the smaller ones (`--all` lists those too); with `--pages`, also write page images for a look. |
| `sheets meta <song> --ccli ... --copyright ... --composer ...` | Set copyright details in the song source, after copying the source into `_backups` (section 7.2). It changes only the directives named and does not touch built Word files: build again to get sheets with the new line. |

There is no `reformat` command: reformatting an old chart is `import` (if the folder has no
source yet) and then `build`, which writes the new chart beside the old one.

`<song>` is a song folder's name, matched exactly and in full, never by its first words and
never with anything in parentheses removed: `Forever` and `Forever (Johnson)` are two songs.
A name found in two places (once in `Songs`, once in a container folder) is an error that
lists both. A song's files do not always start with the folder's name
(`Christmas songs/Emmanuel, Emmanuel/Emmanuel - PPT Lyrics.docx`), so lookup goes by folder,
never by file name.

A **song folder** is a folder directly inside `Songs`, or directly inside one of the
**container folders** named in `profile` (`Christmas songs` and `Psalms` today). Folders whose
names start with `__` are neither.

A folder inside a song folder whose name starts with `mashup`, in any letter case
(`mashup- All Hail + Great Are You Lord`, `mashup of Psalm 118 & Hosanna`), is a song
folder of its own (decision D26). It gets its own song source, named after it, and is
built and named in a service description by its full folder name, like any other song. It
is independent of the songs it is made from: a change to their sources does not reach it.
The prefix is kept in `profile`. Mashups do not nest: a folder inside a mashup folder is
not a song folder.

Any other folder inside a song folder (`__MACOSX`, `thumbnail`, `sample charts`,
`_backups`) is not a song folder: no command looks inside it, and the catalog report lists
each one, so a mashup named some other way ("medley") is seen there and not lost.

Sections are named by their label, exactly as written in the song source. Where a label
occurs more than once (a chart that changes key writes the chorus out again in the new
key), the later ones are named with a count, `Chorus#2`, in `--skip`. A
bare `Chorus` means the first one. `--skip Chorus` therefore drops only the first;
`--skip Chorus,Chorus#2` drops both (decision D27). A name that matches no section is an
error that names the option or directive and lists the song's section names; it is never
skipped silently. The count is by position, so adding or removing an earlier section with
the same label changes which one `Chorus#2` means; `build` prints the sections it dropped,
with each one's first two words, so a wrong match shows.

Every command that writes: refuses to overwrite an existing file unless told to with the
`--overwrite` flag, which `build` and `service` take (section 7.2 says what it does first),
prints what it wrote, and never edits the input file. Song sources count as user files: once
written they are edited by hand or by `sheets meta`, never silently replaced. Every file
is written under a temporary name and renamed when complete, so a stopped run never leaves
half a file.

**When the file already exists.** `build` is about to write `<Song> - G.docx` and one is
already there. It reads the existing file and compares it with the chart it was about to
write, with the same code as `check --against`, and prints what differs: "the existing file
differs from this build: 3 chords moved, 1 line changed" (or "is the same"). Then it
proposes a new name and writes nothing over the old file. This is how a hand edit made in
Word is noticed before it is left out of a new chart (decisions D1, D25); it stores nothing
in the files and works on charts made before the toolkit existed. A difference can equally
come from a change to the song source; the person decides which copy is right.

`service` writes several files for one Sunday, and it is all or nothing. It works out every
file first. If any of them already exists, it writes none: it names each file in the way
and says how it differs from the new build. The person then renames the old file, or runs
again with `--overwrite`, which backs the old file up first (section 7.2). A service
folder therefore never holds files from two different builds under their normal names.

**Names for new files.** A new chart takes the name the folder's existing charts start with
(`All Creatures - #.docx` in `All Creatures Of Our God And King`); where the folder has no
chart to follow, the folder's name. The song source is always named after the folder. A
variant note goes in parentheses after the key, as the rules document says (5): an
arrangement gives `- G (blues).docx`, and skipped sections are listed together,
`- G (no bridge, no chorus 2).docx`.

### 4.4 Service description

A short text file per Sunday, in the service folder. Readings are referenced, not typed by the
tool: their text is taken from the file the user wrote them in.

```text
date: 2026-11-22
readings-from: 2026-11-21 Lyrics.docx

item CTW | reading Psalm 97:1a, 6, 9 CSB
song He Is Exalted | key D
reading Psalm 97:10, 12 CSB
song Dolor Sit Amet | key D,E
song Hosanna (In The Highest) | key E
reading Psalm 57:1-2, 10-11 ESV
song Great Is Thy Faithfulness | key G,A | note: capo 2
item Prayer
song Nothing But The Blood | key C | chart: alt. 2
item Communion / Offering / Sermon
song No Condemnation | key E
item Benediction | reading Romans 5:8, 11 NIV

lyrics-file: skip last 3 songs
```

The grammar. Each line is a kind (`date:`, `readings-from:`, `song`, `item`, `reading`,
`lyrics-file:`), then its value, then options separated by ` | `.

**Service sections (`item`).** Prayer, Communion, Sermon, CTW (call to worship) and
Benediction are all service sections. An `item` line is the section's heading, printed
bold, and it can carry:

| Option | Meaning |
|---|---|
| `note: <text>` | Supplemental text after the heading in regular type: the presenter's name, the sermon's text or title. `item Sermon \| note: Lorem Ipsum, Romans 8`. |
| `reading <reference> <translation>` | A Scripture reading that goes with the section. Printed as the rules document's reading heading (3A item 4): `Benediction:` then the reference, then the translation. |
| `paragraphs 4-6 @3f9a` | Where the reading's text is in the `readings-from` file (decision D18), with a short hash of that text. |
| `text: <text>` | The reading's text given directly, for a reading that is not in the notes file (the 2026-12-06 benediction was given in chat). This is the one place Scripture text sits in a service description, which is a user file in the service folder and never in the repository. |

A bare `reading` line is a reading with no section of its own; it prints under the heading
`Reading:` and takes the same `paragraphs` and `text:` options.

`paragraphs 4-6 @3f9a` says which paragraphs of the `readings-from` file hold the text, and
carries a short hash of that text as it was when the line was written. `service` checks the
hash before using the paragraphs. If the notes file was edited so the numbers now point at
different text, it stops and names the reading; it never pulls in the neighboring
paragraphs. The hash is of the text; no text is stored.

**Songs (`song`).** The song folder's name, then:

| Option | Meaning |
|---|---|
| `key D`, `key D,E` | The service key, or the two keys of a song that changes key. |
| `arrangement blues` | Which song source, as `build --arrangement`. |
| `capo 3` | The one way to set a capo: builds the chart three half steps down and adds the cue (below). |
| `note: <text>` | A cue printed as written on the road map line. It changes nothing else. A note with the word "capo" in it, like `note: capo 2` above, prints the words, leaves the key alone, and makes `service` warn that `capo 2` is the option that changes the chart. |
| `chart: <variant>` | Do not build this song. Paste the existing chart in its folder whose name carries that variant note (`- C alt. 2.docx`), with its license number moved to the footer. |
| `hymnal 140`, `skip Bridge` | Below. |

`lyrics-file:` takes `none`, or `skip last N songs` for songs the congregation sings from
memory.

Song lines also take, as the 2026-12-06 service needed:

- `hymnal 140`: printed after the title in the combined chords file, `Emmanuel  (140)`. Used
  when the congregation sings from a hymnal; the service then has no combined lyrics file
  (`lyrics-file: none`). A title never wraps (rules document 3A item 6b): if title and number
  don't fit on one line of the column, the number moves to the start of the authors line,
  `(130) Charles Wesley, ...` in regular 12 pt; if the title alone still doesn't fit, it is
  set in bold 14 pt. `render` measures the title with the Arial widths in `metrics` against
  the column width. The user did this by hand for O For A Thousand Tongues To Sing on
  2026-12-05 (bold 16 pt plus `  (130)` wrapped in the 3.8 in column).
- `capo 3`: the chart is built in the key three half steps below the service key, with the
  cue `capo 3 (Bb)` on the road map line. `key Bb | capo 3` gives a G chart.
- `skip Bridge`: drops sections, as `build --skip` does.

**Closing up when space is tight.** By default a section's heading is on its own line and
its reading text starts on the next. When a column is a line or two too long, `fit` may
close up, in this order, before it moves a song to another column:

1. Start a section's reading text or note on the same line as its heading, removing the
   line between them.
2. Remove the small blank lines at the edges of a song's chart: the spacer after its header
   lines and the spacer before its CCLI line.

It reports each line it closed up. It never removes a line inside a song's sections.

How the tool finds each reading's text inside the user's notes file is not solved. The
prototype used patterns written for that one file. See decision D18.

### 4.5 Catalog conversion

`sheets catalog` gives every song folder that has something importable a song source, once.
It never edits or deletes a Word file, and it never replaces a song source that already
exists. No placeholder files are written (decided 2026-12-05): a folder with nothing to
import simply has no `.cho`, and the report says why. A survey on 2026-12-05 found 213 song
folders, sorted here by their best source:

| Folder holds | Folders | What the catalog conversion does |
|---|---|---|
| A plain numbers chart (`- #.docx`) | 108 | Imports it. Reference key: the key of the folder's plain keyed chart, else C with the reason in the report (decision D20). |
| Plain keyed charts only | 27 | Imports the plain keyed chart; its key is the reference key. |
| A plain keyed chart named for a minor key (`- Bm`) | not counted apart | The reference key is the relative major (D), as section 4.1 requires; the report says "D, from Bm". |
| A plain keyed chart that changes key (`- D,E`) | not counted apart | The reference key is the first key (D). Import writes `{key: E}` before the first section in the new key and drops the `modulate to E` cue, which the build adds back. |
| Charts, but none of them plain | not yet counted | No import. The report lists the charts by name, for a person to pick one and run `sheets import <file>`. |
| A lyrics sheet only | 26 | Imports the words with no chords, from the slide lyrics sheet (`PPT lyrics` or `- lyrics`) if there is one, else the congregation sheet. Other lyrics files are listed (45 folders hold two, 6 hold three). |
| Old `.doc` files only | 8 | Converts a copy to `.docx` with LibreOffice in a temporary folder, then imports that. File types are matched in any case (`.DOC`). Tested on 2026-12-05 on copies of all 19 `.doc` files in the catalog: every one converted; each is already in the house shape (Arial, one paragraph with line breaks, two columns) with no tabs, tables, lists or symbol-font characters; and the text and page count rendered from the `.doc` and from its `.docx` were identical in all 19. Both renderings were LibreOffice's, so this shows the conversion step loses nothing, not that LibreOffice reads a `.doc` exactly as Word does. |
| PDF or text only | 25 | Imports a text file of chords over words if there is one; otherwise no source, and listed. |
| Nothing usable (shortcuts, notes) | 19 | No source; listed. |
| Already has a `.cho` | 1 of the 108 above (In Christ Alone, words only, 2021) | Left alone, and listed; decision D21. |

The 213 came from the survey script. A recount on 2026-12-05 by the definition in section
4.3 (folders directly inside `Songs`, `Christmas songs` or `Psalms`) gave 236, 24 song
folders hold a subfolder, and three hold no files directly, so the numbers in this table
are provisional. The dry run's report is the count that matters.

**Which chart is imported.** Never simply the newest file. A **plain chart** is one whose
name ends in just ` - #`, ` - <Key>` or ` - <Key>,<Key>` before the file type. A key may
be minor (` - Bm`). Anything
more in the name makes it a variant: `(large print)`, `compact`, `capo`, `chorus only`,
`short`, `altered`, `(no bridge)`, `alt. 2`. Only a plain chart is imported. Where a folder
has several plain charts of the same kind, the most recently saved is used and the others
are listed. A review on 2026-12-05 measured why: by file time alone the newest chart was a
variant in 18 of 96 numbers-chart folders and 45 of 93 keyed-chart folders. A large print
chart would put its split lines into the source for good, a "chorus only" chart would lose
the verses, and the round trip would not notice, because it compares against the same
file. File times are also unreliable here: 20 files share one day in 2019 and 13 more were
all touched on 2026-11-21.

Variant charts are never imported automatically and never become arrangements
automatically. The report lists them; a person who wants `(blues)` as an arrangement
imports that chart with `--as` and adds `{x_arrangement: blues}`.

Every imported chart is built again from its new source and compared with the chart it came
from (the round trip). The report, `Songs/__About, Other/ChordPro catalog report.md`, has one
row per folder: the file imported and the candidates passed over, reference key and where it
came from, chords imported, largest chord move, anything guessed, a count of anything left
behind (pictures, comments, highlights and the like), subfolders and stray `.cho` files, and
for a folder with no source, the reason.

A run can be stopped and resumed. Each row is added to the report as its folder finishes.
Running the command again only works on folders that still have no song source; it keeps
the rows already in the report and replaces only the rows of the folders it works on. A
folder listed with no source is tried again on every run, so adding a chart to it later is
enough. Without `--report`, a dry run prints its report to the screen and writes no file anywhere.
`--dry-run` writes nothing in the song folders; its report goes to the file named
with `--report`.

### 4.6 Skills

Three skills in `~/.claude/skills/`, each a checklist that ends in a verification step.

| Skill | Use when | Steps in short |
|---|---|---|
| `song-chart` | "make a chart", "version in E", "modulates to A", "reformat this chart", "here are the chords for a new song" | Find the song source, or import one first (a new song always gets a `.cho` before any Word file); build; if `build` says an existing file differs, show the user the difference before going on; run `check --against` the chart it came from; report largest chord shift, anything guessed, anything left out for want of details (a missing CCLI line, road map or tempo), and files written. |
| `service-files` | "build Sunday's files", "large print version" | Write or update the service description; import any song that has no source yet; build; look at every page; fix column fitting; report page count and where each song starts. |
| `chart-format` | "make this chart follow the format", "fix this chart's format", "update the rules" | Makes a chart compliant; it writes. Run `check` on the chart; import it if the folder has no song source; build the chart again in the house format beside the old one (never over it); run `check` on the new chart and `check --against` the old one; report each break that was fixed and any chord that moved. An agent can stop after the first `check` to only report whether a chart complies. For a rule change, edit the rules document and the profile together. |

Each skill states the standing rules from this session: never overwrite, never type song words
or Scripture, say what was and was not verified, use plain names for files.

## 5. Chord placement rules the library must implement

These were worked out and confirmed during the session.

1. A chord's position is the width of the lyric text before its syllable, in the lyric's font
   and size.
2. Fill the gap with the whole number of body-size spaces that lands closest; when two
   counts are equally close, the smaller, so a chord errs toward its syllable and never
   past it. If that is
   more than 0.8 pt off, use instead whichever lands closest of: some whole spaces plus one
   bold space at 2, 4, 6, 8 or 10 pt. (A 5.0 pt gap at 12 pt is one whole space plus a 6 pt
   space; a 5.5 pt gap is one whole space plus an 8 pt space.) The rules document's 2.3
   item 4a says to "add" a fine space to the closest whole count, which cannot fix a count
   that already overshoots; it needs the same wording (section 13).
3. Two chords are normally at least two spaces apart (decision D9). Where two spaces would
   put a chord more than 0.8 pt past its syllable, a crowded spot, a chord sheet tries these
   in order and stops at the first that puts the chord within 0.8 pt:
   1. **Spread the lyric between words**, if the two chords are over different words and the
      line has room, meaning the spread line is still no wider than the column (rule 10).
      This is the preferred fix: space between words reads better than a broken word.
   2. **Shrink the gap** to one space plus one fine space, then to one space. Never less than
      one whole space. This is for a line too full to spread, and for chords inside one word.
   3. **Spaced hyphens inside the word** (decision D24), the last resort, only when both
      chords are over the same word, shrinking was not enough, and the line has room.

   A chord that still ends more than 0.8 pt from its syllable is reported; a smaller miss is
   inside the allowance and is not.
   Chords are also one space apart on a chord-only line (rules document 2.4, item 3) and in
   a run of chords typed one space apart after the last word (decision D28), bar lines
   included. In a song source such a run is written with single spaces, `[A] [E] | [D]`.
4. Changing key or symbol format changes widths, so every chord line is laid out again from
   positions, never by replacing text.
5. Scaling every character by the same factor keeps alignment, so large print reuses the
   regular layout except where a line is split. Word sizes go in half points, so a scaled
   fine space is rounded to the nearest half point (2 pt becomes 2.5 pt, not 2.33), which
   moves a chord by at most 0.07 pt for each fine space before it on the line.
6. A line wider than the column is split after punctuation if both halves are at least 35% of
   the line, otherwise at the most balanced word gap. Chords go to the half their syllable is
   in. Chords that run on past the words move to their own line underneath. The second
   half of any cut line starts with a capital letter, whether the cut is after punctuation
   or at a word gap (rules document 3A item 10). A line still too wide after one cut, wider
   than two columns, is reported and left as it was. Where more than one punctuation mark
   qualifies, the cut is after the one that leaves the two halves most nearly equal.
7. Superscript width is taken as 65% of the full-size character. In the two charts measured
   in Word, predicted and measured chord positions agreed to within 0.3 pt. Word's actual
   superscript scale was not measured directly. On 2026-12-05, three charts built this way
   and measured in LibreOffice landed within 0.7 to 1.1 pt of their sources, apart from
   crowded chords.
8. Importing places each chord at the letter nearest its measured position in the source;
   a chord exactly between two letters goes to the earlier one
   (`build_songs.spaced` does this). A chord past the end of the words keeps its distance
   from the last letter, in whole spaces.
9. Crowded chords inside one word, as in `Is[Em]ra[F#m]el`, get spaced hyphens in chord
   sheets where the chords would otherwise move more than 0.8 pt, and never in lyrics sheets
   (decision D24).
10. **Packed lines, chord sheets only** (rules document 2.9, user rule of 2026-12-05). Charts
   and combined chords files may space words unevenly to keep lines few; lyrics sheets and
   the combined lyrics file never do, since they are projected. When a chord is too wide to
   fit before the next chord's syllable on a later word, the build spreads the lyric rather
   than pushing that chord or cutting the line: it adds regular spaces after the word before
   the crowded syllable until the next chord, one space after the first, lands within 0.8 pt
   of its syllable. Two short phrases may share one line, as the lyrics sheet's lines already
   do. The song source holds plain words with single spaces; spreading happens only at
   build. The model is the Emmanuel section of the 2026-12-06 chords file, spaced by hand:
   `Fmaj7 G7` one space apart over `Emmanuel,` plus ten spaces and `Emmanuel`. The
   prototype `build_1205b.py` instead cut such lines in two, which this rule replaces.
11. **Lead-in chords, chord sheets only** (rules document 2.3, lyric line item 4, user rule
   of 2026-12-05). A chord that sounds just before a line's first word is sung starts that
   line, and the lyric is indented with regular spaces (two in the model) so the chord sits
   ahead of the first word; later chords on the line keep their syllables. In the song source
   it is written at the start of the line, before a space: `[A7/C#] His name is called
   Emmanuel`. Importing a chart line that starts with a chord over the indent writes it that
   way; a chord after the last word of a line stays where it is unless the source moves it.
   Lyrics sheets drop the chord with the rest and never indent. The model is the last line
   of Emmanuel in the 2026-12-06 chords file: `A7/C#` (in G, `E7/G#`) moved there from the
   end of `God with us, Revealed in us`.

## 6. Checking and verification

| Check | Method | Status of the method |
|---|---|---|
| File opens, page count | Render to PDF, count pages | Works |
| Chord positions vs. source | Render both, read character positions from the PDF, compare | Works (`verify_pdf.py`); 0.01 pt resolution |
| Follows the rules | Read runs, compare each to the profile | Not built; the rules document's section 6 lists the tests. `check` picks its rule set by the kind of sheet, taken from the file name: section 6's "exactly one paragraph" and "no column or page breaks" hold for a single chart or lyrics sheet, but not for a chart that changes key (one column break, rules 2.4 item 1b) or a combined file (many paragraphs, rules 3A item 2) |
| Column fitting | Page images, looked at | Manual today. `fit` should not try to predict line heights; it should render, read where each song's title landed from the PDF, move a break, and repeat until every song starts where planned |
| Round trip | Import a chart, build it again, compare chord positions of the two rendered files | Not built. Needs `check` to handle more than `verify_pdf.py` does (section 4.2): any body size, real column edges, one page at a time |
| Valid ChordPro | Our `chordpro` module reads every file it writes, and writes only directives and chord names that the ChordPro program accepted in strict mode in probes P2, P3 and P7. The program itself is not run (decision D22) | Not built. The probes were one-time; their results are in section 10.1 |
| Unit tests | Lorem Ipsum sources as fixtures; expected run lists stored as text | Not built |

Renderers, from this session's experience:

- **LibreOffice** (headless) is reliable and scriptable. It ignored a column break placed in
  the middle of a paragraph, but honors one at the start of a paragraph. On 2026-12-05 it
  honored four paragraph-start column breaks in a three-page combined chords file, and
  each song started at the top of its column.
- **Word** through automation rendered accurately but hung three times and had to be stopped,
  which can leave a recovery prompt. It must run with a time limit, in its own process.
- **OnlyOffice** is what the user edits in. Its command-line converter failed without extra
  font setup; not yet usable for checks.

## 7. Rules that protect the user

### 7.1 Song words and Scripture

- No script, test, fixture or skill contains song words or Bible translation text. Fixtures
  use Lorem Ipsum.
- Words move only from one of the user's files to another, by code, at run time.
- The tool prints structure, never text, when it shows what it read (first two words of a line
  at most).
- Copyright details (CCLI number, year, owner, authors) are supplied by the user and stored in
  the song source.

### 7.2 Files

- Never overwrite or edit a file in the song or service folders without the `--overwrite`
  flag. The one exception is `sheets meta`, whose whole job is to edit the song source; it
  makes the same backup first.
- When that flag is given, first copy the original into a `_backups` folder inside the same
  folder, as `<name> 2026-12-05.docx`; a second backup on the same day adds the time. A
  folder inside a song folder is never looked into (section 4.3), so a backup is never
  mistaken for a chart.
- A `.~lock.*#` file means the document is open; stop, and say which file, the lock's date,
  and that a lock left by a crash is cleared by deleting that lock file. Two such leftovers
  are in the song folders today. The tool never deletes one itself.
- New files follow the existing names in that folder (`- #`, `- G`, `- D,E`,
  `(large print)`, `(no bridge)`).
- Song sources are user files under every rule above. The catalog conversion writes only
  where no `.cho` exists.

## 8. Things that went wrong, so the build avoids them

| Problem | Cause | What the toolkit does instead |
|---|---|---|
| Word automation hung | Hidden instance waiting on something unseen | LibreOffice by default; Word only with a time limit |
| A column break was ignored in a check render | LibreOffice, break mid-paragraph | Start a new paragraph at every column break |
| Backslashes lost in generated scripts | Shell here-documents | No generated scripts; real modules and tests |
| Escapes turned into real characters | Format-on-save hook | Tests cover the characters that matter (flat sign, apostrophes) |
| Paths failed between shells | Mixed path styles | One entry point; paths handled by the library |
| "Line breaks set line height" was wrong | Assumed, not measured | Measured facts recorded in the rules document, with the test that proved them |
| An existing file blocked a name | `C alt. 2.docx` already there | `build` reports the clash, says how the existing file differs from the new build, and proposes a name |
| The catalog would have imported the wrong chart | The newest chart in a folder is often a large print, capo or "chorus only" variant (review of 2026-12-05) | Only plain charts are imported; variants are listed (section 4.5) |
| Two songs would have been taken for one | Folder names end in parentheses (`Forever (Johnson)`) | Songs are matched by exact folder name; arrangements are marked inside the file (section 4.1) |
| Lyrics typed into scripts | Fastest way at the time | Song source files; rule 7.1 |
| A sharp bass came out as a flat (`A7/C#` as `A7/Db`) | One preferred spelling per pitch (`songkit.DEGREES`) | Keep the written spelling (section 4.1) |
| A chart was taken to be 11 pt when it was 12 pt | Text with no size of its own was assumed 11 pt (`build_nbtb.source_lines`, and a check on 2026-12-05) | `docx_io` reads the default from `styles.xml` |
| A chord-position check showed a 295 pt shift that wasn't there | `verify_pdf.py` paired a chord line at a column's bottom with the next column's top line | `check` pairs lines within one column and page only |
| Old shortcuts point at a Google Drive path that no longer exists | Song folders moved out of an old Google Drive folder, which no longer exists (2019 service shortcuts) | Shortcuts are made fresh for each service; never copied from an old one |

## 9. Decisions

All 28 are decided (approved by the user on 2026-12-05). Each keeps its table of options and
what each one leads to, as the record of what was chosen and why.

### D1. What is the master copy of a song? (decided 2026-12-05: A, as a ChordPro file)

The song source is a standard ChordPro file (section 4.1). When `build` finds a chart of
the same name already there, it says how that chart differs from the one it was about to
write (section 4.3, decision D25), so a hand edit can be copied into the source. (A build never overwrites the edited chart, but the new chart it writes
would leave the edit out.) Re-importing over an existing source (option C) stays out unless
lost hand edits turn out to be a real problem.

| Option | Leads to |
|---|---|
| **A. Song source text file (chosen)** | Every sheet regenerates the same way. Hand edits to a .docx are lost on the next build unless also made in the source. Needs an import step for each existing song the first time. |
| B. The numbers chart .docx stays the master | No new file type and hand edits keep working. Every build re-reads positions from spaces, so errors compound, and cues or line cuts for large print have nowhere to live. |
| C. Both: source file, with "re-import from the .docx" when the .docx is newer | Most forgiving. More code, and a real risk of the two disagreeing. |

### D2. Where does the code live? (decided 2026-12-05: A)

| Option | Leads to |
|---|---|
| **A. New git repository `C:\dev\song-sheets` (chosen)** | Tests, history and the commit gate apply. Skills in `~/.claude/skills` call it by path. |
| B. Inside `~/.claude` | One place for skills and code, but mixes a real program into the config repository. |
| C. Inside the Songs folder | Travels with the charts, but that folder is not under version control and syncs elsewhere. |

### D3. How are .docx files written? (decided 2026-12-05: A)

| Option | Leads to |
|---|---|
| **A. Own minimal writer over the standard library (chosen)** | What the prototypes do. Full control of runs and breaks, no dependencies, about 150 lines to maintain. |
| B. `python-docx` | Less code for reading. It hides run boundaries, which this format depends on. |
| C. `docx` for Node | Another language in the project for no gain. |

### D4. Which program checks the output? (decided 2026-12-05: A)

| Option | Leads to |
|---|---|
| **A. LibreOffice, with Word as an optional second opinion (chosen)** | Reliable today. Small differences from OnlyOffice in line breaks stay unmeasured. |
| B. Make OnlyOffice's converter work | Checks match what the user sees. Unknown effort; it failed once. |
| C. Word only | Most faithful to the original files, but it hung three times. |

### D5. How are songs pushed to the top of a column? (decided 2026-12-05: A)

| Option | Leads to |
|---|---|
| **A. Column breaks (chosen)** | Holds in every program. Differs from the blank-line edits made by hand on 2026-11-21; a later hand edit above a break does not disturb it. |
| B. Blank lines, as edited by hand | Matches current habit and is easy to nudge. Breaks when anything above changes or another program measures a line differently. |
| C. Column breaks for songs, blank lines only for lining up two key columns | Each tool where it is strongest. Two mechanisms to explain. |

### D6. Are flats superscript like sharps? (decided 2026-12-05: A)

Confirmed by the user from a side-by-side example sheet.

| Option | Leads to |
|---|---|
| **A. Yes, both (current rule; chosen)** | Consistent. Only 5 of 32 existing charts with flats do this. |
| B. Sharps only | Matches most existing charts; `Bb` and `F#` look different in size. |

### D7. What is the lyrics sheet called? (decided 2026-12-05: B)

"PPT" was a habit from an earlier church, not part of the generic format. New slide sheets are
`<Song> - lyrics.docx`; new congregation sheets are `<Song> - lyrics (congregation sheet).docx`.
Existing files keep their names, so `build` must still check for an old congregation sheet
already called `- lyrics.docx` before writing.

| Option | Leads to |
|---|---|
| A. `<Song> - PPT lyrics.docx` | Matches 146 existing files. |
| **B. `<Song> - lyrics.docx` (chosen)** | Matches "drop the PPT". Collides with the 8 older congregation sheets of the same name. |
| C. `<Song> - slides lyrics.docx` | No collision, new name to learn. |

The 146 and 8 are from the 2026-11-21 survey. A recount on 2026-12-05 found 107 files ending
`PPT lyrics.docx`, 197 with "ppt lyrics" in any case or file type, and 32 named
`- lyrics.docx` (new slide sheets included). The decision does not depend on the numbers.

### D8. What does "reformat a chart" do to the original? (decided 2026-12-05: A)

| Option | Leads to |
|---|---|
| **A. Write a new file beside it; keep the original (chosen)** | Safe. Folders gain a file per reformat until the old one is removed by hand. |
| B. Replace in place after a dated backup | Tidy folders. One wrong run changes a file the band may be using. |
| C. Replace in place, no backup | What was done once this session on request, with the only backup in a temporary folder. Not recommended as a default. |

### D9. Minimum gap between crowded chords (decided 2026-12-05: A, with one space allowed in tight lines)

Two spaces is the normal minimum. The user's existing sheets also have chords one space
apart, or one space plus a smaller-font space, and that is allowed in a very tight line. The
order of fixes is the user's (section 5, rule 3): spread the lyric between words first, if
the line has room, because more space between words is better than a hyphenated word; then
shrink the gap; hyphens inside a word last. The gap is never less than one whole space. The
rules document's 2.3 item 5 and 2.9 say the same.

| Option | Leads to |
|---|---|
| **A. Two spaces; in a crowded spot, spread between words if the line has room, else shrink to one space plus a fine space, then one space (chosen)** | Chords stay over their syllables in tight lines, as on the existing sheets. `A D` one space apart can read as one chord at a glance. |
| B. One space when crowded | Closer to the syllable, by about 3 pt. `A D` can read as one chord at a glance. |
| C. One space, plus a fine space | Closest. Hardest to edit by hand afterwards. |

### D10. When the road map, tempo or copyright details are missing (decided 2026-12-05: C, and tell the user)

Nothing is printed in place of a missing detail. The build's output names each thing it
left out, and the skill that ran the build tells the user in chat, every time, so a missing
CCLI line is not forgotten.

| Option | Leads to |
|---|---|
| A. Build with a visible placeholder and list it in the report | Nothing blocks. Placeholders can reach print if the report is not read. |
| B. Refuse to build until supplied | Nothing incomplete is ever printed. Slower when details are simply unknown. |
| **C. Leave the line out, and say so to the user in chat (chosen)** | Clean page. The reminder is in the chat, not on the sheet. |

### D11. Where large print line cuts come from (decided 2026-12-05: A)

The 2026-12-05 review changed the recommendation from B to A. The one large print build so
far used five column-start breaks and no hand-chosen line cuts, so there is no case yet
that needs B, and naming a line by its first words breaks when those words are edited.
B can be added when a real line cuts badly.

| Option | Leads to |
|---|---|
| **A. Always automatic; a bad cut is fixed by hand in the large print file (chosen)** | No work and nothing new in the song source. A hand fix is not remembered at the next build, though `build` reports that the existing file differs. |
| B. Automatic, overridden by an `{x_lp_break}` in the source | Good defaults, fixable once and remembered. One more directive, and it must fail loudly when its words no longer match a line. |
| C. Always by hand | Best phrasing. Every wide line needs a decision before the first large print build. |

### D12. Layout of a song that changes key (decided 2026-12-05: A)

| Option | Leads to |
|---|---|
| **A. Old key in column one, new key in column two, sections lined up, when it fits one page (chosen)** | What was liked this session. Leaves white space under the shorter column. |
| B. Straight down the page with a `modulate` cue | Most compact. The key change is easier to miss. |

In a combined file the song always runs straight down, as was done on 2026-11-21.

A song that changes key does not always repeat the whole song in the new key. The song
source holds, after `{key: A}`, only the sections that are played in the new key, written
as they are played; nothing is repeated automatically. Column two then holds just those
sections. With only one or two sections in the new key, the second column is short, and
"lined up" means only that its first label sits level with column one's first label.

### D13. How many skills? (decided 2026-12-05: A)

`chart-format` is used to make a chart comply with the format, so it writes a corrected
chart; checking without fixing is a lesser use, mostly for agents (section 4.6).

| Option | Leads to |
|---|---|
| **A. Three: charts, service files, format (chosen)** | Each stays short and triggers on distinct requests. |
| B. One skill for everything | One thing to maintain; longer, and loaded even for small requests. |
| C. Commands only, no skills | Least to write. Claude re-derives the checking steps each session. |

### D14. Existing charts (decided 2026-12-05: every song folder, all years)

Every song folder gets a song source through the catalog conversion (section 4.5), not only
charts from 2019 on, and not only when a song is next needed.

| Option | Leads to |
|---|---|
| A. Import a song the first time it is needed | No up-front work; the catalog converts as it is used. |
| B. Batch-import all charts from 2019 on | Everything is ready. About 270 charts to import and spot-check, many with quirks. |
| C. Never import; new songs only | Old songs keep the manual workflow. |
| **D. Batch-import every song folder that has something importable (chosen)** | 213 folders by the first survey: 160 import from Word charts or lyrics sheets, 8 from converted `.doc` copies, 25 from text files where there is one, 19 have nothing usable, and 1 already has a source. The round-trip report is the spot-check. |

Two changes decided 2026-12-05. No placeholder ("stub") files: a folder with nothing to
import has no `.cho` and is listed in the report. And the real run comes late in the build
order (section 11, step 9), after the dry run and a few weeks of per-song imports.

### D15. The 0.2 in vs 0.3 in bottom margin, and other house-format values (decided 2026-12-05: A)

| Option | Leads to |
|---|---|
| **A. The rules document is final; builds always use it (chosen)** | Consistent output. Rebuilt charts can differ slightly from their old versions. |
| B. Keep each song's existing values when rebuilding | No visible change per song. Inconsistency stays forever. |

### D16. Combined file names (decided 2026-12-05: A)

| Option | Leads to |
|---|---|
| **A. Keep `m-d-yy chords.docx` (chosen)** | Matches every existing service folder. Does not sort by date. |
| B. `yyyy-mm-dd chords.docx` | Sorts correctly and matches the folder name. Differs from the older folders. |

### D17. What happens to the prototype scripts (decided 2026-12-05: A)

| Option | Leads to |
|---|---|
| **A. Keep as reference until the library replaces them, then delete (chosen)** | Working logic stays available. Two files hold typed song words and Scripture and must stay out of git. |
| B. Delete now | Nothing with song words lingers. The working logic must be rewritten from this spec alone. |

### D18. How a reading's text is found in the notes file (decided 2026-12-05: A)

| Option | Leads to |
|---|---|
| **A. Claude picks the paragraphs each week and records their numbers, with a hash of their text, in the service description (chosen)** | Works with notes written any way. Not fully automatic: each service needs that step. If the notes file is edited, the hash no longer matches and `service` stops until the step is re-done, so the wrong passage is never used. |
| B. A marker convention in the notes file (for example a line starting `Reading:` before each one) | Fully automatic and repeatable. Requires writing notes to the convention every week. |
| C. Readings go in their own small file per service | Cleanest input. One more file to keep, and the text is typed or pasted twice. |

### D19. Python version and project setup (decided 2026-12-05: A)

| Option | Leads to |
|---|---|
| **A. Follow `development-methodology.md` as written: Python 3.12, `uv`, `src/` layout, ruff, mypy strict, pytest, pre-commit, `gate.json` (chosen)** | Same gates as the other projects. Needs 3.12 installed through `uv`; this machine's default Python is 3.14. |
| B. Same toolchain on Python 3.14 | No extra install. Departs from the methodology's pinned version. |
| C. Plain scripts, no gates | Fastest start. Repeats this session's problems. |

### D20. Reference key for a song imported from a numbers chart (decided 2026-12-05: A)

A numbers chart has no key, but a song source holds letters.

| Option | Leads to |
|---|---|
| **A. The key of the folder's plain keyed chart (the most recently saved if several), else C (chosen)** | Opening the source in another app shows a key the band has used. Every numbers chart rebuilds the same, since numbers are relative. Variant charts are not used: a name like `Eb (C capo 3)` does not say which of its two keys the chords are written in. |
| B. Always C | Simple and predictable. Other apps show most songs in a key nobody plays. |
| C. Store numbers in the source; ChordPro's Nashville mode | No reference key needed. The ChordPro program then turns transposing off for that song, and most other apps cannot show it in letters. |

### D21. Song sources that already exist (decided 2026-12-05: A)

`In Christ Alone/In Christ Alone.cho` (2021) has the words but no chords, and an identical
`In Christ Alone - Copy.cho` sits beside it.

| Option | Leads to |
|---|---|
| **A. Leave both; the catalog conversion lists them; chords are added by hand or by importing the numbers chart to a new name for a person to merge (chosen)** | Nothing the user wrote is touched. One song needs a manual step. |
| B. Merge the numbers chart's chords into the existing file | Done in one pass. The tool edits a user file, which section 7.2 forbids without a flag. |

### D22. The ChordPro program (decided 2026-12-05: C, not used)

Its two uses, a PDF in its own layout and a second check of the song sources, add next to
nothing to the weekly job: every printed sheet is a Word file. The probes of section 10.1
already settled that our files are valid. A PDF command can be added the first time one is
wanted.

| Option | Leads to |
|---|---|
| A. Optional: used for `sheets pdf` and the strict-mode check; everything else works without it | No hard new install. Two features report it missing. |
| B. Required | Strict-mode checks run on every build. One more program to keep current. |
| **C. Not used (chosen)** | No install to maintain. No PDF in the program's layout, and song sources are checked only by our own reader. |

The notes below record how it was installed for the probes.

It installs from the Windows installer on the project's GitHub releases page, into
`C:\Program Files\ChordPro.ORG\ChordPro\`. Version 6.101.0 was installed that way on
2026-12-05 (silent install, `/VERYSILENT`, elevated). An elevated install into Program Files
works from the Claude desktop app's shell; only per-user installs under AppData are redirected
into the app's private copy of Windows. winget's `Vromans.ChordPro` is older (6.70).

### D23. Song sources: one file per song, or per arrangement (decided 2026-12-05: A)

| Option | Leads to |
|---|---|
| **A. One per arrangement: `<folder name>.cho`, plus a second file holding `{x_arrangement: blues}` for a different arrangement; key, size and dropped sections are build options (chosen)** | Few files, and the file name is never parsed, so a folder such as `Forever (Johnson)` cannot be taken for an arrangement of `Forever`. |
| B. One per song; arrangements as sections inside one file | One file to find. ChordPro has no standard way to mark alternatives, so other apps would print them all. |
| C. One per arrangement, marked in the file name: `<Song Title> (blues).cho` | Visible in the folder without opening the file. Collides with the 13 song folders whose names end in parentheses and with variant notes in chart names (first written this way; changed by the 2026-12-05 review). |

### D24. Crowded chords inside one word (decided 2026-12-05: A, chord sheets only)

Old charts spread such words with spaced hyphens: `Is - ra - el`. Today's builder pushes the
chords right instead; on 2026-12-05 that moved three chords in "O Come O Come Emmanuel" about
5 pt off their syllables. Between words, chord sheets spread the lyric (section 5, rule 10).

The user chose A, with one condition: the hyphens never reach a lyrics sheet (slide or
congregation) or the combined lyrics file, which always print the whole word. Hyphens are
worked out per sheet, at build, from that sheet's chord widths, so a numbers chart may need
fewer than the letter chart of the same song.

| Option | Leads to |
|---|---|
| **A. The build adds spaced hyphens where chords inside a word would otherwise move more than 0.8 pt, as the old charts did (chosen; chord sheets only)** | Chords stay over their syllables. The word looks broken on the chart, as it always has. |
| B. Push chords right and report it | Words stay whole. Chords drift off their syllables by up to a chord's width. |
| C. Keep the hyphens in the song source | Old charts round-trip exactly. Other apps print the hyphens, and the lyrics sheet must strip them. |

### D25. How a hand-edited chart is recognized (decided 2026-12-05: A)

Added by the 2026-12-05 review. Comparing file times cannot work, because every build makes
the chart newer than its source. A hash stored in each built file was tried on paper and
dropped: fixing a copyright line would renew it over an earlier hand edit, footers and
margins fell outside it, none of the existing charts would have one, and it depended on
what OnlyOffice does to a hidden property on save, which was never tested.

| Option | Leads to |
|---|---|
| **A. Compare at build: when the file `build` would write already exists, say how the two differ (chosen)** | Nothing stored anywhere, and it works on charts made before the toolkit. A hand edit is noticed when that song is next built, not before; there is no one command that lists every edited chart. |
| B. A hash stored inside each built file, and a `stale` command that lists files whose content no longer matches | One command lists every edited chart. The holes above. |
| C. File times only | Simplest. Lists every folder after every build, so the list is noise. |

### D26. Folders inside a song folder (decided 2026-12-05: B)

22 song folders hold a subfolder: `__MACOSX`, `thumbnail`, `sample charts`,
`free online resources`, and several mashups (`mashup- All Hail + Great Are You Lord`).

| Option | Leads to |
|---|---|
| A. Not song folders; never looked inside; listed in the catalog report | Predictable lookup. A mashup's charts get no song source until a person moves the mashup to its own song folder. |
| **B. A subfolder whose name starts with `mashup` is a song folder of its own; other subfolders are not (chosen)** | Mashups get sources and can be built and put in a service. Song lookup has one more level. The rule rests on the naming habit of the four mashup folders there today; one named differently is passed over, and the catalog report shows it. |

### D27. Naming a section whose label repeats (decided 2026-12-05: A)

| Option | Leads to |
|---|---|
| **A. A count on the later ones: `Chorus#2`; a bare name is the first; a name that matches nothing is an error (chosen)** | Every section can be named exactly. `--skip Chorus` on a key-change chart drops only the first chorus, which may surprise. The count is by position, so it shifts if an earlier chorus is added or removed; `build` prints what it dropped. Labels repeat in only 15 of 652 existing files. |
| B. A bare name means every section with that label | `--skip Chorus` drops them all, which is what "no chorus" usually means. No way to drop one of two. |
| C. Labels must be unique in a source; the importer renames a repeat to `Chorus (A)` | Nothing new to learn in the commands. The printed label changes from what the rules document says. |

### D28. Chords in a run after the last word: one space apart, or two (decided 2026-12-05: A)

The rules document (2.3 item 5) put a chord after the last word two spaces after the chord
before it. The builds of 2026-11-21 and 2026-12-05 kept runs typed one space apart together
(`A E | D`), as on a chord-only line, and section 5 rule 3 follows them. The rules
document's item 5 was changed to match on 2026-12-05.

| Option | Leads to |
|---|---|
| **A. One space inside such a run; change the rules document's 2.3 item 5 to say so (chosen)** | Matches what was built and liked. A rules document edit (section 13). |
| B. Two spaces, as the rules document says now | No rules change. Runs after the last word get wider and more lines need splitting in large print. |

## 10. Project setup and dependencies

- Toolchain per `~/.claude/development-methodology.md` (decision D19), including its unit
  test style. The pure parts (`metrics`, `chords`, `placement`, `profile`) import only the
  standard library, enforced by a test.
- Windows only as designed: font widths are read from `C:\Windows\Fonts\arial*.ttf`, and
  shortcuts are `.lnk` files.
- External programs, reported clearly when missing. LibreOffice (rendering, and converting
  `.doc` copies in the catalog conversion) and Ghostscript (page images and character
  positions) are hard requirements of the commands that use them. The ChordPro program is
  not used (decision D22).
- The flat sign in numbers charts uses Segoe UI Symbol, which Arial does not cover.
- The skills live in `~/.claude/skills/`, are written and tested with the
  `superpowers:writing-skills` skill, and are committed in the `~/.claude` repository.

### 10.1 Probes of the ChordPro program (run 2026-12-05)

The design rests on how the ChordPro program behaves, so these ran before planning, on Lorem
Ipsum files in a scratch folder, with ChordPro 6.101.0. Results are below the table; the
sections they changed cite them.

| # | Probe | The design depends on it because |
|---|---|---|
| P1 | Install; `chordpro --version` | Every other probe |
| P2 | A file with `{meta: ccli 0000000}`, `{x_roadmap: ...}`, `{x_slides: ...}`, `{x_lp_break: ...}` in strict mode: warnings or not | Section 4.1 assumes the `x_` lines pass silently and that `{meta: name value}` is the right syntax; neither was confirmed (the docs say no `{ccli}` directive exists) |
| P3 | Chords `A7/C#`, `Dsus4`, `Asus`, `Bbmaj7`, `F#m7`, `C7/E`, `Em7b5`, `Cadd9` in strict mode | Whether strict mode accepts the catalog's chord names; the docs give a built-in list without naming these |
| P4 | `--transcode=nashville` on `{key: D}` with a `Bm` tonic, and on `{key: Bm}` | Section 4.1's minor-mode rule |
| P5 | `--a2crd` on a chords-over-words file shaped like the Emmanuel one (short fragments, a chord past the end of a line, `A7/C#`) | Whether the program's import is good enough to use, or `importers` keeps its own (`songkit.mono`) |
| P6 | Open a written `.cho` in the program and write it back as ChordPro (`-o out.cho`) | Whether the program keeps annotations, comments and `x_` lines, which matters if the user edits sources in its editor |
| P7 | A file with `{key: G}`, then `{key: A}` before its chorus, and `{x_status: stub}`, in strict mode and with `--transcode=nashville` | Section 4.1 writes a key change as a second `{key}` |

Results:

- **P1.** Installed from `ChordPro-Installer-6-101-0-1-msw-x64.exe` (GitHub release R6.101.0,
  unsigned, Inno Setup). `chordpro --version` prints `This is ChordPro core 6.101.0`.
- **P2.** Strict mode is **not** the default; it needs `--strict`. Without it, nothing in the
  file warns. With it, every `x_` directive passes silently, but `{meta: ccli 0000000}` warns
  `Unknown metadata item: ccli`, and `%{ccli}` prints empty in a PDF. With the config line
  `metadata.keys : [ append ccli ]`, both `{meta: ccli N}` and `{ccli: N}` pass strict mode
  and `%{ccli}` prints the number. Section 4.1 keeps `{meta: ccli N}`, which other apps that
  don't know `ccli` can still skip, and adds the config file. Strict mode also warns
  `Song is missing {key} directive`, which our sources never lack.
- **P3.** Accepted in both modes: `A7/C#`, `Dsus4`, `Dsus`, `Asus`, `Gsus`, `Bbmaj7`, `F#m7`,
  `C7/E`, `Em7b5`, `Bm7b5`, `Cadd9`, `Cmaj9`, `A2`, `Bbsus2`, `Esus4`, `E7sus4`, `Cdim`,
  `Caug`, `C+`, `Fm6`, `N.C.` and slash chords. Rejected in both modes, as `Unknown chord`:
  `C°`. Unknown chords warn even without `--strict`.
- **P4.** With `{key: D}`, `Bm` is `6m`, `A7/C#` is 5 with a 7 over bass 7, `Bb` is `b6`, and
  `F` is `#2` (the house charts write `b3`). With `{key: Bm}`, the same `Bm` is `1m`. With
  `{key: C}`, `A7/C#` is 6 with a 7 over bass `#1`, and `Db` is `b2`. `--transpose=2` on `{key: C}` turns `A7/C#` into
  `B7/D#` and `Db` into `D#`; `--transpose=-2` turns `Ab` into `Gb`. The text backend also
  prints Perl `Use of uninitialized value $fsiz` warnings in Nashville mode, so `check` must
  not treat stderr from `--transcode` runs as failures.
- **P5.** `--a2crd` on an Emmanuel-shaped file: chords land by character column, which is
  right only for monospaced text; `Key: C` stays a lyric line; the title keeps `by <author>`;
  a chord past the end of a line is attached to the line's last letter (`Consect et a[C]d[A7/C#]`).
  Not used (section 4.2).
- **P6.** `--generate=ChordPro` keeps `x_` directives, `{comment_italic}`, annotations
  (`[*cresc.]`, `[*} last time x3]`) and chords exactly. It rewrites
  `{start_of_verse: Verse 1}` as `{start_of_verse label="Verse 1"}`, moves `{tempo}` above
  `{meta}`, and appends a block of `#{chord: ...}` diagram comments. A second pass appends a
  second block, so repeated write-backs grow the file. Consequences: our `chordpro` reader
  accepts both label forms and ignores `#` comment lines, and no command writes a source back
  through the program. Whether the program's own editor (`wxchordpro.exe`) saves the text as
  typed or rewrites it the same way was not probed; until it is, sources are edited in a text
  editor.
- **P7.** No warnings in strict mode. The text output prints the verse in G and the chorus in
  A; in Nashville mode both print as `1` and `4`, so the program numbers each section from
  the `{key}` above it. `{x_status: stub}` passes silently.

## 11. Build order

The weekly job comes first; the one-time conversion of the whole catalog comes after the
importer has been used on real songs for a few weeks (decided 2026-12-05).

1. `metrics`, `chords`, `chordpro`, `placement`, `profile`, `docx_io`, with unit tests on
   Lorem Ipsum.
2. `compose` for charts and lyrics sheets from a song source; `sheets build`, with its
   report when a file already exists; `sheets check --against`.
3. `importers`; `sheets import`; the round trip on the Lorem Ipsum samples.
4. `sheets catalog --dry-run` over the real folders. It writes nothing there. Its report
   shows the real folder shapes, labels and CCLI lines the importer must handle, and is
   reviewed with the user.
5. The combined chords file and `sheets service`, importing each song the first time a
   service needs it.
6. `fit`: column fitting by render-and-adjust.
7. Large print: scaling and splitting wide lines.
8. The three skills; move the standing rules into them.
9. The real `sheets catalog` run, after a few weeks of services have exercised the
   importer; review its report with the user.
10. Rule checker against the rules document.

Each step from 2 on ends with the Lorem Ipsum samples regenerated and compared with the ones
in the Template folder. Step 1 has no renderer yet; it ends with its unit tests passing.

Done means, for the whole toolkit (details in section 12.4):

1. The four Lorem Ipsum samples (numbers chart, keyed chart, slide lyrics sheet, congregation
   lyrics sheet) rebuild from source files.
2. One real song imported from its numbers chart rebuilds in two keys.
3. The 2026-11-22 service rebuilds from a service description into its three combined files,
   and the 2026-12-06 service into its combined chords file.
4. Every song folder has a song source or is listed in the catalog report with the reason
   it has none, and the report shows each imported chart's round trip.
5. The repository holds no song words or Scripture text.

## 12. Test cases

Sections 12.1 to 12.3 are unit tests on the pure modules, written in the methodology's
`When ..., <function> should ...` form, with Lorem Ipsum text only. Section 12.4 holds the
end-to-end checks. Expected numbers below were worked out from Arial's metrics: a space is
0.278 of the type size, so 3.336 pt at 12 pt.

### 12.1 Chord spelling (`chords`)

| Input | Expected |
|---|---|
| `C#m` read in E | `6m` |
| `A/C#` read in D | `5/7` |
| `A#` read in D | `#5` (the written spelling decides; a prototype gave flat 6) |
| `Bb` read in D | flat 6 |
| `A7/C#` read in C | `6` + superscript `7`, `/`, superscript `#` + `1`; written back in C as `A7/C#`, never `A7/Db` |
| `Bm` read with reference key D (a song in B minor) | `6m` |
| `Em7b5`, `Bdim`, `Caug`, `F6` read in C | `3` with quality `m7b5`; `7` with `dim`; `1` with `aug`; `4` with a superscript `6`. Each written back in C gives the chord it came from; none rejected |
| `Dsus` read in F | `6` + small `sus` |
| `Am7` read in F | `3m` + superscript `7` |
| `C#M` read in E (typo for minor in one source) | rejected with a message naming the chord, not silently read as minor |
| `1/3` written in A | `A/C` + superscript `#` |
| `2/#4` written in G | `A/C` + superscript `#` |
| `6` + superscript `7` written in A | `F` + superscript `#7` |
| flat 7 + `add9` written in C | `B` + superscript `b`, small `add`, superscript `9` |
| `2m` + superscript `7` written in G | `Am` + superscript `7`; the 7 stays a 7 |
| any supported chord, letters to numbers and back in the same key | unchanged (property test over all 12 roots, the qualities in the rules document, and all 12 major keys, with F# and Gb both accepted) |
| `5` written in Bb, and in Eb | `F`; `B` + superscript `b`. Keys the prototype lacked |
| a key name that is not a key (`H`) | rejected with a message, not a wrong spelling |

The "7 stays a 7" case is a regression test: a prototype transposed the digit inside a
superscript and produced `F#` for it.

### 12.2 Placement (`placement`)

All at 12 pt.

| Case | Expected |
|---|---|
| First chord at position 0 | no spaces before it |
| The four "gap wanted" rows below | each is the first chord on its line, with the gap measured from the start of the line, so the two-space minimum between chords does not apply |
| Gap wanted 10.0 pt | 3 whole spaces (10.01 pt); no fine space |
| Gap wanted 5.0 pt | 1 whole space + one 6 pt space (5.00 pt). Whole spaces alone would be 1.66 pt off |
| Gap wanted 4.0 pt | 1 whole space (3.34 pt); 0.66 pt off is inside the 0.8 pt allowance, so no fine space |
| Second chord, on the next word, wanted 5.0 pt after the first ends (two spaces would land 1.67 pt past), on a line with room in the column | the lyric is spread between the two words (rule 10) until the chord is within 0.8 pt; no fine space, no hyphens; not reported |
| The same, on a line already as wide as the column | no spreading; the gap shrinks to 1 whole space + one 6 pt space (5.00 pt); not reported |
| Second chord, inside the same word as the first, wanted 5.0 pt after it ends | 1 whole space + one 6 pt space (5.00 pt); the word is not hyphenated |
| Second chord, inside the same word, wanted 3.5 pt after the first ends | 1 whole space (3.34 pt); the word is not hyphenated; not reported |
| Second chord wanted 2 pt after the first ends, or left of where it ends, inside the same word, on a line with room | one space is still more than 0.8 pt past, so the word is spread with spaced hyphens until the chord is within 0.8 pt (decision D24); never less than one whole space between the chords |
| The same, on a line already as wide as the column | one whole space between the chords; the chord is reported with how far it sits from its syllable |
| Chart: `Fmaj7` on `Emmanuel,` and `G7` on the next word, `Emmanuel` (Lorem Ipsum equivalent) | the lyric gets regular spaces after the comma; `G7` one space after `Fmaj7` and within 0.8 pt of its syllable; one lyric line, not two; nothing reported (section 5, rule 10) |
| The same song built as a lyrics sheet | single spaces between words; no spreading |
| Chart: a lead-in chord `[A7/C#] Lorem ipsum` (section 5, rule 11) | the chord at the left edge; the lyric indented by regular spaces so its first letter is after the chord's start; every later chord within 0.8 pt of its syllable |
| The same line in a lyrics sheet | `Lorem ipsum` at the left edge, no indent |
| Old chart whose line starts with a chord over two spaces of indent | song source holds `[A7/C#] Lorem ipsum`; built again, the chart matches within 0.8 pt |
| Chord past the end of the words by 3 fixed-width columns | placed 3 spaces after the width of the words |
| Chords typed one space apart past the end of the words | kept together as a run, one space apart |
| Any uncrowded layout (property test) | every chord within 0.8 pt of its wanted position; positions strictly increase; no two chords closer than 1 whole space; closer than 2 spaces only in a tight spot, a packed line, a run past the words or a chord-only line |
| Two chords inside one word that would move more than 0.8 pt even one space apart (decision D24, option A) | spaced hyphens added to the word on the chart; each chord within 0.8 pt of its syllable; the song source is unchanged |
| The same song built as a slide lyrics sheet, a congregation lyrics sheet, and in a combined lyrics file | the word printed whole (`Lorem` for `Lo[..]rem`), no hyphens and no extra spaces, in all three |
| The same song as a numbers chart and as a letter chart | hyphens decided separately for each from its own chord widths; a word may be hyphenated in one and whole in the other |
| Gap wanted 5.5 pt | 1 whole space + one 8 pt space (5.56 pt). The closest whole count, 2, overshoots by 1.17 pt, so adding to it cannot work |
| The same layout with every size multiplied by 14/12 | every position multiplied by 14/12, to within 0.1 pt plus 0.07 pt for each fine space before the chord; a 2 pt fine space becomes 2.5 pt |
| A superscript `7` at 12 pt | 4.34 pt wide (0.556 of the size, times 65%), to within 0.01 pt |
| First chord, gap wanted 4.136 pt (one space is exactly 0.8 pt off) | 1 whole space; no fine space, because the rule is "more than 0.8 pt" |
| First chord, gap wanted 4.14 pt (one space is 0.804 pt off) | 1 whole space + one 2 pt space (3.89 pt, 0.25 pt off) |
| A gap exactly midway between two whole-space counts, and the same input run twice | the smaller count is the starting point both times; the layout is identical on both runs |
| Second chord wanted 8.0 pt after the previous chord ends | 2 whole spaces + one 4 pt space (7.78 pt); not reported as crowded |
| Two chords inside one word that would each move 0.7 pt | no hyphens added; both chords within 0.8 pt of their syllables |
| The 14/12 scaling of 4, 8 and 10 pt fine spaces | 4.5, 9.5 and 11.5 pt; each moves a chord by less than 0.05 pt |
| The fine space | bold, as section 5 rule 2 says; `check` reports a fine space that is not bold |
| A chord-only line `[A] [E] \| [D]`, as built | exactly one body-size space (3.34 pt at 12 pt) between each chord or bar and the next |
| `metrics`: a space, a `7` and a `W` at 12 pt in regular Arial | 3.336 pt, 6.672 pt and 11.328 pt; bold text is measured from the bold font file, never the regular one |

### 12.3 Importing, splitting and writing

| Case | Expected |
|---|---|
| Lyric with spaced syllable hyphens (`lo - rem ip - sum`), a chord over each syllable | hyphens and their spaces removed; each chord still over the same syllable |
| Lyric with a run of spaces typed to spread chords | collapsed to one space; chords keep their words |
| Lyric with a modifier-letter apostrophe or a straight one | written as a curly apostrophe |
| A reading heading (bold label, then regular text) followed by regular text | not treated as a chord line |
| A section label followed by a chord line | not treated as a chord/lyric pair |
| Line wider than the column, with a comma 40% of the way along | cut after the comma; second half capitalized |
| Line wider than the column, with a comma 20% of the way along | comma ignored; cut at the most balanced word gap |
| Wide line with four chords, two in each half | two chords on each new chord line, each within 0.8 pt of its syllable |
| Words fit but chords run on past the column | chords over the words stay; the rest move to a chord-only line underneath; the lyric is not cut |
| Line that cannot be cut so both halves fit | reported; left alone |
| Paragraph that starts with blank lines, ends with blank lines, or has three or more in a row | leading and trailing ones removed; a run of three or more becomes one |
| Two blank lines in a row inside a chart (road map line, then spacer) | kept |
| A requested column start in the middle of a paragraph | the paragraph is divided there and the break is the first thing in the new paragraph |
| Read a .docx, write it back unchanged | the same paragraphs, lines and runs (round trip) |
| A .docx whose body text has no size of its own and a 12 pt default in `styles.xml` | read as 12 pt |
| Size table in the rules document vs `profile` | identical, read by the test from both |
| Placement constants in the rules document (0.8 pt, two spaces, fine space sizes) vs `profile` | identical, read by the test from both |
| Lorem Ipsum song source with every row of the section 4.1 table, written then read (`chordpro`) | the same song: metadata, sections and labels, chords at the same letters, annotations, comments, `x_` directives |
| A ChordPro file with a directive the module does not know (`{x_other: 1}`, `{album: x}`) | read without error; written back unchanged |
| A ChordPro file with `[A] [E] | [D]` on its own line | one chord-only line, chords and bars one space apart |
| The Lorem Ipsum source as the ChordPro program writes it back (`{start_of_verse label="Verse 1"}`, `{tempo}` moved above `{meta}`, two blocks of `#{chord: ...}` lines) | read as the same song as the original; the `#` lines are ignored (probe P6) |
| An old chart with `C°` or `Co7` | the song source holds `Cdim`, `Cdim7` (probe P3) |
| A sheet whose CCLI line ends `CCLI License # 00000`, and one ending `CCLI License: #99999` with `profile` holding 00000 | both sources hold no license number; the second is reported as a different license |
| House numbers chart imported (Lorem Ipsum sample `- #`) with reference key G | letters in G at the letters the numbers sat over; label cues become `{comment_italic}`; chord-line cues become annotations |
| Old chart with `Is - ra - el` | song source holds `Is[..]ra[..]el` with no hyphens; each chord on the same syllable |
| Old lyrics sheet with `lo - rem` copied from a chart | song source holds `lorem`; reported as a joined word, as for charts |
| CCLI line `© 0000 Lorem Music - Ipsum Publishing` | kept exactly, ` - ` included; nothing reported as joined |
| Chords-over-words text in short fragments, with `--words` from a lyrics sheet of longer lines (the Emmanuel shape) | each chord on the letter it was typed over; a chord typed past a fragment's end lands on the next fragment's first letter, or after the last word if the fragment ends the line |
| Chords-over-words text whose words do not match the lyrics sheet | rejected, naming the first line that differs |
| Lyrics sheet imported with no chords (blocks: verse, bold chorus, verse, `(Chorus x2)`) | each plain block becomes its own verse-kind section, numbered in order, and is reported as a guess; the bold block is `{start_of_chorus}`; the order and repeats become `{x_roadmap: V1-C-V2-CC}` |
| Road map `I-V1-C-V2-CC-B-C`, built as a slide lyrics sheet | Verse 1's words, the chorus's words, Verse 2's words, `(Chorus x2)`, the bridge's words, `(Chorus)`; nothing for the intro |
| Road map `V1-CC-V2-C`: the chorus is doubled the first time it is sung | the chorus's words, then `(x2)` under them; later `(Chorus)` |
| Road map naming a section with no words (`I`, or a token for an Interlude or Instrumental section) | no slide and no marker for it |
| Road map `V1-PC-C-T` on a source with sections `Pre-Chorus` and `Tag` (tokens not in `profile`'s table) | `PC` and `T` are matched to those sections by their labels' initials, and reported; their words are printed |
| Road map token `T`, no `Tag` section in the source, and a `Tag` label in the folder's most recently saved chord chart | `build --lyrics` stops and names the token, the label and that chart; no lyrics sheet is written; no words are taken from the chart; charts still build |
| Road map token `X` that matches no label in the source or the folder's charts; and a token that matches two different sections in the source | `build --lyrics` stops and names the token; no lyrics sheet is written; charts still build |
| A source with no road map | each section that has words, once, in the order written; reported |
| A key-change source with `Chorus` written twice (G, then A) and road map `V1-C-V2-C` | the chorus's words once, then `(Chorus)`; the second writing adds no slide |
| Numbers chart imported where the folder has no keyed chart (decision D20) | reference key C |
| A folder with `<Song> - #.docx`, `<Song> - # (large print).docx` saved later, and `<Song> (blues) - #.docx` | one song source, imported from the plain `- #` chart; the other two are listed in the report as variants; no arrangement file is written |
| A folder whose only charts are variants (`- G (large print).docx`, `- D capo 3.docx`) | no import; the report lists both names |
| A folder with two plain keyed charts, `- G.docx` and `- A.docx`, and a plain numbers chart | the numbers chart is imported; the reference key is the key of whichever keyed chart was saved last; the report names both |
| Label lines `Chorus 2`, `Chorus*`, `Prechorus`, `Verse` with no number, `Bridge 2`, `Interlude 2 (guitar lead)`, `End:` and an unknown word | chorus kind for the first two, bridge kind for `Bridge 2`, verse kind for the rest; each label kept as written except `Prechorus` and `End:`, which are read as `Pre-Chorus` and `Ending`; the unknown word is reported |
| A label line with a cue after two or more spaces (`Verse 2  lorem solum`) | the label, then `{comment_italic: lorem solum}` as the section's first line |
| A first line holding road map, tempo and key together | `{x_roadmap}`, `{tempo}` and `{key}`; with an unreadable tempo, the other two are set and the tempo is reported |
| CCLI lines ending `CCLI License No. 00000`; holding song number, copyright and `w. by` authors in one line; and a chart with no CCLI line | the first holds no license number; the second gives `{meta: ccli}`, `{copyright}` and `{composer}`; the third is reported as "CCLI line not read" |
| A CCLI line in a shape the importer does not know | left out of the source whole and reported; nothing from it lands in `{copyright}` |
| A fixture chart with a picture, a comment, highlighted text and underlined text | the source has the chords and words; the import prints a count of each kind left behind |
| File types `.DOC` and `.Docx` | read like `.doc` and `.docx` |
| Fixture chart with one chord 2 pt right of a letter's left edge | imported at that letter; the round trip lists that chord with its move, and no other chord |
| Fixture chart where every chord is within 0.8 pt of a letter | the round trip gives the largest move and lists no chord |
| What a round trip prints for a listed chord | its section and at most the first two words of its line |
| `^one beat` over a point in a chord line | an annotation `[*one beat]` at that letter |
| A block closed by a brace and `last time x3` | `[*} last time x3]` at the end of the block's last line; built again, the brace and the words are back |
| A source saved with a byte order mark and Windows line endings | read as the same song; neither reaches a chord, a label or a directive |
| Wide line with a comma at exactly 35% of its width; and at 34.9% | cut after the comma; comma ignored and the line cut at the most balanced word gap |
| Wide line with a comma after its first word (8% of the width) | comma ignored; cut at the most balanced word gap |
| A line exactly as wide as the column; and 0.01 pt wider | not cut; cut |
| Wide line with a chord on the last letter of the first half and one on the first letter of the second | the first stays on the first chord line; the second goes to the second |
| Plain-chart names: `- #`, `- G`, `- Bb`, `- F#`, `- D,E`, in any letter case of the file type | each is a plain chart |
| Variant names: `- C alt. 2`, `- C compact`, `- # chorus only`, `- G short`, `- G altered`, `- G (no bridge)`, `- Bb (C capo 3)`, `- G (large print)` | none is a plain chart |
| A folder with two plain keyed charts, `- G.docx` (older) and `- A.docx` (newer), and no numbers chart | imported from `- A`; reference key A; `- G` listed as passed over |
| Plain charts `<Song> - Bm.docx` and `<Song> - #.docx`; and `<Song> - F#m.docx` alone | reference key D, and the report says "D, from Bm"; reference key A |
| Lorem key-change chart named `- G,A`: G sections in column one, `modulate to A` and A sections in column two, `Chorus` written twice | one source with `{key: G}` at the top and `{key: A}` before the second `Chorus`; the `modulate to A` cue is not in the source; both `Chorus` sections kept |
| `lorem-ipsum` (no spaces) with a chord over each half; and with a chord over the first half only | the hyphen is kept in both; chords over the same letters |
| `lo - rem` joined on import | the import output lists it as a joined word |
| A chord exactly midway between two letters | imported at the earlier letter |
| Wide line cut at a word gap, and one cut after a comma | the second half starts with a capital letter in both |
| A line wider than twice the column | reported and left as it was |
| Road map `V1-C-V1` and `V1-C-B-C-BB`, built as a slide lyrics sheet | `(Verse 1)` for the repeated verse; `(Bridge x2)` for the doubled bridge after its words were printed |
| Road map `V1-BB-C` | the bridge's words, then `(x2)` under them |
| A lyrics-only folder with a slide lyrics sheet and a congregation sheet; and one with only a congregation sheet | words from the slide sheet, the other listed; words from the congregation sheet, and the report says so |
| A folder with a chords-over-words text file and no Word file; a folder with only a PDF | the first is imported; the second has no source and its report row says "PDF only" |
| `X - Copy.cho` beside `X.cho` | `build X` uses `X.cho`; the catalog report lists the other file |
| Table of road map tokens in `profile` vs the rules document (2.2) | identical, read by the test from both |
| Road map tokens `C2`, `E`, `V3` on a source holding `Chorus 2`, `Ending`, `Verse 3` | each matched through the table; nothing reported as guessed |
| Road map tokens `V`, `P`, `P2`, `C1`, `O` on a source holding `Verse`, `Prechorus`, `Pre-Chorus 2`, `Chorus 1`, `Outro` | each matched through the table; nothing reported as guessed |
| Road map `V1-C-BBB-C` and `V1-BBBB` | the bridge's words, then `(x3)` under them; and `(x4)` the first time it is sung four times; a later `BBB` prints `(Bridge x3)` |
| Road map `V1-C-R-V2-C-R` on a Lorem source with two sections labelled `Reading` | the first `R` prints the first reading's text on its own slide, the second `R` the second's; neither prints a repeat marker |
| Road map token `R` on a source with no `Reading` section; and with one `Reading` section but two `R` tokens | both stop the lyrics sheet and name the token; charts still build |
| Road map token `Int` on a source with an `Interlude` section that has words | matched because the label starts with it, and reported; its words are printed |
| A `.doc` chart (fixture made from the Lorem Ipsum sample) | a `.docx` copy is made in a temporary folder and imported; the `.doc` and its folder are unchanged; with LibreOffice missing, the folder is reported and skipped |
| Anything a command prints about what it read (rule 7.1) | no more than the first two words of any line of the fixture |
| Imports of `metrics`, `chords`, `placement`, `profile` | standard library only (section 10) |

Reading-heading, chord-run and mid-paragraph break cases are regression tests for mistakes
made on 2026-11-21. The default-size, `A7/C#` and fragment cases are regression tests for
mistakes made on 2026-12-05.

### 12.4 Commands and end-to-end

| Case | Expected |
|---|---|
| `build` when the output file exists | refuses; names the file; writes nothing |
| `build` with no CCLI details in the source | builds; the chart has no CCLI line and no placeholder text; the output says the CCLI line was left out (decision D10) |
| `meta` for one song with two built charts | the song source's `{copyright}`, `{meta: ccli}` and `{composer}` change; both charts' bytes are unchanged |
| `check --against` on a chart and a copy with one chord moved 3 pt | reports that chord and no other |
| `import` of a chart | the input file's bytes are unchanged afterwards |
| Lorem Ipsum numbers and keyed samples rebuilt from source | every chord within 0.8 pt of its syllable. Against the current sample files: within 2.5 pt, and every chord more than 0.8 pt from the sample is listed. (The samples were made with whole spaces only, so a sample chord can be up to half a space, 1.67 pt, from its syllable, and the rebuilt one up to 0.8 pt the other way.) |
| Lorem Ipsum lyrics samples rebuilt, slide sheet and congregation sheet | same lines and formatting as the current samples, run for run |
| One real song imported from its numbers chart and built in two keys | every uncrowded chord within 0.8 pt of its position in the numbers chart; crowded ones listed |
| 2026-11-22 service, regular size | 3 pages; each song starts in the column it does in the hand-edited `11-22-26 chords.docx`: page 1 left He Is Exalted, right Dolor Sit Amet; page 2 left Hosanna then Great Is Thy Faithfulness; page 3 left Nothing But The Blood, right No Condemnation |
| 2026-11-22 service, large print | 4 pages; column starts as in the file built on 2026-11-21 (Dolor Sit Amet p.1 right; Hosanna p.2 left; Great Is Thy Faithfulness p.2 right, its Verse 3 p.3 left; Nothing But The Blood p.3 right, its Verse 4 p.4 left; No Condemnation's verse p.4 right) |
| 2026-11-22 combined lyrics file | 1 page; three songs, the call to worship and benediction sections with their readings, two readings between songs; no chord symbols |
| `item Sermon \| note: Lorem Ipsum` and `item Benediction \| reading <ref> NIV \| text: lorem ipsum` (fixture text) | the heading bold, the note after it in regular type; the reading printed as a reading heading with the given text under it |
| A combined file one line too long for its column, with a section heading and its reading text on separate lines | `fit` starts the reading text on the heading's line and reports it; no song moves column |
| The same, still too long after that | the spacer after a song's header lines and the one before its CCLI line are removed, and reported; no line inside a section is removed |
| 2026-12-06 service, regular size, from its service description | 3 pages; page 1 left Emmanuel, right O Come O Come Emmanuel; page 2 left To God Be The Glory, right Jesus Paid It All with no bridge and `capo 3 (Bb)`; page 3 Thousand Tongues verses 1-2 left, verse 3 right; each title followed by its hymnal number |
| `build --skip Bridge` | writes `- G (no bridge).docx`; the road map loses the bridge's letters; the source is unchanged; the output lists the dropped section with its first two words |
| Combined chords file (regular and large print) and combined lyrics file | no song's CCLI line contains `CCLI License #`; every page's footer is one line with `CCLI License # <number from profile>` centered in 6 pt and the page number right-aligned in 12 pt. A single chart built from the same source keeps the license number on its CCLI line |
| `service` | one shortcut per song, numbered in order, each pointing at the song's folder (nested folders included) |
| A song name that matches no folder, and one that matches two | error naming the song; for two, both folders listed |
| `build` in a folder with no song source | refuses and says "no song source; import one first" |
| `build --overwrite` on a file in a song folder | the original is copied into `_backups` in that folder under a dated name first (section 7.2); the backup is not offered as a chart by any later command |
| `meta` on a song source | a copy of the source as it was is in `_backups`; then the directives change |
| `--overwrite` twice on the same file in one day | two backups, the second with the time in its name; neither replaced |
| A lyrics source with an 8-line verse | two 4-line slides on the lyrics sheet |
| `catalog --dry-run --report <file>` on a fixture tree with one folder of each kind in section 4.5 | the report lists each folder's source and outcome; nothing is written in the tree |
| `catalog` on the same tree, run twice | the first run writes one song source per folder that has something importable (the existing `.cho` untouched) and none elsewhere; the second ends without error, writes no source, and the report still holds every row of the first run |
| `catalog` stopped after half the folders, then run again | the second run does only the remaining folders; the report has one row for every folder, with the first run's round-trip results intact |
| A chart added to a folder that was listed with no source, then `catalog` again | that folder gets a source and its report row is replaced |
| `catalog` round trip on the Lorem Ipsum numbers sample | the report row shows the largest chord move, at most 2.5 pt (the same comparison as the samples row above), and lists every chord that moved more than 0.8 pt |
| `build` where the chart it would write already exists and is the same | says the existing file is the same; writes nothing |
| `build` where the existing chart has one chord moved 3 pt by hand | says the existing file differs, with that one chord; proposes a new name; the existing file's bytes are unchanged |
| `build` where the existing chart was made before the toolkit (a Template sample) | the same comparison works; no hidden property is needed or written |
| `build --congregation` on the Lorem Ipsum source | every section once in order, choruses bold, an eight-line verse in one block, no repeat markers; same lines and formatting as the Template sample |
| `build --key G,A` on a Lorem Ipsum source with `{key: A}` before its last chorus (decision D12) | one page; G sections in column one, A sections in column two after the one column break; the first A section carries `modulate to A`; the first labels of the two columns sit level |
| `build --skip Chorus` and `--skip Chorus,Chorus#2` on that source (decision D27) | the first drops only the G chorus; the second drops both |
| `build --arrangement blues` | built from the `.cho` in the folder that holds `{x_arrangement: blues}`, whatever its file name; without the flag, from `<folder name>.cho`; with no such file, an error listing the arrangements found |
| Song folders `Lorem` and `Lorem (Ipsum)` in the fixture tree | `build Lorem` uses only `Lorem/Lorem.cho`; `Lorem (Ipsum)` is its own song, never an arrangement of `Lorem` |
| `--skip Tag` on a source with no `Tag` section | an error naming the option and listing the song's sections; nothing is written |
| A service `reading` line with `paragraphs 2-3` and its hash, after a paragraph is added above them in the notes file | `service` stops and names the reading; nothing is written. With the notes file unchanged, the two paragraphs are used |
| A service line with `note: capo 2` | the words are printed, the key is unchanged, and `service` warns that `capo 2` is the option that changes the chart |
| A `.~lock.<name>#` file left beside a chart | `build` of that name refuses, names the lock file and its date, and says how to clear a leftover one; the lock file is not deleted |
| A lock file for a different chart in the same folder; a chart named `<Song> - #.docx` with its lock `.~lock.<Song> - #.docx#` | the first does not stop a build of another name; the second is recognized as that chart's lock |
| A command stopped while writing a file (the write is made to fail halfway) | no file of the final name exists, and no temporary file is left in the folder; a later run writes it normally |
| `import` into a folder with no source, and into one whose source has words | the first writes `<folder name>.cho`; the second refuses, and with `--as` writes that second file and leaves the source alone |
| `check` on a key-change chart with its one column break, and on a combined file | neither is reported for having a column break or more than one paragraph; a single chart with a column break is |
| A song folder holding subfolders `mashup- Lorem + Ipsum`, `Mashup of Dolor`, `__MACOSX` and `sample charts` in the catalog fixture tree (decision D26) | the two mashup folders each get their own song source, named after the folder; the other two get none and are listed in the report |
| `build "mashup- Lorem + Ipsum"`; a service line `song mashup- Lorem + Ipsum \| key G` | both find the mashup folder inside its parent song folder and build from its own source |
| The parent song's source is changed, then the mashup is built | the mashup's sheets are unchanged |
| A folder named `medley of Lorem` inside a song folder; a folder inside a mashup folder | neither is a song folder; both are listed in the report; `build` of either name is "no such song" |
| A mashup folder with the same name inside two different song folders | `build` of that name is an error that lists both |
| A service line with `chart: alt. 2` | that existing chart is pasted, not built, and its CCLI line stops before `CCLI License #` |
| Rendering with Word, where Word does not answer (a stand-in program that sleeps) | stopped at the time limit and reported; no Word process is left running |
| A stand-in program named `chordpro` on the path that records every call, during the whole test run | it is never called |
| Whole catalog, after the real run (local test group) | every song folder has a `.cho` or is listed in the report with the reason it has none; every imported chart's round trip is in the report; every imported file was a plain chart |
| `service` where one of its output files already exists (a hand-edited combined chords file) | that file is not written over: it is named, and how it differs from the new build is printed; its bytes are unchanged; none of the run's other files is written either |
| `service` where a shortcut of the same name already exists | the shortcut is not replaced |
| `service --overwrite` where the combined chords file already exists | the old file is copied into `_backups` first; then every file of the run is written |
| `service` run a second time with nothing changed | writes nothing; says each existing file is the same |
| `build --lyrics` in a folder where `<Song> - lyrics.docx` is an old congregation sheet (decision D7) | the old file is not written over; `build` says the existing file differs and proposes another name; the old file's bytes are unchanged |
| `build` in a folder with no chart, for `--key G`, `--key G,A`, `--numbers`, `--lyrics`, `--congregation`, `--large-print --key G` | `<folder> - G.docx`, `- G,A.docx`, `- #.docx`, `- lyrics.docx`, `- lyrics (congregation sheet).docx`, `- G (large print).docx` |
| `build --key G` in folder `All Creatures Of Our God And King` whose charts are named `All Creatures - #.docx` | writes `All Creatures - G.docx` |
| `build --key G,A,B` | an error naming the option; nothing written |
| Lorem source with ccli `0000000` and copyright `0000 Lorem Ipsum Publishing`, built as a single chart | the last line is exactly `CCLI Song # 0000000 © 0000 Lorem Ipsum Publishing CCLI License # <profile number>` |
| `build` with no road map; with no tempo | the chart has neither, and no placeholder text; the output names each thing left out |
| Sections of 1, 3, 4, 5, 6, 7, 8 and 9 lines on the slide lyrics sheet; a section with no lines | blocks of 1; 3; 4; 5; 6; 4 and 3; 4 and 4; 4 and 5; no block and no marker |
| Second chord wanted 6.0 pt after the previous chord ends | 2 whole spaces (6.67 pt); 0.67 pt past, inside the allowance; not reported |
| Wide line with commas at 36% and 50% of its width | cut after the one at 50% |
| `build --arrangement blues --key G`; `build --key G --skip Bridge,Chorus#2` | `- G (blues).docx`; `- G (no bridge, no chorus 2).docx` |
| `catalog --dry-run` with no `--report` | the report is printed; no file is written anywhere |
| `check --against` a copy with one chord moved 0.5 pt and one moved 0.9 pt; the same with `--all` | lists only the second, and says one smaller move was found; lists both |
| A lyric holding a character that is in neither Arial nor Segoe UI Symbol | an error naming the character and the line; nothing written |
| Lorem service with `date: 2026-01-04` | the combined chords file is `1-4-26 chords.docx` and the large print one `1-4-26 chords (large print).docx` |
| `build <song>` with no sheet flag | lists the sheets it could build; writes nothing |
| `build --skip` naming every section of the song | an error, "nothing left to build"; nothing written |
| `build` on a source with `{key: Bm}` | stops; the message says to write `{key: D}` |
| `--skip Chorus#2` on a source with one chorus; `--skip bridge` on a source whose label is `Bridge` | both are errors that list the song's section names; nothing written |
| `build --lyrics --skip Bridge` on road map `V1-C-B-C` | no bridge slide; the second `C` prints `(Chorus)`; no error about the bridge's token |
| `build --lyrics` on a Lorem source with chords, `[*cresc.]`, a chord-only line, a cue after a label and an instrumental note | words only: no chord, annotation, chord-only line, cue or instrumental note on the sheet |
| Lorem numbers source built with `--key Bb`, `--key F#` and `--key E` | every uncrowded chord within 0.8 pt of its syllable in each, chords with sharps, flats and superscripts included |
| `build --key G,A`: the chords in column two | each within 0.8 pt of its syllable |
| `build --key G,A` on a source where only the last chorus follows `{key: A}` | column one holds the whole song in G; column two holds only that chorus in A, with `modulate to A`, its label level with column one's first label; no other section is repeated |
| `build --large-print --key G` on a Lorem source with one line too wide at 14 pt | body text 14 pt; the wide line split by section 5 rule 6; every chord within 0.8 pt of its syllable, plus 0.05 pt for each fine space before it |
| A numbers chart with a flat 7 | the flat sign is U+266D in Segoe UI Symbol; its width is read from that font; chords after it on the line are within 0.8 pt of their syllables |
| `{capo: 2}` in a source | the built chart is the same as without it; the directive is written back unchanged |
| `{comment_italic: instrumental: piano, first two lines of Bridge}`, built | `instrumental:` and `Bridge` bold italic; the rest italic, not bold (rules document 2.7) |
| `{composer}` holding an apostrophe, an ampersand and accented letters | printed as written |
| `meta --ccli` alone | only the `{meta: ccli}` line changes; every other line of the source is byte for byte the same |
| `meta` in a folder with no song source | says "no song source; import one first"; nothing written |
| Song folders named `Lorem, Ipsum`, `Lorem's Ipsum` and `Lörem (Ipsum)` | each is found by its exact name; its `.cho`, charts and shortcut are named from it |
| Service line `song Lorem's Ipsum (Dolor) \| key D` | read as the song `Lorem's Ipsum (Dolor)` in D |
| Lorem service: `key Bb \| capo 3` on a source whose reference key is G | the chart is in G; the road map line carries `capo 3 (Bb)`; every chord within 0.8 pt of its syllable |
| Lorem service: `hymnal 140` | the title line is the title, two spaces, `(140)` |
| Lorem service: `hymnal 130` on a title that fits at bold 16 pt only without the number | `(130)` starts the authors line in regular 12 pt; the title stays 16 pt, on one line |
| Lorem service: `hymnal 130` on a title too long for one line even at 16 pt alone | `(130)` starts the authors line; the title is bold 14 pt, on one line |
| Lorem service: `arrangement blues`; `note: lorem ipsum` | built from the file holding `{x_arrangement: blues}`; the note printed on the road map line with no warning |
| Lorem service with a song that changes key | the song runs straight down its column with the `modulate to` cue, and no column break inside it (decision D12) |
| Lorem service naming a song that has no source | stops and names the song; no combined file is written |
| Lorem service: `paragraphs 9-12` where the notes file has six paragraphs; `paragraphs 2-3` with no hash; `paragraphs 3-2` | each stops and names the reading; nothing is written |
| Lorem service: `readings-from:` naming a file that is not there | stops and names the file |
| Lorem service: `lyrics-file: skip last 9 songs` with five songs | an error naming the line |
| Lorem service: combined chords file, large print file and combined lyrics file | the footer and CCLI line checks of the combined-file row above, without the user's files |
| `check --against` on a two-column Lorem chart whose first column ends with a chord line and whose second starts with a lyric line | no shift reported between them; each chord line is paired with the lyric under it in its own column and page |
| `check --against` a copy with one word changed; with one chord added; with one chord removed | "1 line changed" and no chord moved; the chord reported as added; as removed, neither as a move |
| `check` on single charts with 11 pt body text, with two paragraphs, with a column break, and with the label `Refrain` | each reports that one break by name; the clean sample reports none |
| `check --pages` | one image per page; an existing image is never written over |
| `check` on a file that is not there | an error naming the file, and a failing exit code |
| `catalog` fixture tree: top-level folders `__About` and `__MACOSX` | neither is a song folder or gets a report row as one; `build __About` is "no such song" |
| `catalog` fixture tree: `Psalms/Lorem` | found by `build Lorem` |
| Every `.docx` and `.doc` in the fixture tree, before and after `catalog` | byte for byte the same |
| A catalog report row for an imported folder | holds each thing section 4.5 lists: the file imported and those passed over, the reference key and where it came from, chords imported, largest move, anything guessed, counts left behind, subfolders and stray `.cho` files |
| The catalog dry run on a fixture tree with road map tokens `PC` and `X` | the report lists each token and how it was matched, or that it was not |
| A tracked file holding a four-word line from a user song with its capitals changed and curly apostrophes (local pre-commit check, on a stand-in songs folder of Lorem text) | the check fails and names the file |
| A fixture `.cho` containing a word that is not on the Lorem Ipsum list | the CI check fails and names the word |
| Every `.docx` and `.cho` in `tests/fixtures` | holds only words from the Lorem Ipsum list |

Notes on these:

- The rows that read the user's own files run only on this machine, not in CI: the three
  2026-11-22 service rows, the 2026-12-06 service row, the real-song row and the
  whole-catalog row. They are a separate, named test group that fails if the files are
  missing, so it cannot pass by being skipped.
- Every other row runs in CI on Lorem Ipsum fixtures kept in `tests/fixtures`: a copy of each
  of the four `Lorem Ipsum Sample` files from the Template folder, one hand-written Lorem
  Ipsum `.cho` for them to be rebuilt from (with an eight-line verse, a bridge and a
  chord-only line), a fixture tree of song folders, and one Lorem Ipsum service description
  of five songs. The Template folder's other files are a real song's charts and are never
  copied. Rows that say "the current samples" compare with the repository copies. The
  repository's `.gitignore` leaves out every `.docx`, so it needs an exception for
  `tests/fixtures`.
- Page and column expectations are measured in LibreOffice. They depend on decision D5; with
  blank-line padding instead of column breaks they are expected to be fragile.
- "No song words or Scripture in the repository" is checked by a local pre-commit step: it
  collects every line of four or more words from the user's song and service files and fails
  if any appears in a tracked file, comparing without regard to capital letters, punctuation
  or the kind of apostrophe. Shorter lines are not checked. It cannot run in CI for the
  same reason. CI instead checks that fixtures contain only words from a fixed Lorem Ipsum list.

### 12.5 What is not tested, and why

- How Word and OnlyOffice lay out the files. Word automation was unreliable and OnlyOffice's
  converter did not run (section 6). Until one of them works, layout is checked in
  LibreOffice and by eye in OnlyOffice.
- Whether a line cut reads well when sung. That needs a person; decision D11 covers it.
- Chord correctness. The tools move chords; they do not know if a chord is right.
- How apps other than the ChordPro program show the song sources. Probe P6 covers the
  program; other apps are not checked.

## 13. Changes the rules document needs

This design disagreed with, or added to, the rules document in the places below. D15 makes the
rules document final, so each needed an edit there. All were made on 2026-12-05. The road map
initials were taken from a survey of the catalog's charts the same day (section 4.1).

| Rules document | Now says | Needs to say | Decision |
|---|---|---|---|
| 2.3 item 4a | Add one smaller space to the closest whole count | The closest of: whole spaces plus one smaller space (section 5, rule 2) | none: a correction |
| 2.3 item 5 | A chord after the last word goes two spaces after the chord before it | Except in a run typed one space apart | D28 (done) |
| 2.3 label list | Ten labels | `Tag` added | none |
| 6, items 1 and 4 | One paragraph; no column or page breaks | For single sheets only; key-change charts and combined files excepted | D5 |
| 2.2 item 1 | Initials `V`, `C`, `B`, `I`, `E`; a doubled letter means twice | `V` alone, `C1`/`C2`, `P`/`P1`, `O`, and letters repeated three or four times added; the road map also sets the slide order | none |
| 3A items 4 and 7 | Reading headings (`CTW:`, `Benediction:`) and other items (`Prayer`, `Sermon`) are separate kinds | One kind, the service section: a bold heading that may carry a note (presenter, sermon text) and a reading | none |
| 3A item 9 | Close up a spacer or the space between paragraphs when a song is a line or two too long | Also: start a section's text on its heading's line, and remove the small blank lines at the edges of a song's chart | none |
| 3.1 item 5 | A repeat marker for the chorus: `(Chorus)`, `(Chorus x2)`, `(x2)` | The same for any section sung again: `(Verse 1)`, `(Bridge x2)` | none |
| 2.9 (new), 2.3 chord line item 5, 2.3 lyric line item 2 | (nothing) | Packed lines in chord sheets: spread words, chords one space apart, two short phrases per line, spaced hyphens inside a crowded word; never in lyrics sheets | user rule and D24, made 2026-12-05 |
