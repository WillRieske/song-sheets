# Large Print Chord Sizes, `69` and the Church Name Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Large print charts give each part of a chord its own size; a 6-9 chord prints `69`
everywhere; a combined file names the church after the date; tool files may open with a
comment.

**Architecture:** `chords.typeset` returns pieces tagged with a role and no look. A
`ChordStyle` (plain numbers, in `profile.py`) gives each role its size and superscript
setting; `chords.piece_look` joins the two, and `compose.chordline.styled_runs` builds the
runs. Both large print paths (`sheets build --large-print` and the packet converter) go
through `styled_runs`. The church name is read from the service description or a defaults
file (`service/defaults.py`) and printed by one function, `compose.combined.date_line`, that
all three combined files and the converter share.

**Tech Stack:** Python 3.12, uv, pytest 9 with xdist, ruff, mypy strict, import-linter;
LibreOffice and Ghostscript through `songsheets.render` for the rendered tests.

**Spec:** `docs/superpowers/specs/2026-12-31-large-print-chord-sizes-design.md` (section
numbers below are its sections).

**Status:** implemented 2027-01-01

**Staleness:** written on the branch `feat/six-nine-chord` at `78d1449`, whose base is `main`
at `ecbd367`. If either has moved, run `/review-plan` on this file before executing it.

## Global Constraints

- A regular chart and a regular combined file with no church name must have the bytes they
  have today, apart from `69` for `6-9`.
- Sizes (spec 2.2), large print: root, slash and `N.C.` 14; root accidental 15 superscript,
  16 superscript when set apart; minor `m` 13; alteration words and numbers 15 superscript;
  bass 13; bass accidental 14 superscript. Church name and its two spaces 12 pt; the name is
  never set below 8 pt.
- Layers (import-linter): `profile` is the lowest module and imports nothing of ours;
  `chords` may import `profile`; `check`, `importers`, `service` sit under `compose`, which
  sits under `commands`. Do not import upward.
- Notes and errors name a line by its place or its first two words (`first_words`), never by
  more of its words. Fixtures hold Lorem Ipsum only. No real church name, person or path in
  any tracked file: use `Lorem Ipsum Church`.
- American spelling. Docstrings follow ruff's `D` rules, the summary on one line. Every new
  function gets a docstring, private ones too; keep the type annotations (mypy is strict).
- Every dataclass is `frozen=True`.
- `src/songsheets/chords.py` and `src/songsheets/compose/` are mutation-tested. Do not delete
  or reword an existing `# gremlin: pardon` comment; when a line that carries one moves, the
  comment moves with it. Mutation runs in the pull request's check, not in a task.
- Unit tests follow the repository's style: a class per function under test, a docstring
  `When ..., <function> should ...` plus a `Function under test:` line, and `# Arrange`,
  `# Act`, `# Assert` comments. Each task lists its cases: write one test per case, or one
  parametrized test for the cases of one bullet. Write the tests first and see them fail.
  A case marked "(guard)" passes before the change: it is there so the change cannot break
  it.
- Run only the test files a task names, through the machine-wide lock, in parallel:
  `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest <files> --no-testmon -n auto -q`.
  Another session may hold the lock for minutes: wait, never stop another session's program.
  A run that may take long goes in the background with `timeout 900` after the `--`.
- After the tests: `uv run ruff format .`, `uv run ruff check .`, `uv run mypy`,
  `uv run lint-imports`. These need no lock.
- Never run `pre-commit install`. Stage, then commit, in two separate commands; commit with
  explicit paths (`git commit -m "<message>" -- <paths>`); then `git log -1 --oneline` to see
  that it landed. Conventional commits, no attribution lines, no heredoc and no `$(...)` in a
  commit command. The commit hook runs for several minutes: give the command a 9 minute
  timeout.
- If the commit gate asks for a warm-up run, stop and report; do not run it.
- Nothing is written into the user's song or church folders by any task. Tests write under
  `tmp_path` only.

## Files

| File | Change |
|---|---|
| `src/songsheets/chords.py` | `69`; `Role`, `Piece`, `typeset`, `set_apart` rule, `piece_look`; `PieceStyle` removed |
| `src/songsheets/profile.py` | `ChordStyle`, two styles, `chord_style` and `church_pt` on profiles; `small_word_pt` removed |
| `src/songsheets/compose/chordline.py` | `styled_runs`; `chord_runs` uses it |
| `src/songsheets/compose/large_print.py` | chords restyled whole; fallback mapping; the date line built again |
| `src/songsheets/compose/combined.py` | `date_line`; outlines take `church` |
| `src/songsheets/compose/model.py` | `Outline.notes` |
| `src/songsheets/check.py` | `allowed_formats` reads the chord style |
| `src/songsheets/service/defaults.py` | new: find and read the defaults file |
| `src/songsheets/service/hymnal.py` | `choose` takes the defaults' value; file reading moves out |
| `src/songsheets/service/description.py`, `service/model.py` | `church:` header; `#` comment lines |
| `src/songsheets/commands/service.py` | reads defaults once; passes `church`; prints date line notes |
| `src/songsheets/commands/large_print.py` | `"comment"` in the layout file |
| `src/songsheets/importers/marks.py` | a note when `6-9` is read |
| `docs/song-sheet-formatting-rules.md`, `README.md`, the two parent specs | as spec section 8 and Amendments |
| `C:\dev\bulletin-template` (another repository) | Task 9 |

## Interfaces across tasks

```python
# profile.py (Task 2)
@dataclass(frozen=True)
class ChordStyle:
    root_pt: float             # root letter or number, slash, N.C.
    root_accidental_pt: float  # superscript
    set_apart_pt: float        # superscript; a root accidental with set_apart
    minor_pt: float
    word_pt: float             # sus, maj, add, dim, aug
    word_superscript: bool
    number_pt: float           # superscript
    bass_pt: float
    bass_accidental_pt: float  # superscript
    def formats(self) -> frozenset[tuple[float, bool]]: ...  # every (size, superscript) it can give

REGULAR_CHORDS: ChordStyle      # 12, 12, 12, 12, 10, False, 12, 12, 12
LARGE_PRINT_CHORDS: ChordStyle  # 14, 15, 16, 13, 15, True, 15, 13, 14
# SheetProfile: chord_style: ChordStyle | None = None; church_pt: float | None = None (Task 5)

# chords.py (Task 2)
class Role(enum.Enum): ROOT, ROOT_ACCIDENTAL, MINOR, ALTERATION_WORD, ALTERATION_NUMBER, SLASH, BASS, BASS_ACCIDENTAL, NO_CHORD
@dataclass(frozen=True)
class Piece: text: str; role: Role; symbol_font: bool = False; set_apart: bool = False
def typeset(chord: Chord) -> tuple[Piece, ...]: ...          # one piece per part, not joined
def piece_look(piece: Piece, style: ChordStyle) -> tuple[float, bool]: ...  # (size, superscript)

# compose/chordline.py (Task 2)
def styled_runs(pieces: Sequence[Piece], style: ChordStyle) -> tuple[Run, ...]: ...

# service/defaults.py (Task 4)
DEFAULTS_NAME = "service-defaults.txt"
class DefaultsError(ValueError): ...
@dataclass(frozen=True)
class Defaults: hymnal: str | None = None; church: str | None = None
def find(folder: Path) -> Path | None: ...
def read(path: Path) -> Defaults: ...

# compose/combined.py (Task 5)
def date_line(day: date, church: str | None, sheet: SheetProfile) -> tuple[Line, tuple[str, ...]]: ...
def chords_outline(day, parts, sheet=PACKET, church: str | None = None) -> Outline: ...
def lyrics_outline(day, parts, sheet=PACKET_LYRICS, church: str | None = None) -> Outline: ...
# compose/model.py: Outline gains  notes: tuple[str, ...] = ()
```

