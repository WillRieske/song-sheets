# `sheets meta`: design spec

**Date:** 2026-12-20

**Status:** implemented 2026-12-20 via `2026-12-20-sheets-meta.md`

**Parent spec:** `2026-11-21-song-sheet-tooling-design.md` (sections 4.1, 4.3, 7.2, 11, 12.4, 14)

## Summary

`sheets meta` changes a song's copyright details (its CCLI song number, its copyright and its
composer) in the song source, the `.cho` file every sheet is built from. Before this, those
lines were changed by hand in a text editor.

For example, a song was imported with the wrong CCLI number:

```text
sheets meta "Lorem Ipsum" --ccli 1234567
```

finds the `Lorem Ipsum` song folder under the Songs folder, copies `Lorem Ipsum.cho` into the
folder's `_backups`, and changes the one line `{meta: ccli 7654321}` to
`{meta: ccli 1234567}`. Every other byte of the file stays as it was. Any arrangement of the
song (`blues.cho`, holding `{x_arrangement: blues}`) that also holds a `{meta: ccli}` line
gets the same change after its own backup, so it does not keep the old number. The Word
sheets already built are not touched; the command says to build them again.

The parent spec already gives the command's shape (section 4.3) and its test rows (section
12.4). This spec settles what that left open: how a line is found and changed without
rewriting the rest of the file, where a missing line goes, which files count as
arrangements, what values are accepted, and what happens when one of several files cannot
be written.

## Key terms

