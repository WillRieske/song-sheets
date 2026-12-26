# Killed mutants hidden by a pardon

A pardon covers every mutant on its line, and a pardoned mutant is never run. Each row is a
mutant that a test kills, on a line pardoned for another mutant that could not be moved to a
line of its own. If the test named here is weakened, mutation testing will not notice.

| Module | Source line | Hidden mutant | Test that kills it |
|---|---|---|---|
| `songsheets.compose.sections` | `return False` after the missing-key and label test in `_rest_of_before` | `False` to `True` | `tests/unit/test_compose_sections.py::TestRestOf::test_a_section_is_the_rest_of_the_one_before_it_by_the_rule` [no key between them] |
| `songsheets.compose.sections` | `return False` after the kind and default-label test in `_rest_of_before` | `False` to `True` | `tests/unit/test_compose_sections.py::TestRestOf::test_a_section_is_the_rest_of_the_one_before_it_by_the_rule` [two verses with no label] |
| `songsheets.compose.sections` | `return False` after `if not all(word_lines(part) ...)` in `_rest_of_before` | `False` to `True` | `tests/unit/test_compose_sections.py::TestRestOf::test_a_section_is_the_rest_of_the_one_before_it_by_the_rule` [two sections of chords alone] |
| `songsheets.compose.sections` | `return False` after `if same_key:` in `_rest_of_before` | `False` to `True` | `tests/unit/test_compose_sections.py::TestRestOf::test_a_key_that_cannot_be_read_makes_no_rest_of` and `tests/unit/test_compose_sections.py::TestRestOf::test_a_section_is_the_rest_of_the_one_before_it_by_the_rule` [a key that is the key in force] |
| `songsheets.compose.roadmap` | `first[0][1] < where < first[-1][1]` in `doubled_note` | first `<` to `>` | `tests/unit/test_compose_roadmap.py::TestDoubledNote::test_a_skip_that_doubles_the_chorus_is_noted` and `::test_a_run_of_three_is_counted` |
| `songsheets.compose.roadmap` | `first[0][1] < where < first[-1][1]` in `doubled_note` | second `<` to `>` | `tests/unit/test_compose_roadmap.py::TestDoubledNote::test_a_skip_that_doubles_the_chorus_is_noted` and `::test_a_run_of_three_is_counted` |
| `songsheets.service.description` | `return True, 0` after the empty-value test in `_lyrics_file` | return value to `None` | `tests/unit/test_service_description.py::TestParseDescription::test_faulty_whole` [empty lyrics-file] |
| `songsheets.service.description` | `return True, 0` after the `_SKIP_LAST` match test in `_lyrics_file` | return value to `None` | `tests/unit/test_service_description.py::TestParseDescription::test_faulty_line` [lyrics-file: something else] |
| `songsheets.service.description` | `return True, 0` after the song-count range test in `_lyrics_file` | return value to `None` | `tests/unit/test_service_description.py::TestParseDescription::test_faulty_line` [skip more songs than there are] |
| `songsheets.chordpro` | `max((line for line in stands if line < end), default=0)` in `set_hymnal` | `<` to `>` | `tests/unit/test_chordpro_header.py::TestSetHymnal::test_a_new_line_goes_after_the_last_header_line` and `::test_a_new_line_goes_after_the_last_hymnal_line` |
| `songsheets.compose.large_print` | `return False` after the song-name test in `_Placer._is_at` | `False` to `True` | `tests/unit/test_compose_large_print.py::TestLargePrintCopy::test_breaks_find_the_right_song` |
| `songsheets.compose.large_print` | `return False` after the chords-or-words test in `_Placer._is_at` | `False` to `True` | `tests/unit/test_compose_large_print.py::TestLargePrintCopy::test_a_break_never_parts_chords_from_words` and `::test_a_mark_passes_over_words_to_its_label` |