---

### Task 1: The `69` chord

Spec section 3.

**Files:**

- Modify: `src/songsheets/chords.py` (`QUALITIES`, `_ALIASES`, `_QUALITY_TOKEN`)
- Modify: `src/songsheets/importers/marks.py` (the note)
- Modify: `src/songsheets/compare.py` (`_marks`, near lines 226 to 246)
- Test: `tests/unit/test_chords.py`, `tests/unit/test_check.py`, `tests/unit/test_compare.py`,
  `tests/unit/test_importers_marks.py`, `tests/unit/test_importers_round_trip.py`

**Interfaces:**

- Produces: `Chord("C", "69")` for both `C69` and `C6-9`; `format_chord` writes `C69`.

- [x] **Step 1: Write the failing tests.** In `test_chords.py` change the three places that
  pin `6-9` (the `QUALITIES` copy near line 39, the parse case near line 190, the typeset
  case near line 1137) to `69`, and add:
  - `parse_letters("C69")` gives `Chord("C", "69")`; `parse_letters("C6-9")` gives the same.
  - `parse_numbers("169")` and `parse_numbers("16-9")` give `Chord("1", "69")`.
  - `format_chord(parse_letters("C6-9"))` is `"C69"`.
  - `to_numbers` then `to_letters` of `C69/E` in C comes back `C69/E`.
  - `typeset(Chord("C", "69"))` is the root then one superscript `69` (today's `Piece` form;
    Task 2 changes the form).
  - `parse_letters("C6/9")` raises `ChordError` (the `9` is no bass). (guard)

  In `test_check.py`, in the class for `is_chord_line`: a bold line `C6-9  G` is a chord
  line (guard), and so is `C69  G`. In `test_compare.py`, the same two for the chord test
  there (`compare._is_chord`; follow how its existing tests reach it), and for
  `compare._marks`: a chord line that prints `C6-9` and one that prints `C69` at the same
  place give the same marks, so comparing the two documents reports no chord added or
  removed.

  In `test_importers_marks.py`: reading a chord line that holds `C6-9` gives the chord name
  `C69` and one note, `<where>: 6-9 was written 69`; reading `C69` gives no note. Follow the
  existing tests of `_note_cue_superscript` for how notes and `where` are passed.

  In `test_importers_round_trip.py`: a chart that prints `C6-9`, imported and built again,
  reports no chord difference.

- [x] **Step 2: Run them and see them fail.**

  `python3 "$HOME/.claude/hooks/run_lock.py" -- uv run pytest tests/unit/test_chords.py tests/unit/test_check.py tests/unit/test_compare.py tests/unit/test_importers_marks.py tests/unit/test_importers_round_trip.py --no-testmon -n auto -q`

- [x] **Step 3: Implement.** In `chords.py`:

  ```python
  QUALITIES = (..., "6", "69", "7", ...)          # "69" in the place of "6-9"
  _ALIASES = {
      _DEGREE_SIGN: "dim",
      _DEGREE_SIGN + "7": "dim7",
      "o": "dim",
      "o7": "dim7",
      "+": "aug",
      "6-9": "69",
  }
  _QUALITY_TOKEN = re.compile("|".join([*_SMALL_WORDS, "m", "[#b]", r"\d+"]))
  ```

  Update `parse_letters`'s docstring: "`6-9` is read as `69`". In `importers/marks.py`, find
  where a chord token is turned into its name (`Spelling.name` / `chord_word`; read the
  module first). Where the token as written holds `6-9`, add the note through the `NoteList`
  the caller already has, with its `changed` method: `f"{where}: 6-9 was written 69"`, once
  per line.

  In `compare.py`, `_marks` names each chord by the text it is drawn with
  (`Mark(word if printable else ..., ...)`), so `C6-9` against `C69` shows as one chord
  removed and one added. Make it name a word that holds `6-9` with `69` in its place
  (`word.replace("6-9", "69")`, applied only to a word that `_is_chord` accepts). Do not
  put every chord through `format_chord`: that would also rewrite `o`, `+` and the flat
  sign, which is more than the spec asks.

- [x] **Step 4: Run the tests again and see them pass;** then ruff format, ruff check, mypy,
  lint-imports.

- [x] **Step 5: Commit.** `feat(chords): write a 6-9 chord as 69`

> **As built (`4b66556`):** diverged — `importers.marks.note_text` also adds the `6-9 was written 69` note (it takes `notes` and `where`; `importers/chart.py` passes them); reason: task review finding, a note line rewrote the chord silently.

---

### Task 2: Roles, chord styles and the large print look

Spec sections 2, 4.1, the fallback mapping of 4.2, and section 8.

**Files:**

- Modify: `src/songsheets/profile.py`, `src/songsheets/chords.py`,
  `src/songsheets/compose/chordline.py`, `src/songsheets/compose/large_print.py`
  (`_large_size` and `_large_runs` only), `src/songsheets/check.py` (`allowed_formats`),
  `docs/song-sheet-formatting-rules.md` (2.4, 2.6, section 4)
- Test: `tests/unit/test_chords.py`, `tests/unit/test_profile.py`,
  `tests/unit/test_profile_rules_document.py`, `tests/unit/test_check_rules_document.py`,
  `tests/unit/test_compose_chordline.py`, `tests/unit/test_compose_large_print_chart.py`,
  `tests/unit/test_compose_large_print.py`, `tests/unit/test_check.py`,
  `tests/unit/test_command_build_large_print.py`

**Interfaces:**

- Produces: everything under `profile.py (Task 2)`, `chords.py (Task 2)` and
  `compose/chordline.py (Task 2)` in "Interfaces across tasks".

- [x] **Step 1: Pin today's regular output before changing anything.** In
  `test_compose_chordline.py` add a parametrized test of `chord_runs(name, spelling, CHART)`
  for these names, keyed (`Spelling("C", "C")`) and in numbers (`Spelling("C", None)`):
  `C`, `Am`, `Am7`, `Bb`, `Bbmaj7`, `F#m7`, `Dsus4`, `Gsus`, `Cadd9`, `Bdim`, `Caug`,
  `Cm7b5`, `C7b9`, `G/B`, `D/F#`, `Eb/Bb`, `C69`, `N.C.`. Write the expected runs out by
  hand from rules 2.4 (for example `Bbmaj7` keyed: `B` bold 12; `b` bold 12 superscript;
  `maj` bold 10; `7` bold 12 superscript). Run it: it passes on today's code. Commit it
  alone: `test(compose): pin a regular chart's chord runs`.