| Term | Meaning |
|---|---|
| Song source | The song's own `.cho` file, `<folder name>.cho` in the song folder (parent 4.1). |
| Arrangement file | Another `.cho` of the same song that holds `{x_arrangement: <name>}`, in the song folder or in one of its version subfolders (parent 4.3). |
| Copyright details | The three header lines this command sets: `{meta: ccli N}`, `{copyright: ...}` and `{composer: ...}`. |
| Header line | A metadata directive outside every section, such as `{title}` or `{key}`. The copyright details are always header lines; the reader refuses them inside a section. |
| House header order | The order `chordpro.write` puts header lines in: title, composer, copyright, `meta ccli`, `meta mode`, key, tempo, time, `x_roadmap`, `x_arrangement`. |
| Backup | A dated copy in the `_backups` folder beside the file it copies (for an arrangement in a version subfolder, that subfolder's own `_backups`), made by `files.replace_with_backup` (parent 7.2). |

## 1. The command

```text
sheets meta <song> [--arrangement <name>] [--ccli N] [--copyright TEXT] [--composer TEXT]
```

- `<song>` is looked up as every command looks a song up (parent 4.3,
  `service.songs.find_song_folder`), under the Songs folder from `profile.songs_root()`
  (`SONGSHEETS_SONGS`). No new reader of that setting is added.
- At least one of `--ccli`, `--copyright` and `--composer` must be given. With none, the
  command is refused with a message naming the three options, and nothing is read or
  written.
- It takes no `--overwrite`: editing the song source is its whole job (parent 7.2, the one
  exception). It still backs every file up first and keeps every other rule of 7.2.
- A song folder with no song source says `<folder name>: no song source; import one first`
  and writes nothing, with or without `--arrangement` (the existing `NoSongSourceError`
  message, `service/songs.py` `song_source`).
- The other lookup failures stop the run the same way, with nothing written, each with the
  existing message: the Songs folder not set, not a full path or not a folder (the
  `ValueError` of `profile.songs_root()`); no song folder of that name, or two
  (`SongLookupError` from `find_song_folder`); and, with `--arrangement`, no file holding
  that arrangement (the message lists the arrangements found) or two files holding it
  (`SongLookupError` from `song_source`).
- Exit status: 0 when every file that needed a change was changed, including when nothing
  needed one; 1 for any refusal or failure, after printing `sheets meta: <message>` to
  standard error (the `CommandError` convention of `songsheets.commands`, printed by
  `cli.run`).

## 2. Which files change

**Without `--arrangement`:**

1. The song source. Each detail given is set in it: changed when the line is there, added
   when it is not (section 4).
2. Every arrangement file of the song: each `.cho` in the song folder or in one of its
   version subfolders, other than the song source, whose `{x_arrangement}` is set. "Version
   subfolder" means what it means for `song_source(folder, arrangement)` today: a folder
   directly in the song folder that is not on `profile`'s never-read list and is not a
   mashup folder. A mashup folder is a song of its own and is never changed by its parent's
   `meta` run (parent 4.3).
   - In an arrangement file, only details it already holds are changed. A detail it lacks
     is not added: the parent spec says "every arrangement file in the folder that holds
     the directives named", and an arrangement that leaves a line out on purpose keeps
     doing so. The output names each detail left out of each arrangement (section 6).
   - An arrangement file that holds none of the details given is left alone and listed.
3. A `.cho` with no `{x_arrangement}` that is not the song source (a second file written by
   `import --as` for a person to merge, parent 4.3) is neither: it is left alone and listed
   as "not the song source or an arrangement".

**With `--arrangement <name>`:** only the file `song_source(folder, name)` returns, the one
`.cho` whose `{x_arrangement}` is that name. Each detail given is set in it, changed or
added, as for the song source. The song source itself still has to exist (the "no song
source" message above comes first), since an arrangement without its song is not a state
the toolkit makes.

**Finding the files.** `service.songs` makes its folder walk public: `_sources` becomes
`source_files(folder)`, returning every `.cho` in the song folder and in its version
subfolders in path order (the order `sorted` gives `Path` objects, which on Windows ignores
letter case: `blues.cho` sorts before `Dolor Sit.cho`), and `song_source` keeps calling it, so the two never disagree
about where arrangements live. Without `--arrangement`, the command reads each of those
files once (section 5) and sorts it by what it holds: the song source is the file directly
in the song folder whose name is `<folder name>.cho`, compared ignoring letter case as
Windows does; any other file is an arrangement file when its `{x_arrangement}` is set, and
"not the song source or an arrangement" otherwise. Reading each file once gives the
command both the arrangement name and the bytes it will edit, so no file is read twice.

**What stops the run before anything is written** (without `--arrangement`; with it,
`song_source` already refuses the second and third, and the command still reads the song
source to check the first, since `song_source` would otherwise return the song source
itself for a name it holds):

- A song source that holds `{x_arrangement}`. Parent 4.1 makes that an error naming the
  file.
- Two files whose `{x_arrangement}` names are the same, ignoring letter case. Parent 4.1
  makes that an error naming both; the message names both, as `song_source`'s does.
- A `.cho` among those files that is not UTF-8 or does not read (section 4, rule 1), even
  one that may be a stray copy: until it reads, it cannot be told apart from an
  arrangement. The message names the file and the line, as `read_file`'s does.

## 3. Values

- `--ccli N`: one or more ASCII digits, nothing else. A CCLI song number is a whole number;
  anything else (a `#`, spaces, a pasted `CCLI Song # 1234567`) is refused with a message
  that says to give the number alone.
- `--copyright TEXT`: one line. A leading `©`, `(c)` or `(C)`, and the spaces after it, are
  removed, because the source never holds the sign and the build adds it (parent 4.1, CCLI
  line row); the output says it was removed. A value that holds `CCLI` in any letter case is
  refused: a whole pasted CCLI line belongs in its parts, and the source must never hold a
  license number (parent 4.1). Give `--ccli` and `--copyright` separately.
- `--composer TEXT`: one line.
- Every value, after the step above, must be non-empty and must read back unchanged as a
  directive value: no line break, no leading or trailing space, no `}` outside square
  brackets. This is `chordpro._check_value`'s rule, made public as `check_value(what, name,
  value)` (the private name stays as an alias or its callers move to it) and called with
  the directive name the value is written under: `copyright`, `composer`, and for the
  number `meta` with the value `ccli N`. `_check_value` alone accepts an empty value
  (`{copyright}` reads back as an empty copyright), so the command checks non-empty
  itself. Emptying or removing a line is not something `meta` does; that is a hand edit.
- Values are taken as given otherwise: no change of letter case or spacing.

## 4. Changing a file without rewriting it

`chordpro.write` puts a hand-edited file into the house form (it drops `#` lines and blank
lines in sections, reorders the header, rewrites short directive names). `meta` must not do
that: the parent's row "`meta --ccli` alone: only the `{meta: ccli}` line changes; every other
line of the source is byte for byte the same" rules it out. So `meta` edits the text line by
line. A new pure function in `chordpro` does it:

```python
def set_header(text: str, changes: Mapping[str, str], *, add_missing: bool) -> HeaderEdit
```

`changes` maps a field name (`ccli`, `copyright`, `composer`) to its new value.
`HeaderEdit` holds the new text, the fields changed, the fields added and the fields left
out (missing, with `add_missing` false). Its rules:

1. **The text must read first.** `read(text)` must succeed. A file that does not read stops
   the whole run before anything is written, naming the file and the line (the reader's
   own message). `meta` never edits a file it cannot read.
