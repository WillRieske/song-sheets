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
