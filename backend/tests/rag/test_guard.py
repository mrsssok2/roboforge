"""S5 guard: citations exist, one per sentence, every number / ID is in a source that sentence cites."""

import pytest

from roboforge.rag.guard import check, numbers_in, sentences

SRC = {
    1: "fall rate 0.625 (20/32), Held-out v3: **2 / 3 PASS**, fine-tuned **72.5 %**, 27,547 results, INC-0093, "
    "2026-11-29, success 88 % mean (84-91 %), threshold 12.0 m",
    2: "stop latency median 0.73 s",
}


@pytest.mark.parametrize(
    "answer",
    [
        "The fall rate was 0.625 [S1].",
        "The fall rate was 0.63 [S1].",  # rounded to the precision written in the answer
        "It passed 2 / 3 tries [S1].",
        "It passed 2/3 tries [S1].",
        "The fine-tuned model reached 72.5% [S1].",
        "There are 27547 results [S1].",
        "There are 27,547 results [S1].",
        "See INC-0093 from 2026-11-29 [S1].",
        "Mean 88 % with a range of 84-91 % [S1].",
        "The threshold is 12 m [S1].",
        "The fall rate was 0.625 [S1]. Stop latency had a median of 0.73 s [S2].",
        "Fall rate 0.625 and latency 0.73 s [S1][S2].",
    ],
)
def test_supported_answers_pass(answer):
    assert check(answer, SRC) == []


@pytest.mark.parametrize(
    "answer,needle",
    [
        ("The fall rate was 0.7 [S1].", "0.7"),
        ("The model reached 94 % [S1].", "94"),
        ("It is INC-0094 [S1].", "INC-0094"),
        ("Range 84-92 % [S1].", "92"),
        ("Stop latency median 0.73 s [S1].", "0.73"),  # number is in S2, sentence cites S1
        ("The fall rate was 0.625.", "no citation"),
        ("The fall rate was 0.625 [S9].", "S9"),
        ("It passed 3 / 3 [S1].", "3/3"),
        ("It used mAP95 [S1].", "mAP95"),
    ],
)
def test_violations_are_reported(answer, needle):
    v = check(answer, SRC)
    assert v and any(needle in x for x in v), v


def test_sentences_do_not_split_decimals_or_ids():
    assert sentences("Value 0.916 [S1]. It was det_v1_s.v2 [S1]! Done [S2]?") == [
        "Value 0.916 [S1].",
        "It was det_v1_s.v2 [S1]!",
        "Done [S2]?",
    ]


def test_numbers_in_reads_ids_dates_ranges_fractions():
    got = numbers_in("INC-0093 on 2026-11-29: 3 / 3 and 84-91 % of 27,547; det_v1_s; v3; [S1]")
    assert {"INC-0093", "2026-11-29", "3/3", "84", "91", "27547", "det_v1_s", "v3"} <= set(got)
    assert "1" not in got  # citation markers are not numbers


def test_project_names_are_not_numbers():
    import re

    assert check("Gurdy 4.0 passed 2 / 3 [S1].", SRC) != []
    assert check("Gurdy 4.0 passed 2 / 3 [S1].", SRC, ignore=[re.compile(r"\bgurdy\s*4(?:\.0)?\b", re.I)]) == []


def test_violation_says_where_the_number_is():
    v = check("Stop latency median 0.73 s [S1].", SRC)
    assert any("it is in S2" in x for x in v), v
    v = check("It reached 94 % [S1].", SRC)
    assert any("in none of the sources" in x for x in v), v


def test_identifiers_and_named_numbers_from_the_question_are_not_checked():
    from roboforge.rag.guard import question_patterns

    qp = question_patterns("What was the median stop latency in the lab4 v3 runs of Phase 4, run 7?")
    assert check("In lab4 v3 the median stop latency was 0.73 s [S2].", SRC, ignore=qp) == []
    assert check("In Phase 4 the fall rate was 0.625 [S1].", SRC, ignore=qp) == []
    assert check("Run 7 had a fall rate of 0.625 [S1].", SRC, ignore=qp) == []
    # an identifier the question did NOT name is still checked
    assert check("In lab5 the latency was 0.73 s [S2].", SRC, ignore=qp)


def test_plain_numbers_from_the_question_stay_strictly_checked():
    from roboforge.rag.guard import question_patterns

    qp = question_patterns("Did the fine-tuned model reach 94 % or 7 of 8?")
    assert check("It reached 94 % [S1].", SRC, ignore=qp)
    assert check("It passed 7 of 8 [S1].", SRC, ignore=qp)


@pytest.mark.parametrize(
    "answer",
    [
        "The fine-tuned rate was 73 % [S1].",  # 72.5 rounds half-up to 73: not a value the source states
        "The stop latency was 1 s [S2].",  # 0.73 rounds to 1: a coincidence, not a quote
        "The fall rate was 1 [S1].",  # 0.625 rounds to 1
    ],
)
def test_integer_answers_need_an_equal_source_value(answer):
    """RF-INC-0017: an integer in the answer passed when ANY cited number rounded to it ("8" <- "8.2"). Rounding is
    only accepted to a precision of at least one decimal; an integer must equal a source value (12 <- 12.0 is equal)."""
    assert check(answer, SRC)


def test_integer_equal_to_a_decimal_source_value_still_passes():
    assert check("The threshold was 12 m [S1].", SRC) == []
    assert check("The fall rate was 0.63 [S1].", SRC) == []
    assert check("The fall rate was 0.6 [S1].", SRC) == []