2. **Lines are split as `read` splits them**: on `\r\n`, `\r` or `\n` only (the regular
   expression `\r\n|\r|\n`), each line keeping its own ending. Not `str.splitlines`, which
   also splits on `\v`, `\f`, `\x1c`-`\x1e`, `\x85`, `\u2028` and `\u2029`, so its line
   numbers would not be `read`'s and a value holding one of them would be cut. Joining the
   lines gives back the text exactly. A byte order mark at the start of the file is kept:
   the command decodes the file's bytes itself with `bytes.decode("utf-8")`, which keeps it
   as the first character (`read` drops it, `chordpro.py` `read`), and encodes the new text
   with `str.encode("utf-8")`. It never uses `read_file` or `read_text` with `utf-8-sig`,
   which drop the mark, nor opens the file in text mode, which turns every `\r\n` into
   `\n`. A file that is not UTF-8 stops the run, named as `read_file` names it
   (`<file>: not UTF-8 text`). Nothing outside the changed or added lines is touched, so
   mixed line endings, trailing spaces, `#` lines and blank lines all survive.
3. **Finding a line.** The line of a field is the one header line `read` takes the field
   from: `{copyright: ...}`, `{composer: ...}`, and for `ccli` either `{meta: ccli N}` or the
   short form `{ccli: N}`, with directive names matched as `read` matches them (any letter
   case, spaces inside the braces allowed). `read` refuses a field written twice, so there
   is at most one. The reader itself says which line that is: `chordpro`'s parser records
   the line number at which it sets each field, and `set_header` uses that record, so a
   `#{copyright: ...}` line (a comment to `read`), a line starting with byte order marks,
   and every directive alias are found exactly as `read` finds them, with no second
   matcher to drift from it.
4. **Changing a line.** The directive is replaced by the long form, `{meta: ccli N}`,
   `{copyright: TEXT}` or `{composer: TEXT}`. Whatever came before the `{` on that line (an
   indent, a stray byte order mark), whatever came after its closing `}` (trailing spaces,
   which `read` allows) and the line's own ending are kept. A line that already holds the
   same value (the value `read` gives, compared exactly) is not changed and is not counted
   as changed, whatever its form: `{ccli: 1234567}` given `--ccli 1234567` stays as written.
5. **Adding a line** (only with `add_missing`). The new line goes directly after the header
   line of the nearest field before it in the house header order that the file holds; if
   the file holds none of those, directly before the header line of the nearest field
   after it; if the file has no header line of any of those fields, at the very start of
   the file. A byte order mark at the start of the file stays the file's first character
   in both of the last two cases: the new line goes after it, never before. Fields are added one at a time in house order, each
   placed in the text the earlier additions left, so `--composer` and `--copyright` added
   together land as composer, then copyright directly after it. The new line takes the
   file's first line ending, or `\n` when it has none; a line it is put after that has no
   ending (the last line of the file) gets that ending first. For `key`, the line is the
   first `{key}` outside a section, the one `read` takes as the song's key.
6. **The result is checked.** `read(new)` must equal `read(text)` with the changed and added
   fields replaced (`dataclasses.replace`). If it does not, `set_header` raises
   `ChordProError` and nothing is written. This is a guard against a mistake in the editor,
   not a rule a user meets.

## 5. Writing several files safely

All files are read and their new text worked out before the first write. Then:

1. **Judge everything first.** Every file whose text changes is checked with
   `files.ensure_unlocked` and `files.refusal` (Read-only file, `_backups` that is a file).
   Any refusal stops the run with nothing written, naming the file and the reason (parent
   7.2, "A target that would be refused stops the run before the first write"). A folder
   that cannot be listed for lock files (`ensure_unlocked` raises `OSError`) stops the run
   the same way, with "nothing was written" (parent 7.2, same item).
2. **Write in order**: the song source first, then arrangement files in path order. Each
   is written with `files.replace_with_backup(path, new_bytes, expected=old_bytes)`, where
   `old_bytes` are the bytes read in the first step and `new_bytes` the new text encoded
   as section 4 rule 2 says (`replace_with_backup` writes the bytes it is given and does
   no encoding). So a file changed since it was read is refused and left alone, a failed
   rename removes its own backup, and each backup goes in the `_backups` beside its file.
3. **A failure part-way** stops the run. The message names the file that failed and why,
   lists the files already changed (each with its backup), and says the rest were not
   touched. Files already changed are not put back: each is a correct new version with its
   backup beside it, and a second run changes only what is still different.

A file that `set_header` leaves the same is not written and gets no backup (parent 12.4,
"`meta --ccli` with the number the source already holds").

## 6. Output

Results go to standard output, one line per file, paths relative to the song folder:

```text
changed  Lorem Ipsum.cho: copyright added, ccli changed (backup _backups/Lorem Ipsum 2026-12-20.cho)
changed  Dolor version/dolor.cho: ccli changed; copyright not added, an arrangement keeps the lines it has (backup Dolor version/_backups/dolor 2026-12-20.cho)
same     Blues version/blues.cho
left     Lorem version/lorem.cho: holds none of copyright, ccli
skipped  Lorem Ipsum 2.cho: not the song source or an arrangement
```

