# Song sheet tooling: design spec

**Status:** the foundation and the seven wave-1 plans are built and merged (2026-12-09). The chart comparison and `sheets check --against`, `--all` and `--pages` are built (2026-12-10). `sheets meta` and `sheets build` are built (2026-12-20). `sheets import` is built (2026-12-21). The first-service corrections (2026-12-21) are built too: see their design spec. Section 11's table lists each piece, built or not; section 14 says where things stand and what to do next

<!-- organize-docs: pinned -->

<!-- child-plans: 2026-12-06-song-sheets-foundation.md, 2026-12-08-song-sheets-files.md, 2026-12-08-song-sheets-render.md, 2026-12-08-song-sheets-compose.md, 2026-12-08-song-sheets-importers.md, 2026-12-08-song-sheets-service.md, 2026-12-08-song-sheets-paragraphs.md, 2026-12-08-song-sheets-rule-checker.md, 2026-12-10-song-sheets-compare.md, 2026-12-17-song-sheets-service-command.md, 2026-12-20-sheets-meta.md, 2026-12-20-song-sheets-build.md, 2026-12-21-sheets-import.md -->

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
- a handful of **commands** (import, build a sheet (including in a new key), set copyright
  details, build a Sunday's files, convert the whole catalog, check a file);
- three **skills** that tell Claude which command to run and what to check afterwards.

The free ChordPro program (chordpro.org, version 6.101.0 installed 2026-12-05) was used to
test that these song sources are valid ChordPro (section 10.1). The toolkit itself does not
use it (decided 2026-12-05, decision D22): it cannot write Word files, and every sheet that
is printed is a Word file built by this toolkit's own code.

Section 11's table says what is built so far, and section 14 what comes next. Section 9
records every decision, with the options considered
and what each one leads to; all were approved on 2026-12-05, and the questions a second
review raised were settled on 2026-12-06 (end of section 9). Section 10.1 records
what the ChordPro program actually does with our files (probes run 2026-12-05).

## Key terms

| Term | Meaning |
|---|---|
| **Chart** | A chord chart for one song: chords on a line above each line of words that has any. |
| **Numbers chart** | A chart written in Nashville numbers (1, 4, 5, 6m) instead of letter chords, so it works in any key. |
| **Keyed chart** | A chart in letter chords for one key, or two keys when the song changes key. |
| **Lyrics sheet** | Words only, cut into slide-sized blocks, for whoever builds the slides (`- lyrics.docx`; older files, from the user's earlier church, say "PPT lyrics"). Also called the slide lyrics sheet. |
| **Congregation lyrics sheet** | Words only, every section once, the chorus in regular type like a verse, for the congregation to read from (rules document 3.2). |
| **Combined chords file** | One document for a service: readings and every song's chart in order (`11-22-26 chords.docx`). |
| **Combined lyrics file** | The same for the slides: readings and every song's words, no chords. |
| **Written record** | `_backups/written.json`: the SHA-256 of each combined file the tool last wrote (section 7.2). |
| **Hand-edited file** | A combined file whose bytes no longer match the written record, or that has none. |
| **Stale build** | A combined file that matches the written record but differs from what the tool would write now. |
| **Hymnal setting** | Which hymnal or hymnals a service uses, by short code; hymnal numbers print only when one is chosen (section 4.4). |
| **Large print** | The same chart or combined file at 14 pt instead of 12 pt. |
| **Rules document** | [`docs/song-sheet-formatting-rules.md`](../../song-sheet-formatting-rules.md), the written house format. Until 2026-12-23 it was a file in the user's Songs folder. |
| **ChordPro file** | A plain text song file (`.cho`) with chords in square brackets inside the words, `[G]Amazing [C]grace`, and directives in braces, `{title: ...}`. An open standard read by many apps. |
| **Song source** | The song's ChordPro file. All of a song's sheets are generated from it (section 4.1). |
| **ChordPro program** | The free reference program for the format (chordpro.org). It reads ChordPro and writes PDF, text, HTML or ChordPro; it has no Word output. |
| **Import** | Making a song source from an existing Word chart, lyrics sheet or text file. The input file is never changed. |
| **Build** | Making Word sheets in the house format from a song source. |
| **Round trip** | Import a Word chart, then build it again; every chord should land over the same letter it was over, except the chords import corrects (a chord where no syllable can start moves to the nearest one). |
| **Catalog conversion** | The one-time import of every song folder (section 4.5). |
| **Catalog report** | The file the catalog conversion writes, one row per song folder: what was imported, or why nothing was (section 4.5). |
| **Container folder** | A folder directly inside `Songs` that holds song folders and is not one itself (`Christmas songs`, `Psalms`); named in `profile`. |
| **Song folder** | A folder directly inside `Songs` or inside a container folder, other than a container folder itself or a folder whose name starts with `__`. A folder inside a song folder is a song folder only if its name starts with `mashup` (section 4.3). Everything else in a song folder, files and version subfolders alike, is the same song. |
| **Version subfolder** | A folder inside a song folder that holds a chart and is neither a mashup nor on `profile`'s list of folders never read (`__MACOSX`, `thumbnail`, `CCLI docs`, `_backups`). It is an arrangement of the song, named after the subfolder (section 4.3). |
| **Plain chart** | A chart whose file name ends in just `- #`, `- G` or `- D,E`, with no variant note such as `(large print)`, `capo`, `chorus only` or `alt.` (section 4.5). |
| **Variant, variant note** | Any other chart of the same song in its folder, and the words in its file name that say how it differs: `(large print)`, `(no bridge)`, `capo 3`, `(blues)`. A variant with the same chords is rebuilt with a build option; one with different chords becomes an arrangement (section 4.5). |
| **Service description** | The short text file that lists one Sunday's songs, readings and service sections (section 4.4). |
| **Service section** | A part of the service that is not a song: Prayer, Communion, Sermon, call to worship, Benediction. It may carry a note and a reading. |
| **Reading** | Two things, told apart by where they are written. A *service reading* is Scripture read between or with service sections, listed in the service description; in a combined file it prints under a reading heading. A *`Reading` section* is a reading placed inside a song, written in the song source and named `R` in the road map (section 4.1). |
| **Spread** | Extra regular spaces between two words of a lyric line on a chord sheet, to make room for a chord (section 5, rule 3). |
| **Spaced hyphens** | ` - ` between the syllables of one word on a chord sheet, to make room for chords inside the word (`Lo - rem`). Not called a spread in this spec. |
| **Tighten** | Putting two chords closer than the normal two spaces: one space plus a fine space, or one space (section 5, rule 3). |
| **Packed line** | A chord sheet line whose words are spaced unevenly, or that holds two short phrases, to keep lines few (section 5, rule 10). |
| **Strict mode** | The ChordPro program's `--strict` option, which warns about anything outside the standard. |
| **Arrangement** | A second song source for the same song with different chords or structure, marked inside the file with `{x_arrangement: <name>}` (section 4.1). It sits in the song folder or in a version subfolder. |
| **Reference key** | The key a song source's letter chords are written in. Numbers charts are built relative to it. |
| **Chord placement** | Where a chord sits horizontally. Charts position chords with space characters only. |
| **Fine space** | One smaller-font space added before a chord when whole spaces land it visibly off. |
| **Column fitting** | Laying a combined file out in two passes: first each song starts at the top of a column and does not straddle columns or pages; then, only if it saves a page, space is trimmed (section 4.4). |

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

- `parse` and `read_chord_line`: a reader for house charts that follow the rules document's
  line order, numbers or letters, at any body size. It resolves text with no size of its own
  to the default paragraph style in `styles.xml`, which the older readers did not
  (`build_nbtb.source_lines` assumes 11 pt). It is not yet general: it starts at a fixed
  fourth line and stops with an error on a chart that has no CCLI line. It replaces
  `build_gitf.sections`, which knows only five labels and the keys G and A. Its `LABEL`
  pattern (`build_1206.py:48`) already matches the rules document's labels, and also
  `Refrain`.
- `transpose`: letters in one key to letters in another, through numbers.
- `emmanuel_segments`: matches a chords-over-words text file to the words of a lyrics sheet
  letter by letter, so chords typed over short fragments land on the right syllables of the
  sheet's longer lines. It is written for one song (its folder, file name and key are typed
  in), so only the idea carries over.
- Per-song options the service needed: a hymnal number after the title, a capo cue, dropping
  a section ("no bridge"), and dividing a song too long for one column at a section label.

## 2. Goals

1. Any sheet for a song can be regenerated from one source with one command.
2. Chord placement is computed, not eyeballed, and checked automatically.
3. A Sunday's three files and its shortcuts come from one short service description.
4. No command replaces or edits a file the user made unless asked to with `--overwrite`,
   and then only after a dated backup; `sheets meta` edits a song source only after the same
   backup (section 7.2). No code, test or skill contains song words or Scripture text.
5. Claude can do all of the above by following a skill, without writing new scripts.
6. Every song folder holds a ChordPro song source or is listed in the catalog report with
   the reason it has none, and every new song starts as a song source.
7. Conversion works both ways: Word to ChordPro (import) and ChordPro to Word (build). After a
   round trip every chord sits over the same letter it was over, except the chords import corrects (section 5, rule 8), and the catalog report and
   `check --against` list any chord that moved more than 0.8 pt. (ChordPro records a chord's place as a letter, not a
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
or in a version subfolder of it (section 4.3),
marked by a directive inside it, `{x_arrangement: blues}`; its file name is free
(`<folder name> - blues.cho` is the form the catalog conversion writes). The file name is never parsed for an
arrangement, because parentheses already mean other things here: 13 song folders end in
one (`Forever` and `Forever (Johnson)` are two different songs), and chart names use them
for notes (`(large print)`, `(no bridge)`). A difference that is only key, size or a
dropped section is not an arrangement; those are build options (decision D23). Any other
`.cho` in the folder (`In Christ Alone - Copy.cho`) is ignored and listed in the catalog
report. The song's own file (`<folder name>.cho`) may not carry `{x_arrangement}`; that is
an error naming the file. Two files of one song with the same arrangement name are an
error naming both. To find arrangements, `build` and `catalog` open every `.cho` in the
folder and in its version subfolders and read its directives.

The file is **standard ChordPro**, so the ChordPro program and other apps can open it. House
details with no standard directive use `x_` directives, which the format reserves for
programs' own extensions; other programs ignore them without a warning (confirmed for the
ChordPro program, probe P2). `ccli` is not one of that program's known metadata names:
anyone who runs our files through it in strict mode needs the config line
`metadata.keys : [ append ccli ]` (probe P2). `hymnal` is not a known name either (not
probed, but the same list applies), so the line becomes
`metadata.keys : [ append ccli, append hymnal ]`. The toolkit does not run the program, so it
carries no config file.

```text
{title: Lorem Ipsum Dolor Sit}
{composer: Consectetur Adipiscing, Tempor Incididunt}
{copyright: 0000 Lorem Ipsum Publishing}
{meta: ccli 0000000}
{key: G}
{tempo: 60}
{x_roadmap: I-V1-C-V1-C}

{comment_italic: intro: last line of Chorus}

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
| CCLI line | `{meta: ccli N}`, `{copyright}`; the line is assembled from these and the license number in `profile`, exactly as `CCLI Song # <ccli> © <copyright as written> CCLI License # <license>` (rules document 1.5), except that a leading `©` or `(c)` in the copyright is not printed twice, a `{year: YYYY}` the text lacks is put before it, and a whole pasted CCLI line in `{copyright}` is read apart (section 4.4, "The CCLI line of every song"). With only one of the CCLI number and the copyright in the source, the line prints the part that is there and leaves the other out (`CCLI Song # <ccli> CCLI License # <license>`, or `© <copyright> CCLI License # <license>`); with neither, the whole CCLI line is left out. A public-domain song with no CCLI number needs no license, so its line is the credit alone (`© <label>: Public Domain`, rules document 1.5 item 5; decision D29); `sheets check` accepts it as the last line (rule 6.6), with or without the license number older charts have. A missing road map or tempo is left out the same way. Nothing is printed in their place. The build's output names each thing left out, and the skill tells the user in chat (decision D10). Import reads the shapes the catalog really has: `CCLI License # N`, `CCLI License: #N` and `CCLI License No. N` for the license; `CCLI Song # N` followed by the copyright, with authors sometimes in the same line (`w. by ...`, or after a colon), which go to `{composer}`. `{copyright}` holds no `©` sign: import removes it and the build adds it. A line it cannot split is left out of the source whole and reported as "CCLI line not read"; a chart with no CCLI line (107 of the 652 `.docx` files in the Songs folder, counted in the 2026-12-05 review) is reported the same way. In a combined file, chords or lyrics, the line stops before `CCLI License #`, and the number is printed once in the page footer (rules document 1.5). The source never holds a license number: import drops it, and reports one that differs from `profile` (the 2026-11-22 Dolor Sit Amet lyrics sheet shows `#99999`, not the `00000` on every other song) |
| Mode | `{meta: mode minor}` marks a song in a minor mode; the short form `{mode: minor}` is read the same way, and `write` writes the long form. `{key}` stays the relative major. A service line that gives the song a major key stops the run and names the two minor keys it may mean (2026-12-18 service spec, section 2). |
| Hymnal number | `{meta: hymnal CODE n}`, one line per hymnal the song is in (`CODE` is the hymnal's short code, compared without regard to capital letters); read only when that hymnal is chosen (section 4.4). `sheets meta --hymnal "TWC 77"` sets it: it changes the line of that hymnal, or adds one after the other header lines, and keeps the lines of other hymnals |
| Road map | `{x_roadmap}` (no standard directive exists). It also sets the order of the slide lyrics sheet (below) |
| Tempo, time | `{tempo}`, `{time}` |
| Capo | Not in the source: a capo belongs to a Sunday, so it is the `capo N` option of the service description (section 4.4). A `{capo}` already in a file is kept for other apps and changes no build |
| Chorus | `{start_of_chorus}` ... `{end_of_chorus}`; bold on the slide lyrics sheet only. Labels of the chorus family (`Chorus 1`, `Chorus 2`, `Chorus*`) keep their label: `{start_of_chorus: Chorus 2}`. A bare `{start_of_chorus}` is the section named `Chorus`. `Refrain` is a chorus too, a lesser-used label, written `{start_of_chorus: Refrain}` and printed as `Refrain` |
| Bridge | `{start_of_bridge}` ... `{end_of_bridge}`; `Bridge 2` keeps its label the same way, and a bare `{start_of_bridge}` is named `Bridge` |
| A reading inside the song | `{start_of_verse: Reading}` ... `{end_of_verse}`. `Reading` is a known label of a kind of its own: import and `check` do not report it, it is never repeated, and it is printed in regular type (the road map token `R`, below). It carries no chords: a chart prints the label and the text in regular type, like a reading in a combined file, and the congregation lyrics sheet prints it in its place between the sections. A chord written inside a `Reading` section is an error naming the line |
| Verse 1, Intro, Ending, Pre-Chorus, Interlude, Outro, Tag, Instrumental | `{start_of_verse: <label>}` ... `{end_of_verse}`; the label is printed as written. A label outside the rules document's list (2.3), such as `Turn`, is imported and printed as written, and `check` reports it |
| Which kind a label is (import) | By its first word, ignoring case, digits, a trailing `*` and anything in parentheses: `Chorus...` and `Refrain...` are a chorus, `Bridge...` a bridge, `Reading` a reading, everything else a verse-kind section. Import writes a known label in the rules document's spelling, whatever the chart has: `verse 1` becomes `Verse 1`, `Prechorus` becomes `Pre-Chorus`, `End:` becomes `Ending`; a number, a `*` and a note in parentheses are kept. It reports each label it changed. A first word the importer does not know becomes a verse-kind section, kept exactly as written, and is reported. A `*` straight after a label word belongs to the label, even in italic type (`Chorus*`, not `Chorus` with a cue `*`). A line of words that starts with its verse number (`3. Lorem ipsum`) is words, however it is set, and starts the section `Verse 3`; in a chart with no label at all and two or more blocks of words, the blocks are named `Verse 1`, `Verse 2` and so on, and the note calls it a guess |
| A label line with a cue after it (`Verse 2  piano only`) | Split at the run of two or more spaces: the label, then `{comment_italic: piano only}` as the section's first line |
| A first line holding road map, tempo and key together (`V1-C-V2-C  72 bpm  Key: G`) | Split into `{x_roadmap}`, `{tempo}` and `{key}`; a part that cannot be read is reported, not guessed. The `Key:` becomes `{key}` only on a keyed or loosely formatted chart. On a numbers chart a filled-in `Key:` is the key of one Sunday (rules document 2.2 item 3): it is ignored and reported, and the reference key comes from decision D20. The authors may share that line with the tempo or the key (`Lorem Ipsum  72 bpm`): the other text becomes `{composer}`, on a house chart up to the line's first bold character, and text that starts with `tune:` or `vv.` is not authors. Each of road map, tempo and key is taken from the first header line that has it. A road map token may end in `*` (`V1-C-V2-C*`): it names the section labeled with the same star, and a starred token with no starred section means the plain section, with a note |
| A run of spaces typed between words to spread chords | Collapsed to one space; each chord stays on its syllable. The source holds plain words with single spaces (section 5, rule 10) |
| A chart line that holds two phrases (a packed line) | Stays one line in the source, so the chart rebuilds as it was; the build never joins two source lines, and a person who wants two phrases packed writes them as one line. Existing lyrics sheets often are not packed, so where the folder has a lyrics sheet, import compares its lines with the chart's and reports each chart line the lyrics sheet divides in two, by section and line number. A person splits such a line in the source if the slides matter more for that song |
| Cue after a section label | `{comment_italic}` as the section's first line |
| Cue at a point in a chord line, or `^one beat` on a chord line | an annotation, `[*cresc.]`, placed like a chord |
| Cue at the end of a lyric line | an annotation written after every chord and bar of the line; a leading `^` or `}` is kept (`[*^one beat]`) |
| Intro, outro or instrumental passage (rules 2.7) | Import keeps the form the chart has. A label line followed by chord lines is a section: `{start_of_verse: Intro}` with its chord-only lines. A one-line italic note stays a note: `{comment_italic: instrumental: organ, last two lines of Bridge}`; the build bolds the label before the colon and any section name, which is any word or words equal to a label in the same source. A note's own chords are written in square brackets inside the comment, `{comment_italic: intro: [G] [C] [D] x2}`, and the build prints them bold, typeset as chords, on the same line. A comment inside a section that holds chords in square brackets prints them the same way, on a line of its own, a section's first comment included; a bracket that is not a chord is an error naming the section and line |
| Chord-only line | a line of chords and bars only: `[A] [E] \| [D]` |
| Key change | `{key: A}` before the section that changes; the build adds the `modulate to A` cue. A numbers chart names the distance instead, since it may be played in any key: `modulate up a half step`, `modulate up a whole step`, `modulate down a whole step`, or `modulate up 3 half steps` (decided 2026-12-08). A second `{key}` naming the key already in force is an error. Only the sections played in the new key are written after it, which need not be the whole song (decision D12). The second `{key}` follows the same rule as the first: a major key, and a minor one (`{key: F#m}`, `{key: Bbm}`) does not build, with a message naming the relative major (`A`, `Db`). A numbers chart counts each section from the `{key}` above it, so the new key's sections start again from 1. `build --key G,A` needs a source with a second `{key}`: the first key is for the sections before it and the second for those after; on a source with one `{key}` two keys are an error. `build --key G` on a source with two keys moves both by the same distance (a source in D then E, built with `--key G`, is in G then A) and the file is named with both keys. The ChordPro program accepts a second `{key}` in strict mode and numbers each section from its own key (probe P7). On a service line with a minor key, the keyed cue is the chart key's relative minor: `key Em,F#m` prints `modulate to F#m`, and with `capo 2` `modulate to Em`. Import reads a cue that gives a distance instead of a key (`modulate up a step`, `a step`, `one step`; a step with neither `half` nor `whole` is a whole step) on a keyed and on a numbers chart, and writes the `{key}` it gives, starting at the next section; a cue that gives neither a key nor a distance (`modulate & repeat`) stays a comment, with a note. `build --no-key-change` (and `no-key-change` on a service line) writes the whole song in its first key: no later `{key}`, no cue, one column. A verse that changes key half way is written as two sections with the same label, the second after its own `{key}`; a chart prints both, the second with the cue, and the lyrics sheets and `--no-key-change` join them into one verse, noted (2026-12-21 corrections spec, decision S8) |
| Congregation lyrics sheet (rules 3.2) | nothing extra: every section that has words once, the chorus in regular type, in the order each is first sung in the road map; a section the road map never names follows, in the order written. With no road map, the order written. A `Reading` section is printed in its place |
| Order of slides on the lyrics sheet | Worked out from the road map; nothing extra is written (below) |
| Arrangement | `{x_arrangement: blues}` in the arrangement's own file |
| Things a Word chart holds that ChordPro cannot (pictures, comments, highlights, colored or underlined text, links) | Not carried over. Import counts each kind it left behind and reports the counts; the Word file stays as the only copy |
| A tab in a Word chart | A tab on a chord line, or on the lyric line under one, makes import refuse the file, naming each such line (`lines 4, 7 and 12 hold tabs, so the chords cannot be placed; replace each tab with spaces and import again`), because the chords after the tab would land over the wrong syllables. A tab on any other line (title, authors, road map, label, comment, a lyric line with no chord line over it, footer) is read as one space and noted as guessed (`lines 2 and 9 held a tab, read as a space`). A lyrics sheet never refuses: its tabs are read as spaces and noted the same way. A text file's tabs are 8 columns. The notes name lines and quote no text |
| Repeat brace (`}` plus `last time x3`) | an annotation at the end of the block's last line: `[*} last time x3]` |

**Chords are letters in a reference key**, not numbers. `{key}` names the reference key. The
ChordPro program and other apps can then transpose and show the song, and numbers charts are
computed from it. Four rules keep that consistent with the house numbers charts:

- A source with chords always has `{key}`. A words-only source (imported from a lyrics
  sheet) need not: it builds lyrics sheets, and a chart build from it stops and says the
  source has no chords.
- `{key}` is always the major key whose 1 the numbers chart counts from, even for a song in a
  minor mode. A source that says `{key: Bm}` does not build: the message names the relative
  major to write instead. A carol in B minor is `{key: D}`, so its tonic is `6m`, as on
  its existing numbers chart. The ChordPro program numbers chords from the `{key}` root when
  it converts to Nashville numbers (`--transcode=nashville`), so `{key: Bm}` prints that chord
  as `1m` and disagrees with the house charts (probe P4). A service line is the one place a
  minor key is written (`key Em`): the chart is built in the relative major and its cues name
  the minor key (2026-12-18 service spec).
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
| `V` | the verse, in a song whose one verse is labeled `Verse` with no number |
| `C` | the chorus, labeled `Chorus`, or `Refrain` in a song that has no `Chorus` (`C1`, `C2`: `Chorus 1`, `Chorus 2`) |
| `P` | the pre-chorus, labeled `Pre-Chorus` or `Prechorus` (`P1`, `P2`: `Pre-Chorus 1`, `Pre-Chorus 2`) |
| `B` | the bridge |
| `E` | `Ending` |
| `O` | `Outro` |
| `I` | an intro or instrumental: no words, so no slide |
| `R` | a reading placed inside the song: a section labeled `Reading`. Each `R` takes the next `Reading` section in the order written, since a reading is not repeated; an `R` with no `Reading` section left for it stops the lyrics sheet and names the token, and `RR` is an error. Its text is printed on one slide of its own whatever its length (the four-line blocks below are for sung sections), in regular type, and on the chart under its label |

A letter with a number names the section labeled that way, of any kind: `B2` is
`Bridge 2`, `E2` is `Ending 2`. A `*` after a token names the section labeled with the same star (`C*` is `Chorus*`). A token that mixes plain and starred letters (`CC*`) is read letter by letter, `C` then `C*`, and is printed as written unless one of its sections is skipped.

A token repeated means that many times: `CC` twice, `BBB` three times, `BBBB` four; the
marker is `(Bridge x3)`, or the words with `(x3)` under them the first time.

**A token whose section is not in the source.** `I`, `E` and `O` (intro, ending, outro)
need no section, because on a chart these are often only a note ("ending: last line of
chorus"): with no section they make no slide, and the build says so. Any other token in the
table (`V2`, `C`, `B`, `P`) with no section means words are missing: the lyrics sheet stops
and names the token. Charts still build.

The table lives in `profile` and matches the rules document (2.2). It was filled in from a
survey of the catalog on 2026-12-05: 231 of the 431 `.docx` chord charts that survey looked
at have a road map line, and these tokens cover every one of them. `R` is used in one chart, a version of a well-known hymn
with Scripture readings between its sections. No chart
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
  `(Bridge x2)`, or the bridge's words with `(x2)`. Where the section is printed as more
  than one block, the `(x2)` goes under the last block.
- A section with no words makes no slide and no marker, whatever its token: an Intro, an
  Interlude or an Instrumental. The rules document's `[instrumental: blank slide]` line
  (3.1) is not produced by the build; a person adds it by hand where a blank slide is
  wanted.
- A chord line whose only words are a repeat count (`[C] | [G] x2`) holds no words, so it
  prints nothing on the lyrics sheets. A section made of such lines alone has no words.
- A section written out twice because the key changes (`Chorus`, then `Chorus` again in A)
  is one section here: its words are printed once, and `C` means that chorus. Two sections
  are the same when they have the same label and the same words, chords, capital letters
  and punctuation ignored. This holds for the congregation lyrics sheet too.
- Two sections with the same label and different words (a last chorus with a changed line)
  are not guessed at: the lyrics sheet stops, names the label, and says to label the second
  one `Chorus 2`, which the road map then calls `C2`. Charts still build.
- `--skip Bridge` removes the bridge's tokens first. Where a section is written twice,
  `--skip Chorus` drops only the first written copy from a chart (section 4.3); the lyrics
  sheet loses the chorus and its tokens only when every copy is skipped. When skipping a section leaves the chorus's token twice running where the road map did not have it, the road map is printed as it is, and a note says how many times running and in how many places; it is not closed up, since after a skipped bridge the chorus may be wanted twice.

A token that is not in the table is looked up in the song itself, because the section it
stands for is normally spelled out as a label on a chord chart:

1. In the song source: a section whose label has the token as its initials (`PC` is
   `Pre-Chorus`, `T` is `Tag`) or starts with it (`Int` is `Interlude`, `Tu` is `Turn`). One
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

**Syllable hyphens.** Old charts break a word with spaced hyphens to fit its chords:
`Is - ra - el`. Only a hyphen with a space on each side, between two word fragments on the
same line, is a spaced hyphen: import removes it and joins the parts, and reports where it joined words and how many,
never the words themselves (rule 7.1; decided 2026-12-08). A hyphen at the end of a line is left as it is and reported. This applies to
lyric lines only, never to the CCLI line, where ` - ` separates names
(`1982 Universal Music - Brentwood Benson`; 7 of the 251 lyrics sheets counted in the
2026-12-05 review have one, and none has a hyphenated word). A hyphen with no spaces
(`lorem-ipsum`) is part of the word and is kept. The song
source holds the plain word with chords inside it, `Is[Em]ra[F#m]el`, and the build decides
how to show crowded chords (decision D24): a chord sheet gets spaced hyphens where its chords
need them; a lyrics sheet, either kind, and the combined lyrics file always print the whole
word, `Israel`, since they are projected and have no chords to make room for.

**What the file must not hold:** service keys (they belong to a Sunday, in the service
description); a hymnal number, except as `{meta: hymnal CODE n}` naming the hymnal it belongs
to (one line per hymnal the song is in); and anything only one program understands except as
an `x_` directive.

The file holds the user's own licensed words. It lives beside the user's charts, never in the
code repository.

### 4.2 Library

A Python package with these modules. Each exists in prototype form except `chordpro`,
`service` and `files` (new) and the rules checks in `check` (only the PDF position check
exists).

| Module | Job | Prototype |
|---|---|---|
| `metrics` | Arial character widths read from the font files. A character in neither Arial nor Segoe UI Symbol is an error naming the character and its line, never a width of zero | `build_samples.load_widths` |
| `chords` | Parse a chord name; letters to numbers and back in any of the 12 major keys, keeping the written spelling; typesetting rules (superscripts, small words, flats) | `songkit.to_number`, `to_letters`, `build_1206.transpose` (partial, see below); `build_1205b.to_number` takes the degree from the letter name, so it keeps the written spelling (`A7/C#` in C is `6⁷/#1`) |
| `chordpro` | Read and write ChordPro: directives, sections, chords at letter positions, annotations, the `x_` directives of section 4.1. Writing then reading gives the same song back | none |
| `placement` | Turn "chord at this syllable" into spaces, with fine spaces and a minimum gap | `build_nbtb.gap_runs`, `songkit.chord_line` |
| `profile` | The sizes and page setup for regular, large print, lyrics, combined files, and the CCLI license number | hard-coded constants today |
| `docx_io` | Read a .docx into paragraphs, lines and formatted runs, resolving text with no size of its own from `styles.xml`; write one back | `build_large_print.read`, `run_xml`, `build_1206.source_lines`, `default_size` |
| `compose` | Chart, lyrics sheet, combined chords, combined lyrics, from a song source; the large print copy of a finished combined chords file | `songkit`, `build_songs.packet`, `build_large_print`, `build_1206.chart_segments` |
| `importers` | House chart (numbers or letters), loosely spaced Word chart, lyrics sheet, chords-over-words text; each produces a song source | `build_1206.parse` (charts in the rules' line order only), `build_1206.LABEL`, `build_songs.spaced`, `songkit.mono`, `build_1206.emmanuel_segments` (idea only; song-specific paths) |
| `fit` | Split lines too wide for the column; plan which column each song starts in; close up a column that is a line or two too long, then trim space when that saves a page (the two passes of section 4.4); keep a title with a hymnal number on one line (section 4.4). Built 2026-12-27 as the package `songsheets.fit` (`landing`, `steps`, `passes`, `rendering`); splitting wide lines and keeping a title on one line were already done in `compose` (`placement`, `compose.header.with_hymnal`, `compose.large_print`) | `build_large_print.split_wide`, `apply_breaks` |
| `check` | Compare a file with the rules; compare chord positions between two files | `verify_pdf.py` (PDF positions only); the rules checks have no code yet, and section 6 of the rules lists them |
| `compare` | Compare two rendered sheets chord by chord and line by line (`check --against`); also finds a difference of format (`format_difference`) and refuses a file with a page footer before anything is drawn (`refuse_footer`) | the comparison of `verify_pdf.py` |
| `service` | Read a service description; put its songs, readings and service sections in order for `compose`; make the song folder shortcuts (`.lnk`) | none; the prototypes typed each service in |
| `render` | Run LibreOffice and Ghostscript (and Word, when asked) in their own processes with a time limit: a `.docx` to PDF, page count, page images, character positions | parts of `verify_pdf.py` |
| `files` | The file-safety layer of section 7.2: write under a temporary name and rename, lock-file check, `_backups`, `--overwrite` | none |

`profile` is the one place that sizes and placement constants live (the 0.8 pt allowance,
the two-space minimum, the fine space sizes, the 65% superscript width). The rules
document and the code must agree; a test reads both and fails if they differ.

What the prototypes do **not** yet cover, so the modules must add it (each has a test in
section 12):

- Keys: `songkit.SCALES` (`songkit.py:53`) has only C, D, E, G and A, and `build_gitf.SCALES`
  only G and A. F, Bb and Eb charts are common in the catalog.
- Spelling: `songkit.DEGREES` (`songkit.py:39`) picks one spelling per pitch, so a sharp bass
  comes out as a flat (`A7/C#` in C became `A7/Db`).
- Qualities: `songkit.QUALITY` (`songkit.py:60`) knows seven named qualities and plain
  major; `to_number` fails on anything else, for example `m7b5`, `dim`, `aug`, `6`, `9`,
  `11`, `13`, `maj9`. It also reads a capital `M` as minor (`CM`), which the `chords` module
  must reject instead (section 12.1).
- Labels: `build_nbtb.LABELS` (`build_nbtb.py:66`) has only Verse 1-4 and Chorus;
  `verify_pdf.py:77` matches only Verse, Chorus, Bridge, Ending and Intro, and a line that
  starts like `V1-`. The rules document (2.3) lists eleven labels. `build_1206.LABEL`
  (`build_1206.py:48`) matches all eleven and is the starting point; it also matches
  `Refrain`, which is a label too since 2026-12-06 (a chorus; section 4.1) and is to be
  added to the rules document (section 13).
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

`sheets build` lives in `songsheets.commands.build`, with the drawing helper it shares with
`check` in `songsheets.commands.drawings`; `sheets import` lives in
`songsheets.commands.import_song`, with the round trip it shares with `sheets catalog` in
`songsheets.commands.round_trip`; `sheets large-print` lives in
`songsheets.commands.large_print` and writes with `write_planned` of `songsheets.commands.service`.
Commands are registered in `cli.COMMANDS`.

| Command | What it does |
|---|---|
| `sheets import <file> [--words <lyrics.docx>] [--as <file name>]` | Make a song source (`.cho`) from a house chart, a loose Word chart, a lyrics sheet, or a chords-over-words text file. With `--words`, the words come from that sheet and the chords from the file (the Emmanuel case). Prints anything it guessed and a count of anything it left behind (section 4.1). Where the folder already has a source (a file named `<folder name>.cho`; words only, say), import refuses unless `--as` names a second `.cho` to write, for a person to merge by hand; that file is not a source or an arrangement until it is renamed or marked. `--as` takes a bare file name ending in `.cho`, written in the folder of `<file>`; a name with a path or another ending, a name that already exists, and `--as` in a folder that has no source yet are each refused. A `<file>` that is not inside a song folder is an error. With `--words`, lines whose words do not match are reported by section and line number, without printing the words. `<file>` is a path to a `.docx`, `.doc` (converted to a `.docx` copy by LibreOffice) or `.txt` file. The source is named after the song folder as the Songs folder lists it; a folder named `<folder name>.cho`, or a `--words` that names a folder, is refused, and an existing source is found whatever its letter case. A numbers chart takes its reference key from the folder's newest plain keyed chart (decision D20); a lyrics sheet's kind comes from its name where the name settles it (2026-12-20 spec, decision B13); a chart is compared with the folder's lyrics sheet for lines the sheet divides in two; a large print or partial chart is imported with a warning. A chart read from a Word file is built again and compared with the original (the round trip), which is printed and never stops the import. A file in a version subfolder is refused. `<file>` and `--words` may be relative to the Songs folder: a relative path is looked for where the command runs, then in the Songs folder. A chord inside a word that sits where no syllable can start moves to the nearest syllable start, with a note a line; a key change written as a distance, authors beside the tempo, a starred road map token, a numbered verse line, `5^7`, trailing dots and the credits at the foot of a text file are read (2026-12-21 corrections spec, sections 1 to 4). Needs `SONGSHEETS_SONGS` and the CCLI license number. Exit status 0 when the source was written, 1 when refused. Details: `2026-12-21-sheets-import-design.md`. |
| `sheets build <song> [--arrangement blues] [--key G,A] [--numbers] [--lyrics] [--congregation] [--large-print] [--skip Bridge] [--as <file name>] [--no-key-change] [--repeat-chorus] [--out <folder>] [--overwrite]` | Write the requested Word sheets next to the source. `--key` takes one key, or two for a song that changes key. `--arrangement` picks the `.cho` of that song that holds `{x_arrangement: blues}`, in the song folder or a version subfolder; without it the song's own source is used. `--lyrics` is the slide lyrics sheet (rules document 3.1); `--congregation` is the congregation lyrics sheet (3.2): every section once, in the order each is first sung, the chorus in regular type, no slide-sized blocks and no repeat markers (section 4.1). `--skip` drops sections and adds the variant note to the name: `- G (no bridge).docx`. `--as` names the file to write when the usual name is taken (below). `--no-key-change` builds the charts in the song's first key throughout, with no cue and one column (the file name gains `no key change`); `--repeat-chorus` prints the chorus each time the road map comes to it (`chorus repeated`); both change the charts only, and are refused when no chart is asked for (`--no-key-change` and `--out` also when no sheet is). `--out <folder>` writes the sheets in another existing folder outside the Songs folder, for a trial. In a folder with no source it says "no song source; import one first". With none of `--key`, `--numbers`, `--lyrics` or `--congregation` it lists the sheets it could build and writes nothing. A `--skip` that leaves no section is an error. A chart build from a words-only source stops and says the source has no chords. `--large-print` builds the keyed or numbers chart in large print (14 pt), laid out again from the song source and named `(large print)`; it is refused with the lyrics options. |
| `sheets catalog [--dry-run] [--report <file>]` | Catalog conversion (section 4.5): give every song folder that has something importable a song source, write an arrangement for each version subfolder and each variant chart whose chords differ, and write a report. |
| `sheets service <service.txt> [--overwrite] [--discard-edits] [--hymnal <code>[,<code>] \| --no-hymnal] [--no-fit]` | Build the combined chords file, the combined lyrics file and the shortcuts. (The large print file is made from the finished one by `sheets large-print`.) It never imports: a song with no source stops it, and the `service-files` skill imports that song first. The one exception is a `chart:` song (section 4.4), which needs no source unless the lyrics file must print its words. It needs `SONGSHEETS_SONGS`, which must be a full path (section 10). `--overwrite` replaces an older build of a file, and a shortcut that points elsewhere, after a backup; a file edited by hand since it was built is replaced only with `--overwrite --discard-edits` (section 7.2); `--discard-edits` without `--overwrite` is refused. A file that would be refused at write time (Read-only) stops the run before anything is written, with every flag. `--hymnal <code>` or `--no-hymnal` overrides the hymnal setting (section 4.4). It prints each Word file's page count as OnlyOffice draws it, and warns when no program gives one. |
| `sheets large-print <chords.docx> [--layout <file.json>] [--overwrite] [--discard-edits] [--no-fit]` | Make the large print copy of a finished combined chords file, beside it (section 4.4, "Large print from the finished file"). Column breaks come from `large-print.json` beside the file, or from `--layout`; with neither, `fit` chooses them (`--no-fit` builds the copy without that). A copy already there is judged, backed up and replaced as `sheets service` does with its own files (section 7.2). |
| `sheets hymnal-index <CODE> --from <page>... [--overwrite]` | Make a hymnal's index from listing pages saved from hymnary.org in a browser (`https://hymnary.org/hymnal/<CODE>`, then each `?page=N`). Never goes on line itself. `<CODE>` is a short word, the same rule as a hymnal code in a service (section 4.4): a letter, then letters or digits, up to 12 in all, and not `none`; any other code is refused and nothing is written. A saved page must be UTF-8, or the run stops and names the page. Writes `<Songs>/__About, Other/Hymnals/<CODE>.tsv`, sorted by number; replaces an index that differs only with `--overwrite`, after a backup. The listing parser was checked on 2026-12-18 against three real TWC pages saved from hymnary.org (all 300 hymns read, none skipped); hymnary.org's robots.txt allows these pages (5 seconds apart), and its security check refuses pages fetched by a script, so they are saved from a browser. |
| `sheets paragraphs <notes file>` | List the paragraphs of a service's notes file for the `service-files` skill to copy from: each paragraph's number, its first two words and its hash, and nothing more of its text (rule 7.1). With a range, `sheets paragraphs <notes file> 4-6`, it prints the one hash for those paragraphs together, in the form a service description takes, `paragraphs 4-6 @3f9a` (section 4.4). It reads the file and writes nothing. |
| `sheets check <file.docx> [--against <other.docx>] [--all] [--pages]` | Report rule breaks and the page count; with `--against`, list each chord that moved more than 0.8 pt, give the largest move, list a cue's words that moved and count them apart from chords, and count the smaller ones (`--all` lists those too); with `--pages`, also write page images for a look, into a new temporary folder whose path it prints, never into a song or service folder. The rule set depends on the kind of sheet, which is taken from the file name (section 6), except that a plain `- lyrics` beside a `- PPT lyrics` sheet is a congregation sheet (2026-12-20 spec, decision B13); the output says which kind was assumed, and why. A page header added by hand, and any footer beyond the one default footer (first-page, even-page or a second default one), are counted as things the file holds that the toolkit cannot carry, and break rules document 1.2 item 3. Exit status: 0 the sheet passes and, with `--against`, is the same as the other file; 1 rule breaks were found or, with `--against`, the two files differ, so a script can test "is it the same" from the status alone; 2 the file could not be checked or compared (decided 2026-12-08; the `--against` part decided 2026-12-11). |
| `sheets meta <song> [--arrangement blues] [--ccli N] [--copyright TEXT] [--composer TEXT] [--hymnal "TWC 77"]` | Set copyright details and a hymnal number in the song source, after copying it into `_backups` (section 7.2). At least one of the four options is needed. `--hymnal` takes a hymnal code and a number of digits and sets the `{meta: hymnal TWC 77}` line, as section 4.1 says. Without `--arrangement` it changes the song's own source (adding a line it lacks) and every arrangement file of the song, in the song folder or a version subfolder, that holds a line named (never adding one), so an arrangement does not keep an old copyright line; with it, only that arrangement (adding a line it lacks). It changes only the lines named, keeping every other byte, and does not touch built Word files: build again to get sheets with the new line. `--ccli` takes digits only; a leading `©` in `--copyright` is left off; a value holding `CCLI` is refused. A source the change would leave the same is not written and not backed up. In a folder with no source it says "no song source; import one first". Details: `2026-12-20-sheets-meta-design.md`. |

There is no `reformat` command: reformatting an old chart is `import` (if the folder has no
source yet) and then `build`, which with `--as` writes the new chart beside the old one
(below).

`<song>` is a song folder's name, matched in full, without regard to capital letters, never
by its first words and
never with anything in parentheses removed: `Forever` and `Forever (Johnson)` are two songs.
A name found in two places (once in `Songs`, once in a container folder) is an error that
lists both. A song's files do not always start with the folder's name
(`Christmas songs/Emmanuel, Emmanuel/Emmanuel - PPT Lyrics.docx`), so lookup goes by folder,
never by file name.

A **song folder** is a folder directly inside `Songs`, or directly inside one of the
**container folders** named in `profile` (`Christmas songs` and `Psalms` today). Folders whose
names start with `__` are neither. A container folder is never a song folder itself:
`build Psalms` is "no such song", and the catalog gives it no row. Containers are searched
one level down and do not nest, so a container inside a container is an ordinary song
folder name. A `mashup...` folder directly inside a container is a song folder like any
other folder there.

A folder inside a song folder whose name starts with `mashup`, in any letter case
(`mashup- Lorem + Ipsum Dolor`, `mashup of Psalm 1 & Sit Amet`), is a song
folder of its own (decision D26). It gets its own song source, named after it, and is
built and named in a service description by its full folder name, like any other song. It
is independent of the songs it is made from: a change to their sources does not reach it.
The prefix is kept in `profile`. Mashups do not nest: a folder inside a mashup folder is
not a song folder.

Any other folder inside a song folder is never a song of its own, because everything in a
song folder is the same song (decided 2026-12-06). It is one of two things:

- A **version subfolder**: it holds at least one chart (`Karen version`,
  `Reharmonization`). It is an arrangement of the parent song, named after the subfolder.
  The catalog conversion writes its source inside it, `<subfolder name>.cho`, holding
  `{x_arrangement: <subfolder name>}`, read from the chart that section 4.5's order picks
  among the subfolder's own files. It is built with
  `build <song> --arrangement "Karen version"` and named in a service description the same
  way, and its sheets are written inside the subfolder, beside its source.
- A folder never read: one on the list in `profile` (`__MACOSX`, `thumbnail`, `CCLI docs`
  and `_backups` to start with), or one that holds no chart. No command looks inside it.

The catalog report lists every subfolder and what was done with it, and the dry run shows
the same before anything is written, so the list in `profile` can be corrected first and a
mashup named some other way ("medley") is seen there as a version, not lost. Version
subfolders do not nest: a folder inside one, or inside a mashup folder, is not read.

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
write, with the same code as `check --against` (but a chord's spelling counts here: `6-9` and
`69` differ; 2026-12-31 chord sizes spec, section 3.1), and prints what differs: "the existing file
differs from this build: 3 chords moved, 1 line changed" (or "is the same"). That code
compares rendered files, so `build` first writes the new chart to a temporary folder and
renders both. Then it
proposes a new name and writes nothing over the old file. The name it proposes is the
usual one with a space and `(new)` before the file type, `<Song> - G (new).docx`; when that
name is taken it proposes `(new 2)`, `(new 3)`, and warns that several `(new)` copies
already exist and their names want tidying (decided 2026-12-08). To write the new
chart beside the old one, run the same build again with `--as "<Song> - G (new).docx"`, or
any other name. `--as` takes a bare file name ending in `.docx`, written in the folder the
sheet would go in; it is for a build of one sheet. It refuses a name with a path in it, a
name that already exists (unless `--overwrite` is given and the file is one `build --as` wrote and nobody has edited since: section 7.2), and a build that asks for more than
one sheet. Nothing on this path renames or deletes a file. This is how a hand edit made in
Word is noticed before it is left out of a new chart (decisions D1, D25); it stores nothing
in the files and works on charts made before the toolkit existed. A difference can equally
come from a change to the song source; the person decides which copy is right. A difference of
format alone (a size, bold, the page setup) counts too (2026-12-20 spec, section 4).

A lyrics sheet is compared the same way, by its lines, whatever its kind: a probe of the
real sheets on 2026-12-20 found no content rule that tells an old congregation sheet from a
slide sheet (2026-12-20 spec, decision B3), so `build` does not guess; the difference is
printed, at most 12 lines, and a `(new)` name proposed. In a folder that holds a
`- PPT lyrics` sheet the names settle it, as the rules document says: there `- lyrics.docx`
is the congregation sheet and `PPT lyrics` the slide sheet, and `build` compares each with
its own kind and never names a new slide sheet `- lyrics` (2026-12-20 spec, decision B13). The importer still names the kind it
found, by repeat markers and block length, and finds a chorus only by bold (decision B11
there). Where a folder has more than one slide sheet (two `PPT lyrics` variants, say), the
most recently saved is used; a `- lyrics` beside a `PPT lyrics` is the congregation sheet
(decision B13 there), not a second slide sheet; the other lyrics files are listed by `sheets catalog` in its report
(section 4.5), not by `build`.

`service` writes several files for one Sunday. It works out every file first and judges
each one against what is already in the service folder:

- **missing**: it will be written;
- **there and the same**: left alone, and said to be the same. A Word file is the same
  when the comparison above finds no difference; a shortcut is the same when it already
  points at the right folder (the song folder, or the version subfolder that holds the
  arrangement's song source). A Word file the tool wrote is the same when its content
  matches; one that matches in content but holds other bytes (an editor saved it again) is
  the same too, but is not recorded (section 7.2);
- **there and different**: the whole run stops before anything is written. It names each
  such file and says how it differs from the new build (for a shortcut, where it points; for
  a Word file, only the lines that differ, with a legend of which side each is from).

A file the run would replace but could not (Read-only, or a `_backups` that is a file) stops
the run too, before the first file is replaced and with every flag, and the message says why
(decided 2026-12-18); the person clears the cause and runs again. So does a service folder
that cannot be listed for lock files: it is reported, and nothing is written.

So a run that was stopped after two of its three files can be finished by running it
again, and a second run with nothing changed writes nothing. When a file differs, the
person renames the old file, or runs again with `--overwrite`, which replaces an older build
of a combined file and a shortcut that points elsewhere, backing each up first (section
7.2). A combined file edited by hand since it was built is replaced only with `--overwrite
--discard-edits` (section 7.2), and `--overwrite` alone stops at it. A service folder
therefore never holds files from two different builds under their normal names. A lock
file beside any output that would be written stops the run the same way.

After the writes the run prints each Word file's page count as OnlyOffice draws it (as
LibreOffice draws it, and says so, when OnlyOffice is missing). When neither gives a count,
it warns, naming the file, `no page count (OnlyOffice and LibreOffice gave none)`; the files
are still written and the run still succeeds.

**Names for new files.** A new sheet takes the name the folder's existing charts or lyrics
sheets start with (`Lorem Ipsum - #.docx` in `Lorem Ipsum Dolor Sit Amet`): the start is
taken from the most recently saved of them, split at its last ` - `. In a version subfolder
with none, it is the song folder's; where there is none to follow, the folder's name (never
a version subfolder's; decision B7 of the 2026-12-20 spec, `sheet_names.name_start`). Only
that first part, the text before the last ` - `, comes from the folder's files; what follows
it is fixed by the rules document and decision D7 (`<Song> - #`, `<Song> - G`,
`<Song> - D,E`, `<Song> - lyrics`, `<Song> - lyrics (congregation sheet)`), whatever the
older files in the folder are called. The song source is always named after the folder. A
variant note goes in parentheses after the key, `#` or `lyrics`, as the rules document
says (5): an arrangement gives `- G (blues).docx`, and skipped sections are listed
together, `- G (no bridge, no chorus 2).docx`. Several notes share one pair of
parentheses, separated by commas, always in the order arrangement, skipped sections, large
print: `- G (blues, no bridge, large print).docx`, `- # (large print).docx`,
`- lyrics (blues, no bridge).docx`. The congregation sheet's own note comes first:
`- lyrics (congregation sheet, no bridge).docx`.

Where two files in a folder were saved at the same time to the second, "the most recently
saved" is the one whose name comes later in alphabetical order, so the choice is the same
on every run.

### 4.4 Service description

A short text file per Sunday, in the service folder. Readings are referenced, not typed by the
tool: their text is taken from the file the user wrote them in.

```text
date: 2026-11-22
readings-from: 2026-11-21 Lyrics.docx

item CTW | reading Psalm 97:1a, 6, 9 CSB | paragraphs 2 @3f9a
song Lorem Ipsum | key D
reading Psalm 97:10, 12 CSB | paragraphs 5 @0c71
song Dolor Sit Amet | key D,E
song Consectetur (Adipiscing Elit) | key E
reading Psalm 57:1-2, 10-11 ESV | paragraphs 9-10 @a40e
song Sed Do Eiusmod | key G,A | note: capo 2
item Prayer
song Tempor Incididunt | key C | chart: alt. 2
item Communion / Offering / Sermon
song Ut Labore | key E
item Benediction | reading Romans 5:8, 11 NIV | paragraphs 14-15 @d2b8

hymnal: TWC
lyrics-file: skip last 3 songs
```

The grammar. Each line is a kind (`date:`, `readings-from:`, `hymnal:`, `church:`, `song`,
`item`, `reading`, `lyrics-file:`), then its value, then options separated by ` | `. A line
that starts with `#` is a comment and is skipped. `church:` names the church; the combined
files print it after the date. (Changed 2026-12-31, large print chord sizes design.)

**Service sections (`item`).** Prayer, Communion, Sermon, CTW (call to worship) and
Benediction are all service sections. An `item` line is the section's heading, printed
bold, and it can carry:

| Option | Meaning |
|---|---|
| `note: <text>` | Supplemental text after the heading in regular type: the presenter's name, the sermon's text or title. `item Sermon \| note: Lorem Ipsum, Romans 8`. |
| `reading <reference> <translation>` | A Scripture reading that goes with the section. Printed as the rules document's reading heading (3A item 4): `Benediction:` then the reference, then the translation. The last word must be a known translation code (`ESV`, `CSB`, `NIV` and others), in any letter case; a line that does not end with one is an error (decided 2026-12-08). |
| `paragraphs 4-6 @3f9a` | Where the reading's text is in the `readings-from` file (decision D18), with a short hash of that text. |
| `text: <text>` | The reading's text given directly, for a reading that is not in the notes file (the 2026-12-06 benediction was given in chat). This is the one place Scripture text sits in a service description, which is a user file in the service folder and never in the repository. |
| `not-in-lyrics` | Keep this reading out of the combined lyrics file; the combined chords file still prints it. An error with `lyrics-heading`, and on an `item` with no reading. |
| `lyrics-heading` | Print this section's heading in the combined lyrics file too (below), as a bold paragraph of one line, above the reference's paragraph. No value. `item Responsive Reading \| reading Psalm 100 ESV \| paragraphs 7 @91c2 \| lyrics-heading`. |

A bare `reading` line is a reading with no section of its own; it prints under the heading
`Reading:` and takes the same `paragraphs`, `text:`, `lyrics-heading` and `not-in-lyrics` options.
A bare reading that has a part for the congregation (a paragraph of its text that starts
with `All:`) is a responsive reading, and prints under `Responsive Reading:` instead (rules
document 3A item 4, amended 2026-12-21). A section an `item` line names keeps its own heading
whatever its reading holds; an `item Reading | reading ...` line, written with that
capital, is the same section as a bare reading and follows the rule. The combined lyrics file is unchanged: it prints no section
heading, and the bulletin command tells a responsive reading by the `All:` line.

**What the combined lyrics file prints besides songs** (decided 2026-12-06). Every
reading, with its reference and translation as the line above its text, and no section
heading: no `CTW:`, `Benediction:` or `Reading:`. A service section with no reading
(Prayer, Sermon, Communion) is not printed at all. A heading is printed only on a line
that carries `lyrics-heading`, for a heading that tells the congregation what to do, such
as `Responsive Reading`. This follows the user's practice: of 130 past service lyrics
files looked at on 2026-12-06, 100 hold a reading, 59 of those have no section heading at
all, and the one heading used often is `Responsive Reading`, in 29 files. The combined
chords file is not changed by this: it prints every heading, as before.

The size of a reading's translation code and of the date line that starts a combined file
are part of the sheet's profile (`translation_pt` and `date_pt`), not constants: the packet
is 10 pt and 12 pt, the packet lyrics sheet 11 pt and 12 pt, and the large print packet
10 pt and 14 pt (rules document 2.6, rows added 2026-12-18 from the user's large print
packets). A profile with no such size cannot build a combined
file, and says so.

**The CCLI line of every song** (amended 2026-12-18; section 4.1 has the row). It is
`CCLI Song # <number>`, then `©`, then the copyright text. Three rules apply to every song's
line, in every sheet that prints it (keyed charts, lyrics sheets and both combined files):

1. A `©` or `(c)` that the `{copyright}` text starts with is not printed twice: the line
   adds one sign.
2. When the source has a `{year: YYYY}` directive and the copyright text does not already
   hold that year, the year goes in front of the text: `{copyright: X}` with `{year: 2001}`
   prints `© 2001 X`. (Before this, `{year}` was ignored.) With no copyright text, `{year}`
   prints nothing.
3. Some sources hold a whole pasted CCLI line in `{copyright}` (`CCLI Song # <number>`, a
   sign, the publisher with `(w. by ...)` authors, `CCLI License # <number>`). It is read
   apart: the number is used when there is no `{meta: ccli}`, the `CCLI License #` part is
   dropped (the footer holds it), and the rest is the text, so the line prints once as
   `CCLI Song # <number> © <year> <text>`. A copyright that only mentions the license in its
   text (`0000 CCLI License Lorem`) is kept whole.

A pasted chart's own CCLI line is cut before `CCLI License #`, and a space, `;`, `,`, `|` or
a dash just before it goes too.

Every heading there is a paragraph of one line: a reading is its heading (reference and
translation, bold) with no space after it, then its text as the next paragraph; with
`lyrics-heading`, the section heading is its own bold one-line paragraph above the
reference's. The bulletin command (a separate project) tells a reading from a song by that
shape (an all-bold first line with more lines after it is a song), and stops when the file
has song words and no license line in its footer, so the lyrics file carries the same
footer as the chords file. A line the congregation reads starts with a bold `All:`; its
text is regular type when the leader reads one part and everyone the next (rules document
3A item 5, amended 2026-12-17).

In the combined chords file a reading's heading and its text share one paragraph, as the
2026-12-17 prototype made it; rules document 3A item 2 reads as two paragraphs. The rules
document is final (decision D15), so the user settles which.

`paragraphs 4-6 @3f9a` says which paragraphs of the `readings-from` file hold the text, and
carries a short hash of that text as it was when the line was written. `service` checks the
hash before using the paragraphs. If the notes file was edited so the numbers now point at
different text, it stops and names the reading; it never pulls in the neighboring
paragraphs. The hash is of the text; no text is stored. (The paragraph numbers and hashes
in the example above are made up.)

Every reading, on an `item` line or on its own, carries exactly one of `paragraphs` and
`text:`. One with neither, or with both, is an error that names the reading, and nothing
is written. A **paragraph** is a paragraph of the `readings-from` file that is not empty
or only white space; they are numbered from 1 in the order they appear. `paragraphs 4` is
one paragraph and `paragraphs 4-6` is three. A range past the end of the file, a range
written backwards (`3-2`), and `paragraphs` with no hash are each an error naming the
reading. The hash is the first four hexadecimal digits of the SHA-256 of the named
paragraphs' text: each paragraph trimmed, every run of white space turned into one space,
the paragraphs joined by a line feed, encoded as UTF-8. `sheets paragraphs` (section 4.3)
prints the numbered paragraphs and their hashes for the skill to copy from, so nobody
types a hash.

The `readings-from` file is a `.docx`, `.txt` or `.md` file (decided 2026-12-08). In a
`.docx`, a tab character is read as a space, so `1<tab>Lorem` and `1 Lorem` hash the same;
text in tables is not numbered, and `sheets paragraphs` says when a file has a table
(readings are never kept in tables). In a `.txt` or `.md` file a paragraph is a run of
non-blank lines, its lines joined by a space; Markdown is read as plain text, so a heading
line is a paragraph of its own.

**Songs (`song`).** The song folder's name, then:

| Option | Meaning |
|---|---|
| `key D`, `key D,E` | The service key, or the two keys of a song that changes key. `key Em` and `key C#m` are minor: the chart is built in the relative major (G, E) and its cues name the minor key. The minor spellings are Cm, C#m, Dm, D#m, Ebm, Em, Fm, F#m, Gm, G#m, Am, Bbm, Bm. The two keys of a key change must have different chart keys: `key Em,G` and `key D,D` are refused. |
| `arrangement blues` | Which song source, as `build --arrangement`. |
| `capo 3` | The one way to set a capo: builds the chart in the key three half steps below the service key, with the cue `capo 3 (Bb)` on the road map line. `key Bb \| capo 3` gives a G chart. With a minor key the cue names it: `key Em \| capo 2` gives an F chart and `capo 2 (Em)`. |
| `note: <text>` | A cue printed as written on the road map line. It changes nothing else. A note with the word "capo" in it, like `note: capo 2` above, prints the words, leaves the key alone, and makes `service` warn that `capo 2` is the option that changes the chart. |
| `chart: <variant>` | Do not build this song. Paste the existing chart in its folder whose name carries that variant note (`- C alt. 2.docx`), with its license number moved to the footer. Its number is whatever it already shows; the hymnal number is not added. The song needs no song source for this: with none, the song folder's name is its title, and the hymnal index is searched by that name. The combined lyrics file needs a source only when it must print the song's words, that is, when the song is not left out by `lyrics-file:` and has no hymnal number, or has a `words` option; then the run stops with `needs a song source for its words in the lyrics file; import one first`. `roadmap` and `skip` change only the song's words in the lyrics file; the run notes that the pasted chart keeps its own road map. When its words are not printed (a hymnal number, or the `lyrics-file: skip last N songs` tail) the run adds the note `its words are not printed, so the road map is not used`, and the road map is neither checked nor applied. |
| `skip Bridge` | Drops sections, as `build --skip` does. |
| `no-key-change` | The chart in the song's first key throughout, as `build --no-key-change`. It takes one key: `key A \| no-key-change`. `key A,A` is refused, and so is any second spelling of one key (`key F#,Gb`: two keys with one chart key); the message names this option. An error on a `chart:` line. |
| `repeat-chorus` | The chart prints the chorus each time the road map comes to it, as `build --repeat-chorus`. An error on a `chart:` line, as `no-key-change` is. |
| `roadmap V1-V1-C` | The song's road map for this service, in place of its `{x_roadmap}`. Sections it never names (by group) are dropped from the chart and the lyrics file, each with a note; skip applies after it. A token that names no section stops the run. |
| `words V2-C` | The sections whose words the combined lyrics file prints, as road map tokens, built from the source as written. A song with a hymnal number keeps its title-and-number line and prints them under it. The chart is not changed. An error on a song `lyrics-file:` leaves out, with `chart:` and `roadmap` together, and for a token whose section is missing or dropped by `skip` (2026-12-31, `2026-12-31-two-hymnals-design.md` section 4). |
| `hymnal 140`, `hymnal GS 140` | A one-off hymnal number for the chosen hymnal, or for the one it names, printed after the title in the combined chords file: `Emmanuel  (140)`, and only when a hymnal is chosen. Used when the congregation sings from a hymnal; the combined lyrics file then holds a title-and-number line for the song in place of its words, unless `words` asks for some. Details below. |

`lyrics-file:` takes `none`, or `skip last N songs` for songs the congregation sings from
memory. An `N` larger than the number of songs is an error naming the line.

**A title with a hymnal number.** A title never wraps (rules document 3A item 6b): if title
and number don't fit on one line of the column, the number moves to the start of the
authors line, `(130) Charles Wesley, ...` in regular 12 pt; if the title alone still doesn't
fit, it is set in bold 14 pt. `fit` measures the title with the Arial widths in `metrics`
against the column width. The user did this by hand for a hymn with a long title
on 2026-12-05 (bold 16 pt plus two spaces and `(130)`, wrapped in the 3.8 in column).

**Fitting in two passes** (rules document 3A item 9; refined by the user on 2026-12-09 from
the hand edits to the 2026-12-13 large print file, which went from five pages to four).

*First pass: every song at the top of a column.* `fit` starts each song at the top of a
column with a column break (decision D5) and keeps it in one column where it can. A song too
long for one column is divided at a section label. By default a section's heading is on its
own line and its reading text starts on the next. When a column is a line or two too long,
`fit` may close up, in this order, before it moves a song to another column:

1. Start a section's reading text or note on the same line as its heading, removing the
   line between them.
2. Remove the small blank lines at the edges of a song's chart: the spacer after its header
   lines and the spacer before its CCLI line.

*Second pass: shorten only to save a page.* `fit` then looks at the rendered result. If the
last page is less than half full and there is white space earlier in the file, it trims
space one step at a time, rendering after each step, to bring the page count down by one.
It stops as soon as the count drops. If the count cannot drop within the limits below, it
puts back the first-pass layout and reports that it did. The steps:

1. Line breaks inside readings, the prime candidates: a reading's lines are run together as
   prose, and a lead-in sentence goes on the same line as the quotation. A reading the
   congregation reads together may have its short lines joined too.
2. After that, as needed and in no fixed order: let a song start under the item before it
   instead of at the top of a column (its column break is removed); and the two close-ups
   of the first pass, wherever they were not already used. Where a reading heading is too
   long for one line, abbreviate a book name in its reference (`2 Cor.`); since 2026-12-31
   the build does this for every file, before any fitting. Where a song's CCLI
   song line and license line are printed apart, join them on one line with a semicolon.

*Limits, in both passes.* A chord line is never separated from the lyric line under it, by
a column or a page. A verse is not split across a page boundary where that can be avoided;
it may be when that is what saves the page. No line inside a song's sections is removed.

`fit` reports each line it closed up, each reading it ran together and each song it moved
off the top of a column.

The column starts expected of the 2026-11-22 and 2026-12-06 files in section 12 were
measured before there was a second pass. Whether the second pass would change any of them
is not yet known; it is measured when `fit` is planned, and those rows are corrected then.

Built 2026-12-27: `fit` is the two passes above as one render-and-adjust loop, and the numbers (what counts as "a line or two", the 37 and 26 renders and the 300 seconds), the lone last column and what is not built (the CCLI semicolon join among it) are in `2026-12-26-fit-column-fitting-design.md`. In the combined lyrics file a song is never divided (decision F16): dividing it makes two paragraphs, and the bulletin command would not read the second as the song's words.

Changed 2026-12-31: whether a page can be saved by letting songs start under the item before
them and run on into the next column is worked out by a column planner, whatever the last page
holds, and checked by one render (`2026-12-31-fit-hand-compaction-design.md`). It takes the place
of the song step of the second pass. The bounds are 45 and 29 renders.

**Large print from the finished file** (built 2026-12-23). `sheets large-print <chords.docx>`
makes the large print copy from the regular combined file, not from the song sources. It takes
the place of the session scripts `build_large_print` and `lp_1220`, whose results it was compared
with. It uses `docx_io`, `metrics`, `profile`, `placement.fill_gap` and the writing half of
`sheets service`. It does not use `placement.layout_line`, which adds spreads and hyphens to plain
words: a finished file's lines already have theirs. Where columns break is read from a
`large-print.json` beside the file when there is one, and it wins; without it `fit` chooses (2026-12-27). An entry there names a title, a
label, a note or the CCLI line, never a line of words or chords; one that finds no place stops
the run. `docs/examples/large-print` holds a file before and after. Section 5 rule 5 still holds for
`build --large-print`, which will lay a song out from its source.

**Findings from the 2026-12-20 service, for the `fit` and large print plans.** (1) A last
page holding one column of text that cannot reasonably be compacted into the page before
goes in the right-hand column, with one more column break in front of it (rules document 3A
item 9e). (2) `fit` renders with OnlyOffice, where the user prints: LibreOffice drew the
2026-12-20 large print file on five pages and OnlyOffice on six. (3) After every change that
moves text (a footer line, a column break, a size), look again at the last page for a few
stray lines. (4) A header note line too wide for its column at 14 pt is set at 12 pt (rules
document 2.7 item 1). (5) A spacer above a section may be set one point smaller to pull two
hanging lines back. (6) A repeat cue joined to the chord line under it comes first on the
line and may drop the word 'then'.

**Laying out the combined lyrics file** (rules document 3A items 11a to 11c; from the
user's hand edits to the 2026-12-13 lyrics file, added 2026-12-09).

1. A song printed in full starts at the top of a column, with a column break, and is not
   split across columns: the first pass above. (Changed 2026-12-31: when it saves a page, a
   song may start under the item before it, whole in its column.)
2. The second pass runs the other way. When the page count is already as low as it can go
   and there is room to spare, `fit` adds space instead of trimming it: one blank line at
   the text size before each reading's reference line and each hymn title, so the white
   space is not left in one block at the end. It adds them only while the page count stays
   the same, and reports how many it added.
3. A note meant for whoever builds the slides, such as `[instrumental: blank slide]`, is
   never printed in a combined lyrics file. The build does not produce that line
   (section 4.1); where a person has added it to a song's slide lyrics, the combined
   lyrics file leaves it out and the song's own slide lyrics sheet keeps it.

#### Which hymnal, and when numbers print (decided 2026-12-17)

Hymnal numbers are printed, in either combined file, only when a hymnal is chosen, by its
short code (`TWC`). Which hymnal a service uses is decided by the first of these that says
anything. Since 2026-12-31 each may list several, separated by commas (`hymnal: TWC, GS`);
`2026-12-31-two-hymnals-design.md` has the details.

| Order | Where | Written as | Turns numbers off with |
|---|---|---|---|
| 1 | The command line | `--hymnal TWC` | `--no-hymnal` |
| 2 | The service description | a line `hymnal: TWC` | `hymnal: none` |
| 3 | The church's defaults file | `service-defaults.txt` in the service folder or any folder above it, holding `hymnal: TWC` | `hymnal: none` |
| 4 | Nothing says | | no numbers are printed |

The nearest defaults file wins: the one in the service folder before one in its parent.
Only one is read. `--hymnal` and `--no-hymnal` together are refused.

A song's number in the chosen hymnal is the first of, in this order: the service line's
`hymnal <n>` (`hymnal <book> <n>` where several are listed); the song source's `{meta: hymnal <CODE> <n>}`, one line per hymnal (the code
is compared without regard to capital letters); and third, the hymnal's index,
`<Songs>/__About, Other/Hymnals/<CODE>.tsv` (UTF-8, one hymn a line: number, first
line and tune, tab-separated; made by `sheets hymnal-index` from listing pages saved
from hymnary.org, and the user's own file, outside the repository). A song whose
title equals a hymn's first line, letters and digits only, takes that hymn's number,
and the run prints the `{meta: hymnal CODE n}` line to add to the song source. A title
that only starts a first line gets a note with a guess, never a number.

What prints: with a hymnal chosen, a song with a number prints it after its title in the
chords file (`Lorem Ipsum  (140)`, or `Lorem Ipsum  (TWC 140)` when several hymnals are
listed) and is a title-and-number line in the lyrics file (`Lorem Ipsum  #140`) in place of
its words, or above the ones a `words` option asks for; a song with no number is not in the hymnal. With no hymnal chosen, a
service line's `hymnal <n>` prints nothing and the run says so. A hymnal song that
`lyrics-file: skip last N` leaves out keeps its title-and-number line in the lyrics file
(the option governs words, not the line; the bulletin command takes a hymn's printed title
from that line, matched by number). A pasted `chart:` is pasted as it is: it is not given
the hymnal number, and the run notes that.

The defaults file is plain text, UTF-8, `name: value` lines, `#` comments, and `hymnal`,
`church` and, since 2026-12-31, `hymnal-acronym` (`hymnal-acronym: GSC GS`: the code in song
sources, then the acronym printed) are the names known. It is read on every run, whatever chose
the hymnals. (Changed 2026-12-31, large print chord sizes design.) It is kept in the
church's own folder, so another church's services are not given its hymnal, and never in the
repository.

Every run's first line says which hymnal was used and where the choice came from.

A hymnal code, wherever it is written (`--hymnal`, a `hymnal:` line, a defaults file), is a
short word: a letter, then letters or digits, up to 12 in all. `none` is a setting, not a
code. A bad `hymnal:` line in the service description is reported with its line number
(`line 3: hymnal: ...`). A number taken from a hymnal's index must be plain digits (ASCII
`0` to `9`): any other value (`133a`) is not printed, and a note says that row of the index
needs fixing; a hymnal number written in a song source or on a service line has the same
rule.

A second `{meta: hymnal CODE n}` line for the chosen code is an error; so is a hymnal line
not written as code and number, and a number that is not a whole number. Only lines before
the song's first section are read, because ChordPro keeps one inside a verse as a line of
the verse.

### 4.5 Catalog conversion

`sheets catalog` gives every song folder that has something importable a song source, once.
It never edits or deletes a Word file, and it never replaces a song source that already
exists. No placeholder files are written (decided 2026-12-05): a folder with nothing to
import simply has no `.cho`, and the report says why.

**Which file is read** (decided 2026-12-06). A folder often holds several kinds of file,
and the conversion makes one song source, so it reads one of them. It takes the first of
these that the folder has:

1. **The numbers chart** (`- #`). With several, the most recently saved.
2. **The most recently saved chart in a key** (`- G`, `- D,E`, `- C alt. 2`).
3. **A text file of chords over words.**
4. **A lyrics sheet**, only when the folder has no chords at all. The source then holds
   words only. It is still worth having: a service's combined lyrics file and the slide
   lyrics sheet are built from it. The slide lyrics sheet (`PPT lyrics` or `- lyrics`) is
   read if there is one, the most recently saved of several, else the congregation sheet;
   the other lyrics files are listed.
5. Otherwise nothing: a PDF only, shortcuts, notes. No source; listed with the reason.

So any chart with chords wins over a words-only sheet. Within steps 1 and 2:

- **Large print and partial charts are passed over** (`(large print)`, `chorus only`,
  `short`, `(no bridge)`, `compact`), because a large print chart would put its cut lines
  into the source for good and a partial chart would lose sections, and the round trip
  would not notice, since it compares against the same file. One of them is read only when
  the folder has no other chart with chords, numbers charts before keyed ones; the report
  then says what the source is missing.
- **An old `.doc` chart counts like any other chart.** A copy is converted to `.docx` with
  LibreOffice in a temporary folder and that is read. File types are matched in any case
  (`.DOC`). Tested on 2026-12-05 on copies of all 19 `.doc` files in the catalog: every
  one converted; each is already in the house shape (Arial, one paragraph with line
  breaks, two columns) with no tabs, tables, lists or symbol-font characters; and the text
  and page count rendered from the `.doc` and from its `.docx` were identical in all 19.
  Both renderings were LibreOffice's, so this shows the conversion step loses nothing, not
  that LibreOffice reads a `.doc` exactly as Word does.
- **File times.** A review on 2026-12-05 found them unreliable here (20 files share one
  day in 2019 and 13 more were all touched on 2026-11-21), which is one reason the numbers
  chart comes first whatever its date. Equal times fall back to name order (section 4.3).
  The report names the file read and every file passed over, so a wrong pick shows.

**The reference key.**

- From a numbers chart: the key of the folder's most recently saved plain keyed chart,
  else C with the reason in the report (decision D20). An old `.doc` keyed chart's name
  counts; a chart with a variant note before its key (`<Song> (blues) - G`) is not plain.
  A **plain chart** is one whose name
  ends in just `<Song> - #`, `<Song> - <Key>` or `<Song> - <Key>,<Key>` before the file type; a name with a
  capo in it (`- Eb (C capo 3)`) does not say which of its two keys the chords are written
  in, so it is not used for this.
- From a chart in a key: that key, from its `Key:` line, else from its name. Where the
  name gives a capo and the chart has no `Key:` line, the key is a guess and is reported as
  one.
- A chart named for a minor key (`- Bm`): the relative major (D), as section 4.1 requires;
  the report says "D, from Bm".
- A chart that changes key (`- D,E`): the first key (D). Import writes `{key: E}` before
  the first section in the new key and drops the `modulate to E` cue, which the build adds
  back. When the numbers chart is the one read and it carries a distance cue (`modulate up a whole step`), the cue is carried into the source as the `{key}` it gives, and the numbers after it are read from that key. When the numbers chart has no such cue and the folder also has a `- D,E` chart, the key change is not carried into the source; the report says so.

**A folder that already has a `.cho`** (In Christ Alone, words only, 2021) is left alone
and listed (decision D21). A folder "has a song source" when it holds a file named
`<folder name>.cho`; any other `.cho` does not count.

**The other charts in the folder: variants** (decided 2026-12-06). Every file in a song
folder is the same song, never a separate one. A chart other than the one read is a
variant. A note in parentheses just before the `- <key>` part marks a variant too
(`<Song> (blues) - #.docx`), unless those parentheses are part of the folder's own name
(`Forever (Johnson) - G.docx` in the folder `Forever (Johnson)` has no note). The
conversion reads every variant chart as well and compares its chords with the new source:

- The comparison is section by section, with both sides turned into numbers, each from
  its own key, so a chart in another key or with a capo compares equal when the chords
  are the same. It ignores where lines are cut, and a section that one side lacks. A
  variant whose key is a guess (a capo name) is tried in each key its name gives and is
  the same if either matches.
- **Same chords:** nothing is written. The variant differs only in key, size or dropped
  sections, and those are build options (`--key`, `--large-print`, `--skip`; `capo` in a
  service description), so it is rebuilt from the one source when it is wanted.
- **Different chords:** nothing can rebuild it from the main source, so the conversion
  writes it its own source, an arrangement: `<folder name> - <note>.cho`, holding
  `{x_arrangement: <note>}`, with the note taken from the variant's file name (`blues`,
  `alt. 2`). A variant with no note is named by its key (`G`). Two that would get the same
  name are told apart with a count, and reported.
- The report lists every variant, which case it fell in, and for the second how many
  chords differ and in which sections, so a variant that is only out of date can be told
  from a real arrangement. An arrangement nobody wants is a file to delete by hand; the
  conversion never deletes one.
- The dry run reports how many arrangements the real run would write, before any is
  written.

**Version subfolders** (decided 2026-12-06) are converted too, each as an arrangement of
its parent song named after the subfolder (section 4.3), from the file the order above
picks among the subfolder's own files. Mashup folders are song folders and are converted
like any other.

**Counts so far.** A first survey on 2026-12-05 found 213 song folders: 108 with a plain
numbers chart, 27 with plain keyed charts only, 26 with only a lyrics sheet (45 folders
hold two lyrics files, 6 hold three), 8 with only old `.doc` files, 25 with only a PDF or
text file, and 19 with nothing usable. A recount the same day by the definition in section
4.3 (folders directly inside `Songs`, `Christmas songs` or `Psalms`, leaving out the two
containers and `__` folders) gave 236, and three hold no files directly, so those numbers
are provisional. A count on 2026-12-06 by the same definition found 29 song folders
holding a subfolder: five subfolders are named `mashup...`, and about 20 of the others
look like versions of the song. The dry run's report is the count that matters.

Every imported chart is built again from its new source and compared with the chart it came
from (the round trip). The report, `Songs/__About, Other/ChordPro catalog report.md`, has one
row per folder: the file imported and the candidates passed over, reference key and where it
came from, chords imported, largest chord move, anything guessed, a count of anything left
behind (pictures, comments, highlights and the like), each variant and whether its chords
are the same, each arrangement written, each subfolder and what was done with it, stray
`.cho` files, and for a folder with no source, the reason.

The report is the tool's own file, never one of the user's, so `catalog` rewrites it
without `--overwrite` (decided 2026-12-06). It still writes it under a temporary name and
renames it. `--report` may name another place for it; a `--report` path that names an
existing file which is not a catalog report (it does not start with the report's own
first line) is refused, and nothing is written.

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
| `song-chart` | "make a chart", "version in E", "modulates to A", "here are the chords for a new song" | Find the song source, or import one first (a new song always gets a `.cho` before any Word file, and its words arrive as a file, never typed); ask for the key when the request names none; build; if `build` says an existing file differs, show the user the difference before going on; run `check` and look at the page; run `check --against` the chart it came from when that chart is in the same key (a chart in another key cannot be compared); report largest chord shift where a comparison was made, anything guessed, anything left out for want of details (a missing CCLI line, road map or tempo), anything asked for that no command does (a key change the source lacks: the skill never edits a song source), and files written. Written 2026-12-25: `2026-12-24-song-chart-skill-design.md`. |
| `service-files` | "build Sunday's files", "large print version" | Write or update the service description, running `sheets paragraphs` on the notes file and copying each reading's paragraph numbers and hash from its output; import any song that has no source yet; build; look at every page; fix column fitting; report page count, where each song starts, and anything left out for want of details (a missing CCLI line, road map or tempo; decision D10). |
| `chart-format` | "make this chart follow the format", "fix this chart's format", "update the rules" | Makes a chart compliant; it writes. Run `check` on the chart; import a source if the folder has none; build the same sheet in the same key into a scratch folder outside the Songs folder (`build --out`), run `check` on that trial sheet, look at the page, and run `check --against` the old chart; if the comparison shows only chords moved (and at most the last line changed), build it beside the old one with `build --as` (never over it), else show the comparison and ask; report each break that was fixed, any chord that moved, and anything the build left out for want of details (decision D10). An agent can stop after the first `check` to only report whether a chart complies. The old chart is replaced only when the user names it, by `build --overwrite`, after its hash and the build's hash are checked directly before. For a rule change, confirm the wording with the user, then edit the rules document and the profile together in the repository; no chart is rebuilt. Written 2026-12-27: `2026-12-26-chart-format-skill-design.md`. |

Each skill states the standing rules from this session: never pass `--overwrite` unless the
user named that file, never type song words or Scripture, never edit a song source by hand
(`sheets meta` does that), never write a new script, say what was and was not verified, use
plain names for files. `chart-format` adds one: never change a Word file except by a
`sheets` command.

**After a refusal.** A command can refuse: a lock file, an existing file that differs, a
`service` run stopped by a file in the way, an `import` into a folder that has a source, a
reading whose hash no longer matches, a song name found in two places. Each skill then
does the same thing: it reports what the command said, shows the difference where there is
one, and asks the user what to do. It does not retry with `--overwrite`, delete a lock
file, rename the user's file or pick one of two songs on its own.

## 5. Chord placement rules the library must implement

These were worked out and confirmed during the session.

1. A chord's position is the width of the lyric text before its syllable, in the lyric's font
   and size.
2. Fill the gap with the whole number of body-size spaces that lands closest. If that is
   more than 0.8 pt off, use instead whichever lands closest of: some whole spaces plus one
   bold space at 2, 4, 6, 8 or 10 pt. (A 5.0 pt gap at 12 pt is one whole space plus a 6 pt
   space; a 5.5 pt gap is one whole space plus an 8 pt space.) Two whole counts are equally
   close only when each is half a space (1.67 pt) off, so a tie always goes to the fine
   space step and needs no rule of its own. Widths are held and compared in whole
   thousandths of a point, never as floating-point numbers, so "more than 0.8 pt" is exact:
   a miss of exactly 0.800 pt gets no fine space. The rules document's 2.3
   item 4a said to "add" a fine space to the closest whole count, which cannot fix a count
   that already overshoots; it now has the same wording (section 13).
3. Two chords are normally at least two spaces apart (decision D9). Where two spaces would
   put a chord more than 0.8 pt past its syllable, a crowded spot, a chord sheet tries these
   in order and stops at the first that puts the chord within 0.8 pt:
   1. **Spread the lyric between words**, if the two chords are over different words and the
      line has room. This is the preferred fix: space between words reads better than a
      broken word. The whole method (decided 2026-12-06):
      - Add regular spaces to the lyric after the word before the crowded syllable. Add the
        fewest, counting from none, for which the chord, placed one whole space after the
        chord before it, is no more than 0.8 pt past its syllable.
      - Then fill the gap between the two chords by rule 2 with a minimum of one whole
        space instead of two. With the fewest spaces added, that is always one space, or
        one space plus one fine space, and it always lands within 0.8 pt: spreading moves
        the syllable a whole space at a time, and the fine space takes up what is left.
      - So after a spread the two chords are one space apart, or one space and a fine
        space, never two. Where no space needs adding, the result is the same as step 2.
   2. **Tighten the gap**: apply rule 2 again with a minimum of one whole space instead of
      two, which gives one space plus a fine space, or one space. Never less than one whole
      space. This is for a line too full to spread, and for chords inside one word. A line
      that fits the column as typed but would not fit with the spread is tightened, not
      spread and cut (rule 6).
   3. **Spaced hyphens inside the word** (decision D24), the last resort, only when both
      chords are over the same word, tightening was not enough, and the line has room. A
      spaced hyphen (` - `, 10.67 pt at 12 pt) goes at the syllable break before the
      crowded chord. If the chord is wider than that, regular spaces are added around the
      hyphen, alternately after it and before it (`Lo -  rem`, then `Lo  -  rem`), the
      fewest for which the chord, one whole space after the chord before it, is no more
      than 0.8 pt past its syllable. The gap is then filled by rule 2 with a minimum of one
      whole space. A syllable break takes one hyphen, never two.

   Where none of these is open, because the line has no room, the chords stay one whole
   space apart and the chord is reported with how far it sits past its syllable.

   **Room** is the same test in steps 1 and 3 and in rule 10: after the change, the wider of
   the line's chord line (chords after the last word included) and its lyric line, measured
   at the sheet's own type size, is still no wider than the column. It is judged on the
   line as it would be with every spread and hyphen on it, not one at a time. "Chord sheet"
   here means every sheet with chords: a keyed chart, a numbers chart, a combined chords
   file, each at regular size and in large print.

   A chord that still ends more than 0.8 pt from its syllable is reported; a smaller miss is
   inside the allowance and is not.
   Chords are also one space apart on a chord-only line (rules document 2.4, item 3) and in
   a run of chords typed one space apart after the last word (decision D28), bar lines
   included. In a song source such a run is written with single spaces, `[A] [E] | [D]`.
   The first chord after the last word goes at least two spaces after the chord before it,
   a lead-in chord included, even when that chord runs on past the last letter (rules
   document 2.3, chord line item 5; corrected 2026-12-17, decision 32).
4. Changing key or symbol format changes widths, so every chord line is laid out again from
   positions, never by replacing text.
5. **Large print is laid out again from the song source at 14 pt** (decided 2026-12-06),
   by rules 1 to 3, 6 and 10 with the large print sizes in `profile`. It is not the regular
   chart scaled up: a line that had room for a spread at 12 pt may have none at 14 pt, and
   each line gets the fix its real width calls for. A large print line may therefore be
   spaced differently from the same line on the regular chart. The 0.8 pt allowance is the
   same at every size. (Scaling every character by the same factor does keep alignment,
   which is why a hand-made large print chart lines up; the build does not rely on it.)
   Built 2026-12-27: the 0.8 pt holds by the font's widths; as drawn, large print is checked
   to 0.85 pt in OnlyOffice and 1.2 pt in LibreOffice (decision L10 of
   `2026-12-26-build-large-print-design.md`, decided by the user on 2026-12-27).
6. **A line wider than the column is cut in two**, in this order (decided 2026-12-06):
   1. Lay the line out first, by rules 1 to 3, with its spreads and spaced hyphens. A line
      that fits the column with every crowded gap only tightened is never spread past the
      column: rule 3's room test keeps it on one line. A line too wide even then is going
      to be cut, so it is laid out with its spreads as if it had room.
   2. Judge the width of that layout, the wider of its chord line and its lyric line. If
      it is wider than the column, cut it at a natural place: after punctuation if both
      halves are at least 35% of the laid-out line's width, otherwise at the word gap that
      leaves the two halves most nearly equal in width. Where more than one punctuation
      mark qualifies, the cut is after the one that leaves the halves most nearly equal.
      The cut never falls before or inside a cue at the end of the lyric line.
   3. Lay each half out again as a line of its own, by rules 1 to 3 with the room test, so
      its chords sit right from its new start. Chords go to the half their syllable is in.
      A cue on the chord line goes to the half it sits over. A half with no chords and no
      chord-line cue prints its lyric line alone, with no blank chord line above it (rules
      document 2.3, chord line item 2).

   Because widths include the chords, a letter chart and a numbers chart of the same song
   may cut the same line at different words. The second half of any cut line starts with a
   capital letter, whether the cut is after punctuation or at a word gap (rules document 3A
   item 10). A line is cut once only: if a half is still wider than the column after one
   cut, the line is reported and left as it was.

   Where the words fit but chords that run on past the last word do not, the lyric is not
   cut: the chords past the column move to a chord-only line directly under the lyric line.
   A chord-only line is already part of the house format (intros), so `check` allows one
   after a lyric line as well as before one.

   Built 2026-12-27 for large print only (decision L2 of
   `2026-12-26-build-large-print-design.md`): a regular chart still reports a wide line and
   leaves it whole. The whole trailing run moves under the lyric line, not only the chords
   past the column (L5).
7. Superscript width is taken as 65% of the full-size character. In the two charts measured
   in Word, predicted and measured chord positions agreed to within 0.3 pt. Word's actual
   superscript scale was not measured directly. **LibreOffice is the reference renderer**
   (decided 2026-12-06): it is what the checks run on. One exception since 2026-12-26: the
   sample charts are held to 0.8 pt in OnlyOffice, where the sheets are printed, and to
   1.0 pt in LibreOffice, which draws a space narrower (section 12.4, samples row). The
   0.8 pt allowance is measured
   between a chord and its own syllable in the rendered file. A comparison with a
   hand-made chart is a different measure, since such a chart can itself sit up to half a
   space (1.67 pt) from its syllables: it allows 2.5 pt and lists every chord more than
   0.8 pt away. That is why three charts built on 2026-12-05 measured 0.7 to 1.1 pt from
   their hand-made sources without breaking the allowance. One acceptance test (section
   12.4) renders a Lorem Ipsum chart in LibreOffice and checks the 0.8 pt figure on the
   rendered positions (1.0 pt for the sample charts), so it is measured and not assumed.
8. Importing places each chord at the letter nearest its measured position in the source;
   a chord exactly between two letters goes to the earlier one
   (`build_songs.spaced` does this). A chord past the end of the words keeps its distance
   from the last letter, in whole spaces: the distance is to the mark's own left edge, for
   every chord, bar and chord-line cue past the words; a mark at the build's minimum gap
   after the mark before it is written as close as the source allows, so the build puts it
   back exactly (2026-12-21 spec, section 6, decision I12). A chord that starts left of the line's first
   letter, over the indent, is a lead-in (rule 11) and is not put on the first letter; this
   rule applies to every chord after it. A chord strictly inside a word whose piece before it holds no vowel, or whose last piece cannot be a syllable, is then moved to the nearest place where a syllable can start, which may be inside the word; every place where one can start is left alone, and the line is noted (2026-12-21 corrections spec, section 1). A bar inside a word goes with the chord after it. A chord on a word that an earlier chord of the line starts, over a letter of it or before its last letter or digit, is never moved (a held vowel takes a second chord, as in `[G]lor[D]m`; the user, 2026-12-22; corrections spec, section 1). A passing bass chord falls on the next short syllable, and tight spacing draws it over the end of the word before, so a slash chord over a word's last letter goes to the next word when that word has no chord of its own and no punctuation comes between; a plain chord there stays and is noted. A first chord before a word's first vowel goes to the nearer of its own word's start and the next word's first letter (that word free of chords and punctuation); a chord over the end of the line's last word goes to its last syllable and never past the words (the user, 2026-12-22).
9. Crowded chords inside one word, as in `Is[Em]ra[F#m]el`, get spaced hyphens in chord
   sheets where the chords would otherwise move more than 0.8 pt, and never in lyrics sheets
   (decision D24). Rule 3 step 3 is the method, including the extra spaces around the
   hyphen for a chord wider than its syllable.
10. **Packed lines, chord sheets only** (rules document 2.9, user rule of 2026-12-05). Charts
   and combined chords files may space words unevenly to keep lines few; lyrics sheets and
   the combined lyrics file never do, since they are projected. When a chord is too wide to
   fit before the next chord's syllable on a later word, and the line has room (rule 3 defines
   room), the build spreads the lyric rather
   than pushing that chord or cutting the line. Rule 3 step 1 is the method, and this rule
   adds nothing to it: the chords end one space apart, or one space and a fine space. Two
   short phrases may share one line where the song source writes them as one line; the
   build never joins two source lines (section 4.1). The song source holds plain words with
   single spaces; spreading happens only at build. The model is the Emmanuel section of the 2026-12-06 chords file, spaced by hand:
   `Fmaj7 G7` one space apart over `Emmanuel,` plus ten spaces and `Emmanuel`. The
   prototype `build_1205b.py` instead cut such lines in two, which this rule replaces.
11. **Lead-in chords, chord sheets only** (rules document 2.3, lyric line item 4, user rule
   of 2026-12-05). A chord that sounds just before a line's first word is sung starts that
   line, and the lyric is indented with regular spaces so the chord sits ahead of the first
   word; later chords on the line keep their syllables. The indent is the smallest number
   of regular spaces, at least two, that lets a chord over the first word follow the
   lead-in chord by the gap of rule 3; with no chord near the start of the first word it is
   two. In the song source the lead-in
   is written at the start of the line, before a space: `[A7/C#] Lorem ipsum dolor sit`.
   Importing a chart line that starts with a chord over the indent writes it that
   way (rule 8); a chord after the last word of a line stays where it is unless the source
   moves it. Lyrics sheets drop the chord with the rest and never indent. The model is the
   last line of Emmanuel in the 2026-12-06 chords file: `A7/C#` (in G, `E7/G#`) moved there
   from the end of the line before it.

## 6. Checking and verification

| Check | Method | Status of the method |
|---|---|---|
| File opens, page count | Render to PDF, count pages; `check` prints the count | Works |
| Chord positions vs. source | Render both in LibreOffice, the reference renderer (section 5, rule 7), read character positions from the PDF, compare. A chord against its own syllable: 0.8 pt. Against a hand-made chart: 2.5 pt, listing everything over 0.8 pt. A chart in another key cannot be compared: chords are paired by name, so each reads as one removed and one added (2026-12-24 spec, section 4.1) | Works (`songsheets.compare`; `verify_pdf.py` was the prototype); 0.01 pt resolution |
| Follows the rules | Read runs, compare each to the profile | Not built; the rules document's section 6 lists the tests. `check` picks its rule set by the kind of sheet, taken from the file name: section 6's "exactly one paragraph" and "no column or page breaks" hold for a single chart or lyrics sheet, but not for a chart that changes key (one column break, rules 2.4 item 1b), a chart with one column break directly before a section label to keep that section together (rules 2.8 item 3, added 2026-12-17; allowed only while the chart still fits one page), or a combined file (many paragraphs, rules 3A item 2). A chart with more than one column break, or one inside a section, is reported. For a kept-together break `check` tests only the one-page condition; that column two holds everything after the break, and that no spacing elsewhere had to change (rules 2.8 item 3), are left to a person. A chord line need not have a lyric line under it: a chord-only line is allowed before a lyric line (an intro) and directly after one (chords that ran past the column, section 5 rule 6). Paragraph spacing is checked on combined files only, where 8 pt after each paragraph separates the items (rules 3A item 2); on a single sheet the one paragraph's spacing has no visible effect (decided 2026-12-08). The combined lyrics file is checked against its own page setup, 3A item 11 |
| Column fitting | Page images, looked at | Manual today. `fit` should not try to predict line heights; it should render, read where each song's title landed from the PDF, move a break, and repeat until every song starts where planned. The second pass of section 4.4 uses the same loop: trim one step, render, read the page count. Built 2026-12-27: `fit` reads where every line landed, not only each title (`2026-12-26-fit-column-fitting-design.md`) |
| Round trip | Import a chart, build it again, compare chord positions of the two rendered files | Built: `sheets import` runs it (`songsheets.commands.round_trip`) |
| Valid ChordPro, apart from `ccli` | A unit test, not a command: our `chordpro` module reads every file it writes, and writes only directive forms that the ChordPro program accepted in strict mode in probes P2 and P7. `{meta: ccli N}` is the one exception (`{meta: hymnal CODE n}` is the same kind of exception, added 2026-12-17): strict mode warns about it unless the config line of section 4.1 is used. Chord names are not limited to the list probe P3 tried; that list is the tested subset, and a quality outside it is written as our `chords` module spells it. The program itself is not run (decision D22) | Not built. The probes were one-time; their results are in section 10.1 |
| Unit tests | Lorem Ipsum sources as fixtures; expected run lists stored as text | Not built |

Renderers, from this session's experience:

- **LibreOffice** (headless) is reliable and scriptable. It ignored a column break placed in
  the middle of a paragraph, but honors one at the start of a paragraph. On 2026-12-05 it
  honored four paragraph-start column breaks in a three-page combined chords file, and
  each song started at the top of its column.
- **Word** through automation rendered accurately but hung three times and had to be stopped,
  which can leave a recovery prompt. It must run with a time limit, in its own process.
- **OnlyOffice** is what the user edits in. Its converter (`x2t.exe`) runs when given a font
  index and its own parameter file (`render.onlyoffice_to_pdf`); `sheets service` uses it for
  the page count the user sees (amended 2026-12-18). LibreOffice stays the checker
  (decision D4).

## 7. Rules that protect the user

### 7.1 Song words and Scripture

- No script, test, fixture or skill contains song words or Bible translation text. Fixtures
  use Lorem Ipsum.
- Words move only from one of the user's files to another, by code, at run time.
- The tool prints structure, never text, when it shows what it read (first two words of a line
  at most).
- Copyright details (CCLI number, year, owner, authors) are supplied by the user and stored in
  the song source.

### 7.1a Personal details (added 2026-12-08)

- No tracked file or commit message holds the user's name, user name, church names, license
  numbers or a home folder path naming a user. Paths in docs use placeholders
  (`<Songs folder>`); the CCLI license number is a local setting (section 10).
- `scripts/check_no_private_terms.py` enforces this against the untracked `.private-terms`
  list, in file contents and file names: at commit on the staged files and the message, and
  at push on every commit the remote lacks (on any local branch or tag), with its message,
  author, committer and every file it adds or changes, so a term added and then removed
  still stops the push. CI checks every tracked file for home
  folder paths (`tests/fitness/test_no_home_paths.py`), which needs no list.

### 7.2 Files

- Never overwrite or edit a file in the song or service folders without the `--overwrite`
  flag. The one exception is `sheets meta`, whose whole job is to edit the song source; it
  makes the same backup first.
- When that flag is given, the steps run in this order, and any that fails stops the
  command with the original untouched:
  1. Check for a lock file (below).
  2. Compare the existing file with the new one and print how they differ, as without the
     flag. If they are the same, write nothing and make no backup.
  3. Copy the original into a `_backups` folder inside the same folder, made if it is not
     there, as `<name> 2026-12-05.docx`; a second backup on the same day adds the time,
     `<name> 2026-12-05 1432.docx` (no colons, which Windows does not allow in a name), and
     a third in the same minute adds a count. A backup is never replaced. If the copy
     cannot be made, stop.
  4. Write the new file under a temporary name and rename it over the original.

  A rename that Windows refuses because something has the file open for a moment (a virus
  scanner, the search indexer, cloud sync) is tried again, up to 5 times over about 2
  seconds. If the final rename still fails, the command stops, says the file may be open
  in an editor, and removes the backup it just made, so failed runs leave nothing behind.
  This holds for every command that replaces a file, `sheets meta` included (decided
  2026-12-08).
- **A hand edit is recognized (added 2026-12-17).** Each command that writes a combined file
  records the SHA-256 of what it wrote in `_backups/written.json`. A file that differs from a
  new build is an *older build* when it still matches that record, and *edited by hand* when
  it does not or has no record. `--overwrite` replaces an older build. It stops at a file
  edited by hand, listing how the file differs, unless `--discard-edits` is given too; the
  edited file is then backed up and replaced. A shortcut is not in the record: one that
  points elsewhere is replaced under `--overwrite` alone, after a backup. Only bytes the tool
  produced are recorded: a file that is the same by content but holds other bytes (an editor
  saved it again, or edited it in a way the comparison cannot see) is left alone and not
  recorded, so a later difference reads as edited by hand. Reason: on 2026-12-17 a rebuild
  was copied over a file the user had edited seconds before, twice; a backup existed both
  times and did not help, because nothing said an edit was there.
- **A target that cannot be read stops the run (added 2026-12-18).** A folder where a
  shortcut belongs, or a file another program holds, cannot be judged. That always stops the
  run, whatever the flags (`--overwrite` and `--discard-edits` included), and nothing is
  written.
- **A target that would be refused stops the run before the first write (added 2026-12-18).**
  A file the flags allow replacing but that a replace would refuse (a Read-only file, or a
  `_backups` that is a file) is found while the run is judged, so no file is replaced and the
  message says why. A folder that cannot be listed for lock files stops the run the same way,
  with "nothing was written"; one that fails later, during the writes, says where it stopped
  and which files were already written.
- **A file is checked again just before it is replaced (added 2026-12-18).** The command
  judged a file by its bytes; before replacing it, it checks that the file still holds those
  bytes. A file changed after it was judged is refused and left as it is, because the
  backup and the replacement would be of something the user never saw.
- **What counts as a hand edit in a Word file (added 2026-12-18).** The `.docx` reader counts
  page headers as left-behind content (each header reference counts), and each footer beyond
  the one default footer (first-page, even-page or a second default one) too, so a file with
  a page header or an extra footer added by hand is not treated as untouched. `sheets check`
  reports them under rules document 1.2 item 3.
- `_backups` is on `profile`'s list of folders never read (section 4.3), so a backup is
  never mistaken for a chart or a version of the song.
- `import --as` writes only a name that does not exist yet, and neither it nor `build --as` can
  rename or delete a file. `build --as` records the file it wrote in `_backups/written.json`; with
  `--overwrite` it replaces a file of that name that it wrote and nobody has edited since, after a
  backup. A file edited since, or not written by the tool, is refused, and the message says which.
- The catalog report is the tool's own file and is rewritten freely; a `--report` path
  naming any other existing file is refused (section 4.5).
- A `.~lock.*#` file (LibreOffice) or a `~$` owner file (Word, named from the document's
  name with its first one or two letters replaced by `~$`) means the document is open;
  stop, and say which file, the lock's date, and that a lock left by a crash is cleared by
  deleting that lock file (Word's is hidden; decided 2026-12-08). The lock file is never
  opened. Two such leftovers
  are in the song folders today. The tool never deletes one itself.
- New files take the first part of their name from the folder's existing files and the
  rest from the rules document (`- #`, `- G`, `- D,E`, `(large print)`, `(no bridge)`;
  section 4.3).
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
| An existing file blocked a name | `C alt. 2.docx` already there | `build` reports the clash, says how the existing file differs from the new build, and proposes a name to pass to `--as` |
| The catalog would have imported the wrong chart | The newest chart in a folder is often a large print, capo or "chorus only" variant (review of 2026-12-05) | The numbers chart is read first, whatever its date; large print and partial charts are passed over unless nothing else has chords (section 4.5) |
| Two songs would have been taken for one | Folder names end in parentheses (`Forever (Johnson)`) | Songs are matched by exact folder name; arrangements are marked inside the file (section 4.1) |
| Lyrics typed into scripts | Fastest way at the time | Song source files; rule 7.1 |
| A sharp bass came out as a flat (`A7/C#` as `A7/Db`) | One preferred spelling per pitch (`songkit.DEGREES`) | Keep the written spelling (section 4.1) |
| A chart was taken to be 11 pt when it was 12 pt | Text with no size of its own was assumed 11 pt (`build_nbtb.source_lines`, and a check on 2026-12-05) | `docx_io` reads the default from `styles.xml` |
| A chord-position check showed a 295 pt shift that wasn't there | `verify_pdf.py` paired a chord line at a column's bottom with the next column's top line | `check` pairs lines within one column and page only |
| Old shortcuts point at a Google Drive path that no longer exists | Song folders moved out of an old Google Drive folder, which no longer exists (2019 service shortcuts) | Shortcuts are made fresh for each service; never copied from an old one |

## 9. Decisions

All 29 are decided (D1 to D28 approved by the user on 2026-12-05, D29 on 2026-12-16). Each keeps its table of options and
what each one leads to, as the record of what was chosen and why. A second review on
2026-12-06 raised further questions; their answers are in the table at the end of this
section, and where one changes a decision below, that decision says so.

### D1. What is the master copy of a song? (decided 2026-12-05: A, as a ChordPro file)

The song source is a standard ChordPro file (section 4.1). When `build` finds a chart of
the same name already there, it says how that chart differs from the one it was about to
write (section 4.3, decision D25), so a hand edit can be copied into the source. (Without `--overwrite` a build never replaces the edited chart, but the new chart it writes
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
| B. Make OnlyOffice's converter work | Checks match what the user sees. Unknown effort; it failed once, then worked with a font index (2026-12-18). |
| C. Word only | Most faithful to the original files, but it hung three times. |

**Amended 2026-12-18:** option B was done for the page count only. `sheets service` renders
with OnlyOffice when it is installed and says when it and LibreOffice disagree; every check
still runs on LibreOffice.

### D5. How are songs pushed to the top of a column? (decided 2026-12-05: A)

| Option | Leads to |
|---|---|
| **A. Column breaks (chosen)** | Holds in every program. Differs from the blank-line edits made by hand on 2026-11-21; a later hand edit above a break does not disturb it. |
| B. Blank lines, as edited by hand | Matches current habit and is easy to nudge. Breaks when anything above changes or another program measures a line differently. |
| C. Column breaks for songs, blank lines only for lining up two key columns | Each tool where it is strongest. Two mechanisms to explain. |

**Amended 2026-12-09: both are permissible, column breaks first.** While bringing the
2026-12-13 large print file down a page, the user removed seven of its eight column breaks
and used blank lines where a section still needed pushing to the next column. The user's
rule: start with column breaks; blank lines are also allowed.
`fit` still writes column breaks. `check` does not report blank lines used to push a section
in a combined file.

### D6. Are flats superscript like sharps? (decided 2026-12-05: A)

Confirmed by the user from a side-by-side example sheet.

| Option | Leads to |
|---|---|
| **A. Yes, both (current rule; chosen)** | Consistent. Only 5 of 32 existing charts with flats do this. |
| B. Sharps only | Matches most existing charts; `Bb` and `F#` look different in size. |

**Amended 2026-12-07: the flat sign in a numbers chart is full size.** The user looked at
rendered charts and found the superscript flat sign too small to read: Segoe UI Symbol's flat
sign is small and thin at full size, and superscript shrinks it to about two-thirds of that.
At full size it sits about level with the number after it. So the flat sign before a root or
bass number (`♭7`, `5/♭7`) is full size; a flat inside a superscript extension (`7♭9`, `m7♭5`)
stays superscript with the numbers around it. A keyed chart's lowercase `b` and every `#` stay
superscript, as chosen above. The rules document (section 2.4, item 0a) and the six numbers
charts that had a superscript flat sign were changed the same day.

### D7. What is the lyrics sheet called? (decided 2026-12-05: B)

"PPT" was a habit from an earlier church, not part of the generic format. New slide sheets are
`<Song> - lyrics.docx`; new congregation sheets are `<Song> - lyrics (congregation sheet).docx`.
Existing files keep their names, so `build` must still check for an old congregation sheet
already called `- lyrics.docx` before writing. (2026-12-20: `build` no longer tells the
kinds apart by content; see the 2026-12-20 spec, decision B3. In a folder with a
`PPT lyrics` sheet, the names tell them apart; decision B13 there.)

| Option | Leads to |
|---|---|
| A. `<Song> - PPT lyrics.docx` | Matches 146 existing files. |
| **B. `<Song> - lyrics.docx` (chosen)** | Matches "drop the PPT". Collides with the 8 older congregation sheets of the same name. |
| C. `<Song> - slides lyrics.docx` | No collision, new name to learn. |

The 146 and 8 are from the 2026-11-21 survey. A recount on 2026-12-05 found 107 files ending
`PPT lyrics.docx`, 197 with "ppt lyrics" in any case or file type, and 32 named
`- lyrics.docx` (new slide sheets included). The decision does not depend on the numbers.

### D8. What does a rebuild do to a file that is already there? (decided 2026-12-05: A)

First asked about a `reformat` command, which no longer exists: reformatting is `import`
and then `build` (section 4.3). The answer holds for every build. A is what happens by
default. B is available, never by default: it is the `--overwrite` flag (section 7.2).

| Option | Leads to |
|---|---|
| **A. Keep the original; write the new file beside it (chosen as the default)** | Safe. Folders gain a file per rebuild until the old one is removed by hand. |
| B. Replace in place after a dated backup (only with `--overwrite`) | Tidy folders. One wrong run changes a file the band may be using, so it is never done unless asked for. |
| C. Replace in place, no backup | What was done once this session on request, with the only backup in a temporary folder. Not offered. |

### D9. Minimum gap between crowded chords (decided 2026-12-05: A, with one space allowed in tight lines)

Two spaces is the normal minimum. The user's existing sheets also have chords one space
apart, or one space plus a smaller-font space, and that is allowed in a very tight line. The
order of fixes is the user's (section 5, rule 3): spread the lyric between words first, if
the line has room, because more space between words is better than a hyphenated word; then
shrink the gap; hyphens inside a word last. The gap is never less than one whole space. The
rules document's 2.3 item 5 and 2.9 say the same.

Settled on 2026-12-06: after a spread the two chords are one space apart, as in the user's
hand-spaced Emmanuel layout, plus one fine space when whole spaces of spread cannot land
the chord within 0.8 pt. The two-space minimum is for uncrowded chords only. Section 5,
rule 3 holds the whole method; nothing here adds to it.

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
B can be added when a real line cuts badly. (Since 2026-12-06 large print is laid out
again from the source at 14 pt, section 5 rule 5; the cuts are still automatic.)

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

### D14. Existing charts (decided 2026-12-05: D, every song folder, all years)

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
order (section 11, step 10), after the dry run and a few weeks of per-song imports.

Extended on 2026-12-06: the conversion also writes an arrangement for each version
subfolder and for each variant chart whose chords differ from the main source, and the
file it reads is chosen by a fixed order, the numbers chart first (section 4.5). The counts
in option D are the first survey's and are provisional.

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
already settled that our files are valid ChordPro apart from the `ccli` name, which needs
one config line (section 4.1). A PDF command can be added the first time one is wanted.

| Option | Leads to |
|---|---|
| A. Optional: used for a PDF command (not designed here) and a strict-mode check; everything else works without it | No hard new install. Two features report it missing. |
| B. Required | Strict-mode checks run on every build. One more program to keep current. |
| **C. Not used (chosen)** | No install to maintain. No PDF in the program's layout, and song sources are checked only by our own reader. |

How it was installed for the probes is recorded in section 10.1 (probe P1).

### D23. Song sources: one file per song, or per arrangement (decided 2026-12-05: A)

| Option | Leads to |
|---|---|
| **A. One per arrangement: `<folder name>.cho`, plus a second file holding `{x_arrangement: blues}` for a different arrangement; key, size and dropped sections are build options (chosen)** | Few files, and the file name is never parsed, so a folder such as `Forever (Johnson)` cannot be taken for an arrangement of `Forever`. |
| B. One per song; arrangements as sections inside one file | One file to find. ChordPro has no standard way to mark alternatives, so other apps would print them all. |
| C. One per arrangement, marked in the file name: `<Song Title> (blues).cho` | Visible in the folder without opening the file. Collides with the 13 song folders whose names end in parentheses and with variant notes in chart names (first written this way; changed by the 2026-12-05 review). |

### D24. Crowded chords inside one word (decided 2026-12-05: A, chord sheets only)

Old charts break such words with spaced hyphens: `Is - ra - el`. Today's builder pushes the
chords right instead; on 2026-12-05 that moved three chords in one carol about
5 pt off their syllables. Between words, chord sheets spread the lyric (section 5, rule 10).

The user chose A, with one condition: the hyphens never reach a lyrics sheet (slide or
congregation) or the combined lyrics file, which always print the whole word. Hyphens are
worked out per sheet, at build, from that sheet's chord widths, so a numbers chart may need
fewer than the letter chart of the same song.

Settled on 2026-12-06: where a chord is wider than its syllable and one spaced hyphen is
not enough, the hyphen is padded with extra spaces until the chord fits, if the line has
room; with no room the chords stay one space apart and the chord is reported (section 5,
rule 3 step 3).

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

**Amended 2026-12-18:** combined files keep a written record (`_backups/written.json`,
section 7.2), because on 2026-12-17 a hand edit was overwritten without being noticed. Single
charts still store nothing. A combined file is also checked again just before it is replaced,
and one that cannot be read stops the run (section 7.2).

### D26. Folders inside a song folder (decided 2026-12-05: B)

29 song folders hold a subfolder (counted 2026-12-06): `__MACOSX`, `thumbnail`,
`sample charts`, `free online resources`, other versions of the song, and five mashups
(`mashup- Lorem + Ipsum Dolor`).

| Option | Leads to |
|---|---|
| A. Not song folders; never looked inside; listed in the catalog report | Predictable lookup. A mashup's charts get no song source until a person moves the mashup to its own song folder. |
| **B. A subfolder whose name starts with `mashup` is a song folder of its own; other subfolders are not (chosen)** | Mashups get sources and can be built and put in a service. Song lookup has one more level. The rule rests on the naming habit of the five mashup folders there today; one named differently is passed over, and the catalog report shows it. |

Extended on 2026-12-06. Everything in a song folder is the same song, so a subfolder that
is not a mashup is never a separate song, but it is no longer passed over either: one that
holds a chart is a **version subfolder** and is converted as an arrangement of the parent
song, named after the subfolder (`Karen version`, `Reharmonization`). Subfolders on
`profile`'s list (`__MACOSX`, `thumbnail`, `CCLI docs`, `_backups`) and those with no chart
are not read. A mashup named some other way is therefore converted as a version of its
parent song, and the dry run's report shows it before anything is written (section 4.3).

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

### D29. The last line of a public domain song with no CCLI song number (decided 2026-12-16: B)

| Option | What it leads to |
|---|---|
| A. Keep the license number after the credit | Every sheet's last line ends the same way, but a song that needs no license prints one. |
| **B. The credit alone** | The line says only what is true of the song. Older charts keep the license number until they are built again. Design: `2026-12-16-public-domain-ccli-line-design.md`. |

### Decisions of 2026-12-06 (second review)

A second review of this spec left questions that needed the user. They were settled in
conversation on 2026-12-06. The body of the spec already says each of these; this table is
the record. "By Claude" marks smaller points the user left to the recommendation.

| # | Question | Decision |
|---|---|---|
| 1 | How far apart are two chords after the words are spread? | One space, as in the user's own Emmanuel layout, plus one fine space when whole spaces of spread cannot land the chord within 0.8 pt (section 5, rule 3 step 1). |
| 2 | A chord wider than the syllable under it, inside one word | Pad the spaced hyphen with extra spaces until the chord fits, if the line has room. With no room: one whole space, and the chord is reported (rule 3 step 3). |
| 3 | A line that needs both a spread and a cut | Lay the line out first, spreads included; then judge its width and cut at a natural place; then lay out each half again. A letter chart and a numbers chart may cut at different words (rule 6). |
| 3a | A line that fits as typed but would overflow if spread | Tightened, not spread and cut. The order of fixes stays: spread if there is room, tighten, hyphens last. |
| 4 | Large print: scale the regular layout, or lay out again? | Laid out again from the source at 14 pt. The 0.8 pt allowance is the same at every size (rule 5). |
| 5 | Chords that run past the column after the last word | They go on a chord-only line under the lyric line, and `check` allows a chord-only line after a lyric line (rule 6). |
| 6 | Which renderer counts, and how exact | By Claude: LibreOffice is the reference. 0.8 pt is a chord against its own syllable in the rendered file; a comparison with a hand-made chart allows 2.5 pt and lists anything over 0.8 pt; one acceptance test renders a Lorem Ipsum chart and checks the 0.8 pt (rule 7). Since 2026-12-26 the sample charts are held to 0.8 pt in OnlyOffice and 1.0 pt in LibreOffice (section 12.4, samples row). |
| 7 | A `Reading` section inside a song | No chords. The chart prints its label and text in regular type; the congregation lyrics sheet prints it in its place (section 4.1). |
| 8 | The road map names a section the source lacks | `I`, `E` and `O`: no slide, and the build says so. Any other token in the table stops the lyrics sheet and names the token. Charts still build. |
| 9 | A section written twice for a key change | The same label and the same words, chords ignored, is one section. The same label with different words stops the lyrics sheet and asks for `Chorus 2` (`C2`). `--skip Chorus` still drops only the first written copy from a chart; the slide sheet loses the chorus only when every copy is skipped. |
| 10 | Order of the congregation lyrics sheet | The order each section is first sung in the road map, each once; with no road map, the order written. |
| 11 | A chart line that holds two phrases | It stays one source line, and the build never joins lines. Existing lyrics sheets often are not packed, so import compares with the folder's lyrics sheet and reports each line that sheet divides. |
| 12 | Intro, outro and instrumental passages: section or note | By Claude: import keeps the form the chart has. A note's chords are written in brackets inside the comment and printed bold. |
| 13 | Labels typed in another spelling | Import writes the rules document's spelling (`Verse 1`, `Pre-Chorus`, `Ending`) and reports each change. An unknown label is kept as written and reported. |
| 14 | Is `Refrain` a label? | Yes: a chorus, lesser used, printed as `Refrain`. |
| 15 | Variant charts in a song folder | Files in a song folder are always the same song. The catalog conversion reads every variant, compares its chords with the main source, and writes an arrangement only when they differ; a variant with the same chords gets nothing, because key, size and dropped sections are build options. A note in parentheses before the `- <key>` part marks a variant unless it is part of the folder's name (section 4.5). |
| 16 | Subfolders that are versions of a song | A subfolder that holds a chart is converted as an arrangement of the parent song, named after the subfolder. Mashups stay songs of their own. Folders on `profile`'s never-read list are skipped (section 4.3). |
| 17 | Which file the conversion reads | The numbers chart if there is one; otherwise the most recently saved chart in a key; then a text file of chords over words; a lyrics sheet only when the folder has no chords at all. Large print and partial charts are passed over unless nothing else has chords. |
| 18 | May `catalog` rewrite its own report? | Yes, without `--overwrite`: it is the tool's own file. A `--report` path naming any other existing file is refused. |
| 19 | Running `service` again | Each output is judged: missing, write it; the same, leave it; different, stop before writing anything and say how it differs, unless `--overwrite` (an older build, or a shortcut that points elsewhere) or `--overwrite --discard-edits` (a file edited by hand; section 7.2). A shortcut that already points at the right folder is the same. |
| 20 | Section headings in the combined lyrics file | Each reading prints with its reference and no section heading; a heading appears only on a line that carries `lyrics-heading`, for `Responsive Reading`. Sample of 2026-12-06: 130 past service lyrics files, 100 with a reading, 59 of those with no heading, `Responsive Reading` in 29. |
| 21 | Building beside a chart that already exists | `build --as "<file name>"`. The "existing file differs" message suggests the usual name with a space and `(new)` before the file type. `--as` refuses a name that exists, unless `--overwrite` is given and the file is one `build --as` wrote and nobody has edited since; it is then replaced after a backup. Nothing on that path deletes or renames a file. |
| 22 | Where a reading's paragraph numbers and hash come from | `sheets paragraphs <notes file>` lists each paragraph's number, first two words and hash, for the skill to copy. |
| 23 | Build order | By Claude: the rule checker is built before the skills, since `chart-format` depends on it (section 11). |
| 24 | Goal 7's wording | By Claude: the catalog report and `check --against` list moved chords, not "the build". |
| 25 | Word as a second opinion (decision D4) | By Claude: Word is listed as optional in section 10; no command needs it. |
| 26 | A source with no `{key}` | By Claude: `{key}` is optional in a words-only source; a chart build from one stops and says "no chords". |
| 27 | A CCLI number with no copyright, or the reverse | By Claude: the CCLI line prints the parts present, and the build reports the missing part. A public domain song with no number is the exception: nothing is missing (D29). |
| 28 | Where variant notes go in a file name | By Claude: in one pair of parentheses after the key, `#` or `lyrics`, in the order arrangement, skipped sections, large print. |
| 29 | Two files saved at the same time | By Claude: name order decides. |
| 30 | Letter case in a song name | By Claude: song lookup ignores it. |
| 31 | Where `check --pages` writes | By Claude: a temporary folder, whose path it prints. |
| 32 | A chord after the last word when the chord before it runs past the last letter | By Claude: it follows by one space. Corrected 2026-12-17 to two spaces, as the rules document's 2.3 chord line item 5 says, whichever word that chord is over, and after a lead-in chord too. A bar in that place is spaced the same way (`6m  \| 5`); a run after it stays one space apart. |
| 33 | "Wider than two columns" | By Claude: it means a half that is still wider than the column after one cut; the line is reported and left as it was. |
| 34 | The road map letter for `Refrain` | By Claude: `C`, in a song that has no `Chorus`. `R` stays the reading. |

## 10. Project setup and dependencies

- Toolchain per `~/.claude/development-methodology.md` (decision D19), including its unit
  test style. The pure parts (`metrics`, `chords`, `placement`, `profile`) import only the
  standard library. As the methodology has it, `import-linter` (`lint-imports`) checks the
  direction of imports between modules, and a test that reads each pure module's imports
  checks them against a list of standard library names.
- The church's CCLI license number is a local setting, the user environment variable
  `SONGSHEETS_CCLI_LICENSE`, read by `profile.ccli_license()` (changed 2026-12-08). It
  names the church, so it is never written into the repository; wherever this spec says
  the license number is in `profile`, it comes from there.
- The Songs folder's path is a local setting too, the user environment variable
  `SONGSHEETS_SONGS` (decided 2026-12-11). `build <song>`, `meta <song>`, `service` and the planned `catalog` look a song up by its
  folder's name under it; `import` finds a relative path there, and `hymnal-index` writes into it. The path names the user, so it is
  never written into the repository. `profile.songs_root()` reads it, says how to set it
  when it is not, and refuses a path that is not a full one (built with `sheets service`).
- Windows only as designed: font widths are read from `C:\Windows\Fonts\arial*.ttf`, and
  shortcuts are `.lnk` files.
- External programs, reported clearly when missing. LibreOffice (rendering, and converting
  `.doc` copies in the catalog conversion) and Ghostscript (page images and character
  positions) are hard requirements of the commands that use them. Word is optional: no
  command needs it, and `render` can use it, with a time limit, for a second look at a
  layout (decision D4). OnlyOffice Desktop Editors (`x2t.exe`, named by `SONGSHEETS_X2T`, or found on `PATH`, then under
  `C:\Program Files\ONLYOFFICE\DesktopEditors\converter`, then the `Program Files (x86)` one), for
  the page count `sheets service` prints: it is the editor the user reads and prints from. It
  is optional; without it the count comes from LibreOffice and says so. The ChordPro program
  is not used (decision D22).
- The flat sign in numbers charts uses Segoe UI Symbol, which Arial does not cover. Before a
  root or bass number it is full size, not superscript (decision D6, amended 2026-12-07).
- The skills live in `~/.claude/skills/`, are written and tested with the
  `superpowers:writing-skills` skill, and are committed in the `~/.claude` repository. The
  `song-chart` skill's scenarios and their results are recorded there, in
  `docs/superpowers/skill-tests/2026-12-24-song-chart/`.

### 10.1 Probes of the ChordPro program (run 2026-12-05)

The design rests on how the ChordPro program behaves, so these ran before planning, on Lorem
Ipsum files in a scratch folder, with ChordPro 6.101.0. Results are below the table; the
sections they changed cite them. The probes are a record of that day: P2 and P7 used
directives that later decisions removed (`{x_slides}`, `{x_lp_break}`, `{x_status}`). They
do not need running again for the directives used now (`{x_roadmap}`, `{x_arrangement}`),
because P2 showed that the program passes any directive starting `x_`.

| # | Probe | The design depends on it because |
|---|---|---|
| P1 | Install; `chordpro --version` | Every other probe |
| P2 | A file with `{meta: ccli 0000000}`, `{x_roadmap: ...}`, `{x_slides: ...}`, `{x_lp_break: ...}` in strict mode: warnings or not | Section 4.1 assumes the `x_` lines pass silently and that `{meta: name value}` is the right syntax; neither was known before the probe (the docs say no `{ccli}` directive exists) |
| P3 | Chords `A7/C#`, `Dsus4`, `Asus`, `Bbmaj7`, `F#m7`, `C7/E`, `Em7b5`, `Cadd9` in strict mode | Whether strict mode accepts the catalog's chord names; the docs give a built-in list without naming these |
| P4 | `--transcode=nashville` on `{key: D}` with a `Bm` tonic, and on `{key: Bm}` | Section 4.1's minor-mode rule |
| P5 | `--a2crd` on a chords-over-words file shaped like the Emmanuel one (short fragments, a chord past the end of a line, `A7/C#`) | Whether the program's import is good enough to use, or `importers` keeps its own (`songkit.mono`) |
| P6 | Open a written `.cho` in the program and write it back as ChordPro (`-o out.cho`) | Whether the program keeps annotations, comments and `x_` lines, which matters if the user edits sources in its editor |
| P7 | A file with `{key: G}`, then `{key: A}` before its chorus, and `{x_status: stub}`, in strict mode and with `--transcode=nashville` | Section 4.1 writes a key change as a second `{key}` |

Results:

- **P1.** Installed from `ChordPro-Installer-6-101-0-1-msw-x64.exe` (GitHub release R6.101.0,
  unsigned, Inno Setup). `chordpro --version` prints `This is ChordPro core 6.101.0`. It
  installs into `C:\Program Files\ChordPro.ORG\ChordPro\` (silent install, `/VERYSILENT`,
  elevated). An elevated install into Program Files works from the Claude desktop app's
  shell; only per-user installs under AppData are redirected into the app's private copy
  of Windows. winget's `Vromans.ChordPro` is older (6.70).
- **P2.** Strict mode is **not** the default; it needs `--strict`. Without it, nothing in the
  file warns. With it, every `x_` directive passes silently, but `{meta: ccli 0000000}` warns
  `Unknown metadata item: ccli`, and `%{ccli}` prints empty in a PDF. With the config line
  `metadata.keys : [ append ccli ]`, both `{meta: ccli N}` and `{ccli: N}` pass strict mode
  and `%{ccli}` prints the number. Section 4.1 keeps `{meta: ccli N}`, which other apps that
  don't know `ccli` can still skip. Strict mode also warns
  `Song is missing {key} directive`, which a source with chords never lacks; a words-only
  source may (section 4.1).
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

1. Repository setup (decision D19): `pyproject.toml`, `gate.json`, pre-commit, CI, and the
   `.gitignore` exception that lets `tests/fixtures` hold `.docx` files (today it leaves out
   every `.docx`). CI needs a Windows runner with LibreOffice, Ghostscript and Arial. The
   two song-word checks of section 12.4 go in here: the local pre-commit check against the
   user's files, and the CI check that fixtures hold only Lorem Ipsum words. Then
   `metrics`, `chords`, `chordpro`, `placement`, `profile`, `docx_io`, with unit tests on
   Lorem Ipsum.
2. `files` (the safety layer of section 7.2: temporary name and rename, lock check,
   `_backups`, `--overwrite`) and `render`; `compose` for charts and lyrics sheets from a
   song source; `sheets build`, with its report when a file already exists;
   `sheets check --against` and `--pages`; `sheets meta`.
3. `importers`; `sheets import`; the round trip on the Lorem Ipsum samples.
4. `sheets catalog --dry-run` over the real folders. It writes nothing there. Its report
   shows the real folder shapes, labels and CCLI lines the importer must handle, which
   file each folder would be read from, every subfolder, and how many arrangements the
   real run would write, and is reviewed with the user.
5. The `service` module, the combined chords file, `sheets service` and
   `sheets paragraphs`. The command never imports; a song is imported with `sheets import`
   the first time a service needs it.
6. `fit`: column fitting by render-and-adjust, in the two passes of section 4.4.
7. Large print: every sheet laid out again from the source at 14 pt, with its own line
   cuts.
8. Rule checker against the rules document (`sheets check` without `--against`). It comes
   before the skills because `chart-format` runs it.
9. The three skills; move the standing rules into them.
10. The real `sheets catalog` run, after a few weeks of services have exercised the
   importer; review its report with the user.

Each step from 2 on ends with the Lorem Ipsum samples regenerated and compared with the ones
in the Template folder. Step 1 has no renderer yet; it ends with its unit tests passing.

**Plans.** Each piece is planned on its own so independent pieces can be built in parallel
(wave 1: `files`, `render`, `compose`, `importers`, `service`, `paragraphs`, the rule
checker). Plans are in `docs/superpowers/plans/`.

| Piece | Build step | Plan | State |
|---|---|---|---|
| Repository setup and core library | 1 | `2026-12-06-song-sheets-foundation.md` | Built |
| `files` | 2 | `2026-12-08-song-sheets-files.md` | Built |
| `render` | 2 | `2026-12-08-song-sheets-render.md` | Built |
| `compose` (single-song charts and lyrics sheets) | 2 | `2026-12-08-song-sheets-compose.md` | Built |
| `importers` (reading one chart, lyrics sheet or text file) | 3 | `2026-12-08-song-sheets-importers.md` | Built |
| `service` (reading a service description, shortcuts) | 5 | `2026-12-08-song-sheets-service.md` | Built |
| `paragraphs` (and the `sheets` entry point) | 5 | `2026-12-08-song-sheets-paragraphs.md` | Built |
| Rule checker (`sheets check` without `--against`) | 8 | `2026-12-08-song-sheets-rule-checker.md` | Built |
| The chart comparison (`songsheets.compare`) and `sheets check --against`, `--all` and `--pages` | 2 | `2026-12-10-song-sheets-compare.md` | Built |
| `sheets meta` | 2 | `2026-12-20-sheets-meta.md` | Built |
| `sheets build`, with its report when a file already exists (it calls the chart comparison) | 2 | `2026-12-20-song-sheets-build.md` | Built |
| The congregation sheet's chorus is no longer bold (rules document change of 2026-12-10; section 14) | 2 | `2026-12-20-song-sheets-build.md` | Built |
| `sheets import` and the round trip on the Lorem Ipsum samples | 3 | `2026-12-21-sheets-import.md` | Built |
| `sheets catalog --dry-run` | 4 | `2026-12-26-catalog-dry-run.md` | Built |
| The combined chords file, the combined lyrics file and `sheets service` (no large print, no render-and-adjust fitting) | 5 | `2026-12-17-song-sheets-service-command.md` | Built |
| `sheets hymnal-index` (a hymnal's index from saved hymnary.org pages) | 5 | `2026-12-17-song-sheets-service-command.md` | Built; parser checked on real TWC pages (2026-12-18) |
| Corrections after the first real service | 2, 3, 5 | `2026-12-21-first-service-corrections.md` | Built |
| `fit` (column fitting) | 6 | `2026-12-26-fit-column-fitting.md` | Built |
| `fit`: compacting the columns the way it is done by hand | 6 | `2026-12-31-fit-hand-compaction.md` | Built |
| Large print of a finished combined chords file (`sheets large-print`, section 4.4) | 7 | none: ported from the session scripts on 2026-12-23 | Built |
| Large print laid out from a song source (`build --large-print`) | 7 | `2026-12-26-build-large-print.md` | Built |
| Two hymnals in a service, the `words` option and shortened reading headings | 5, 7 | `2026-12-31-two-hymnals.md` | Built |
| The `song-chart` skill, and the test that keeps it in step with the commands | 9 | `2026-12-24-song-chart-skill.md` | Built |
| The `chart-format` skill, the test that keeps it in step with the commands, and the test of its sequence of commands | 9 | `2026-12-26-chart-format-skill.md` | Built |
| The `service-files` skill | 9 | none yet | Not planned |
| The real `sheets catalog` run | 10 | none yet | Not planned |

**Next.** The pieces marked "Not planned" are what is left, in build-step order. Build step
2 was planned as three pieces on 2026-12-10, since `sheets build` calls the chart
comparison and `sheets meta` needs neither; `sheets build` and the chorus change were built
on 2026-12-20, and so was `sheets meta`. `sheets import` was built on 2026-12-21. The
`song-chart` skill was written on 2026-12-25, ahead of the other two skills, since `build`
and `import` are all it needs. The `chart-format` skill was written on 2026-12-27.
Section 14 keeps the current
state and the next thing to do.

Done means, for the whole toolkit (details in section 12.4):

1. The four Lorem Ipsum samples (numbers chart, keyed chart, slide lyrics sheet, congregation
   lyrics sheet) rebuild from source files.
2. One real song imported from its numbers chart rebuilds in two keys.
3. The 2026-11-22 service rebuilds from a service description into its three combined files,
   and the 2026-12-06 service into its combined chords file.
4. Every song folder has a song source or is listed in the catalog report with the reason
   it has none, and the report shows each imported chart's round trip.
5. The repository holds no song words or Scripture text.
6. Chord placement is checked automatically (goal 2): the placement tests of section 12.2
   pass, and `check --against` runs in the round trip and, for a chart in the same key, in
   the `song-chart` skill.
7. No user file was replaced or edited without `--overwrite` and a backup (goal 4): the
   file-safety rows of section 12.4 pass.
8. Claude can do a chart, a Sunday's files and a format fix by following the three skills,
   without writing a new script (goal 5): each skill has been run once on a real request.

## 12. Test cases

The tables are grouped by subject, not by kind of test: 12.1 to 12.3 are mostly unit tests
and 12.4 mostly runs whole commands, but a few rows of each kind sit in the other tables
beside the behavior they belong with. Each row states a case and what is expected; the
tests written from them use the methodology's `When ..., <function> should ...` form.
All use Lorem Ipsum text only. Expected numbers below were worked out from Arial's metrics: a space is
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
| `C#M` read in E (typo for minor in one source); `CM` read in C | each rejected with a message naming the chord, not silently read as minor (the prototype read a capital `M` as minor) |
| `C9`, `C11`, `C13`, `Cmaj9` read in C | `1` with a superscript `9`, `11`, `13`; `1` with small `maj` and a superscript `9`. Each written back in C gives the chord it came from; none rejected |
| `1/3` written in A | `A/C` + superscript `#` |
| `2/#4` written in G | `A/C` + superscript `#` |
| `6` + superscript `7` written in A | `F` + superscript `#7` |
| flat 7 + `add9` written in C | `B` + superscript `b`, small `add`, superscript `9` |
| `Bbadd9` read in C, typeset as numbers | full-size flat sign (Segoe UI Symbol) + `7`, small `add`, superscript `9` |
| `C7b9` read in C, typeset as numbers | `1` + superscript `7`, superscript flat sign, superscript `9`: a flat inside an extension stays superscript |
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
| First chord, gap wanted 10.0 pt from the start of the line (the two-space minimum between chords does not apply to a first chord) | 3 whole spaces (10.01 pt); no fine space |
| First chord, gap wanted 5.0 pt | 1 whole space + one 6 pt space (5.00 pt). Whole spaces alone would be 1.66 pt off |
| First chord, gap wanted 4.0 pt | 1 whole space (3.34 pt); 0.66 pt off is inside the 0.8 pt allowance, so no fine space |
| Second chord, on the next word, wanted 5.0 pt after the first ends (two spaces would land 1.67 pt past), on a line with room and on a line already as wide as the column | the same on both: no space is added to the lyric, because one space is not past the syllable; the gap is 1 whole space + one 6 pt space (5.00 pt); not reported |
| Second chord, on the next word, wanted 0.5 pt after the first ends (one space would land 2.84 pt past), on a line with room | one regular space is added to the lyric between the two words; the chords are 1 whole space apart, 0.50 pt short of the syllable's new place; no fine space, no hyphens; not reported |
| Second chord, on the next word, wanted 1.0 pt after the first ends, on a line with room (a spread that needs a fine space) | one regular space is added to the lyric (the gap wanted is then 4.34 pt, and one space alone is 1.00 pt short); the chords are 1 whole space + one 4 pt space apart (4.45 pt, 0.11 pt off); not reported |
| Second chord, on the next word, whose syllable starts 5.0 pt before the first chord ends, on a line with room | three regular spaces are added to the lyric (two would leave one space 1.66 pt past); the chords are 1 whole space + one 6 pt space apart (5.00 pt); not reported |
| The "wanted 0.5 pt" case on a line already as wide as the column | no space added; 1 whole space between the chords; the chord is reported as 2.84 pt past its syllable |
| After any spread (property test over gaps wanted from −20 pt to 2.5 pt) | the chords are 1 whole space apart, or 1 whole space + one fine space, never 2 spaces; the chord is within 0.8 pt of its syllable; the number of spaces added is the fewest that allows it |
| Second chord, inside the same word as the first, wanted 5.0 pt after it ends | 1 whole space + one 6 pt space (5.00 pt); the word is not hyphenated |
| Second chord, inside the same word, wanted 3.5 pt after the first ends | 1 whole space (3.34 pt); the word is not hyphenated; not reported |
| Second chord wanted 2.0 pt after the first ends, inside the same word, on a line with room | one space is 1.34 pt past, so the word gets one spaced hyphen at that syllable break (10.67 pt; decision D24); the gap wanted is then 12.67 pt and is filled by rule 2: 4 whole spaces (13.34 pt, 0.68 pt off); not reported |
| Second chord, inside the same word, whose syllable starts 9.0 pt before the first chord ends (a chord wider than its syllable), on a line with room | one spaced hyphen is not enough (one space would still be 1.67 pt past), so one regular space is added after the hyphen, `Lo -  rem`; the chords are 1 whole space + one 6 pt space apart (5.00 pt); one hyphen, never two; not reported |
| Either of those two, on a line already as wide as the column | no hyphen; one whole space between the chords; the chord is reported with how far it sits past its syllable |
| Chart: `Fmaj7` on `lorem,` and `G7` on the next word, `ipsum`, where `Fmaj7` is too wide to end before `ipsum` starts | the lyric gets regular spaces after the comma; `G7` one space after `Fmaj7`, or one space and a fine space, and within 0.8 pt of its syllable; one lyric line, not two; nothing reported (section 5, rule 3 step 1) |
| The same song built as a lyrics sheet | single spaces between words; no spreading |
| Chart: a lead-in chord `[A7/C#] Lorem ipsum` (section 5, rule 11) | the chord at the left edge; the lyric indented by regular spaces so its first letter is after the chord's start; every later chord within 0.8 pt of its syllable |
| The same line in a lyrics sheet | `Lorem ipsum` at the left edge, no indent |
| Old chart whose line starts with a chord over two spaces of indent | song source holds `[A7/C#] Lorem ipsum`, a lead-in, not `[A7/C#]Lorem ipsum` (rule 8 gives way to rule 11); built again, the chart matches within 0.8 pt |
| Chart: a lead-in chord `[A7/C#] [D]Lorem ipsum`, with a second chord on the first letter of the first word | the indent is more than two spaces: enough that `D` follows `A7/C#` by the gap of rule 3 and sits within 0.8 pt of `Lorem`; the two chords do not overlap |
| Chord past the end of the words by 3 fixed-width columns | placed 3 spaces after the width of the words |
| Chords typed one space apart past the end of the words | kept together as a run, one space apart |
| Any uncrowded layout (property test) | every chord within 0.8 pt of its wanted position; positions strictly increase; no two chords closer than 1 whole space; closer than 2 spaces only in a tight spot, a packed line, a run past the words or a chord-only line |
| A song with a word that gets spaced hyphens on its chart (the "wanted 2.0 pt" row above), built as a slide lyrics sheet, a congregation lyrics sheet, and in a combined lyrics file; and its song source after the chart build | the word printed whole (`Lorem` for `Lo[..]rem`), no hyphens and no extra spaces, in all three; the song source is unchanged |
| The same song as a numbers chart and as a letter chart | hyphens decided separately for each from its own chord widths; a word may be hyphenated in one and whole in the other |
| First chord, gap wanted 5.5 pt | 1 whole space + one 8 pt space (5.56 pt). The closest whole count, 2, overshoots by 1.17 pt, so adding to it cannot work |
| The same lines laid out at 14 pt (large print, section 5 rule 5) | laid out again from the source, not scaled: a space is 3.892 pt; every chord within 0.8 pt of its syllable at 14 pt; a gap may get a different fine space than at 12 pt |
| A line with a spread that just fits the column at 12 pt, laid out at 14 pt where the spread line would not fit | at 14 pt the crowded gap is tightened, not spread, if the line fits that way; the regular chart keeps its spread |
| A chord after the last word, where the chord over the last word runs past the last letter | it follows that chord by two spaces; a run after it stays one space apart |
| A superscript `7` at 12 pt | 4.34 pt wide (0.556 of the size, times 65%), to within 0.01 pt |
| First chord, gap wanted 4.136 pt (one space is exactly 0.8 pt off) | 1 whole space; no fine space, because the rule is "more than 0.8 pt". Compared in whole thousandths of a point (4136 − 3336 = 800), since the same subtraction in floating point gives slightly more than 0.8 |
| First chord, gap wanted 4.14 pt (one space is 0.804 pt off) | 1 whole space + one 2 pt space (3.89 pt, 0.25 pt off) |
| First chord, gap wanted 5.004 pt, exactly midway between one and two whole spaces; the same input run twice | both whole counts are 1.668 pt off, so the fine space step decides: 1 whole space + one 6 pt space (5.004 pt); the layout is identical on both runs |
| Second chord wanted 8.0 pt after the previous chord ends | 2 whole spaces + one 4 pt space (7.78 pt); not reported as crowded |
| Second chord, inside the same word, wanted 4.0 pt after the first ends | 1 whole space (3.34 pt, 0.66 pt off); no hyphens added; both chords within 0.8 pt of their syllables |
| The fine space | bold, as section 5 rule 2 says; `check` reports a fine space that is not bold |
| A chord-only line `[A] [E] \| [D]`, as built | exactly one body-size space (3.34 pt at 12 pt) between each chord or bar and the next |
| `metrics`: a space, a `7` and a `W` at 12 pt in regular Arial | 3.336 pt, 6.672 pt and 11.328 pt; bold text is measured from the bold font file, never the regular one |

### 12.3 Importing, splitting and writing

| Case | Expected |
|---|---|
| Lyric with spaced syllable hyphens (`lo - rem ip - sum`), a chord over each syllable | hyphens and their spaces removed: the song source holds `lo[..]rem ip[..]sum`; each chord still over the same syllable; the import output lists each joined word |
| Lyric line ending in a hyphen (`lorem ip -`) | the hyphen is left as it is and reported; nothing is joined across the line end |
| Lyric with a run of spaces typed to spread chords | collapsed to one space; chords keep their words |
| Lyric with a modifier-letter apostrophe or a straight one | written as a curly apostrophe |
| A reading heading (bold label, then regular text) followed by regular text | not treated as a chord line |
| A section label followed by a chord line | not treated as a chord/lyric pair |
| Line wider than the column, with a comma 40% of the way along | cut after the comma; second half capitalized |
| Wide line with four chords, two in each half | two chords on each new chord line, each within 0.8 pt of its syllable |
| Wide line whose chords are all in one half | the half with no chords prints its lyric line alone, with no blank line above it |
| Wide line with a cue on its chord line, over a half with no chords | the cue prints on a chord line above that half |
| Wide lyric line with no chords | cut like any other wide line, with no chord line above either half; reported if it cannot be cut |
| Wide line with a cue after its last word | the cut falls between words of the lyric, never before or inside the cue |
| Words fit but chords run on past the column | chords over the words stay; the rest move to a chord-only line directly under the lyric line; the lyric is not cut; `check` on the built chart does not report that chord-only line |
| Line that cannot be cut so both halves fit | reported; left alone |
| A wide line with a crowded chord pair on neighboring words (it needs a spread and a cut) | laid out first with its spread; the cut point is chosen from that layout's widths; each half is then laid out again, and every chord in both halves is within 0.8 pt of its syllable |
| The same wide line built as a letter chart and as a numbers chart, where the letter chords are wider | each is cut by its own laid-out widths; the two may cut at different words; neither is reported for it |
| A line that fits the column as typed, with a crowded pair whose spread would push it past the column | one line: the gap is tightened; no spread and no cut |
| Paragraph that starts with blank lines, ends with blank lines, or has three or more in a row | leading and trailing ones removed; a run of three or more becomes one |
| Two blank lines in a row inside a chart (road map line, then spacer) | kept |
| A requested column start in the middle of a paragraph | the paragraph is divided there and the break is the first thing in the new paragraph |
| Read a .docx, write it back unchanged | the same paragraphs, lines and runs (round trip) |
| A .docx whose body text has no size of its own and a 12 pt default in `styles.xml` | read as 12 pt |
| Size table in the rules document vs `profile` | identical, read by the test from both |
| Placement constants in the rules document (0.8 pt, two spaces, fine space sizes) vs `profile` | identical, read by the test from both |
| Lorem Ipsum song source with every row of the section 4.1 table, written then read (`chordpro`) | the same song: metadata, sections and labels, chords at the same letters, annotations, comments, `x_` directives |
| A ChordPro file with a directive the module does not know (`{x_other: 1}`, `{album: x}`) | read without error; written back unchanged |
| A ChordPro file with `[A] [E] \| [D]` on its own line | one chord-only line, chords and bars one space apart |
| The Lorem Ipsum source as the ChordPro program writes it back (`{start_of_verse label="Verse 1"}`, `{tempo}` moved above `{meta}`, two blocks of `#{chord: ...}` lines) | read as the same song as the original; the `#` lines are ignored (probe P6) |
| An old chart with `C°` or `Co7` | the song source holds `Cdim`, `Cdim7` (probe P3) |
| A sheet whose CCLI line ends `CCLI License # 00000`, and one ending `CCLI License: #99999` with `profile` holding 00000 | both sources hold no license number; the second is reported as a different license |
| House numbers chart imported (Lorem Ipsum sample `- #`) with reference key G | letters in G at the letters the numbers sat over; label cues become `{comment_italic}`; chord-line cues become annotations |
| Old lyrics sheet with `lo - rem` copied from a chart | song source holds `lorem`; reported as a joined word, as for charts |
| CCLI line `© 0000 Lorem Music - Ipsum Publishing` | kept exactly, ` - ` included; nothing reported as joined |
| Chords-over-words text in short fragments, with `--words` from a lyrics sheet of longer lines (the Emmanuel shape) | each chord on the letter it was typed over; a chord typed past a fragment's end lands on the next fragment's first letter, or after the last word if the fragment ends the line |
| Chords-over-words text whose words do not match the lyrics sheet | rejected, naming the section and line number of the first line that differs, without printing its words |
| Lyrics sheet imported with no chords (blocks: verse, bold chorus, verse, `(Chorus x2)`) | on a slide sheet, plain blocks in a row become one verse-kind section until a chorus, a repeat marker or a blank-slide note ends it (on a congregation sheet each plain block is its own verse); verses are numbered in order, and the grouping is reported as a guess; the bold block is `{start_of_chorus}`; the order and repeats become `{x_roadmap: V1-C-V2-CC}` |
| A congregation sheet with no bold block and a block over 6 lines; the old one with a bold chorus (fixture `-bold`) | the first imports as verses with the note `no chorus found ...` (a sheet of short blocks is read as a slide sheet first and gets no note, decision B11); the second finds its chorus |
| Road map `I-V1-C-V2-CC-B-C`, built as a slide lyrics sheet | Verse 1's words, the chorus's words, Verse 2's words, `(Chorus x2)`, the bridge's words, `(Chorus)`; nothing for the intro |
| Road map `V1-CC-V2-C`: the chorus is doubled the first time it is sung | the chorus's words, then `(x2)` under them; later `(Chorus)` |
| Road map naming a section with no words (`I`, or a token for an Interlude or Instrumental section) | no slide and no marker for it |
| Road map `V1-PC-C-T` on a source with sections `Pre-Chorus` and `Tag` (tokens not in `profile`'s table) | `PC` and `T` are matched to those sections by their labels' initials, and reported; their words are printed |
| Road map token `T`, no `Tag` section in the source, and a `Tag` label in the folder's most recently saved chord chart | `build --lyrics` stops and names the token, the label and that chart; no lyrics sheet is written; no words are taken from the chart; charts still build |
| Road map token `X` that matches no label in the source or the folder's charts; and a token that matches two different sections in the source | `build --lyrics` stops and names the token; no lyrics sheet is written; charts still build |
| A source with no road map, built as a slide lyrics sheet | each section that has words, once, in the order written; reported |
| A words-only source with no `{key}` (imported from a lyrics sheet): `build --lyrics`; `build --key G`; `build --numbers` | the lyrics sheet is built; each chart build stops and says the source has no chords; nothing is written for it |
| A source with a CCLI number and no `{copyright}`; with `{copyright}` and no CCLI number; with neither | `CCLI Song # 0000000 CCLI License # <profile number>`; `© 0000 Lorem Ipsum Publishing CCLI License # <profile number>`; no CCLI line. The build's output names the missing part each time |
| A source with `{copyright: Lorem/Ipsum: Public Domain}` and no CCLI number; the same with a number | `© Lorem/Ipsum: Public Domain`, with no note; `CCLI Song # 0000000 © Lorem/Ipsum: Public Domain CCLI License # <profile number>` |
| A key-change source with `Chorus` written twice (G, then A) with the same words, sung in the order `V1-C-V2-C` | its chorus's words once, then `(Chorus)`; the second writing adds no slide; the congregation sheet prints the chorus once |
| A source with two `Chorus` sections whose words differ in one line | `build --lyrics` and `build --congregation` stop, name the label, and say to label the second `Chorus 2`; no lyrics sheet is written; charts still build |
| That key-change source, `build --lyrics --skip Chorus`; and `--skip Chorus,Chorus#2` | the first still prints the chorus's words and `(Chorus)`, since one copy is left; the second prints no chorus and no error about the `C` tokens |
| Road map `I-V1-C-E-O` on a source with no `Intro`, `Ending` or `Outro` section (each is only a note) | no slide for `I`, `E` or `O`; the build's output says that `E` and `O` have no section; the lyrics sheet is written |
| Road map `V1-C-V2-C` on a source with no `Verse 2`; and road map `V1-B-C` on a source with no bridge | `build --lyrics` stops and names the token; no lyrics sheet is written; charts still build |
| Road map `V1-C-V2` on a source whose chorus is labeled `Refrain` and has no `Chorus` | `C` is the refrain: its words are printed bold on the slide lyrics sheet only, and the chart's label reads `Refrain`; nothing reported as guessed |
| Source written `Verse 1`, `Verse 2`, `Chorus`, `Bridge` with road map `V1-C-V2-C`, built with `--congregation` | `Verse 1`, the chorus (in regular type), `Verse 2`, then `Bridge`, which the road map never names; each once |
| A source with no road map, built with `--congregation` | every section that has words once, in the order written |
| A source with a `Reading` section between `Verse 1` and `Verse 2`, built as a chart and with `--congregation` | the chart prints the `Reading` label and the text in regular type with no chord line; the congregation sheet prints the text in its place between the verses |
| A chord written inside a `Reading` section | an error naming the line; nothing written |
| Numbers chart imported where the folder has no keyed chart (decision D20) | reference key C |
| A folder with `<Song> - #.docx`, `<Song> - # (large print).docx` saved later with the same chords, and `<Song> (blues) - #.docx` with different chords in its chorus | the song source is read from the `- #` chart; the large print chart is listed as a variant with the same chords and gets nothing; the blues chart gets `<folder name> - blues.cho` holding `{x_arrangement: blues}`, and the report says how many chords differ and in which section |
| A folder whose only charts are `- G (large print).docx` and `- D capo 3.docx` | the `- D capo 3` chart is read, since large print is passed over; its key is reported as a guess; the large print chart is compared as a variant |
| A folder whose only chart is `- G (large print).docx`; and one whose only chart is `- # chorus only.docx` | each is read, since nothing else has chords; the report says the source came from a large print chart, and from a partial chart that lacks sections |
| A folder with two plain keyed charts, `- G.docx` and `- A.docx`, and a plain numbers chart | the numbers chart is read; the reference key is the key of whichever keyed chart was saved last; the report names both; both keyed charts compare as the same chords and get nothing |
| A folder with a keyed chart `- G.docx` (older), `- C alt. 2.docx` (newer) and no numbers chart | read from `- C alt. 2`, the most recently saved chart in a key; `- G` is compared as a variant |
| A folder with a numbers chart, an old `.doc` keyed chart saved later, a chords-over-words text file and a lyrics sheet | the numbers chart is read; the `.doc` is converted and compared as a variant; the text file and the lyrics sheet are listed |
| A folder with a lyrics sheet and a keyed chart saved years earlier | the keyed chart is read: any chords beat words only |
| A variant in another key with the same chords (`- A.docx` beside a source in G); one with a capo name and no `Key:` line (`- Eb (C capo 3).docx`) whose chords match in C | both count as the same chords: the comparison is in numbers, and the capo chart is tried in each key its name gives; no arrangement is written |
| A variant that lacks the bridge and cuts two lines differently, chords otherwise the same | the same chords; no arrangement |
| Two variants with different chords whose notes are both `alt.` | two arrangement files, the second named with a count; both reported |
| `Forever (Johnson) - G.docx` in the folder `Forever (Johnson)`; `Lorem (blues) - G.docx` in the folder `Lorem` | the first has no variant note; the second's note is `blues` |
| `catalog --dry-run` on a tree where two variants have different chords and one folder has a version subfolder | the report says three arrangements would be written; none is |
| A song folder `Lorem` with a subfolder `Dolor version` holding a chart | `Lorem/Dolor version/Dolor version.cho` holding `{x_arrangement: Dolor version}`; `build Lorem --arrangement "Dolor version" --key G` builds from it and writes the chart inside the subfolder; `build "Dolor version"` is "no such song" |
| Two charts in one folder saved at the same second | the one whose name comes later in alphabetical order is "the most recent", on every run |
| A chart with a packed line (two phrases on one line), in a folder whose lyrics sheet has those phrases on two lines | the source keeps the one line; the import reports that line, by section and line number, as divided by the lyrics sheet; no words are printed |
| Two short source lines one after the other | built as two lines on the chart; the build never joins them |
| A chart with a labeled `Intro` section holding a chord-only line; a chart with a one-line italic note `intro: G C D x2` with bold chords | the first imports as `{start_of_verse: Intro}` with its chord line; the second as `{comment_italic: intro: [G] [C] [D] x2}`; built again, the note is one italic line with the chords bold |
| Label lines `Chorus 2`, `Chorus*`, `Refrain`, `Prechorus`, `verse 1`, `Verse` with no number, `Bridge 2`, `Interlude 2 (guitar lead)`, `End:` and an unknown word | chorus kind for the first three, bridge kind for `Bridge 2`, verse kind for the rest; the source holds `Chorus 2`, `Chorus*`, `Refrain`, `Pre-Chorus`, `Verse 1`, `Verse`, `Bridge 2`, `Interlude 2 (guitar lead)` and `Ending`; the three changed labels are reported; the unknown word is kept as written and reported |
| A label line with a cue after two or more spaces (`Verse 2  lorem solum`) | the label, then `{comment_italic: lorem solum}` as the section's first line |
| A first line holding road map, tempo and key together, on a keyed chart | `{x_roadmap}`, `{tempo}` and `{key}`; with an unreadable tempo, the other two are set and the tempo is reported |
| A numbers chart whose first line has `Key: G` filled in, in a folder with a plain keyed chart in D | the `Key: G` is ignored and reported; the reference key is D (decision D20) |
| A house chart with no CCLI line; and one with an extra line in its header (four header lines, not three) | each imports its sections and chords; the first reports "CCLI line not read", the second reports the line it could not place; neither stops with an error |
| A chart with a section labeled `Reading`, imported; the same label under `check` | `{start_of_verse: Reading}` with its text in regular type; nothing reported as guessed; `check` does not report the label |
| CCLI lines ending `CCLI License No. 00000`; holding song number, copyright and `w. by` authors in one line; and a chart with no CCLI line | the first holds no license number; the second gives `{meta: ccli}`, `{copyright}` and `{composer}`; the third is reported as "CCLI line not read" |
| A CCLI line in a shape the importer does not know | left out of the source whole and reported; nothing from it lands in `{copyright}` |
| A fixture chart with a picture, a comment, highlighted text and underlined text | the source has the chords and words; the import prints a count of each kind left behind |
| File types `.DOC` and `.Docx` | read like `.doc` and `.docx` |
| Fixture chart built by the toolkit with one chord moved one space (3.34 pt) right | imported at that letter; the round trip lists that chord with its move, and no other chord (`tests/integration/test_command_import_rendered.py`) |
| Fixture chart built by the toolkit itself from a Lorem source, imported and built again | the round trip lists exactly the four chords import corrects (section 5, rule 8); a chart with a key change lists none and gives a largest move of 0.00 pt (`tests/integration/test_command_import_rendered.py`). (A hand-made chart cannot promise this: a chord up to 0.8 pt from its letter one way can be rebuilt up to 0.8 pt the other way.) |
| `^one beat` on a chord line over a point of the words | an annotation `[*one beat]` at that letter |
| `^one beat` at the end of a lyric line, under a chord past the words | `[*^one beat]` after every chord and bar of the line, as many spaces on as the chart has; built again, the caret and its place are back |
| Two chords past a line's last word, the second at the build's minimum gap | each written at its distance from the last letter; built again, both are where they were (`tests/unit/test_importers_round_trip.py`) |
| A block closed by a brace and `last time x3` | `[*} last time x3]` at the end of the block's last line; built again, the brace and the words are back |
| A source saved with a byte order mark and Windows line endings | read as the same song; neither reaches a chord, a label or a directive |
| Wide line with a comma at exactly 35% of its width; and at 34.9% | cut after the comma; comma ignored and the line cut at the most balanced word gap |
| A line exactly as wide as the column; and 0.01 pt wider | not cut; cut |
| Wide line with a chord on the last letter of the first half and one on the first letter of the second | the first stays on the first chord line; the second goes to the second |
| Plain-chart names: `- #`, `- G`, `- Bb`, `- F#`, `- D,E`, in any letter case of the file type | each is a plain chart |
| Names with a note: `- C alt. 2`, `- C compact`, `- # chorus only`, `- G short`, `- G altered`, `- G (no bridge)`, `- Bb (C capo 3)`, `- G (large print)` | none is a plain chart, so none sets a numbers chart's reference key; `(large print)`, `chorus only`, `short`, `(no bridge)` and `compact` are passed over when choosing the file to read; `alt. 2`, `altered` and the capo chart are not |
| A folder with two plain keyed charts, `- G.docx` (older) and `- A.docx` (newer), and no numbers chart | read from `- A`; reference key A; `- G` is compared as a variant and, with the same chords, gets nothing |
| Plain charts `<Song> - Bm.docx` and `<Song> - #.docx`; and `<Song> - F#m.docx` alone | reference key D, and the report says "D, from Bm"; reference key A |
| Lorem key-change chart named `- G,A`: G sections in column one, `modulate to A` and A sections in column two, `Chorus` written twice | one source with `{key: G}` at the top and `{key: A}` before the second `Chorus`; the `modulate to A` cue is not in the source; both `Chorus` sections kept |
| `lorem-ipsum` (no spaces) with a chord over each half; and with a chord over the first half only | the hyphen is kept in both; chords over the same letters |
| A chord exactly midway between two letters | imported at the earlier letter |
| Wide line cut at a word gap, and one cut after a comma | the second half starts with a capital letter in both |
| A line so wide that one half is still wider than the column after one cut | reported and left as it was; it is not cut twice |
| Road map `V1-C-V1` and `V1-C-B-C-BB`, built as a slide lyrics sheet | `(Verse 1)` for the repeated verse; `(Bridge x2)` for the doubled bridge after its words were printed |
| Road map `V1-BB-C` | the bridge's words, then `(x2)` under them |
| A lyrics-only folder with a slide lyrics sheet and a congregation sheet; and one with only a congregation sheet | words from the slide sheet, the other listed; words from the congregation sheet, and the report says so |
| A folder with a chords-over-words text file and no Word file; a folder with only a PDF | the first is imported; the second has no source and its report row says "PDF only" |
| `X - Copy.cho` beside `X.cho` | `build X` uses `X.cho`; the catalog report lists the other file |
| Table of road map tokens in `profile` vs the rules document (2.2) | identical, read by the test from both |
| Road map tokens `C2`, `E`, `V3` on a source holding `Chorus 2`, `Ending`, `Verse 3` | each matched through the table; nothing reported as guessed |
| Road map tokens `V`, `P`, `P2`, `C1`, `O` on a source holding `Verse`, `Prechorus`, `Pre-Chorus 2`, `Chorus 1`, `Outro` | each matched through the table; nothing reported as guessed |
| Road map `V1-C-BBB-C-BBB` and `V1-BBBB` | the first: the bridge's words with `(x3)` under them, then later `(Bridge x3)`; the second: the bridge's words with `(x4)` under them |
| Road map `V1-CC` on a source whose chorus is eight lines (two blocks) | two blocks of four lines; `(x2)` under the second block only |
| Road map tokens `B2` and `E2` on a source holding `Bridge 2` and `Ending 2`; a source with a bare `{start_of_chorus}` and token `C` | each matched to the section with that label; the bare chorus is the section `Chorus`; nothing reported as guessed |
| Road map `V1-RR-C` | an error naming the token: a reading is not repeated |
| A `Reading` section of nine lines, road map `V1-R-C`, built as a slide lyrics sheet | the reading on one slide of nine lines in regular type, not cut into blocks of four |
| A source with `{key: G}` and a later `{key: A}`, built with `--numbers` | each section's numbers count from the `{key}` above it; the first chord of a section that starts on A after the key change is `1` |
| `build --key G,A` on a source with one `{key}`; `build --key G` on a source with `{key: D}` then `{key: E}` | an error naming the option, nothing written; a chart in G then A, named `- G,A.docx` |
| A source with `{key: F#m}` as its second key; with `{key: Bbm}` | stops; the message says to write `{key: A}`; `{key: Db}` |
| Two `.cho` files in one folder that both hold `{x_arrangement: blues}`; `<folder name>.cho` holding `{x_arrangement: blues}` | an error naming both files; an error naming the file. Nothing is built |
| Road map `V1-C-R-V2-C-R` on a Lorem source with two sections labeled `Reading` | the first `R` prints the first reading's text on its own slide, the second `R` the second's; neither prints a repeat marker |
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
| `build --key G` with no CCLI details in the source; with no road map; with no tempo | builds; the chart has no such line and no placeholder text; the output names each thing left out (decision D10) |
| `meta` for one song with two built charts | the song source's `{copyright}`, `{meta: ccli}` and `{composer}` change; both charts' bytes are unchanged (`TestRunMeta`) |
| `check --against` on a chart and a copy with one chord moved 3 pt | reports that chord and no other |
| `import` of a chart | the input file's bytes are unchanged afterwards (`tests/unit/test_command_import_run.py`) |
| Lorem Ipsum numbers and keyed samples rebuilt from source | every chord within 0.8 pt of its syllable as OnlyOffice draws it, and within 1.0 pt as LibreOffice draws it (the end of this row says why). Against the current sample files: within 2.5 pt, and every chord more than 0.8 pt from the sample is listed. (The samples were made with whole spaces only, so a sample chord can be up to half a space, 1.67 pt, from its syllable, and the rebuilt one up to 0.8 pt the other way.) Known exception, measured 2026-12-10: in the numbers sample, two chords that come after their line's last word are 3.14 pt and 2.75 pt from the rebuild (line 31, chord `4`; line 67, chord `1/3`). The test names those two and holds every other chord to 2.5 pt. Decided 2026-12-20 (decision B2): not placed differently; the exception stays. Known exception, found 2026-12-20: 12 chords of the rebuilt samples (10 of the keyed chart, 2 of the numbers chart) sit 0.81 to 0.97 pt left of their syllable on the rendered page; until 2026-12-26 the test pinned them (`DRAWN_MISSES`, each by name with its measured distance rounded up to the next 50 millipoints as its bound) and held every other chord to 0.8 pt; the key-change chart has none. Cause, measured: LibreOffice draws each chord-line space about 11 to 16 thousandths of a point narrower than the font's advance, and that adds up across a line (the metrics' per-mille rounding of Arial's space, 3.336 pt against the exact 3.334 pt, explains only 2 of those). An internal placement target of 0.5 pt would bring every drawn chord within 0.8 pt, but it changes rules document 2.3 item 4a (whole spaces within 0.8 pt are taken as they are) and 10 placement test expectations. Decided 2026-12-21: not made. The user compared renders of the 12 chords both ways and found the difference too small to see, so the placement and the pinned list stayed. Changed 2026-12-26: both programs were measured. OnlyOffice, where the sheets are read and printed, draws every chord of both samples within 0.8 pt (the worst is 0.70 pt); the 12 misses are LibreOffice's alone. The pinned list is gone. A test marked `local` holds every sample chord to 0.8 pt in OnlyOffice; CI does not run it, because OnlyOffice writes the font index its converter needs only when the desktop program is opened. The LibreOffice test, which CI runs, holds every sample chord to 1.0 pt (`LIBREOFFICE_BOUND`) and allows no more chords past 0.8 pt than were measured, 10 keyed and 2 numbers, without naming them. The placement and rules document 2.3 item 4a are unchanged. |
| Lorem Ipsum lyrics samples rebuilt, slide sheet and congregation sheet | same lines and formatting as the fixtures, run for run (the congregation fixture now has a regular chorus; `lorem-sample-congregation-bold.docx` keeps the old bold one) |
| One real song imported from its numbers chart and built in two keys | every uncrowded chord within 0.8 pt of its syllable in both builds, and within 2.5 pt of its position in the numbers chart (a hand-made chart, as in the samples row above); every chord more than 0.8 pt from the numbers chart is listed, crowded ones included |
| 2026-11-22 service, regular size | 3 pages; each song starts in the column it does in the hand-edited `11-22-26 chords.docx`: songs numbered in service order: page 1 left song 1, right song 2; page 2 left song 3 then song 4; page 3 left song 5, right song 6 (Not measured again with `fit`, 2026-12-27; decision F13 of `2026-12-26-fit-column-fitting-design.md`.) |
| 2026-11-22 service, large print | 4 pages; column starts as in the file built on 2026-11-21 (songs numbered in service order: song 2 p.1 right; song 3 p.2 left; song 4 p.2 right, its Verse 3 p.3 left; song 5 p.3 right, its Verse 4 p.4 left; song 6's verse p.4 right) |
| 2026-11-22 combined lyrics file | 1 page; three songs and four readings, each reading under its reference and translation with no section heading (no `CTW:`, `Benediction:` or `Reading:`); Prayer and the other sections with no reading are not printed; no chord symbols |
| Lorem service whose combined lyrics file fits one page with room to spare: several readings, then one song printed in full | the song starts at the top of a column after a column break and stays in that column; one blank line at the text size stands before each reading's reference line; still one page; the output gives the number of blank lines added |
| The same, where the blank lines would push the file onto another page | only as many are added as keep the page count; none if one more would add a page |
| A song whose slide lyrics hold a `[instrumental: blank slide]` line, in a combined lyrics file | the line is not printed and no empty block is left where it was; the song's own slide lyrics sheet still has it (tested on a slide-lyrics document handed to the combined lyrics builder; the build itself never writes that line) |
| Lorem service: an `item` with a reading, a bare `reading`, an `item` with no reading, and an `item` with a reading and `lyrics-heading` | combined lyrics file: the first two print the reference line and the text, with no heading; the third prints nothing; the fourth prints its heading, the reference and the text, each as its own paragraph of one line. Combined chords file: all four headings print |
| `item Sermon \| note: Lorem Ipsum` and `item Benediction \| reading <ref> NIV \| text: lorem ipsum` (fixture text) | the heading bold, the note after it in regular type; the reading printed as a reading heading with the given text under it |
| A combined file one line too long for its column, with a section heading and its reading text on separate lines | `fit` starts the reading text on the heading's line and reports it; no song moves column |
| The same, still too long after that | the spacer after a song's header lines and the one before its CCLI line are removed, and reported; no line inside a section is removed |
| Lorem service whose first-pass layout ends on a page less than half full, with white space earlier and a reading typed as several short lines | second pass: the reading's lines are run together first, and reported; if that is not enough, the other steps of the second pass are used; trimming stops as soon as the page count has dropped by one |
| The same, where no trimming within the limits drops the page count | the first-pass layout is written, every song at the top of a column, and the output says that no column layout saves a page (wording changed 2026-12-31) |
| A first-pass layout whose last page is half full or more | no second pass; nothing is trimmed (since 2026-12-31 the column planner still runs, and trims only when that saves a page) |
| Any combined file after either pass | no chord line is the last line of a column or page with its lyric line at the top of the next |
| A second pass that could save the page only by splitting a verse across a page boundary | allowed, and reported with the verse's label; splits at a section label are tried first |
| 2026-12-06 service, regular size, from its service description | 3 pages; songs numbered in service order: page 1 left song 1, right song 2; page 2 left song 3, right song 4 with no bridge and `capo 3 (Bb)`; page 3 song 5 verses 1-2 left, verse 3 right; each title followed by its hymnal number (Not measured again with `fit`, 2026-12-27; decision F13 of `2026-12-26-fit-column-fitting-design.md`.) |
| `build --key G --skip Bridge` | writes `- G (no bridge).docx`; the road map loses the bridge's letters; the source is unchanged; the output lists the dropped section with its first two words |
| Lorem service: combined chords file (regular and large print) and combined lyrics file | no song's CCLI line contains `CCLI License #`; every page's footer is one line with `CCLI License # <number from profile>` centered in 6 pt and the page number right-aligned in 12 pt. A single chart built from the same source keeps the license number on its CCLI line |
| `service` | one shortcut per song, numbered in order, each pointing at the song's folder (nested folders included), or at the version subfolder that holds the arrangement's song source (decided 2026-12-08) |
| A song name that matches no folder, and one that matches two | error naming the song; for two, both folders listed |
| `build` in a folder with no song source | refuses and says "no song source; import one first" |
| `build --overwrite` on a file in a song folder | the original is copied into `_backups` in that folder under a dated name first (section 7.2); the backup is not offered as a chart by any later command |
| `meta` on a song source | a copy of the source as it was is in `_backups`; then the directives change (`TestRunMeta`) |
| `--overwrite` twice on the same file in one day, the source changed in between | two backups, the second with the time in its name (`<name> 2026-12-05 1432.docx`, no colon); neither replaced |
| `build --overwrite` where a `.~lock.` file sits beside the existing chart | refuses as without the flag; no backup is made; the chart's bytes are unchanged |
| `build --overwrite` where the backup cannot be made (`_backups` is made read-only) | stops and says so; the chart's bytes are unchanged; no temporary file is left |
| `build --overwrite` where the existing chart is the same as the new build | says it is the same; writes nothing; makes no backup |
| `build --overwrite` where the existing chart differs | the difference is printed first, as without the flag; then the backup, then the new file |
| `catalog --dry-run --report <file>` on a fixture tree with one folder of each kind in section 4.5 | the report lists each folder's source and outcome; nothing is written in the tree |
| `catalog` on the same tree, run twice | the first run writes one song source per folder that has something importable (the existing `.cho` untouched) and none elsewhere; the second ends without error, writes no source, and the report still holds every row of the first run |
| `catalog` stopped after half the folders, then run again | the second run works on every folder that still has no song source (the ones not reached, and the ones listed with none); the report has one row for every folder, with the first run's round-trip results intact |
| A chart added to a folder that was listed with no source, then `catalog` again | that folder gets a source and its report row is replaced |
| `catalog` round trip on the Lorem Ipsum numbers sample | the report row shows the largest chord move, at most 2.5 pt (the same comparison as the samples row above), and lists every chord that moved more than 0.8 pt |
| `build` where the chart it would write already exists and is the same | says the existing file is the same; writes nothing |
| `build` where the existing chart has one chord moved 3 pt by hand | says the existing file differs, with that one chord; proposes `<Song> - G (new).docx`; writes nothing; the existing file's bytes are unchanged |
| The same build again with `--as "<Song> - G (new).docx"` | the new chart is written under that name beside the old one; the old file's bytes are unchanged |
| `build --as` naming a file that exists, without `--overwrite`; with `--overwrite` and a file the tool did not write, or edited since; a name with a folder in it; a name not ending in `.docx`; `--as` on a build of two sheets (`--key G --numbers`) | each is refused with a message naming the option; nothing is written, replaced, renamed or deleted, and no backup is made |
| `build --as` naming a file that exists, with `--overwrite`, when `build --as` wrote it and nobody has edited it since | it is replaced after a backup into `_backups`, and recorded again |
| `build` where the existing chart was made before the toolkit (a Template sample) | the same comparison works; no hidden property is needed or written |
| `build --congregation` on the Lorem Ipsum source | every section once, in the order first sung in its road map, an eight-line verse in one block, no repeat markers; same lines and formatting as the fixture `lorem-sample-congregation.docx` |
| `build --key G,A` on a Lorem Ipsum source where only the last chorus follows `{key: A}` (decision D12) | one page; column one holds the whole song in G; column two, after the one column break, holds only that chorus in A, with `modulate to A`, its label level with column one's first label; no other section is repeated; every chord in both columns within 0.8 pt of its syllable |
| `build --key G,A --skip Chorus` and `--skip Chorus,Chorus#2` on that source (decision D27) | the first drops only the G chorus; the second drops both |
| `build --key G --arrangement blues` | built from the `.cho` in the folder that holds `{x_arrangement: blues}`, whatever its file name; without the flag, from `<folder name>.cho`; with no such file, an error listing the arrangements found |
| Song folders `Lorem` and `Lorem (Ipsum)` in the fixture tree | `build Lorem` uses only `Lorem/Lorem.cho`; `Lorem (Ipsum)` is its own song, never an arrangement of `Lorem` |
| A service `reading` line with `paragraphs 2-3` and its hash, after a paragraph is added above them in the notes file | `service` stops and names the reading; nothing is written. With the notes file unchanged, the two paragraphs are used |
| A service line with `note: capo 2` | the words are printed, the key is unchanged, and `service` warns that `capo 2` is the option that changes the chart |
| A `.~lock.<name>#` file left beside a chart | `build` of that name refuses, names the lock file and its date, and says how to clear a leftover one; the lock file is not deleted |
| A lock file for a different chart in the same folder; a chart named `<Song> - #.docx` with its lock `.~lock.<Song> - #.docx#` | the first does not stop a build of another name; the second is recognized as that chart's lock |
| A command stopped while writing a file (the write is made to fail halfway) | no file of the final name exists, and no temporary file is left in the folder; a later run writes it normally |
| `import` into a folder with no source, and into one whose source has words | the first writes `<folder name>.cho`; the second refuses, and with `--as` writes that second file and leaves the source alone (`tests/unit/test_command_import.py`, `tests/unit/test_command_import_run.py`) |
| `import --as` naming a file that exists; a name not ending in `.cho`; a name with a folder in it; `--as` in a folder with no source; a `<file>` outside any song folder | each is refused with a message naming the option or the file; nothing is written (`tests/unit/test_command_import.py`) |
| `import` with `--words` on a file with no chords, and with a `--words` sheet that holds chord lines; with `--words` naming a folder | each is refused with a message naming the file or the option; nothing is written (`tests/unit/test_command_import_run.py`, `tests/unit/test_command_import.py`) |
| `import` of an old `.doc` (the converter stood in for by a copy of a `.docx`); and one whose conversion fails | the first reads the converted copy, says `converted from .doc by LibreOffice`, leaves the `.doc` and its folder as they were apart from the new `.cho`, and removes the work folder; the second is refused naming the `.doc`, and writes nothing |
| `import` of a file in a version subfolder | refused: `in a version subfolder of <song>; importing an arrangement is not built yet`; nothing is written |
| `import` of a chart whose round trip cannot run (a page footer; a drawing that fails) | prints `round trip: not run:` and the reason; the source is still written and the status is 0 |
| `import` of a source that cannot be written out | refused before any line is printed, naming the source; no file is written |
| The hand-made numbers and keyed samples, imported and built again, as LibreOffice draws them (measured 2026-12-21) | numbers sample: largest move 1.65 pt, 39 chords more than 0.8 pt from the sample; keyed sample: largest move 1.43 pt, 25 chords; neither shows a changed line. The toolkit-built keyed and numbers charts come back with the four chords import corrects moved, the chord after one on its line within 0.6 pt, and the rest at 0.00 pt; the key change chart comes back at 0.00 pt (`tests/integration/test_command_import_rendered.py`) |
| `check` on a key-change chart (one column break, with a `modulate to` cue, or a numbers chart's `modulate up` / `modulate down` cue, at the top of column two), on a chart whose one column break sits directly before a section label (its spacer left at the bottom of column one, rules 2.8 item 3), and on a combined file | none is reported for having a column break or more than one paragraph |
| `check` on a chart whose column break falls inside a section, on one whose break leaves a spacer above a label with no key change cue, on one with two column breaks each before a label, and on a kept-together chart whose spacer at the bottom of column one is 12 pt | the first two report the break, the second naming the spacer's place; the third reports both breaks; the fourth reports the spacer, which a kept-together break does not exempt the way a key change's lining-up lines are |
| A song folder holding subfolders `mashup- Lorem + Ipsum`, `Mashup of Dolor`, `__MACOSX`, `thumbnail` (pictures only) and `Dolor version` (one chart) in the catalog fixture tree (decision D26) | the two mashup folders each get their own song source, named after the folder; `Dolor version` gets an arrangement source of the parent song; `__MACOSX` and `thumbnail` are not read; all five are listed in the report with what was done |
| `build "mashup- Lorem + Ipsum"`; a service line `song mashup- Lorem + Ipsum \| key G` | both find the mashup folder inside its parent song folder and build from its own source |
| The parent song's source is changed, then the mashup is built | the mashup's sheets are unchanged |
| A folder named `medley of Lorem` holding a chart, inside a song folder; a folder inside a mashup folder; a folder inside a version subfolder | none is a song folder, and `build` of any of the names is "no such song"; the first is converted as an arrangement of its parent song named `medley of Lorem`; the other two are not read; all are listed in the report |
| `build lorem ipsum` and a service line `song LOREM IPSUM \| key G`, for the folder `Lorem Ipsum` | both find it: lookup ignores capital letters; the files written are named from the folder's own spelling |
| A mashup folder with the same name inside two different song folders | `build` of that name is an error that lists both |
| A service line with `chart: alt. 2` | that existing chart is pasted, not built, and its CCLI line stops before `CCLI License #` |
| Rendering with Word, where Word does not answer (a stand-in program that sleeps) | stopped at the time limit and reported; no Word process is left running. If Word hung before its process id was known, the one new hidden Word started by automation is stopped; if several appeared, none is stopped and their ids are named in the error (decided 2026-12-08) |
| A stand-in program named `chordpro` on the path that records every call, during the whole test run | it is never called |
| Whole catalog, after the real run (local test group) | every song folder has a `.cho` or is listed in the report with the reason it has none; every imported chart's round trip is in the report; no source was read from a large print or partial chart where the folder had another chart with chords; every variant and subfolder is listed with what was done |
| `service` where one of its output files already exists and differs (a hand-edited combined chords file) | that file is not written over: it is named, and how it differs from the new build is printed; its bytes are unchanged; none of the run's other files is written either |
| `service` where a shortcut of the same name already points at the right folder; and one that points somewhere else | the first counts as the same and does not stop the run; the second stops the run before anything is written and is named with where it points; with `--overwrite` it is backed up and replaced |
| `service --overwrite` where the combined chords file was edited by hand since it was built | the run stops and writes nothing; the file is named as edited by hand and its differences are listed; its bytes are unchanged |
| The same with `--overwrite --discard-edits` | the edited file is copied into `_backups`, then replaced |
| A combined file re-saved by an editor with the same content, then the inputs change and `--overwrite` is given | the file is blocked as edited by hand (it was never recorded) |
| A combined file that has a page header added by hand, the inputs changed, and `--overwrite` | the file is not treated as untouched: it is blocked as edited by hand |
| The same file with the inputs unchanged | the file is left as it is and not blocked; the run says it holds content it cannot compare |
| `service` where a target cannot be read (a folder where a shortcut belongs, or a file another program holds), with or without `--overwrite` and `--discard-edits` | the run stops and names the target; nothing is written |
| `service --overwrite` where the combined chords file and the combined lyrics file are both older builds and the second is Read-only | the run stops before any file is replaced; both files' bytes are unchanged, no backup is made, the message says the second is read-only, and the last line is "nothing was written" |
| `service` where the service folder cannot be listed for lock files (a patched listing that fails) | the run stops with "nothing was written"; no traceback |
| `service` with a `chart:` song whose folder has no song source, and a lyrics file that leaves that song out (or gives it a hymnal number) | built; the song's title is the folder's name |
| The same song with the lyrics file printing its words | the run stops: "needs a song source for its words in the lyrics file; import one first"; nothing is written |
| `service` where no program gives a page count | a warning names the file ("no page count (OnlyOffice and LibreOffice gave none)"); the files are written and the run succeeds |
| `service` with `SONGSHEETS_SONGS` set to a relative path | refused: it must be a full path |
| A service description with `hymnal: 1TWC` on line 3 | an error "line 3: hymnal: ..." naming the code rule; nothing is written |
| `sheets hymnal-index ../x --from <page>`, and with `none`, `TWC:x` or a page that is not UTF-8 | the first three warn and exit 1 with nothing written; the last stops and names the page |
| A hymnal index row whose number is `133a` | the number is not printed; a note says the row is not a whole number |
| A source with `{copyright: Lorem Ipsum}` and `{year: 2001}`; one whose copyright starts with `©`; one whose `{copyright}` is a whole pasted CCLI line | `CCLI Song # <n> © 2001 Lorem Ipsum`; one sign only; the number from the pasted line when there is no `{meta: ccli}`, the year in front, and no `CCLI License #` in the song's line |
| `check` on a combined file with a page header added by hand, and on one with a first-page footer added | each reports rules document 1.2 item 3 |
| `service --overwrite` where a combined file is changed by another program after the command judged it | that file is refused and left as the other program wrote it, and the run stops |
| Lorem service: the combined lyrics file | each reading is a heading paragraph of one line and a text paragraph; a hymnal song is a line of title and number; the footer holds the license line |
| `service` run again after an earlier run was stopped with two of its three files written | the two files are found to be the same and left alone; the missing file and any missing shortcuts are written |
| `service --overwrite` where the combined chords file already exists, differs, and matches the written record (an older build) | the old file is copied into `_backups` first; then every missing or differing file of the run is written; files that are the same are left alone and not backed up |
| `service` where a `.~lock.` file sits beside one of the files it would write | stops before anything is written and names the lock file |
| `service` run a second time with nothing changed | writes nothing; says each existing file is the same |
| `build --lyrics` in a folder where `<Song> - lyrics.docx` is an old congregation sheet (decision D7) | the old file is not written over; it is compared by its lines (difference printed, at most 12 lines, `(new)` proposed); its bytes are unchanged (decision B3 of the 2026-12-20 spec). When the folder also holds `<Song> - PPT lyrics.docx`, the slide sheet is compared with that file instead and `--congregation` with `- lyrics.docx` (decision B13 there) |
| A folder with `<Song> - PPT lyrics.docx` (older) and `<Song> - lyrics.docx` (newer), and no chart, in the catalog fixture tree | words imported from the `PPT lyrics` slide sheet; `- lyrics.docx` listed as the congregation sheet (decision B13 of the 2026-12-20 spec); the report names the kind found for each |
| `build` in a folder with no chart, for `--key G`, `--key G,A`, `--numbers`, `--lyrics`, `--congregation`, `--large-print --key G` | `<folder> - G.docx`, `- G,A.docx`, `- #.docx`, `- lyrics.docx`, `- lyrics (congregation sheet).docx`, `- G (large print).docx` |
| `build --key G` in folder `Lorem Ipsum Dolor Sit Amet` whose charts are named `Lorem Ipsum - #.docx` | writes `Lorem Ipsum - G.docx` |
| `build --key G,A,B` | an error naming the option; nothing written |
| Lorem source with ccli `0000000` and copyright `0000 Lorem Ipsum Publishing`, built as a single chart | the last line is exactly `CCLI Song # 0000000 © 0000 Lorem Ipsum Publishing CCLI License # <profile number>` |
| Sections of 1, 3, 4, 5, 6, 7, 8 and 9 lines on the slide lyrics sheet; a section with no lines | blocks of 1; 3; 4; 5; 6; 4 and 3; 4 and 4; 4 and 5; no block and no marker |
| Second chord wanted 6.0 pt after the previous chord ends | 2 whole spaces (6.67 pt); 0.67 pt past, inside the allowance; not reported |
| Wide line with commas at 36% and 50% of its width | cut after the one at 50% |
| `build --arrangement blues --key G`; `build --key G --skip Bridge,Chorus#2` | `- G (blues).docx`; `- G (no bridge, no chorus 2).docx` |
| `catalog --dry-run` with no `--report` | the report is printed; no file is written anywhere |
| `check --against` a copy with one chord moved 0.5 pt and one moved 0.9 pt; the same with `--all` | lists only the second, and says one smaller move was found; lists both |
| A lyric holding a character that is in neither Arial nor Segoe UI Symbol | an error naming the character and the line; nothing written |
| Lorem service with `date: 2026-01-04` | the combined chords file is `1-4-26 chords.docx` and the large print one `1-4-26 chords (large print).docx` |
| `build <song>` with no sheet flag | lists the sheets it could build; writes nothing |
| `build --key G --skip` naming every section of the song | an error, "nothing left to build"; nothing written |
| `build --numbers` on a source with `{key: Bm}` | stops; the message says to write `{key: D}` |
| `build --key G` with `--skip Chorus#2` on a source with one chorus; with `--skip bridge` on a source whose label is `Bridge`; with `--skip Tag` on a source with no `Tag` section | each is an error that names the option and lists the song's section names; nothing written |
| `build --lyrics --skip Bridge` on road map `V1-C-B-C` | no bridge slide; the second `C` prints `(Chorus)`; no error about the bridge's token |
| `build --lyrics` on a Lorem source with chords, `[*cresc.]`, a chord-only line, a cue after a label and an instrumental note | words only: no chord, annotation, chord-only line, cue or instrumental note on the sheet |
| Lorem source built with `--key Bb`, `--key F#` and `--key E` | every uncrowded chord within 0.8 pt of its syllable in each, chords with sharps, flats and superscripts included |
| `build --large-print --key G` on a Lorem source with one line too wide at 14 pt | body text 14 pt; laid out again from the source, not scaled from the regular chart; the wide line cut by section 5 rule 6 and each half laid out again; every chord within 0.8 pt of its syllable, the same allowance as at 12 pt |
| Rendered positions (acceptance test, section 5 rule 7): a Lorem chart with sharps, flats, superscripts, a fine space, a spread and a spaced hyphen, built, rendered in LibreOffice, positions read from the PDF | every chord's rendered start is within 0.8 pt of its syllable's rendered start, except that the sample charts are held to 1.0 pt in LibreOffice and to 0.8 pt in OnlyOffice (the samples row above). Against a hand-made sample the same code allows 2.5 pt and lists every chord over 0.8 pt |
| `build --numbers` on a Lorem source in C that holds a `Bb` chord (a flat 7) | the flat sign is U+266D in Segoe UI Symbol, full size (not superscript); its width is read from that font; chords after it on the line are within 0.8 pt of their syllables |
| `{capo: 2}` in a source | the built chart is the same as without it; the directive is written back unchanged |
| `{comment_italic: instrumental: organ, last two lines of Bridge}`, built | `instrumental:` and `Bridge` bold italic; the rest italic, not bold (rules document 2.7) |
| `{composer}` holding an apostrophe, an ampersand and accented letters | printed as written |
| `meta --ccli` alone | only the `{meta: ccli}` line changes; every other line of the source is byte for byte the same (`TestRunMeta`) |
| `meta` in a folder with no song source | says "no song source; import one first"; nothing written (`TestRunMeta`, `TestPlanEdits`) |
| `meta --copyright` in a folder with the song's source and a `blues` arrangement file, both holding `{copyright}`; the same with `--arrangement blues` | both files change, each after its own backup; only the arrangement file changes (`TestRunMeta`) |
| `meta --ccli` with the number the source already holds | nothing is written and no backup is made; the output says nothing changed (`TestRunMeta`) |
| `meta` where the final rename fails (the write is made to fail, as when the file is open in an editor) | stops and says the file may be open; the source's bytes are unchanged; the backup just made is removed (`TestRunMeta`) |
| `build Psalms` and `build "Christmas songs"` (container folders); the catalog on a fixture tree with a container | "no such song" for both; the report has no row for the container and one for each song folder inside it; no `Psalms.cho` is written |
| A folder `mashup- Lorem + Dolor` directly inside a container folder | a song folder like any other there: it gets its own source and is found by `build` |
| Song folders named `Lorem, Ipsum`, `Lorem's Ipsum` and `Lörem (Ipsum)` | each is found by its exact name; its `.cho`, charts and shortcut are named from it |
| Service line `song Lorem's Ipsum (Dolor) \| key D` | read as the song `Lorem's Ipsum (Dolor)` in D |
| Lorem service: `key Bb \| capo 3` on a source whose reference key is G | the chart is in G; the road map line carries `capo 3 (Bb)`; every chord within 0.8 pt of its syllable |
| Lorem service: a song with `roadmap V1-V1-C` on a two-verse source | the chart's road map line reads `V1-V1-C`; Verse 2 is dropped from the chart and the lyrics file with one note, `the road map leaves out Verse 2`; the lyrics file prints Verse 1, then `(Verse 1)`, then the chorus (`TestPlanServiceRoadmapAndMinorKeys`, `TestUnnamedSections`) |
| The same with `skip Verse 2` also given; and with a source that has no `{x_roadmap}` | one note for Verse 2, not two; the service road map is used and no missing-road-map note is printed (`TestPlanServiceRoadmapAndMinorKeys`) |
| `roadmap V1-C-V2-C` on a source whose chorus is written again in A | both choruses stay and the second keeps its `modulate to A` cue (`TestPlanServiceRoadmapAndMinorKeys`, `TestUnnamedSections`) |
| A road map token `V5` with no such section; `Chor` for `Chorus`; `I` with no instrumental; a road map and `skip` that leave nothing | the first and last stop the run naming the song; the middle two build with a note (`TestPlanServiceRoadmapAndMinorKeys`, `TestUnnamedSections`) |
| `roadmap` on a `chart:` song, with and without a song source | the pasted chart is kept and the run says so; the lyrics file follows the road map (`TestPlanServiceRoadmapAndMinorKeys`) |
| Lorem service: `key Em`, `key C#m`, `key Em,F#m`, `key Bm` | read as minor keys; `key Hm` is refused as not a key (naming the major and minor keys); `key Dbm` is refused and told to use `C#m` (`TestParseDescription`, `TestParseKey`) |
| Lorem service: `key Em,F#m`; `key Em` on a G-then-A source; `key Em,F#m \| capo 2`; `key D,E \| capo 2` | the key-change cue reads `modulate to F#m`, `modulate to F#m`, `modulate to Em`, `modulate to D`; the capo cue reads `capo 2 (Em)` (`TestPlanServiceRoadmapAndMinorKeys`, `TestChartKeys`, `TestCapoCue`, `TestPacketChart`) |
| `{meta: mode minor}` and `{meta: mode major}` in a source; `{meta: mode dorian}`; `{meta: mode}` | the first two read and are written back unchanged; the last two stop with a message naming the line (`TestReadModeMarker`, `TestWriteModeMarker`) |
| A song marked `{meta: mode minor}` given `key E`, `key Db`, `key Em,A`, `key Em` | the first three stop and name the minor keys meant; `key Em` builds. An unmarked song given `key Em` builds (`TestPlanServiceRoadmapAndMinorKeys`, `TestMinorKeyProblem`, `TestMinor`) |
| Lorem service: a song with `hymnal 140` and no hymnal chosen | no number in either file; the run says the number was not printed |
| The same with `--hymnal TWC` | the title line is the title, two spaces, `(140)`; in the lyrics file a line of title and `#140` in place of the words |
| Lorem service with `--hymnal TWC`: `hymnal 130` on a title that fits at bold 16 pt only without the number | `(130)` starts the authors line in regular 12 pt; the title stays 16 pt, on one line |
| Lorem service with `--hymnal TWC`: `hymnal 130` on a title too long for one line even at 16 pt alone | `(130)` starts the authors line; the title is bold 14 pt, on one line |
| A number from the song source's `{meta: hymnal TWC 27}`, with a line for another hymnal in the same source | the TWC number prints; the other hymnal's line is ignored |
| A hymnal chosen by `--hymnal TWC` | numbers print for TWC; the first line of the run names it and says the command line chose it |
| A hymnal chosen by the description's `hymnal:` line | numbers print for that hymnal; the first line of the run says the description chose it |
| A hymnal chosen by `service-defaults.txt` in a parent folder (found when the command is run from inside the service folder with a relative path) | numbers print for that hymnal; the first line of the run says the defaults file chose it |
| No hymnal chosen anywhere | no numbers print; the first line of the run says none is chosen |
| `--hymnal` with a different `hymnal:` in the description and in a defaults file | the command line wins |
| `--no-hymnal`, and `hymnal: none` in the description or the defaults file | numbers are off, whatever a lower place says |
| `--hymnal TWC` and `--no-hymnal` together | refused; nothing is written |
| A hymnal song in the `lyrics-file: skip last N` tail | its title-and-number line stays in the lyrics file; its words do not |
| A `chart:` song with a hymnal chosen | pasted as it is, not given the number; the run says so |
| Lorem service with `hymnal: TWC, GS` | titles read `(TWC 496)` and `(GS 517)`; the other rows are in `2026-12-31-two-hymnals-design.md` section 7 |
| Lorem service: `arrangement blues`; `note: lorem ipsum` | built from the file holding `{x_arrangement: blues}`; the note printed on the road map line with no warning |
| Lorem service with a song that changes key | the song runs straight down its column with the `modulate to` cue, and no column break inside it (decision D12) |
| Lorem service naming a song that has no source | stops and names the song; no combined file is written |
| Lorem service: `paragraphs 9-12` where the notes file has six paragraphs; `paragraphs 2-3` with no hash; `paragraphs 3-2` | each stops and names the reading; nothing is written |
| Lorem service: a `reading` with neither `paragraphs` nor `text:`; with both; `paragraphs 4 @<hash>` | the first two stop and name the reading, nothing written; the third uses that one paragraph (blank paragraphs are not counted, and numbering starts at 1) |
| Lorem service: `readings-from:` naming a file that is not there | stops and names the file |
| Lorem service: `lyrics-file: skip last 9 songs` with five songs | an error naming the line |
| `check --against` on a two-column Lorem chart whose first column ends with a chord line and whose second starts with a lyric line | no shift reported between them; each chord line is paired with the lyric under it in its own column and page |
| `check --against` a copy with one word changed; with one chord added; with one chord removed | "1 line changed" and no chord moved; the chord reported as added; as removed, neither as a move |
| `check` on single charts with 11 pt body text, with two paragraphs, with a column break inside a section and no key change cue, and with the label `Turn` | each reports that one break by name; the clean sample reports none; a chart with the label `Refrain` reports none |
| `check --pages` | one image per page, in a new temporary folder whose path is printed; nothing is written in the song or service folder |
| `check` on a file that is not there | an error naming the file, and a failing exit code |
| `catalog` fixture tree: top-level folders `__About` and `__MACOSX` | neither is a song folder or gets a report row as one; `build __About` is "no such song" |
| `catalog` fixture tree: `Psalms/Lorem` | found by `build Lorem` |
| Every `.docx` and `.doc` in the fixture tree, before and after `catalog` | byte for byte the same |
| A catalog report row for an imported folder | holds each thing section 4.5 lists: the file imported and those passed over, the reference key and where it came from, chords imported, largest move, anything guessed, counts left behind, each variant and whether its chords are the same, each arrangement written, each subfolder and what was done with it, and stray `.cho` files |
| `catalog` run a second time where the report file exists from the first run | the report is rewritten without `--overwrite`; no backup is made of it |
| `catalog --report <file>` naming an existing file that is not a catalog report (a Lorem `.docx`, a text file of notes) | refused, naming the file; nothing is written anywhere |
| `sheets paragraphs` on a Lorem notes file of six paragraphs with two blank ones between them | six rows: number (1 to 6, blanks not counted), the first two words, a four-digit hash; no third word of any paragraph; the file's bytes are unchanged |
| `sheets paragraphs <notes file> 2-3`; the service line it prints, used in a service description | prints `paragraphs 2-3 @<hash>`; `service` accepts it and uses those two paragraphs |
| `build --arrangement blues --key G --skip Bridge --large-print`; `build --numbers --large-print`; `build --lyrics --skip Bridge`; `build --congregation --skip Bridge` | `- G (blues, no bridge, large print).docx`; `- # (large print).docx`; `- lyrics (no bridge).docx`; `- lyrics (congregation sheet, no bridge).docx` |
| The catalog dry run on a fixture tree with road map tokens `PC` and `X` | the report lists each token and how it was matched, or that it was not |
| A tracked file holding a four-word line from a user song with its capitals changed and curly apostrophes (local pre-commit check, on a stand-in songs folder of Lorem text) | the check fails and names the file |
| A fixture `.cho` containing a lyric word that is not on the Lorem Ipsum list | the CI check fails and names the word |
| Every `.docx` and `.cho` in `tests/fixtures` | its lyric and reading text holds only words from the Lorem Ipsum list. Structural words are not checked: section labels, directive names, chord names, cues from the rules document (`modulate to`, `modulate up a whole step`, `capo`), road map tokens and the fixed wording of the CCLI line |

Notes on these:

- The rows that read the user's own files run only on this machine, not in CI: the three
  2026-11-22 service rows, the 2026-12-06 service row, the real-song row and the
  whole-catalog row. They are a separate, named test group that fails if the files are
  missing, so it cannot pass by being skipped.
- Every other row runs in CI on Lorem Ipsum fixtures kept in `tests/fixtures`. The Template
  folder's other files are a real song's charts and are never copied. Rows that say "the
  current samples" compare with the repository copies. The repository's `.gitignore`
  leaves out every `.docx`, so it needs an exception for `tests/fixtures` (section 11,
  step 1). The fixtures the rows need:
  - a copy of each of the four `Lorem Ipsum Sample` files from the Template folder, and
    one hand-written Lorem Ipsum `.cho` for them to be rebuilt from (an eight-line verse, a
    bridge, a chord-only line);
  - Lorem sources, one for each of: a key change in which just the last chorus is in the new
    key and `Chorus` written twice; two `Reading` sections, one of nine lines; no road map;
    `Tag`, `Pre-Chorus`, `Bridge 2` and `Ending 2` sections; an annotation (`[*cresc.]`), a
    cue after a label and an instrumental note; a ccli of `0000000`; no CCLI details; a
    `blues` arrangement file; a word that needs spaced hyphens; a lead-in chord;
  - Lorem charts made for import: one with a picture, a comment, highlighted and underlined
    text; a `.doc`; a key-change chart named `- G,A`; a chart with no CCLI line; one with an
    extra header line; a numbers chart with `Key:` filled in; one built by the toolkit
    itself for the exact round trip;
  - a fixture tree of song folders with one folder for each step of section 4.5's order
    and for each mixed case in the rows above, variants with the same and with different
    chords, a container folder, mashup, version and never-read subfolders, and top-level
    `__` folders;
  - one Lorem Ipsum service description of five songs with a notes file for its readings,
    and one small service description for each service row that needs a different or
    faulty line (they contradict each other, so they cannot share a file).
- Page and column expectations are measured in LibreOffice. They depend on decision D5; with
  blank-line padding instead of column breaks they are expected to be fragile.
- "No song words or Scripture in the repository" is checked by a local pre-commit step: it
  collects every line of four or more words from the user's song and service files and fails
  if any appears in a tracked file, comparing without regard to capital letters, punctuation
  or the kind of apostrophe. Shorter lines are not checked. It cannot run in CI for the
  same reason. CI instead checks that fixtures contain only words from a fixed Lorem Ipsum list.

### 12.5 What is not tested, and why

- How Word and OnlyOffice lay out the files. Word automation was unreliable and OnlyOffice's
  converter runs, but only the page count uses it. Layout is checked in
  LibreOffice and by eye in OnlyOffice.
- Whether a line cut reads well when sung. That needs a person; decision D11 covers it.
- Chord correctness. The tools move chords; they do not know if a chord is right.
- How any app shows the song sources. Probe P6 looked once at what the ChordPro program
  writes back; the toolkit does not use the program (decision D22), and other apps are not
  checked.
- The three skills (section 4.6). They are checked the way `superpowers:writing-skills`
  says, when they are written, not by rows here. The automatic check of `song-chart` is
  `tests/integration/test_song_chart_skill.py`, a `local` test: it fails when the installed
  `song-chart` skill names a command or option `sheets` does not have, when its front matter
  does not name it, or when it no longer names the four commands it is built on
  (2026-12-24 spec, section 5). The `chart-format` skill has the same test,
  `tests/integration/test_chart_format_skill.py`, which also fails when the skill writes a
  sheet other than by a trial build, `--as` or `--overwrite`; and
  `tests/integration/test_chart_format_sequence.py`, which runs in CI, runs that skill's
  commands in order on Lorem Ipsum charts (2026-12-26 spec, section 5).

## 13. Changes the rules document needs

This design disagreed with, or added to, the rules document in the places below. D15 makes the
rules document final, so each needed an edit there. The first nine rows were made on
2026-12-05. The rows after them come from the review and decisions of 2026-12-06 and were
made that day. The road map
initials were taken from a survey of the catalog's charts on 2026-12-05 (section 4.1).

| Rules document | Now says | Needs to say | Decision |
|---|---|---|---|
| 2.3 item 4a | Add one smaller space to the closest whole count | The closest of: whole spaces plus one smaller space (section 5, rule 2) | none: a correction |
| 2.3 item 5 | A chord after the last word goes two spaces after the chord before it | Except in a run typed one space apart | D28 (done) |
| 2.3 label list | Ten labels | `Tag` added | none |
| 6, items 1 and 4 | One paragraph; no column or page breaks | For single sheets only; key-change charts and combined files excepted | D5 |
| 2.2 item 1 | Initials `V`, `C`, `B`, `I`, `E`; a doubled letter means twice | `V` alone, `C1`/`C2`, `P`/`P1`, `O`, `R` (a reading) and letters repeated three or four times added; the road map also sets the slide order | none (done) |
| 3A items 4 and 7 | Reading headings (`CTW:`, `Benediction:`) and other items (`Prayer`, `Sermon`) are separate kinds | One kind, the service section: a bold heading that may carry a note (presenter, sermon text) and a reading | none |
| 3A item 9 | Close up a spacer or the space between paragraphs when a song is a line or two too long | Also: start a section's text on its heading's line, and remove the small blank lines at the edges of a song's chart | none |
| 3A item 9 | One pass: songs at the top of a column, gaps closed when a column is a line or two long | Two passes (9a-9d): songs at column tops first; then, if the last page is under half full, trim to save a page, reading line breaks first; a chord line never leaves its lyric line; a verse may cross a page only when it must | user rule, 2026-12-09 (done) |
| 3.1 item 5 | A repeat marker for the chorus: `(Chorus)`, `(Chorus x2)`, `(x2)` | The same for any section sung again: `(Verse 1)`, `(Bridge x2)` | none |
| 2.9 (new), 2.3 chord line item 5, 2.3 lyric line item 2 | (nothing) | Packed lines in chord sheets: spread words, chords one space apart, two short phrases per line, spaced hyphens inside a crowded word; never in lyrics sheets | user rule and D24, made 2026-12-05 |
| 2.3 label list | Eleven labels, `Tag` included | `Reading` added, for a reading inside a song: no chords, regular type, printed in place on the congregation sheet (section 4.1) | 2026-12-06, 7; made 2026-12-06 |
| 2.3 label list | No `Refrain` | `Refrain` added: a chorus, lesser used, bold on the slide lyrics sheet only, road map letter `C` | 2026-12-06, 14; made 2026-12-06 |
| 2.3 label list | (nothing on spelling) | Labels are spelled as listed (`Verse 1`, `Pre-Chorus`, `Ending`); a chart with another spelling is corrected when it is imported | 2026-12-06, 13; made 2026-12-06 |
| 2.4, and 6 (the chord line and lyric line check) | Every chord line has a lyric line under it, except a chord-only line in an intro | A chord-only line may also sit directly under a lyric line, for chords that ran past the column after the last word | 2026-12-06, 5; made 2026-12-06 |
| 2.9, 2.3 chord line item 5 | After a spread, chords one space apart | One space, or one space plus one fine space when whole spaces cannot land the chord within 0.8 pt; a spread is used only where one space alone would still be past the syllable | 2026-12-06, 1; made 2026-12-06 |
| 2.9 item 4 | Spaced hyphens inside a crowded word | Only if the line has room; where the chord is wider than its syllable, extra spaces are added around the one hyphen; with no room, one space and the chord sits past its syllable | 2026-12-06, 2; made 2026-12-06 |
| 2.9, 3A item 10 | (no order given for a line that needs a spread and a cut) | Lay the line out first, then cut at a natural place, then lay out each half; a line that fits as typed is tightened, not spread and cut | 2026-12-06, 3; made 2026-12-06 |
| 3A item 10 (large print) | The regular layout enlarged, with wide lines cut and padding removed | Laid out again from the song at 14 pt; a line may be spaced differently from the regular chart; the 0.8 pt allowance is the same | 2026-12-06, 4; made 2026-12-06 |
| 3.2 | The chorus after the first verse, not repeated | Every section once, in the order each is first sung in the road map; with no road map, the order written | 2026-12-06, 10; made 2026-12-06 |
| 3A items 4 and 7 (combined lyrics file) | Reading headings and other items print in both combined files | In the combined lyrics file a reading prints under its reference with no section heading, and a section with no reading is left out; a heading (`Responsive Reading`) prints only when asked for | 2026-12-06, 20; made 2026-12-06 |
| 2.2 item 1 | `I`, `E`, `O` name sections | `I`, `E` and `O` may stand for a passage written only as a note; they then make no slide | 2026-12-06, 8; made 2026-12-06 |
| 3A item 11 (combined lyrics file) | No page setup | **Page:** US Letter, two columns with a 0.1 in gap; margins top 0.3 in, left 0.2 in, right 0.2 in, bottom 0.3 in (as `11-22-26 Lyrics.docx`); footer as the packet's | 2026-12-08; made 2026-12-08 |
| 3A item 11 (combined lyrics file) | Nothing on layout | 11a: a song printed in full starts at the top of a column; 11b: when no page can be saved, a blank line before each reading heading and hymn title spreads the page; 11c: no slide-only notes | user rule, 2026-12-09 (done) |
| 2.5 item 3, and 4 | Ordinal endings in a cue are superscript bold italic | On the line in a regular chart (12 pt); superscript bold italic in a large print chart (14 pt), with a section 4 row for it | 2026-12-08; made 2026-12-08 |
| 2.3 opening paragraph | A section is a label line followed by chord and lyric lines | Every lyric line belongs to a section, so a chart's first lyric line comes after a label; an older chart that starts with words is imported with them in a `Verse` section, flagged | 2026-12-08; made 2026-12-08 |
| 1.5 (new item 5), and 6 item 6 | Every sheet ends with a line starting `CCLI` | A public domain song with no CCLI song number ends with its credit alone, `© <label>: Public Domain` | D29; made 2026-12-17 and 2026-12-22 |
| 2.3 chord line item 2, and 2.9 item 7 | Every lyric line has a chord line | Only a lyric line with a chord or a chord-line cue does: one with neither, such as half of a cut line, has no blank line above it; a cut never falls before or inside a cue at the end of the line | user rule, 2026-12-23 (done) |
| 3A items 6a, 6b, 9c and 11d | One hymnal; a heading shortened only to save a page; nothing on a hymnal song with printed words | The acronym with two hymnals; a heading shortened in every file it overflows; the number above the words | user rule, 2026-12-31 (done) |
| 3A items 4 and 9c | A reading's book name is always spelled out | Where a reading heading is too long for one line, abbreviating a book name in the reference (`2 Cor.`) is one of the ways to save a line | user rule, 2026-12-23 (done) |

## 14. Resume state and next steps

Last updated 2026-12-25. Update this section whenever a plan is written or built, so a new
session can start from here without reading the plans.

**Built and merged** (section 11's table, state "Built"): the repository setup and core
library, `files`, `render`, `compose` for single-song charts and lyrics sheets, `importers`,
`service`, `paragraphs` with the `sheets` entry point, the rule checker, the chart
comparison (`songsheets.compare`), `sheets service`, `sheets hymnal-index`, `sheets meta`
and `sheets build` (both 2026-12-20); `sheets import` (built 2026-12-21); the `song-chart`
skill (written 2026-12-25; it lives in `~/.claude/skills`); the `chart-format` skill
(written 2026-12-27; the same place).
Eight commands run:
`sheets check <file.docx> [--against <other.docx>] [--all] [--pages]`,
`sheets paragraphs <notes file>`,
`sheets service <service.txt> [--overwrite] [--discard-edits] [--hymnal <code> | --no-hymnal]`,
`sheets hymnal-index <CODE> --from <page>... [--overwrite]`,
`sheets large-print <chords.docx> [--layout <file.json>] [--overwrite] [--discard-edits]`,
`sheets meta <song> [--arrangement <name>] [--ccli N] [--copyright TEXT] [--composer TEXT]
[--hymnal "CODE N"]`,
`sheets build <song> [--arrangement <name>] [--key G[,A]] [--numbers] [--lyrics]
[--congregation] [--large-print] [--skip <sections>] [--as <file name>] [--no-key-change]
[--repeat-chorus] [--out <folder>] [--overwrite]` and
`sheets import <file> [--words <lyrics.docx>] [--as <file name>]`.

**What to do next**, in this order:

1. Plan `fit` and `build --large-print`, starting from the findings at the end of section 4.4's
   "Fitting in two passes".
2. The `service-files` skill, after `fit`.

**Built (2026-12-18).** `sheets service` has its plan, `2026-12-17-song-sheets-service-command.md`.
It added the `SONGSHEETS_SONGS` reader, `profile.songs_root()`; `sheets build` and
`sheets meta` use it; no command may add another. It records what the 2026-12-20 service taught about
column fitting and large print (section 4.4, "Fitting in two passes"), for the `fit` and large
print plans. Hymnal numbers are gated behind a hymnal setting (section 4.4).

**Settled since:**

- **Settled since, 2026-12-27: the `chart-format` skill.** Written by
  `2026-12-26-chart-format-skill.md` (design `2026-12-26-chart-format-skill-design.md`).
  It never repairs a Word file: it builds the sheet again, first into a scratch folder,
  then beside the old one. Three limits were found. A plain `sheets build` names its
  file from the folder's newest sheet, so it can write at once or judge another file;
  the skill's first build is always `--out`. The difference `build` prints cannot show
  every hand edit, so before a replacement the skill compares SHA-256 hashes. And no
  command replaces an old sheet whose name is not the name `build` gives; the commands
  that would are listed in the design's section 8.

- **Settled since, 2026-12-25: the `song-chart` skill.** Written by
  `2026-12-24-song-chart-skill.md` (design `2026-12-24-song-chart-skill-design.md`). It asks
  for the key, never edits a song source and never types words. Two limits were found. A
  chart cannot be compared with a chart in another key (`check --against` pairs chords by
  name), so a new key is checked by `check` and the page picture. And no command adds a key
  change, a road map or a tempo to a source, so the skill reports those and stops; the
  commands that would do it are listed in the design's section 8. Its trial on a real song on
  2026-12-25 first stopped, as the skill says to, because the license number variable was not
  set. Once the variable was set, the trial built a keyed chart of a two-key song into a
  scratch folder; `sheets check --pages` found no rule breaks, and the Songs folder was
  unchanged.

- **Settled since, 2026-12-21: corrections after the first real service.** Built by
  `2026-12-21-first-service-corrections.md` (design `2026-12-21-first-service-corrections-design.md`).
  Import puts a chord on a syllable and reads more of what charts say. A song can be built in one
  key (`--no-key-change`) or with the chorus each time the road map comes to it (`--repeat-chorus`), by option and
  with no second source file. A verse may change key half way. `build --as --overwrite`, `--out`
  and `sheets meta --hymnal` were added. The probe of the real Songs folder was run by hand and
  nothing from it is kept in the repository.
- **Settled since, 2026-12-21: cue words are not chords in a comparison.** A cue's words, repeat
  counts and other words on a chord line that moved are listed and counted apart from chords
  (`2 cue words moved`), the largest move is of chords only, and they still make two charts
  differ. Found on a real chart whose cue's superscript ordinal ending the rebuild put on the
  line.
- **Settled since, 2026-12-21: imported marks past a line's last word.** They keep their
  distance from the last letter, and an end-of-line cue keeps its caret, so a chart the
  toolkit built comes back the same (2026-12-21 spec, section 6).
- **Settled since, 2026-12-11: where the Songs folder is.** It is the user environment variable
  `SONGSHEETS_SONGS` (section 10). Read by `profile.songs_root()`.
- **Settled since, 2026-12-18: combined files are compared.** `compare.document_difference` reads two
  combined files, footer included; `sheets service` uses it.
- **Settled since, 2026-12-21: the 12 drawn chords just past 0.8 pt stay as they are.** The user
  compared renders with a 0.5 pt placement target and kept today's placement (section 12.4, the
  samples row; 2026-12-20 spec, decision B12).
- **Settled since, 2026-12-21: older folders name lyrics sheets the old way.** A plain
  `- lyrics` beside a `- PPT lyrics` sheet is the congregation sheet, for `build` and `check`
  (2026-12-20 spec, decision B13).
- **Settled since, 2026-12-20: the congregation lyrics sheet's chorus is no longer bold.** Done by
  the `sheets build` plan (2026-12-20 spec, section 5).
