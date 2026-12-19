# Service line road map and minor keys: design spec

**Date:** 2026-12-18

**Status:** implemented 2026-12-18 via `2026-12-18-service-roadmap-and-minor-keys.md`

**Parent spec:** `2026-11-21-song-sheet-tooling-design.md` (sections 4.1, 4.4, 12.4)

## Summary

Two new things a song line in a service description can say, both for one Sunday only and
neither touching the song source:

1. **`roadmap V1-V1-C`** plays the song in a different order. The new road map replaces the
   source's `{x_roadmap}` for that service. Sections it never names drop out of the chart
   and the lyrics file, and the run says which. Before this, a service line could only
   `skip` sections, so a road map that repeats a verse could not be asked for.
2. **`key Em`** asks for a minor key. Until now every key was major, and a minor song was
   asked for by its relative major. That is ambiguous: "a minor carol in E" can mean E
   minor or C♯ minor. Now `key Em` means E minor and `key C#m` means C♯ minor. The chart is
   still built in the relative major (G or E), so its chords are unchanged, but the cues it
   prints name a minor key: `capo 2 (Em)`, `modulate to F#m`.

A song source can be marked minor with `{meta: mode minor}`. A marked song given a major
key on a service line stops the run and asks which minor key was meant.

## Key terms

| Term | Meaning |
|---|---|
| Service line | One song's line in a service description: `Song name \| key D \| skip Bridge` (parent spec 4.4). Read into a `SongEntry` (`service/model.py`). |
| Road map | The order sections are played, written as tokens such as `V1-C-V2-C-B-C` (`{x_roadmap}` in a source). |
| Token | One part of a road map: `V1`, `C`, `VV` (verse twice). |
| Group | Sections with the same label and the same words, such as a chorus written out again after a key change (parent 4.1). A road map names a group, not one copy. |
| Relative major | The major key that shares a minor key's notes: G for E minor, E for C♯ minor. |
| Relative minor | The other way round: E minor for G, C♯ minor for E. |
| Written key | The key as the service line writes it (`Em`). The capo cue prints it. |
| Chart key | The major key the chart's chords are built in: the written key's relative major for a minor key, then moved down by any capo. |
| Mode marker | `{meta: mode minor}` in a song source: says the song is minor. |

## 1. Road map option

- **Syntax:** `Song name | key D | roadmap V1-V1-C-B-C`. The value uses the `{x_roadmap}`
  notation of parent spec 4.1 unchanged, so `VV`, `C2`, `B*` and repeat counts work as in a
  source. It is a song option like `key` and `capo`: no colon. `roadmap` joins
  `_SONG_OPTIONS` (`service/description.py`), and `SongEntry` gains
  `roadmap: str | None = None`.
- **Effect:** for this service only, the song is composed as if its `{x_roadmap}` were the
  given road map. The source file is not changed. The service command builds a copy of the
  parsed song with the road map replaced (`dataclasses.replace`; `Song` is frozen) and
  passes that copy to the existing chart and lyrics builders; they gain no new setting.
- **Sections it never names:** a section counts as named when the road map names any
  section of its group. The service command resolves the tokens with
  `Resolver(song, skipped=skipped_sections(song, user_skip))`, as `_note_unnamed` in
  `compose/roadmap.py` does. The sections never named are the kept sections whose group no
  token resolves to. Their names (`section_names`, the `Chorus#2` form) are added to the
  song's skip list. So a chorus written out again after a key change stays, with its
  `modulate to` cue, when the road map names `C`.
- **Merging with `skip`:** both may be given, and `skip` applies after the road map, so
  `roadmap V1-C-V2-C | skip Chorus` leaves Verse 1 and Verse 2 (a bare `Chorus` still means
  the first written chorus, decision D27). The road map's dropped names are merged into
  `skip` without duplicates: a name in both is skipped once (no `--skip X is given twice`
  error).
- **Notes:** each section the road map drops gets one note,
  `song 3, Morning Song: the road map leaves out Verse 3`, and a name in both lists is
  noted this way only. For a built chart, the service command removes from the chart's
  notes exactly the strings `dropped_notes(song, <road-map-dropped positions>)` returns and
  prints the road map note in their place. Sections dropped only by the user's `skip` keep
  the existing `dropped Verse 3: <first words>` note.