The exact wording is the plan's to fix; each line must say the file, what happened, which
fields (changed and added told apart, named in house header order), and the backup. The
song source's line comes first, then the others in path order (section 2). When nothing changed:
`nothing changed`. These lines are results and go to standard output. Two notes go to
standard error, as `songsheets.commands` puts notes: when a `©` was removed from
`--copyright`, a note says so; when any file changed, a last note says the Word sheets are
unchanged and to build again to get the new line. Nothing printed holds song words or
values: only file names, field names and the backup's name.

## 7. Where the code goes

| Piece | Module | Layer (import-linter) |
|---|---|---|
| `set_header`, `HeaderEdit`, `check_value` (the public form of the value check), the parser's record of each field's line | `songsheets.chordpro` | the layer of `chordpro`, `placement`, `docx_io`, `files` and `render` |
| `source_files` (the public form of `_sources`) | `songsheets.service.songs` | service |
| The command: arguments, value rules of section 3, sorting the files (section 2), the run of section 5, the output | `songsheets.commands.meta` (new), listed in `cli.COMMANDS` after `paragraphs` | commands |

No new layer and no new import direction. `commands.meta` imports `chordpro`, `files`,
`profile` and `service.songs`, as `commands.service` already does (`commands/service.py`
lines 12 and 41).

`songsheets.commands`'s docstring says a command "never edits the file it reads". That
line gains the one exception, `sheets meta` (parent 7.2), as `files`'s docstring already
names it.

## 8. Testing

Unit tests in the project's style (When/should docstrings, one class per function, Arrange /
Act / Assert), on Lorem Ipsum sources only:

- `set_header`: each rule of section 4, including the parent's byte-for-byte row; mixed and
  missing line endings; a byte order mark, kept first when a line is added at or before
  the first line; a value holding `\u2028` or `\x85` (written into the test file with
  `chr`), which must stay on its line; a `#{copyright: ...}` comment line, left alone; a
  changed line with an indent and trailing spaces, both kept; the short `{ccli: N}` form
  changed and left as is; each place a line is added, and two fields added together;
  `add_missing` false; a file that does not read.
- `check_value`: a value with a line break, with padding spaces and with a `}` outside
  brackets refused; one with a `}` inside brackets accepted.
- `source_files`: files in the folder and in a version subfolder, in path order; a mashup
  folder's and a never-read folder's (`_backups`) left out.
- The command, on a small Songs tree (`tests/service_tree.py`): every `meta` row of parent
  12.4 (lines 2079, 2107, 2199-2203: built charts unchanged, the backup, `--ccli` alone, no
  source, the arrangement file with and without `--arrangement`, the same value, a failed
  final rename), plus:
  - section 1's lookup failures (no such song, an unknown `--arrangement`) and no options
    at all, each with nothing written;
  - section 2's sorting: an arrangement in a version subfolder changed, with its backup in
    that subfolder's `_backups`; a non-arrangement `.cho` skipped and listed; an
    arrangement missing a detail not given it; and the three refusals (a song source
    holding `{x_arrangement}`, two files with one arrangement name, a `.cho` that does not
    read or is not UTF-8);
  - section 3's refusals, and the `©` removal with its note;
  - a source with `\r\n` endings and a byte order mark whose bytes, apart from the one
    line, are the same after the run (the command's own decode and encode);
  - section 5's refusal-before-write (a Read-only arrangement, a lock file beside one)
    with no file changed, and a part-way failure naming the files already changed.

**Against the local installation:** run `sheets meta` on a copy of one real song folder in a
temporary Songs folder outside the repository (`SONGSHEETS_SONGS` pointed at it), then
`git diff --no-index` the
source with its backup to see that one line changed. The real Songs folder is not edited by
the test; the final report gives the user the command to run on it.

## 9. Changes to the parent spec

- Section 4.3, the `meta` row: options are optional but at least one is required;
  arrangements include version subfolders; a detail is added to the song source or the
  named arrangement but never to other arrangements; the value rules of section 3; link to
  this spec.
- Section 11, the table: `sheets meta` gets this spec's plan and, once built, "Built".
- Section 12.4: the `meta` rows name their tests.
- Section 14: item 1 is done; `sheets build` is next.
- README (not the parent spec, but kept with it): the command list gains `sheets meta`,
  and the sentence naming the commands still planned drops `meta`.

## 10. Not in scope

- Hymnal numbers (`{meta: hymnal CODE n}`). `sheets service` prints the line to add; adding a
  `--hymnal` option here is a separate change.
- Any other header line (title, key, tempo, road map).
- Removing a line, or changing built Word files.
- Showing the current details with no options given (refused instead, section 1).
