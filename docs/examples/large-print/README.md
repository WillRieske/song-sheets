# Example: a large print copy

`sheets large-print` read [`1-4-26 chords.docx`](<1-4-26 chords.docx>) and
[`large-print.json`](large-print.json), and wrote
[`1-4-26 chords (large print).docx`](<1-4-26 chords (large print).docx>). Every word is Lorem Ipsum.

![The regular file at 12 pt beside its large print copy at 14 pt](before-and-after.png)

```text
> uv run sheets large-print "1-4-26 chords.docx"
note: hymnal number moved under the title: Lorem Ipsum ...
note: line cut in two: Duis aute ... / Reprehenderit in ...
layout: large-print.json
wrote 1-4-26 chords (large print).docx
1-4-26 chords (large print).docx: 1 pages in OnlyOffice
```

What to look for:

- Each chord is still over its syllable at the larger size.
- Each part of a chord has its own size: the root letter is 14 pt, a `7` or the `sus` of
  `Dsus` is 15 pt and raised, and a flat or sharp after the root is 15 pt (16 pt with a word
  after it, as in `Abmaj7`). The regular file, beside it, sets the word `sus` at 10 pt and a `7` at 12 pt.
- The first line of Verse 2 was too wide, so it is cut after the comma. Its second half has no
  chords, so no blank line stands above it.
- The title fills its line, so the hymnal number moved to the authors line.
- The `st` of `1st` is superscript, as large print has it.
- `large-print.json` starts the second song at the top of a column.

`sheets service` built the regular file. A test builds the copy again and compares it with the
one here. If that test fails after a wanted change, run the command here with `--overwrite`,
then delete the `_backups` folder it makes and draw the picture again.