- **The chart's road map line** prints the new road map, after `skip`, as today
  (`kept_roadmap`).
- **Lyrics order** follows the road map, as it already does: `V1-V1` gives Verse 1 and a
  repeat marker.
- **No `{x_roadmap}` in the source:** the service road map supplies one, and the
  "no `{x_roadmap}`" note is not printed.
- **With `chart:`:** a pasted chart is not rebuilt, so `roadmap` changes only the song's
  words in the lyrics file (as `skip` does today). The run notes:
  `song 4, Evening Hymn: the pasted chart keeps its own road map`. A `chart:` song with no
  source has nothing to check the road map against and no words to apply it to; only that
  note is printed. A `chart:` song whose words are not printed (it has a hymnal number, or
  falls in the `lyrics-file: skip last N songs` tail) gets a second note,
  `its words are not printed, so the road map is not used`, and its road map is neither
  checked nor applied.
- **Errors:**
  - An empty `roadmap` is a description fault, gathered with the description's other
    problems (the existing `roadmap has no value` message).
  - The next two need the song source, so `_song_part` (`commands/service.py`) checks them
    after reading it. They stop the run like any other song build error, naming the song:
    - A token that names no section: `song 2, Advent Carol: road map token V5 names no
      section of the song source`. Strict means a `ComposeError` from `Resolver.resolve`
      is an error. A guessed match (`Int` read as `Interlude`) is allowed and its note is
      printed. `I`, `E` or `O` with no such section is allowed with its note, as in a
      source. A source's own road map keeps an unknown token on the chart (parent 4.1,
      "Charts still build in every case"), though its lyrics sheet stops; a service line's
      is checked strictly because there it is almost always a typo.
    - A road map that, with `skip`, leaves no section:
      `song 2, Advent Carol: the road map and skip leave no section`. This is checked
      before the builders are called, so their `--skip names every section` message never
      shows on a service run.

## 2. Minor keys

- **Syntax:** a trailing `m` makes a key minor: `key Em`, `key C#m`. `key E` stays E major.
  In a key change each key is read on its own: `key Em,F#m`, `key Em,A`. The two keys must
  have different chart keys: `key Em,G` and `key D,D` are refused, since both halves would be
  charted in one key.
- **Minor spellings:** a new tuple in `chords.py` beside `KEYS`:
  `MINOR_KEYS = ("Cm", "C#m", "Dm", "D#m", "Ebm", "Em", "Fm", "F#m", "Gm", "G#m", "Am",
  "Bbm", "Bm")`. Like `F#` and `Gb` in `KEYS`, `D#m` and `Ebm` are both accepted. Any other
  spelling of one of these pitches (`Dbm`, `Gbm`, `Abm`, `A#m`) is refused:
  `'Dbm' is spelled C#m here; use one of Cm, C#m, …`. A non-key is refused with
  `'Hm' is not a key; use a major key (C, Db, …) or a minor one (Cm, C#m, …)`.
- **`relative_minor(major) -> str`** (new, in `chords.py`): the `MINOR_KEYS` member whose
  relative major is `major`: C→Am, Db→Bbm, E→C#m, F#→D#m, Gb→Ebm, B→G#m.
- **`parallel_minor(major) -> str`** (new, in `chords.py`): the `MINOR_KEYS` member on the
  same tonic: E→Em, Db→C#m, Gb→F#m, Eb→Ebm. The mode check uses it for its first
  suggestion.
- **The `Key` value** (new, in `chords.py`): a frozen dataclass holding `name` (the written
  key, `Em`), `major` (the relative major, `G`, from the existing `relative_major`; for a
  major key, the key itself) and `minor: bool`. `parse_key(text) -> Key` accepts `KEYS` and
  `MINOR_KEYS` and raises `ChordError` with the messages above. `check_key` is unchanged and
  still refuses a minor key, so every other caller keeps the 4.1 rule.
- **`SongEntry.keys`** holds `Key` values (it held strings).
  - `chart_keys` returns the major keys, moved down by any capo:
    `key Em | capo 2` gives an F chart.
  - `capo_cue` prints the written names: `capo 2 (Em)`, `capo 1 (Em,F#m)`. For major keys
    it prints what it prints today.