- [x] **Step 2: Write the failing tests.**

  `test_profile.py`:
  - `REGULAR_CHORDS` and `LARGE_PRINT_CHORDS` hold the numbers in "Interfaces across tasks".
  - `CHART.chord_style` and `PACKET.chord_style` are `REGULAR_CHORDS`; `CHART_LARGE_PRINT`
    and `PACKET_LARGE_PRINT` have `LARGE_PRINT_CHORDS`; the three lyrics profiles have None.
  - `LARGE_PRINT_CHORDS.formats()` is `{(14, False), (13, False), (15, True), (16, True),
    (14, True)}`; `REGULAR_CHORDS.formats()` is `{(12, False), (10, False), (12, True)}`.
  - No profile has an attribute `small_word_pt`.

  `test_chords.py`, class for `typeset` (replace the cases that use `PieceStyle`):
  - `Abmaj7`: `A` ROOT; `b` ROOT_ACCIDENTAL, `set_apart`; `maj` ALTERATION_WORD; `7`
    ALTERATION_NUMBER.
  - `Am7`: ROOT, MINOR, ALTERATION_NUMBER. `G/B`: ROOT, SLASH, BASS. `D/F#`: ROOT, SLASH,
    BASS, BASS_ACCIDENTAL. `N.C.`: one NO_CHORD piece.
  - `C7b9` keyed: `7`, `b`, `9` are three ALTERATION_NUMBER pieces, none `symbol_font`.
  - Numbers `b7maj7`: the flat sign ROOT_ACCIDENTAL with `symbol_font`, not `set_apart`,
    then `7` ROOT, `maj` word, `7` number. Numbers `5/b7`: ROOT, SLASH, flat sign
    BASS_ACCIDENTAL with `symbol_font`, BASS. Numbers `17b9`: the middle piece is the flat
    sign, ALTERATION_NUMBER, `symbol_font`.
  - `set_apart` true: `Ab7`, `Absus`, `Abmaj7`, `Abadd9`, `Ab69`, `Abdim`, `Ab2`, `Abaug`,
    `F#9`, `F#9sus4`. False on every piece: `Ab`, `Abm`, `Abm7`, `Abm7b5`, `Ab/C`, `F#7`,
    `F#sus4`, `F#11`, `F#13`, `F#m9`, `C/Bb`,
    numbers `b7maj7`, numbers `#49`.
  - A class for `_is_set_apart(accidental: str, following: Piece | None)`: `("#",
    Piece("4", Role.ALTERATION_NUMBER))` true; `("#", Piece("11", ...))` false; `("#",
    Piece("sus", Role.ALTERATION_WORD))` false; `("b", Piece("sus", ...))` true; `("b",
    Piece("m", Role.MINOR))` false; `("b", None)` false.

  `test_chords.py`, class for `piece_look`, with `LARGE_PRINT_CHORDS`: one case per role
  giving the sizes of Global Constraints; a `set_apart` root accidental gives `(16, True)`;
  a `symbol_font` ROOT_ACCIDENTAL gives `(14, False)`; a `symbol_font` BASS_ACCIDENTAL gives
  `(13, False)`; a `symbol_font` ALTERATION_NUMBER gives `(15, True)`. With `REGULAR_CHORDS`:
  a `set_apart` root accidental gives `(12, True)`; a word gives `(10, False)`.

  `test_compose_chordline.py`, class for `styled_runs` with `LARGE_PRINT_CHORDS`: every row
  of spec 2.5, as runs (all bold; the flat sign's run has `font` `SYMBOL_FONT`). Also
  `chord_runs("Abmaj7", Spelling("C", "C"), CHART_LARGE_PRINT)` gives the 2.5 row, and a
  sheet with `chord_style` None raises `ComposeError` naming the sheet.

  `test_check.py`, class for `allowed_formats`: a large print keyed chart allows bold 13,
  bold superscript 14, 15 and 16, and does not allow bold 11; a regular keyed chart's set is
  the same as before (bold 10 and bold superscript 12 in it).

  `test_compose_large_print.py` (the packet converter): no run of the result is bold 11 pt;
  a bold 10 pt `sus` after a chord comes out bold 15 superscript; a bold 12 superscript `7`
  comes out bold 15 superscript. Change the existing expectations that say 11 pt and 14 pt
  superscript to match (among them the size lists `[14, 11]` near line 129 and
  `[14, 11, 14, 11, 14]` near line 945).

  `test_profile.py` also hard-codes the profile's field list and a dict per profile (near
  lines 38, 65, 97 to 132 and 279): take `small_word_pt` out of each and put `chord_style`
  in.

  `test_profile_rules_document.py` (near lines 160 and 192) and
  `test_check_rules_document.py` (near line 133): read each test first. Replace the
  `small_word_pt` pins with pins of each `ChordStyle` field against the rules document's
  2.4 and 2.6 tables, and change the count of rows that are for large print only to the new
  count after Step 4's document edit.

- [x] **Step 3: Run them and see them fail.** All the test files of this task.

