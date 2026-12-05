# Song sheet tooling: design spec

**Status:** draft, decisions in section 9 not yet approved

## Summary

On 2026-11-21 one long session produced chord charts, lyrics sheets and a Sunday's combined
files by writing a new throwaway script for almost every request. The results were good, but
each script retyped the same logic, some had song words typed into them, and a lot of time
went to problems that will recur (Word hanging, chord alignment, files that already existed).

This spec describes a small, permanent toolkit that turns those one-off scripts into
repeatable commands and Claude skills:

- one **source file per song** that every sheet is generated from;
- one **library** that knows the house format and how to place chords;
- a handful of **commands** (build a chart, change key, build a Sunday's files, check a file);
- three **skills** that tell Claude which command to run and what to check afterwards.

Nothing here is built yet. Section 9 lists every decision that is still open, with the options
and what each one leads to, so they can be approved later in one pass.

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
| **Song source** | The proposed one-file-per-song text file that all of a song's sheets are generated from. |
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

## 2. Goals

1. Any sheet for a song can be regenerated from one source with one command.
2. Chord placement is computed, not eyeballed, and checked automatically.
3. A Sunday's three files and its shortcuts come from one short service description.
4. No command ever overwrites a file the user made, or contains song words or Scripture text.
5. Claude can do all of the above by following a skill, without writing new scripts.

## 3. Not in scope

- Looking up chords, lyrics or copyright details online.
- Music notation, audio, or MuseScore files.
- Converting the whole back catalog (see decision D14).
- Slide (PowerPoint) generation.

## 4. Components

### 4.1 Song source file

One UTF-8 text file per song, kept in the song's folder, in a ChordPro-like form with chords
as Nashville numbers inline at the syllable they fall on.

```text
title: Lorem Ipsum Dolor Sit
authors: Consectetur Adipiscing, Tempor Incididunt
ccli: 0000000
copyright: 0000 Lorem Ipsum Publishing
roadmap: V1-C-V2-C
tempo: 60

{note intro: last line of verse}

## Verse 1 | lorem solum
[1]Lorem ipsum dolor [1/3]sit am[4]et
[4]Dolor [5]sit amet [1]lorem   {cue: cresc.}

## Chorus | key: +2
[4]Dolor [5]sit amet [6m]lorem

{slides: Verse 1 / Chorus / (Chorus x2)}
```

- A line starting `##` opens a section; square brackets are only ever chords.
- Chord markup inside brackets: `6m`, `1/3`, `2m^7` (superscript), `5sus`, `4add^9`,
  `b7`, `#4`. The library decides how each is typeset.
- A section can carry a cue, and a key offset or key name for songs that change key.
- `{slides: ...}` gives the order of blocks on the lyrics sheet: a section name prints its
  words, and a name in parentheses prints a repeat marker instead. Without it, each section
  is printed once in order.
- This syntax is a first draft. It has not been tried against every chart feature found in
  the catalog (repeat braces, bar lines with `|`, chord-only lines), so step 1 of the build
  starts by writing the three sample songs and two real ones in it.
- `{break}` inside a long lyric line marks where to cut it for large print.
- The file holds the user's own licensed words. It lives beside the user's charts, never in
  the code repository.

### 4.2 Library

A Python package with these modules. Each exists in prototype form.

| Module | Job | Prototype |
|---|---|---|
| `metrics` | Arial character widths read from the font files | `build_samples.load_widths` |
| `chords` | Number and letter spelling, transposing, typesetting rules (superscripts, small words, flats) | `songkit.to_number`, `to_letters` |
| `placement` | Turn "chord at this syllable" into spaces, with fine spaces and a minimum gap | `build_nbtb.gap_runs`, `songkit.chord_line` |
| `profile` | The sizes and page setup for regular, large print, lyrics, combined files | hard-coded constants today |
| `docx_io` | Read a .docx into paragraphs, lines and formatted runs; write one back | `build_large_print.read`, `run_xml` |
| `render` | Chart, lyrics sheet, combined chords, combined lyrics, large print | `songkit`, `build_songs.packet`, `build_large_print` |
| `importers` | Fixed-width text, an existing house chart, a loosely spaced Word chart | `songkit.mono`, `build_gitf.sections`, `build_songs.spaced` |
| `fit` | Split lines too wide for the column; plan which column each song starts in | `build_large_print.split_wide`, `apply_breaks` |
| `check` | Compare a file with the rules; compare chord positions between two files | `verify_pdf.py`, section 6 of the rules |

`profile` is the one place that sizes live. The rules document's size tables and the code must
agree; a test reads both and fails if they differ.

### 4.3 Commands

| Command | What it does |
|---|---|
| `sheets import <file>` | Make a song source from a text file, a house chart, or a loose Word chart. Prints anything it guessed. |
| `sheets build <song> [--key G] [--keys G,A] [--numbers] [--lyrics] [--large-print]` | Write the requested sheets next to the source. |
| `sheets reformat <chart.docx>` | Import, then rebuild in the house format under a new name. |
| `sheets service <service.txt>` | Build the combined chords file, the large print file, the combined lyrics file and the shortcuts. |
| `sheets check <file.docx> [--against <other.docx>]` | Report rule breaks; with `--against`, report how far each chord moved. |
| `sheets render <file.docx>` | Make page images for a look. |
| `sheets meta <song> --ccli ... --copyright ...` | Set copyright details in the source and every built file. |

Every command that writes: refuses to overwrite an existing file unless told to with a flag,
prints what it wrote, and never edits the input file.

### 4.4 Service description

A short text file per Sunday, in the service folder. Readings are referenced, not typed by the
tool: their text is taken from the file the user wrote them in.

```text
date: 2026-11-22
readings-from: 2026-11-21 Lyrics.docx

reading "CTW" Psalm 97:1a, 6, 9 CSB
song He Is Exalted | key D
reading Psalm 97:10, 12 CSB
song Dolor Sit Amet | keys D,E
song Hosanna (In The Highest) | key E
reading Psalm 57:1-2, 10-11 ESV
song Great Is Thy Faithfulness | keys G,A | note: capo 2
item Prayer
song Nothing But The Blood | key C | chart: alt. 2
item Communion / Offering / Sermon
song No Condemnation | key E
reading "Benediction" Romans 5:8, 11 NIV

lyrics-file: skip last 3 songs
```

How the tool finds each reading's text inside the user's notes file is not solved. The
prototype used patterns written for that one file. See decision D18.

### 4.5 Skills

Three skills in `~/.claude/skills/`, each a checklist that ends in a verification step.

| Skill | Use when | Steps in short |
|---|---|---|
| `song-chart` | "make a chart", "version in E", "modulates to A", "reformat this chart" | Find or import the source; build; run `check --against` the chart it came from; report largest chord shift, anything guessed, and files written. |
| `service-files` | "build Sunday's files", "large print version" | Write or update the service description; build; render every page; fix column fitting; report page count and where each song starts. |
| `chart-format` | "does this follow the format", "update the rules" | Run `check`; explain each break against the rules document; for a rule change, edit the rules document and the profile together. |

Each skill states the standing rules from this session: never overwrite, never type song words
or Scripture, say what was and was not verified, use plain names for files.

## 5. Chord placement rules the library must implement

These were worked out and confirmed during the session.

1. A chord's position is the width of the lyric text before its syllable, in the lyric's font
   and size.
2. Fill the gap with whole spaces at the body size; if that lands more than 0.8 pt off, use
   one fewer whole space plus one bold space at 2, 4, 6, 8 or 10 pt.
3. Two chords are never closer than two spaces. When that pushes a chord right, report it.
4. Changing key or symbol format changes widths, so every chord line is laid out again from
   positions, never by replacing text.
5. Scaling every character by the same factor keeps alignment, so large print reuses the
   regular layout except where a line is split.
6. A line wider than the column is split after punctuation if both halves are at least 35% of
   the line, otherwise at the most balanced word gap. Chords go to the half their syllable is
   in. Chords that run on past the words move to their own line underneath.
7. Superscript width is taken as 65% of the full-size character. In the two charts measured
   in Word, predicted and measured chord positions agreed to within 0.3 pt. Word's actual
   superscript scale was not measured directly.

## 6. Checking and verification

| Check | Method | Status of the method |
|---|---|---|
| File opens, page count | Render to PDF, count pages | Works |
| Chord positions vs. source | Render both, read character positions from the PDF, compare | Works (`verify_pdf.py`); 0.01 pt resolution |
| Follows the rules | Read runs, compare each to the profile | Not built; the rules document's section 6 lists the tests |
| Column fitting | Page images, looked at | Manual today. `fit` should not try to predict line heights; it should render, read where each song's title landed from the PDF, move a break, and repeat until every song starts where planned |
| Unit tests | Lorem Ipsum sources as fixtures; expected run lists stored as text | Not built |

Renderers, from this session's experience:

- **LibreOffice** (headless) is reliable and scriptable. It ignored a column break placed in
  the middle of a paragraph, but honors one at the start of a paragraph.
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

- Never overwrite or edit a file in the song or service folders without an explicit flag.
- When that flag is given, first copy the original to a dated backup. Where backups go
  depends on decision D8.
- A `.~lock.*#` file means the document is open; stop and say so.
- New files follow the existing names in that folder (`- #`, `- G`, `- D,E`,
  `(large print)`).

## 8. Things that went wrong, so the build avoids them

| Problem | Cause | What the toolkit does instead |
|---|---|---|
| Word automation hung | Hidden instance waiting on something unseen | LibreOffice by default; Word only with a time limit |
| A column break was ignored in a check render | LibreOffice, break mid-paragraph | Start a new paragraph at every column break |
| Backslashes lost in generated scripts | Shell here-documents | No generated scripts; real modules and tests |
| Escapes turned into real characters | Format-on-save hook | Tests cover the characters that matter (flat sign, apostrophes) |
| Paths failed between shells | Mixed path styles | One entry point; paths handled by the library |
| "Line breaks set line height" was wrong | Assumed, not measured | Measured facts recorded in the rules document, with the test that proved them |
| An existing file blocked a name | `C alt. 2.docx` already there | `build` reports the clash and proposes a name |
| Lyrics typed into scripts | Fastest way at the time | Song source files; rule 7.1 |

## 9. Open decisions

Nothing below is approved. Each has a recommendation; the other options stay available.

### D1. What is the master copy of a song?

| Option | Leads to |
|---|---|
| **A. Song source text file (recommended)** | Every sheet regenerates the same way. Hand edits to a .docx are lost on the next build unless also made in the source. Needs an import step for each existing song the first time. |
| B. The numbers chart .docx stays the master | No new file type and hand edits keep working. Every build re-reads positions from spaces, so errors compound, and cues or line cuts for large print have nowhere to live. |
| C. Both: source file, with "re-import from the .docx" when the .docx is newer | Most forgiving. More code, and a real risk of the two disagreeing. |

### D2. Where does the code live?

| Option | Leads to |
|---|---|
| **A. New git repository `C:\dev\song-sheets` (recommended)** | Tests, history and the commit gate apply. Skills in `~/.claude/skills` call it by path. |
| B. Inside `~/.claude` | One place for skills and code, but mixes a real program into the config repository. |
| C. Inside the Songs folder | Travels with the charts, but that folder is not under version control and syncs elsewhere. |

### D3. How are .docx files written?

| Option | Leads to |
|---|---|
| **A. Own minimal writer over the standard library (recommended)** | What the prototypes do. Full control of runs and breaks, no dependencies, about 150 lines to maintain. |
| B. `python-docx` | Less code for reading. It hides run boundaries, which this format depends on. |
| C. `docx` for Node | Another language in the project for no gain. |

### D4. Which program checks the output?

| Option | Leads to |
|---|---|
| **A. LibreOffice, with Word as an optional second opinion (recommended)** | Reliable today. Small differences from OnlyOffice in line breaks stay unmeasured. |
| B. Make OnlyOffice's converter work | Checks match what the user sees. Unknown effort; it failed once. |
| C. Word only | Most faithful to the original files, but it hung three times. |

### D5. How are songs pushed to the top of a column?

| Option | Leads to |
|---|---|
| **A. Column breaks (recommended)** | Holds in every program. Differs from the blank-line edits made by hand on 2026-11-21; a later hand edit above a break does not disturb it. |
| B. Blank lines, as edited by hand | Matches current habit and is easy to nudge. Breaks when anything above changes or another program measures a line differently. |
| C. Column breaks for songs, blank lines only for lining up two key columns | Each tool where it is strongest. Two mechanisms to explain. |

### D6. Are flats superscript like sharps?

| Option | Leads to |
|---|---|
| **A. Yes, both (current rule; recommended)** | Consistent. Only 5 of 32 existing charts with flats do this. |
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

### D8. What does "reformat a chart" do to the original?

| Option | Leads to |
|---|---|
| **A. Write a new file beside it; keep the original (recommended)** | Safe. Folders gain a file per reformat until the old one is removed by hand. |
| B. Replace in place after a dated backup | Tidy folders. One wrong run changes a file the band may be using. |
| C. Replace in place, no backup | What was done once this session on request, with the only backup in a temporary folder. Not recommended as a default. |

### D9. Minimum gap between crowded chords

| Option | Leads to |
|---|---|
| **A. Two spaces (current; recommended)** | Chords never read as one symbol. A chord over a short word can sit up to 9 pt right of its syllable. |
| B. One space when crowded | Closer to the syllable, by about 3 pt. `A D` can read as one chord at a glance. |
| C. One space, plus a fine space | Closest. Hardest to edit by hand afterwards. |

### D10. When the road map, tempo or copyright details are missing

| Option | Leads to |
|---|---|
| **A. Build with a visible placeholder and list it in the report (recommended)** | Nothing blocks. Placeholders can reach print if the report is not read. |
| B. Refuse to build until supplied | Nothing incomplete is ever printed. Slower when details are simply unknown. |
| C. Leave the line out | Clean page. Easy to forget the CCLI line entirely. |

### D11. Where large print line cuts come from

| Option | Leads to |
|---|---|
| A. Always automatic | No work. Some cuts will not match how the line is sung. |
| **B. Automatic, overridden by a `{break}` in the source (recommended)** | Good defaults, fixable once and remembered. |
| C. Always by hand | Best phrasing. Every wide line needs a decision before the first large print build. |

### D12. Layout of a song that changes key

| Option | Leads to |
|---|---|
| **A. Old key in column one, new key in column two, sections lined up, when it fits one page (recommended)** | What was liked this session. Leaves white space under the shorter column. |
| B. Straight down the page with a `modulate` cue | Most compact. The key change is easier to miss. |

In a combined file the song always runs straight down, as was done on 2026-11-21.

### D13. How many skills?

| Option | Leads to |
|---|---|
| **A. Three: charts, service files, format (recommended)** | Each stays short and triggers on distinct requests. |
| B. One skill for everything | One thing to maintain; longer, and loaded even for small requests. |
| C. Commands only, no skills | Least to write. Claude re-derives the checking steps each session. |

### D14. Existing charts

| Option | Leads to |
|---|---|
| **A. Import a song the first time it is needed (recommended)** | No up-front work; the catalog converts as it is used. |
| B. Batch-import all charts from 2019 on | Everything is ready. About 270 charts to import and spot-check, many with quirks. |
| C. Never import; new songs only | Old songs keep the manual workflow. |

### D15. The 0.2 in vs 0.3 in bottom margin, and other house-format values

| Option | Leads to |
|---|---|
| **A. The rules document is final; builds always use it (recommended)** | Consistent output. Rebuilt charts can differ slightly from their old versions. |
| B. Keep each song's existing values when rebuilding | No visible change per song. Inconsistency stays forever. |

### D16. Combined file names

| Option | Leads to |
|---|---|
| **A. Keep `m-d-yy chords.docx` (recommended)** | Matches every existing service folder. Does not sort by date. |
| B. `yyyy-mm-dd chords.docx` | Sorts correctly and matches the folder name. Differs from the older folders. |

### D17. What happens to the prototype scripts

| Option | Leads to |
|---|---|
| **A. Keep as reference until the library replaces them, then delete (recommended)** | Working logic stays available. Two files hold typed song words and Scripture and must stay out of git. |
| B. Delete now | Nothing with song words lingers. The working logic must be rewritten from this spec alone. |

### D18. How a reading's text is found in the notes file

| Option | Leads to |
|---|---|
| **A. Claude picks the paragraphs each week and records their numbers in the service description (recommended)** | Works with notes written any way. Not fully automatic: each service needs that step, and it must be re-done if the notes file is edited. |
| B. A marker convention in the notes file (for example a line starting `Reading:` before each one) | Fully automatic and repeatable. Requires writing notes to the convention every week. |
| C. Readings go in their own small file per service | Cleanest input. One more file to keep, and the text is typed or pasted twice. |

### D19. Python version and project setup

| Option | Leads to |
|---|---|
| **A. Follow `development-methodology.md` as written: Python 3.12, `uv`, `src/` layout, ruff, mypy strict, pytest, pre-commit, `gate.json` (recommended)** | Same gates as the other projects. Needs 3.12 installed through `uv`; this machine's default Python is 3.14. |
| B. Same toolchain on Python 3.14 | No extra install. Departs from the methodology's pinned version. |
| C. Plain scripts, no gates | Fastest start. Repeats this session's problems. |

## 10. Project setup and dependencies

- Toolchain per `~/.claude/development-methodology.md` (decision D19), including its unit
  test style. The pure parts (`metrics`, `chords`, `placement`, `profile`) import only the
  standard library, enforced by a test.
- Windows only as designed: font widths are read from `C:\Windows\Fonts\arial*.ttf`, and
  shortcuts are `.lnk` files.
- External programs, each a hard requirement of the command that uses it and reported
  clearly when missing: LibreOffice (rendering) and Ghostscript (page images and character
  positions).
- The flat sign in numbers charts uses Segoe UI Symbol, which Arial does not cover.
- The skills live in `~/.claude/skills/`, are written and tested with the
  `superpowers:writing-skills` skill, and are committed in the `~/.claude` repository.

## 11. Build order

1. `metrics`, `chords`, `placement`, `profile`, `docx_io`, with unit tests on Lorem Ipsum.
2. `render` for charts and lyrics sheets; `sheets build`; `sheets check --against`.
3. `importers`; `sheets import`; `sheets reformat`.
4. Combined files, `fit`, large print; `sheets service`.
5. The three skills; move the standing rules into them.
6. Rule checker against the rules document.

Each step ends with the Lorem Ipsum samples regenerated and compared with the ones in the
Template folder.

Done means, for the whole toolkit (details in section 12.4):

1. The four Lorem Ipsum samples rebuild from source files.
2. One real song imported from its numbers chart rebuilds in two keys.
3. The 2026-11-22 service rebuilds from a service description into its three combined files.
4. The repository holds no song words or Scripture text.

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
| `A#` read in D | flat 6 |
| `Dsus` read in F | `6` + small `sus` |
| `Am7` read in F | `3m` + superscript `7` |
| `C#M` read in E (typo for minor in one source) | rejected with a message naming the chord, not silently read as minor |
| `1/3` written in A | `A/C` + superscript `#` |
| `2/#4` written in G | `A/C` + superscript `#` |
| `6` + superscript `7` written in A | `F` + superscript `#7` |
| flat 7 + `add9` written in C | `B` + superscript `b`, small `add`, superscript `9` |
| `2m` + superscript `7` written in G | `Am` + superscript `7`; the 7 stays a 7 |
| any supported chord, letters to numbers and back in the same key | unchanged (property test over all 12 roots, the qualities in the rules document, and the keys C, D, E, G, A) |
| a key with no scale table (for example F#) | rejected with a message, not a wrong spelling |

The "7 stays a 7" case is a regression test: a prototype transposed the digit inside a
superscript and produced `F#` for it.

### 12.2 Placement (`placement`)

All at 12 pt.

| Case | Expected |
|---|---|
| First chord at position 0 | no spaces before it |
| Gap wanted 10.0 pt | 3 whole spaces (10.01 pt); no fine space |
| Gap wanted 5.0 pt | 1 whole space + one 6 pt space (5.00 pt). Whole spaces alone would be 1.67 pt off |
| Gap wanted 4.0 pt | 1 whole space (3.34 pt); 0.66 pt off is inside the 0.8 pt allowance, so no fine space |
| Second chord wanted 2 pt after the first ends | 2 whole spaces; reported as crowded with how far it moved |
| Chord wanted left of where the previous chord ends | same: 2 whole spaces, reported |
| Chord past the end of the words by 3 fixed-width columns | placed 3 spaces after the width of the words |
| Chords typed one space apart past the end of the words | kept together as a run, one space apart |
| Any uncrowded layout (property test) | every chord within 0.8 pt of its wanted position; positions strictly increase; no two chords closer than 2 spaces |
| The same layout with every size multiplied by 14/12 | every position multiplied by 14/12, to within 0.1 pt |
| A superscript character | counted at 65% of its full width |

### 12.3 Importing, splitting and writing

| Case | Expected |
|---|---|
| Fixed-width lyric with syllable hyphens (`lo-rem ip-sum`) | hyphens removed; each chord still over the same syllable |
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
| Size table in the rules document vs `profile` | identical, read by the test from both |

Reading-heading, chord-run and mid-paragraph break cases are regression tests for mistakes
made on 2026-11-21.

### 12.4 Commands and end-to-end

| Case | Expected |
|---|---|
| `build` when the output file exists | refuses; names the file; writes nothing |
| `build` beside a `.~lock.*#` file for the same name | refuses and says the file is open |
| `build` with no CCLI details in the source | builds with the placeholder; the report lists it (decision D10) |
| `meta` for one song, on a combined file holding two songs with placeholders | only that song's line changes. A prototype replaced "the first placeholder", which was right only by luck of song order |
| `check --against` on a chart and a copy with one chord moved 3 pt | reports that chord and no other |
| `reformat` | the input file's bytes are unchanged afterwards |
| Lorem Ipsum numbers and keyed samples rebuilt from source | every chord within 0.8 pt of its syllable, and within 1.7 pt of the current samples (those were made with whole spaces only, so they can be up to half a space off) |
| Lorem Ipsum lyrics samples rebuilt | same lines and formatting as the current samples, run for run |
| One real song imported from its numbers chart and built in two keys | every uncrowded chord within 0.8 pt of its position in the numbers chart; crowded ones listed |
| 2026-11-22 service, regular size | 3 pages; each song starts in the column it does in the hand-edited `11-22-26 chords.docx`: page 1 left He Is Exalted, right Dolor Sit Amet; page 2 left Hosanna then Great Is Thy Faithfulness; page 3 left Nothing But The Blood, right No Condemnation |
| 2026-11-22 service, large print | 4 pages; column starts as in the file built on 2026-11-21 (Dolor Sit Amet p.1 right; Hosanna p.2 left; Great Is Thy Faithfulness p.2 right, its Verse 3 p.3 left; Nothing But The Blood p.3 right, its Verse 4 p.4 left; No Condemnation's verse p.4 right) |
| 2026-11-22 combined lyrics file | 1 page; three songs, four readings, benediction; no chord symbols |

Notes on these:

- The three service checks and the real-song check read the user's files, so they run only on
  this machine, not in CI. They are a separate, named test group that fails if the files are
  missing, so it cannot pass by being skipped.
- Page and column expectations are measured in LibreOffice. They depend on decision D5; with
  blank-line padding instead of column breaks they are expected to be fragile.
- "No song words or Scripture in the repository" is checked by a local pre-commit step: it
  collects every line of four or more words from the user's song and service files and fails
  if any appears in a tracked file. It cannot run in CI for the same reason. CI instead
  checks that fixtures contain only words from a fixed Lorem Ipsum list.

### 12.5 What is not tested, and why

- How Word and OnlyOffice lay out the files. Word automation was unreliable and OnlyOffice's
  converter did not run (section 6). Until one of them works, layout is checked in
  LibreOffice and by eye in OnlyOffice.
- Whether a line cut reads well when sung. That needs a person; decision D11 covers it.
- Chord correctness. The tools move chords; they do not know if a chord is right.