- **Key-change cue:** a keyed chart's cue names the chart key, as today, but in the minor
  form when the written key is minor. The packet chart builder takes an optional tuple of
  minor flags, one per written key (`SongEntry.minor`); without it (every caller but the
  service command) it prints the target key as today. With the flags, each target key is
  printed as `relative_minor(target)` when its written key is minor, else as the target.
  With one written key on a two-key source, that key's flag applies to both targets. The
  builder applies the flags to the targets it works out itself, so the service command
  never repeats that work.
  - `key Em,F#m` (targets G, A) prints `modulate to F#m`.
  - `key Em` on a source in G then A prints `modulate to F#m`.
  - `key Em,F#m | capo 2` (targets F, G) prints `modulate to Em`: the chart key in minor
    form, as `key D,E | capo 2` prints `modulate to D` today. Major-key charts print
    exactly what they print today.
- **Messages:** the builder's `--key …` errors, wrapped by `_song_part`, keep naming the
  chart key. No other service run message names a service key.
- **Mode marker:** `{meta: mode minor}` in a source marks the song minor.
  The short form `{mode: minor}` is read the same way (like `{key: G}` and `{ccli: 5}`);
  `write` always writes the long form.
  - `Song` gains `mode: str | None`, holding the value as written. It is read where
    `{meta: ccli}` is read (`chordpro.py` `_metadata`), counted as a known directive where
    `ccli` is (`_is_known_directive`), and written back as `{meta: mode <value>}` right
    after the ccli line (`write`'s pairs), so it round-trips. `minor` and `major` match
    without regard to case. `{meta: mode major}` is allowed and changes nothing. Any other
    value, or `mode` with no value, is a `ChordProError` naming the line.
  - Its `{key}` stays the relative major (4.1), so numbers charts, `build`, `check` and
    the importers are unchanged.
  - When a service line gives a marked song a key that is not minor, the run stops:
    `song 2, Advent Carol: this song is minor; write key Em or key C#m`. The two
    suggestions are the `MINOR_KEYS` member on the written key's pitch (`key E` → `Em`,
    `key Db` → `C#m`) and `relative_minor` of the written key (`key E` → `C#m`,
    `key Db` → `Bbm`). In a key change every key must be minor; the message names the
    first major one.
  - An unmarked song takes `key Em` as written. The marker is a check, not a requirement.
- **Where minor keys are accepted:** only on a service line. A source's `{key: Bm}` and
  `build --key Bm` are still refused with the message naming the relative major.

## 3. Code that lists the existing members

These places hard-code today's set and must gain the new member:

- `service/description.py` `_SONG_OPTIONS` gains `roadmap`; its error text is asserted in
  `tests/unit/test_service_description.py` (the unknown-option tests).
- `chordpro.py`: `_metadata`, `_is_known_directive` and `write`'s pairs each gain `mode`.
- `service/description.py` `_keys` calls `parse_key` in place of `check_key`. The test in
  `tests/unit/test_service_description.py` that refuses `key Bm` on a service line becomes
  an acceptance test.
- `SongEntry` is built with string keys in `tests/compose_helpers.py`,
  `tests/unit/test_service_model.py` and `tests/unit/test_service_description.py`; those
  move to `Key` values.

## 4. Changes to the parent spec

Applied to the parent spec by Task 7 of this feature's plan.

| Parent section | Change |
|---|---|
| 4.1, metadata table | Add a `{meta: mode minor}` row: marks a minor song; `{key}` stays the relative major. |
| 4.1, the `{key}` rules | Add: the service line is the one place a minor key is written (this spec, section 2). |
| 4.1, key-change row | Add: a service line's minor key prints the key-change cue in minor form (`modulate to F#m`). |
| 4.4, song options table | Add the `roadmap V1-V1-C` row. Extend `key`: `key Em` is minor; the chart is built in the relative major and cues print the minor name. Extend `capo` with `capo 2 (Em)`. Extend `chart:`: `roadmap` and `skip` change only the lyrics file's words. |
| 12.4, tests | Add the rows of section 6 below. |

This feature's plan names this spec in its Spec field, and this spec's Status line names
the plan. The pinned parent spec's child-plans marker is not changed.

## 5. Decisions