- [x] **Step 4: Implement.**

  `profile.py`: add `ChordStyle` (fields as in "Interfaces across tasks"; `formats` returns
  `(root_pt, False)`, `(minor_pt, False)`, `(bass_pt, False)`, `(word_pt,
  word_superscript)`, and `(x, True)` for `root_accidental_pt`, `set_apart_pt`, `number_pt`,
  `bass_accidental_pt`), the two constants with a docstring that names rules 2.4 and 2.6,
  and `chord_style: ChordStyle | None = None` on `SheetProfile`. Remove `small_word_pt` from
  the class and from every profile. `ChordStyle` must be defined above `SheetProfile`.

  `chords.py`: replace `PieceStyle` and `Piece`; rewrite `typeset`, `_note_pieces`, `_sign`;
  delete `_join`; add `_is_set_apart` and `piece_look`.

  ```python
  def typeset(chord: Chord) -> tuple[Piece, ...]:
      """Split ``chord`` into its parts, each named by its role (one piece per part)."""
      if chord.is_no_chord:
          return (Piece(chord.root, Role.NO_CHORD),)
      numbers = chord.is_numbers
      quality: list[Piece] = []
      for token in _QUALITY_TOKEN.findall(chord.quality):
          if token in _SMALL_WORDS:
              quality.append(Piece(token, Role.ALTERATION_WORD))
          elif token == "m":
              quality.append(Piece(token, Role.MINOR))
          elif token == "b" and numbers:
              quality.append(Piece(_FLAT_SIGN, Role.ALTERATION_NUMBER, symbol_font=True))
          else:
              quality.append(Piece(token, Role.ALTERATION_NUMBER))
      following = quality[0] if quality else None
      pieces = _note_pieces(chord.root, numbers, Role.ROOT, Role.ROOT_ACCIDENTAL, following)
      pieces.extend(quality)
      if chord.bass is not None:
          pieces.append(Piece("/", Role.SLASH))
          pieces.extend(_note_pieces(chord.bass, numbers, Role.BASS, Role.BASS_ACCIDENTAL, None))
      return tuple(pieces)


  def _note_pieces(
      note: str, numbers: bool, base: Role, sign: Role, following: Piece | None
  ) -> list[Piece]:
      """Return a root's or bass's pieces: the accidental before a number, after a letter."""
      if numbers:
          accidental, digit = note[:-1], note[-1]
          before: list[Piece] = []
          if accidental:
              flat = accidental == "b"
              before = [Piece(_FLAT_SIGN if flat else accidental, sign, symbol_font=flat)]
          return [*before, Piece(digit, base)]
      accidental = note[1:]
      after: list[Piece] = []
      if accidental:
          apart = sign is Role.ROOT_ACCIDENTAL and _is_set_apart(accidental, following)
          after = [Piece(accidental, sign, set_apart=apart)]
      return [Piece(note[0], base), *after]


  def _is_set_apart(accidental: str, following: Piece | None) -> bool:
      """Whether a letter root's accidental would be read with the alteration after it (2.4)."""
      if following is None:
          return False
      if accidental == "b":
          return following.role in (Role.ALTERATION_WORD, Role.ALTERATION_NUMBER)
      return following.role is Role.ALTERATION_NUMBER and following.text[:1] in ("4", "9")


  def piece_look(piece: Piece, style: ChordStyle) -> tuple[float, bool]:
      """Return the size in points of ``piece`` in ``style``, and whether it is superscript."""
      role = piece.role
      if role in (Role.ROOT, Role.SLASH, Role.NO_CHORD):
          return style.root_pt, False
      if role is Role.MINOR:
          return style.minor_pt, False
      if role is Role.BASS:
          return style.bass_pt, False
      if role is Role.ALTERATION_WORD:
          return style.word_pt, style.word_superscript
      if role is Role.ALTERATION_NUMBER:
          return style.number_pt, True
      if role is Role.ROOT_ACCIDENTAL:
          if piece.symbol_font:
              return style.root_pt, False
          return (style.set_apart_pt if piece.set_apart else style.root_accidental_pt), True
      if role is Role.BASS_ACCIDENTAL:
          if piece.symbol_font:
              return style.bass_pt, False
          return style.bass_accidental_pt, True
      assert_never(role)
  ```

  (`from typing import assert_never`; with it mypy proves every role is handled. If the
  `if` chain does not narrow `role` for mypy, write it as a `match role:` with one `case`
  per role or group.)

  Keep the docstrings' references to rules 2.4 item 0a, and drop the "Open point" paragraph
  about `dim` and `aug` (spec 2.1 settles it). `chords.py` gains
  `from songsheets.profile import ChordStyle`.

  `compose/chordline.py`:

  ```python
  def styled_runs(pieces: Sequence[Piece], style: ChordStyle) -> tuple[Run, ...]:
      """Return a chord's pieces as bold runs in ``style``, neighbors of one look joined."""
      runs: list[Run] = []
      for piece in pieces:
          size, superscript = piece_look(piece, style)
          font = SYMBOL_FONT if piece.symbol_font else "Arial"
          last = runs[-1] if runs else None
          if last is not None and (last.size, last.superscript, last.font) == (
              size, superscript, font
          ):
              runs[-1] = replace(last, text=last.text + piece.text)
          else:
              runs.append(Run(piece.text, size, bold=True, superscript=superscript, font=font))
      return tuple(runs)


  def chord_runs(name: str, spelling: Spelling, sheet: SheetProfile) -> tuple[Run, ...]:
      """Return a chord as runs in the sheet's chord style (rules 2.4)."""
      if sheet.chord_style is None:
          raise ComposeError(f"the {sheet.name} sheet has no chord style")
      return styled_runs(spelling.pieces(name), sheet.chord_style)
  ```

  `compose/large_print.py`: `_large_size` and `_large_runs` become the fallback mapping of
  spec 4.2. `_large_runs` handles the two chord cases before `_large_size`:

  ```python
  _REGULAR, _LARGE = REGULAR_CHORDS, LARGE_PRINT_CHORDS
  ...
      for run in runs:
          if run.bold and not run.italic and run.size == _REGULAR.word_pt:
              large.append(replace(run, size=_LARGE.word_pt, superscript=_LARGE.word_superscript))
          elif run.bold and not run.italic and run.superscript and run.size == _REGULAR.number_pt:
              large.append(replace(run, size=_LARGE.number_pt))
          elif run.bold and run.italic and run.size == PACKET.cue_pt:
              large.extend(cue_runs(run.text, size, superscript_ordinals=True))
          else:
              large.append(replace(run, size=_large_size(run.size)))
  ```

  `_large_size` loses its `bold` parameter and its small word branch (10 pt that is not a
  bold chord word is the authors line or a translation and keeps its size: keep that as
  `if size == PACKET.authors_pt: return size`). Fix its callers (`_with_runs`).

  `check.py`, `allowed_formats`: for a chart, in place of the `small_word_pt` lines,

  ```python
          style, cue_pt = sheet.chord_style, sheet.cue_pt
          if style is None or cue_pt is None:
              raise ValueError(f"the {sheet.name} profile has no chord style or cue size")
          formats |= {Format(size, bold=True, superscript=raised) for size, raised in style.formats()}
  ```

  keeping the bold italic, italic and cue formats as they are. `small_word_pt` and
  `PieceStyle` are used only in `check.py`, `chords.py`, `compose/chordline.py`,
  `compose/large_print.py`, `profile.py`, `test_profile.py`,
  `test_profile_rules_document.py` and `test_chords.py`; run
  `grep -rn "small_word\|PieceStyle" src tests scripts` at the end and see that nothing is
  left.

  `docs/song-sheet-formatting-rules.md`:
  - 2.4: add a large print column to the chord table with the sizes of Global Constraints;
    add the row `6-9 chord | 1` + `69` | `C` + `69` | the `69` is superscript; add `dim` and
    `aug` to the rows for the words; add to item 0: "In large print a superscript is one
    size above the character it belongs to (15 pt on a 14 pt chord, 14 pt on a 13 pt bass)";
    add a new item after 0a with the two set-apart cases of spec 2.4 and their examples.
  - 2.6: in the large print size table replace the 11 pt small word row with the chord rows.
  - Section 4: add rows, each marked large print only, for: chord's minor `m` and bass (bold
    13); superscript on a chord (bold 15 superscript); accidental set apart (bold 16
    superscript); bass accidental (bold 14 superscript); `sus`/`maj`/`add` in large print
    (bold 15 superscript).

- [x] **Step 5: Run the tests and see them pass,** Step 1's pin included (it must pass
  unchanged). Large print chords are now wider or narrower than before, so existing tests
  in `test_compose_large_print.py`, `test_compose_large_print_chart.py` and
  `test_command_build_large_print.py` that pin a width, a gap or a cut place for a line
  with `m`, a slash or a superscript may fail: work each expected value out again from the
  new sizes and keep the assertion as exact as it was; never loosen one. Then ruff format, ruff check, mypy, lint-imports. Also run
  `tests/unit/test_compose_samples.py tests/unit/test_compose_combined_chords.py` to see
  that regular output did not move.

- [x] **Step 6: Commit.** `feat(chords): give each chord part a role and each sheet a chord style`

> **As built (`591b1a6`):** diverged — the large print example `.docx` in `docs/examples/large-print` was rebuilt here, not in Task 8 (a test compares against it), and the cap of chords OnlyOffice draws over the allowance on the keyed large print sample went from 6 to 7 (worst 0.84 pt, inside the unchanged 0.85 pt bound); reason: both follow from the new chord widths; the cap change waits for the user to confirm.

---

### Task 3: The packet converter reads each chord whole

Spec section 4.2.

**Files:**

- Modify: `src/songsheets/compose/large_print.py` (`_marks`, `_fitted_note`)
- Test: `tests/unit/test_compose_large_print.py`

**Interfaces:**

- Consumes: `styled_runs`, `typeset`, `parse_letters`, `parse_numbers`, `LARGE_PRINT_CHORDS`.
- Produces: `_mark_runs(runs: Sequence[Run], where: str, notes: list[str]) -> list[Run]`,
  used by Task 3 only.

- [x] **Step 1: Write the failing tests** (`large_print_copy` on a small regular packet
  built with the file's existing helpers):
  - A chord line `Abmaj7` over a lyric: the chord's runs are spec 2.5's row.
  - `G/B`, `D/F#`, `Am7`, `F#9` on one chord line: each is its 2.5 row, and each still sits
    over its syllable within the allowance the existing placement tests use.
  - A numbers chord line `6m7  5/♭7`: the 2.5 rows, the flat sign in the symbol font.
  - A chord line `G | D x2`: the bar and `x2` are bold 14, and there is no note.
  - A repeat cue (`repeat to Chorus then`) over a chord-only line that holds the unreadable
    mark, made too wide for the two to join: the note about the unreadable chord appears
    once, not twice.
  - A chord line whose mark `G(hold)` does not read as a chord, over a lyric: its runs keep
    the fallback mapping, and the notes hold `<first two words of the lyric under it, or of
    the line>: a chord could not be read and kept its old sizes`. Look at how the other
    notes of this module name a line (`first_words(_text(line))`) and use the chord line's
    own first words.
  - A passage note built with `compose.chordline.note_line` from
    `Interlude: [G] | [Dsus4] lorem [Am7]` on the regular sheet (so its label is bold
    italic, each chord a bold run of its own, and the bar and words italic), which fits at
    14 pt: `Dsus4` and `Am7` are their 2.5 rows; the label and the bar are 14 pt.
  - A note with two chords that touch, `[G][D/F#]`: each is styled as its own chord.
  - The same note made too wide for 14 pt: every run is as in the regular file (12 pt, `sus`
    10 pt on the line), with the existing `note set at 12 pt` note.
  - A cue on a chord line (`1st time only`) is unchanged by this task.

- [x] **Step 2: Run them and see them fail.**

- [x] **Step 3: Implement.** `_marks` takes `notes` and a `where` (the line's first words)
  and calls `_mark_runs` for a mark that is not a cue, in place of `_large_runs`:

  ```python
  def _chord_of(text: str) -> Chord | None:
      """Return ``text`` read as a chord, letters first, then numbers; None when it is neither."""
      for parse in (parse_letters, parse_numbers):
          try:
              return parse(text)
          except ChordError:
              continue
      return None


  _NOT_A_CHORD = re.compile(r"\||[xX][0-9]+")
  """Marks a chord line may hold that are no chord: a bar and a repeat count."""


  def _mark_runs(runs: Sequence[Run], where: str, notes: list[str]) -> list[Run]:
      """Return one mark of a chord line at large print size: a chord in the chord style."""
      text = "".join(run.text for run in runs)
      chord = _chord_of(text)
      if chord is not None:
          return list(styled_runs(typeset(chord), LARGE_PRINT_CHORDS))
      if not _NOT_A_CHORD.fullmatch(text):
          notes.append(f"{where}: a chord could not be read and kept its old sizes")
      return _large_runs(runs)
  ```

  `_mark_runs` is for a mark that is not a cue only: `_marks` already holds that as the
  second item of each tuple in `found`; a cue keeps `_large_runs`. Every caller of `_marks`
  passes `notes`: the two calls in `_enlarged` pass the real list; `_joined_repeat` passes a
  scratch list and adds it to the real one only when it returns a line, because when it
  returns None `_enlarged` reads the same chord line again. Keep the width bookkeeping of
  `_marks` as it is: `at` is still computed from the regular file's widths and scaled.

  `_fitted_note`: build the large line by walking the note's runs. In a note each chord is
  a stretch of bold, not italic runs between italic words (`_note_built` in
  `chordline.py`), so each maximal such stretch goes through `_mark_runs` and every other
  run through `_large_runs`. Two chords that touch make one stretch that does not read as a
  chord: when a stretch does not read, try it run-group by run-group, starting a new group
  at each run that is at the root size and not superscript and begins with a capital
  letter or a digit, and style each group that reads; what still does not read keeps the
  fallback and the note. The 12 pt fallback below it is unchanged.

- [x] **Step 4: Run the tests and see them pass;** then the four checks.

- [x] **Step 5: Commit.** `feat(large-print): style each chord of a packet by its parts`

> **As built (`3830973`):** diverged — touching chords in a note are divided at characters (`_chord_groups`), since the regular file merges them into one run; the unreadable-mark tests use a non-breaking space between two chords, because a line holding `G(hold)` is no chord line; `_large_runs` is the plain size map again and the chord-word fallback is `_fallback_runs`, used only by `_mark_runs`; the example `.docx` was rebuilt again; `_marks` works out the line's first words itself (no `where` parameter); the could-not-be-read note is added once per line; `_fitted_note` gathers its notes apart and drops them when the note falls back to 12 pt; reason: what the regular file really holds, and a task review finding.

---

### Task 4: The defaults file and `church:`

Spec section 5.1.

**Files:**

- Create: `src/songsheets/service/defaults.py`
- Modify: `src/songsheets/service/hymnal.py`, `src/songsheets/service/description.py`,
  `src/songsheets/service/model.py`, `src/songsheets/commands/service.py`
- Test: create `tests/unit/test_service_defaults.py`; modify
  `tests/unit/test_service_hymnal.py`, `tests/unit/test_service_description.py`,
  `tests/unit/test_command_service_write.py`, `tests/unit/test_command_service_build.py`,
  `tests/unit/test_command_service_fit.py`,
  `tests/unit/test_hymnal_precedence_documented.py`

**Interfaces:**

- Produces: `service/defaults.py` as in "Interfaces across tasks";
  `hymnal.choose(*, flag: str | None, no_flag: bool, described: str | None, default: str |
  None, default_source: str) -> Choice`; `Service.church: str | None`; in
  `commands/service.py`, `plan_service` works out `church: str | None` (the description's,
  else the defaults') and holds it for Task 5.

- [x] **Step 1: Write the failing tests.**

  `test_service_defaults.py`:
  - `find`: the file in the folder; in a folder above; none; a relative folder still finds
    one above (move the existing `find_defaults` tests here).
  - `read`: `hymnal: TWC` and `church: Lorem Ipsum Church` give both; only one gives the
    other None; blank lines and `#` lines are ignored; a byte order mark is accepted.
  - `read` raises `DefaultsError` with the path and line number for: a line that is not
    `name: value`; an unknown name; `hymnal` twice; `church` twice; `church:` with no
    value; `hymnal:` with no value.

  `test_service_hymnal.py`: `choose` cases rewritten for the new parameters: flag wins;
  `--no-hymnal` wins; both flags raise; the description's value beats `default`; `default`
  is used when nothing else says, and `Choice.source` is `default_source`; nothing at all
  gives no hymnal. Remove the cases about reading the file.

  `test_service_description.py`: `church: Lorem Ipsum Church` sets `Service.church`; no
  line leaves it None; given twice is a fault naming both lines; `church:` with no value is
  a fault; the "not a kind of line" message lists `church:`.

  `test_command_service_*.py`: replace each `monkeypatch` of
  `songsheets.service.hymnal.find_defaults` with `songsheets.service.defaults.find`. Add to
  `test_command_service_build.py`: a defaults file with a fault stops a run that has
  `--hymnal TWC`, with the file's message; a defaults file's `church` reaches the plan; the
  description's `church` beats it.

- [x] **Step 2: Run them and see them fail.**

- [x] **Step 3: Implement.** Move `DEFAULTS_NAME`, `find_defaults` (as `find`) and the file
  reading into `service/defaults.py`; `read` returns `Defaults` and raises `DefaultsError`
  (`f"{path}, line {number}: ..."`) for each fault, an empty value included (`church has no
  value`). `hymnal.py` keeps `check_code`, `Choice`, `HymnalError`, `song_number`; `choose`
  no longer touches a file, and `__all__` loses `DEFAULTS_NAME`, `find_defaults` and
  `read_defaults`. `test_service_hymnal.py` imports the last two near line 14: take them
  out and move the `find_defaults` tests (the class near line 300) to
  `test_service_defaults.py`. Add `church` to `Service` as its last field, after
  `warnings`, with the default None. In `description.py` add `"church:"` to `_HEADERS` and to the
  message that lists the kinds; `_finish` puts the value on `Service.church`. In
  `commands/service.py`, `plan_service`: find and read the defaults once (turn
  `DefaultsError`, `OSError` and `UnicodeDecodeError` into the command's error the way
  `HymnalError` is turned today, near line 539). Import the module, not its functions
  (`from songsheets.service import defaults`), and call `defaults.find(...)` and
  `defaults.read(...)`: the tests replace `defaults.find` so that no test reads a real
  defaults file from above `tmp_path`, and a name imported with `from ... import find`
  would not be replaced. Then pass `default=defaults.hymnal,
  default_source=str(path)` to `choose`, and set `church = service.church or
  defaults.church`. Update the help text that names `service-defaults.txt` only if it says
  the file holds only a hymnal.

- [x] **Step 4: Run the tests and see them pass;** then the four checks.

- [x] **Step 5: Commit.** `feat(service): read the church name from the description or the defaults file`

> **As built (`d46520d`):** diverged — `plan_service` returns the church as `Plan.church` (the description's, else the defaults file's); an `OSError` from `defaults.find` becomes a command error naming the folder searched; the rendered service test also keeps to defaults files under `tmp_path`; reason: the brief left where to hold the name open, and task review findings.

---

### Task 5: The church name on the date line

Spec sections 5.2 and 5.3.

**Files:**

- Modify: `src/songsheets/profile.py` (`church_pt`), `src/songsheets/compose/combined.py`,
  `src/songsheets/compose/model.py` (`Outline.notes`), `src/songsheets/commands/service.py`,
  `docs/song-sheet-formatting-rules.md` (3A item 3, 2.6, section 4)
- Test: `tests/unit/test_compose_combined_chords.py`,
  `tests/unit/test_compose_combined_lyrics.py`, `tests/unit/test_compose_outline.py`,
  `tests/unit/test_profile.py`, `tests/unit/test_profile_rules_document.py`,
  `tests/unit/test_command_service_build.py`, `tests/unit/test_command_service_fit.py`

**Interfaces:**

- Consumes: `church` from Task 4.
- Produces: `date_line`, the `church` parameter of both outlines, `Outline.notes`,
  `SheetProfile.church_pt` (12 on `PACKET`, `PACKET_LARGE_PRINT`, `PACKET_LYRICS`).

- [x] **Step 1: Write the failing tests.**

  For `date_line(day, church, sheet)` with `day = date(2027, 1, 10)`:
  - No church, `PACKET`: one run `January 10, 2027` at 12, break 12, no notes: the same
    line as today.
  - `Lorem Ipsum Church`, `PACKET`: runs merged by `line_of` as `January 10, 2027  Lorem
    Ipsum Church` at 12 (one run, since both parts are 12 pt regular); no notes.
  - `Lorem Ipsum Church`, `PACKET_LARGE_PRINT`: `January 10, 2027` at 14, then two spaces and `Lorem Ipsum Church`
    in one run at 12; break 14; no notes.
  - A name long enough to overflow at 14 and 12 but not at 13 and 11 (build it by repeating
    the word `Lorem` and a space until `text_width` says so), large print: sizes 13 and 11, and the note `the
    date line is set at 13 pt and 11 pt to fit the column`.
  - The same for `PACKET`: sizes 11 and 11, note `... set at 11 pt and 11 pt ...`.
  - A name that does not fit at the floor, large print: sizes 10 and 8, and the note `the
    date line is wider than the column`.
  - A name with a character `check_text` refuses raises `ComposeError`.
  - A sheet with no `date_pt` or no `church_pt` (`CHART`) raises `ComposeError`.

  `chords_outline(day, parts, church="Lorem Ipsum Church")` and the same for
  `lyrics_outline`: the date block's line is `date_line`'s, and `Outline.notes` is its
  notes; with no church `notes` is `()`. `combined_chords` and `combined_lyrics` take
  `church` too and return the notes in their `Built`.

  `test_command_service_build.py`: a service with a church prints it in both planned
  files' first line; a date line note is printed with the file's name.

  `test_command_service_fit.py`: the spy that wraps the outline builders (near lines 93
  to 100) is `def wrapper(day, parts, *rest)`; make it `(day, parts, *rest, **named)` and
  pass `**named` on, so the `church` keyword reaches the builder.

  `test_profile.py` and `test_profile_rules_document.py`: `church_pt` is 12 on the three
  packet profiles and None elsewhere, and is pinned against the rules document's new row.

- [x] **Step 2: Run them and see them fail.**

- [x] **Step 3: Implement.** In `combined.py`, replacing `_date_paragraph`'s line building:

  ```python
  _NAME_FLOOR_PT = 8
  """The church name on the date line is never set smaller than this."""
  _DRAWN_MARGIN = 1_000
  """A measured line may be this many millipoints narrower than the same line drawn."""


  def date_line(day: date, church: str | None, sheet: SheetProfile) -> tuple[Line, tuple[str, ...]]:
      """Return a combined file's first line, the date and then the church, and its notes.

      Both sizes go down a point at a time until the line fits its column; the name stops at
      8 pt (rules 3A item 3).

      Raises:
          ComposeError: the sheet has no date or church size, or the name holds a character
              a Word file cannot hold.

      """
      if sheet.date_pt is None or sheet.church_pt is None:
          raise ComposeError(f"the {sheet.name} sheet has no date size")
      if church is None:
          return line_of([Run(long_date(day), sheet.date_pt)], sheet.date_pt), ()
      check_text(church, "the church's name")
      widest = sheet.column_width - _DRAWN_MARGIN
      down = 0.0
      while True:
          date_pt, name_pt = sheet.date_pt - down, sheet.church_pt - down
          runs = [Run(long_date(day), date_pt), Run("  " + church, name_pt)]
          fits = sum(run_width(run) for run in runs) <= widest
          if fits or name_pt <= _NAME_FLOOR_PT:
              break
          down += 1
      notes: tuple[str, ...] = ()
      if not fits:
          notes = ("the date line is wider than the column",)
      elif down:
          notes = (f"the date line is set at {date_pt:g} pt and {name_pt:g} pt to fit the column",)
      return line_of(runs, date_pt), notes
  ```

  `_date_paragraph` takes `church` and returns the paragraph and the notes. Both outlines
  take `church: str | None = None` as their last parameter and put the notes on the
  `Outline` (`notes: tuple[str, ...] = ()`, the last field of `Outline` in `model.py`).
  `combined_chords` and `combined_lyrics` pass `church` through and return
  `Built(outline.document(), outline.notes)`. `line_of` merges neighboring runs of one
  format (`compose/text.py`), so the regular file's line is one run when both sizes are
  equal. `plan_service` passes `church=church` by keyword.

  `commands/service.py`: pass `church` to both outlines; add each outline's notes, with
  the file's name in front as the other notes of that file have, to what `plan_service`
  reports (read how `found` notes from `fitted_document` are carried and put these beside
  them).

  Rules document: 3A item 3 becomes: "**First paragraph:** the date written out
  (`November 22, 2026`), regular 12 pt. When the church is known, two spaces and its name
  follow on the same line, in regular 12 pt. If the line is wider than the column, the
  date and the name are both set 1 pt smaller at a time until it fits, the name never
  below 8 pt. Then an empty line, then the first heading." Add the church name row (12 pt)
  to 2.6's large print table beside the date row, and to section 4.

- [x] **Step 4: Run the tests and see them pass;** also
  `tests/unit/test_compose_combined_chords.py tests/unit/test_compose_combined_lyrics.py
  tests/unit/test_compose_outline.py` in full, to see that a file with no church did not
  change; then the four checks.

- [x] **Step 5: Commit.** `feat(service): print the church name after the date`

> **As built (`5b327a6`):** diverged — the note for a date line still too wide at the floor is `the date line is wider than the column and is not cut` (the shared `TOO_WIDE` text), so the command prints it under "check the layout:"; an empty church name is treated as none; the tmp-only defaults fixture of the service tests lives once in `tests/service_defaults.py`; reason: task review findings.

---

### Task 6: The packet converter builds the date line again

Spec section 5.4.

**Files:**

- Modify: `src/songsheets/compose/large_print.py` (`large_print_outline`)
- Test: `tests/unit/test_compose_large_print.py`

**Interfaces:**

- Consumes: `date_line` from Task 5.

- [x] **Step 1: Write the failing tests** (`large_print_outline` on a regular packet whose
  first paragraph's first line is as given):
  - `January 10, 2027`: the date block's line is `date_line(date(2027, 1, 10), None,
    PACKET_LARGE_PRINT)`'s.
  - `January 10, 2027  Lorem Ipsum Church` (one 12 pt run): the date at 14, then two spaces
    and `Lorem Ipsum Church` in one run at 12.
  - The same with one space before the name: the same result, two spaces written.
  - The same set at 11 pt in the regular file with a long name: built from 14 and 12 and
    set smaller from there; the build's notes hold `date_line`'s note.
  - A first line `Lorem ipsum dolor` (no date): enlarged run by run, as today (12 to 14).
  - `February 30, 2027  Lorem` (no such day): enlarged run by run, as today.
  - The paragraph's other lines (the empty line after the date) are as today.

- [x] **Step 2: Run them and see them fail.**

- [x] **Step 3: Implement.**

  ```python
  _DATE_LINE = re.compile(
      r"(?P<month>January|February|March|April|May|June|July|August|September|October"
      r"|November|December) (?P<day>\d{1,2}), (?P<year>\d{4})(?: +(?P<name>\S.*))?"
  )


  def _date_line_again(line: Line) -> tuple[Line, tuple[str, ...]] | None:
      """Return a regular file's date line built again at large print size, or None."""
      found = _DATE_LINE.fullmatch(_text(line))
      if found is None:
          return None
      try:
          day = datetime.strptime(
              f"{found['month']} {found['day']} {found['year']}", "%B %d %Y"
          ).date()
      except ValueError:
          return None
      return date_line(day, found["name"], PACKET_LARGE_PRINT)
  ```

  In `large_print_outline`, for the first paragraph that has lines (`not blocks`): after
  `_enlarged`, if the paragraph's first line that is not blank gives a result from
  `_date_line_again` (call it on the regular line, before enlarging), put that line in the
  place of its enlarged one and extend `notes`. Only that one line is looked at; a date
  line is enlarged to exactly one line, so its index in the enlarged lines is its index in
  the regular ones. Add `from datetime import datetime`. `strptime`'s `%B` reads English month
  names in the C locale, which is what Python uses unless a program sets another; the
  regex has already limited the word to those twelve.

  `compose/large_print.py` imports `date_line` from `compose/combined.py`; `combined.py`
  does not import `large_print.py`, so there is no cycle.

- [x] **Step 4: Run the tests and see them pass;** then the four checks.

- [x] **Step 5: Commit.** `feat(large-print): build the date line again with the church name`

> **As built (`587bc0c`):** matches plan.

---

### Task 7: Comments in tool files

Spec section 6.

**Files:**

- Modify: `src/songsheets/service/description.py`, `src/songsheets/commands/large_print.py`,
  `README.md`
- Test: `tests/unit/test_service_description.py`, `tests/unit/test_command_large_print.py`

- [x] **Step 1: Write the failing tests.**
  - Description: a first line `# Lorem ipsum` is ignored; so is `# lorem` with three
    spaces before it and one between two `song` lines; line numbers in a later fault still count the
    comment lines; `song Lorem # Ipsum` is not a comment (the `#` is part of the name, as
    today).
  - Layout (`read_layout`): `{"comment": "lorem"}` gives an empty `Layout`; `{"comment":
    ["lorem", "ipsum"], "column_breaks": [...]}` reads the breaks; `{"comment": 3}`,
    `{"comment": ["lorem", 3]}` and `{"comment": {}}` raise `CommandError` `<file name>:
    comment must be text or a list of texts`.

- [x] **Step 2: Run them and see them fail.**

- [x] **Step 3: Implement.** In `parse_description`, after `line = raw.strip()` and the
  blank check: `if line.startswith("#"): continue`. Say so in the module docstring. In
  `read_layout`, add `"comment"` to the known names and check its value:

  ```python
  comment = loaded.get("comment", "")
  texts = comment if isinstance(comment, list) else [comment]
  if not all(isinstance(text, str) for text in texts):
      raise CommandError(f"{path.name}: comment must be text or a list of texts")
  ```

  README: in the sections on the service description, the defaults file and
  `large-print.json` (find them with `grep -n "service-defaults\|large-print.json\|service
  description" README.md`), say that each may open with a comment and give the wording to
  use. Defaults file:

  ```text
  # Defaults for every service planned in the folders under this one.
  # Written by hand; read by `sheets service` (song-sheets), which looks for the
  # nearest file of this name at or above a service folder.
  # A line in a service's own description overrides the same setting here.
  ```

  Service description:

  ```text
  # The order of one service: its date, readings, songs and keys.
  # Written when the service is planned; read by `sheets service` (song-sheets),
  # which builds the chords and lyrics files beside it, and by the bulletin command.
  ```

  Layout file, as its `"comment"`: `"Column breaks and spacing chosen by hand for this
  Sunday's large print file. Read by sheets large-print (song-sheets), which then skips its
  own column fitting."`

  Also document `church:` (description and defaults file) in the README where `hymnal:` is
  documented, and `69` where chord names are listed, if they are.

- [x] **Step 4: Run the tests and see them pass;** then the four checks.

- [x] **Step 5: Commit.** `feat(service): let a service description and a layout file hold a comment`

> **As built (`1556b15`):** matches plan.

---

### Task 8: Rendered checks, the example and the parent specs

Spec sections 8 (the rest), 9 (the last two bullets), 10 item 5, Amendments.

**Files:**

- Test: `tests/integration/test_command_build_rendered.py` (or the file beside it that
  holds the large print build's rendered tests; read the folder first),
  `tests/unit/test_command_build_large_print.py`
- Modify: `docs/examples/large-print/` (the two `.docx`, `before-and-after.png`,
  `README.md`), `docs/superpowers/specs/2026-11-21-song-sheet-tooling-design.md`,
  `docs/superpowers/specs/2026-12-26-build-large-print-design.md`

- [x] **Step 1: Write the tests.**
  - `test_command_build_large_print.py`: build a large print keyed chart from a Lorem Ipsum
    source whose chord lines hold every chord of spec 2.5's letter rows; `check` it (the
    way the file's existing tests run the checker on a built chart): no findings. Then add
    one bold 11 pt run to a copy of the document and check again: one finding that names
    `bold 11 pt`.
  - Integration, marked as the folder's other rendered tests are: build a regular packet
    of two Lorem Ipsum songs (one with `Abmaj7` and `G/B`) with a church name, make its
    large print copy with `sheets large-print` and no layout file, and assert: it renders;
    the fit step reports no overflow; the first line's runs are the date at 14 and the
    name at 12; the `Abmaj7` runs are spec 2.5's row; no run in the file is bold 11 pt.

- [x] **Step 2: Run them.** The first is expected to pass already (it proves Task 2); the
  integration test needs LibreOffice and may take minutes: run it in the background with
  `timeout 900`. If either fails, fix the code it shows wrong, in the module the earlier
  task changed, and say so in the commit message.

- [x] **Step 3: Rebuild the example.** Read `docs/examples/large-print/README.md` for how
  its files were made, and make them again the same way with the new code (the regular
  file only changes if it holds a `6-9`). Update the README's text where it describes
  chord sizes. Look at the new `before-and-after.png` (Read the image): the chords must be
  legible and sit over their syllables.

- [x] **Step 4: Amend the parent specs** as the spec's Amendments table says: in the
  tooling design's 4.4, add `church:` and the `#` comment line to the list of a
  description's lines, and change "`hymnal` is the only name known" for the defaults file
  to name both and say the file is read on every run; in the build-large-print design,
  where small chord words are given as 11 pt (from 10 pt), point to this spec's 2.2 and
  4.2. Mark each change `(Changed 2026-12-31, large print chord sizes design.)`.

- [x] **Step 5: Run the whole suite once,** in the background:
  `python3 "$HOME/.claude/hooks/run_lock.py" -- timeout 900 uv run pytest --no-testmon -n auto -q -m "not songs_folder"`;
  then the four checks.

- [x] **Step 6: Commit.** `test(build): check a large print chart and packet in the new sizes`

> **As built (`29ef63b`):** diverged — the rendered packet test is in `tests/integration/test_command_service_rendered.py`; the example `.docx` was already current, so only its picture and README were redone; `combined.DRAWN_MARGIN` is public; `_rebuild_date_line` looks at the first line only; one older line of the tooling design (a road map beside a table cell) was reworded because the song-words check matched it; reason: items carried from earlier task reviews, and a repository check.

---

### Task 9: The bulletin tool accepts the new lines

Spec section 10 item 2. **This task is in another repository, `C:\dev\bulletin-template`.**
It has no `CLAUDE.md` or README; its conventions are in `.pre-commit-config.yaml` (ruff,
ruff format, gitlint, markdownlint, mypy, lint-imports, gitleaks). Its tests run with
`uv run pytest` (its `pyproject.toml` sets `-n auto`); run them through the same
machine-wide lock as this plan's. The commit rules of Global Constraints apply there too.

**Files:**

- Modify: `C:\dev\bulletin-template\src\bulletin_template\weekly.py` (`_DATE_ONLY`, near
  line 221; its use near lines 330 to 333)
- Modify: `C:\dev\bulletin-template\src\bulletin_template\order.py`
  (`parse_service_description`, near lines 453 to 481)
- Test: `C:\dev\bulletin-template\tests\test_weekly_lyrics.py` (the cases near line 96)
  and that repository's tests of `parse_service_description`

- [x] **Step 1: Make a branch** in that repository from its `main`:
  `git switch -c feat/church-name-and-comments`. If its working tree is not clean, stop and
  report.

- [x] **Step 2: Write the failing tests.**
  - In the parametrized cases near `test_weekly_lyrics.py:96`, keep
    `("January 4, 2026 service", True)` (one space and text is still reported) and add
    `("January 4, 2026  Lorem Ipsum Church", False)`: the date paragraph with a church
    name is skipped without a "not printed from the combined lyrics file" note.
    `January 4, 2026` alone is still skipped (guard). A paragraph of two lines whose first
    is a date with a church name is still reported.
  - `parse_service_description`: a line `# lorem ipsum`, with and without leading spaces,
    is ignored (today it is refused as unreadable); a `church: Lorem Ipsum Church` line is
    accepted and changes nothing in the result (guard: the branch near line 477 already
    skips a header it does not use).

- [x] **Step 3: Run them and see them fail.**

- [x] **Step 4: Implement.** `_DATE_ONLY` accepts, after the date, two or more spaces and
  then text (`(?:\s{2,}\S.*)?` with no DOTALL, so it cannot run past one line); where it
  is applied to a paragraph's text with its lines joined, apply it only when the paragraph
  has one line. `parse_service_description` skips a line whose first character after
  leading spaces is `#`, before its other tests of the line.

- [x] **Step 5: Run that repository's tests,** `uv run ruff format .`,
  `uv run ruff check .`, `uv run mypy` and `uv run lint-imports`, and see them pass.

- [x] **Step 6: Commit** there: `feat(weekly): accept a church name on the date line and comment lines`.
  Do not push; the controller opens the pull request.

> **As built (`2f6b8f8`):** diverged — the commit is in `bulletin-template`; the work is on the branch `feat/church-name-and-comments` in a worktree under `C:\dev\bulletin-template.worktrees\`, not a branch switched to in the main checkout; lines with no visible text are left out before the one-line check, so a date line with a white-space-only line after it is still skipped; reason: the repository keeps its worktrees there, and a task review finding.

---

## Spec coverage

| Spec section | Task |
|---|---|
| 1 Scope | 2 (Step 1's pin proves regular charts are unchanged) |
| 2.1 to 2.5 | 2 |
| 3 | 1 |
| 4.1 | 2 |
| 4.2 | 2 (fallback mapping), 3 |
| 4.3 | 8 (the rendered packet fits) |
| 5.1 | 4 |
| 5.2, 5.3 | 5 |
| 5.4 | 6 |
| 6 | 7 (the church's own defaults file is made in the rollout, not by a task) |
| 7 | none: a planning rule, recorded outside the repository |
| 8 | 2, 5 |
| 9 | every task; 8 for the rendered checks |
| 10 | 8 (example), 9 (bulletin tool); items 1's `.cho` edits, 3, 4 and 6 touch the user's folders and are done by the controller after the tasks, not by a task |
| Amendments | 8 |

## Divergence index

<!-- generated by plan_map.py --write-index; do not edit -->

| Task | SHA | Divergence |
|---|---|---|
| 1 | `4b66556` | `importers.marks.note_text` also adds the `6-9 was written 69` note (it takes `notes` and `where`; `importers/chart.py` passes them); reason: task review finding, a note line rewrote the chord silently. |
| 2 | `591b1a6` | the large print example `.docx` in `docs/examples/large-print` was rebuilt here, not in Task 8 (a test compares against it), and the cap of chords OnlyOffice draws over the allowance on the keyed large print sample went from 6 to 7 (worst 0.84 pt, inside the unchanged 0.85 pt bound); reason: both follow from the new chord widths; the cap change waits for the user to confirm. |
| 3 | `3830973` | touching chords in a note are divided at characters (`_chord_groups`), since the regular file merges them into one run; the unreadable-mark tests use a non-breaking space between two chords, because a line holding `G(hold)` is no chord line; `_large_runs` is the plain size map again and the chord-word fallback is `_fallback_runs`, used only by `_mark_runs`; the example `.docx` was rebuilt again; `_marks` works out the line's first words itself (no `where` parameter); the could-not-be-read note is added once per line; `_fitted_note` gathers its notes apart and drops them when the note falls back to 12 pt; reason: what the regular file really holds, and a task review finding. |
| 4 | `d46520d` | `plan_service` returns the church as `Plan.church` (the description's, else the defaults file's); an `OSError` from `defaults.find` becomes a command error naming the folder searched; the rendered service test also keeps to defaults files under `tmp_path`; reason: the brief left where to hold the name open, and task review findings. |
| 5 | `5b327a6` | the note for a date line still too wide at the floor is `the date line is wider than the column and is not cut` (the shared `TOO_WIDE` text), so the command prints it under "check the layout:"; an empty church name is treated as none; the tmp-only defaults fixture of the service tests lives once in `tests/service_defaults.py`; reason: task review findings. |
| 8 | `29ef63b` | the rendered packet test is in `tests/integration/test_command_service_rendered.py`; the example `.docx` was already current, so only its picture and README were redone; `combined.DRAWN_MARGIN` is public; `_rebuild_date_line` looks at the first line only; one older line of the tooling design (a road map beside a table cell) was reworded because the song-words check matched it; reason: items carried from earlier task reviews, and a repository check. |
| 9 | `2f6b8f8` | the commit is in `bulletin-template`; the work is on the branch `feat/church-name-and-comments` in a worktree under `C:\dev\bulletin-template.worktrees\`, not a branch switched to in the main checkout; lines with no visible text are left out before the one-line check, so a date line with a white-space-only line after it is still skipped; reason: the repository keeps its worktrees there, and a task review finding. |

## Resume State

- Last completed task: Task 9: The bulletin tool accepts the new lines
- Commit SHA: ad434e2
- Checkboxes: 48/48 ticked
- Next task: none (plan complete)
- Known-failing tests / caveats: Task 9's commits are in the bulletin-template repository (branch feat/church-name-and-comments), not this one. The rollout steps that touch the user's folders (spec section 10: the two .cho files, the church's service-defaults.txt, rebuilding existing large print charts, the Welcome planning note) are not tasks and are still to do. The cap of chords OnlyOffice draws over the allowance on the keyed large print sample went from 6 to 7 and waits for the user to confirm.