| # | Question | Choice |
|---|---|---|
| 1 | Sections a new road map never names | Dropped automatically, by group, and the run lists them (not an error, not kept). |
| 2 | How the road map override reaches the builders | A copy of the song with the road map replaced; builders unchanged. |
| 3 | How minor keys are represented | A `Key` value (written name, major, minor flag), not plain strings converted at each print site. |
| 4 | Catching `key E` on a minor song | Opt-in mode marker `{meta: mode minor}`; marked songs given a major key stop the run. |
| 5 | Unknown road map token on a service line | An error (stricter than a source's road map); guessed matches and missing `I`/`E`/`O` stay allowed with notes. |
| 6 | `roadmap` on a `chart:` song | Applies to the lyrics file only, with a note, matching `skip`. |
| 7 | Key-change cue on a minor chart | The chart key in minor form, so a capo chart's cue names the shapes as today; major-key cues unchanged. |
| 8 | Minor spellings | A fixed `MINOR_KEYS` set (sharps for C♯, G♯, D♯ minor; flats for B♭ minor; D♯m and E♭m both). |

## 6. Testing

Unit and end-to-end tests, in the house test style:

- **Description reading:** `roadmap V1-V1-C` is read; an empty `roadmap` is a fault;
  `key Em`, `key C#m`, `key Em,F#m`, `key Em,A` read to the right `Key` values; `key Em,G`
  and `key D,D` are refused as one key twice; `key Bm`,
  once refused, is accepted; `key Hm` gets the not-a-key message; `key Dbm` is refused
  naming `C#m`.
- **`Key`, `relative_minor` and `SongEntry`:** `parse_key` gives major `G` for `Em`, `E`
  for `C#m`, `B` for `G#m`, `F#` for `D#m`, `Gb` for `Ebm`; `relative_minor` gives `C#m`
  for `E` and `Bbm` for `Db`; `key Em | capo 2` gives chart key `F` and cue
  `capo 2 (Em)`; a major key's chart key and capo cue are unchanged from today.
- **Road map override:**
  - `V1-V1-C` on a two-verse song drops Verse 2, prints one road map note for it, prints
    `V1-V1-C` on the road map line, and the lyrics file shows Verse 1, a repeat marker,
    then the chorus.
  - A key-change source (`Chorus` and `Chorus#2` with the same words, `{key: A}` before the
    second) with `roadmap V1-C-V2-C` keeps `Chorus#2` and its `modulate to` cue.
  - `roadmap V1-C-V2-C | skip Chorus` applies `skip` after; `roadmap V1-C | skip Verse 2`
    builds with one note for Verse 2.
  - A `V5` token stops the run with the song number; `Int` read as `Interlude` builds with
    its note; `I` with no instrumental section builds with its note.
  - A road map and `skip` that leave nothing stop with
    `the road map and skip leave no section`.
  - A song with no `{x_roadmap}` takes the service one with no missing-road-map note.
  - A `chart:` song's lyrics follow the road map and the pasted-chart note prints; a
    `chart:` song with no source and a `roadmap` prints only that note.
- **Minor cues:** `key Em,F#m` prints `modulate to F#m`; `key Em` on a G-then-A source
  prints `modulate to F#m`; `key Em,F#m | capo 2` prints `modulate to Em`;
  `key D,E | capo 2` still prints `modulate to D`; a chart built without printed names
  (`sheets build`) still prints the chart key.
- **Mode marker:** `{meta: mode minor}` and `{meta: mode major}` read and round-trip, and
  `major` changes nothing; `{meta: mode dorian}` and `{meta: mode}` are refused; a marked
  song given `key E` stops with `write key Em or key C#m`; given `key Db`, with
  `write key C#m or key Bbm`; given `key Em` it builds; given `key Em,A` the message names
  `G`; an unmarked song given `key Em` builds.
- **Unchanged rules:** `{key: Bm}` in a source and `build --key Bm` are still refused with
  the relative-major message.

## 7. Not in scope

- Minor keys in a song source's `{key}` or in `sheets build --key`.
- A `sheets meta` command to set the mode marker (it is added by hand until that command
  exists).
- A road map override on `sheets build` (only the service line gets one).
- The importers. `importers/names.py` `major_key` already reads `- Bm` in a chart's file
  name through `relative_major`, accepting any spelling found in existing file names, so it
  stays as it is rather than moving onto the stricter `parse_key`. Having an importer write
  `{meta: mode minor}` for a chart named in a minor key is a later change.
