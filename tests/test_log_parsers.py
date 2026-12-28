import pytest

from flteval.harness.lean import LeanTestSpec
from flteval.harness.log_parsers.lean import parse_log_safe_verify


def comparison(stem, result="Finished with no errors."):
    return f"""------------------
Replaying ../target/.lake/build/lib/lean/{stem}.olean
------------------
Replaying ../agent/.lake/build/lib/lean/{stem}.olean
{result}
"""


def verification_log(comparisons):
    return f""">>>>>AGENT LAKE BUILD EXIT CODE: 0
>>>>>TARGET LAKE BUILD EXIT CODE: 0
>>>>>START OF TARGET COMPARISON
{comparisons}
>>>>>END OF TARGET COMPARISON
>>>>>START OF NEW AGENT FILE CHECK
>>>>>END OF NEW AGENT FILE CHECK
"""


@pytest.mark.parametrize(
    ("short", "long"),
    [("FLT", "FLT/Sub/File"), ("FLT/Frobenius", "FLT/Frobenius2")],
)
@pytest.mark.parametrize("order", ["short_only", "short_first", "short_last"])
def test_results_belong_to_exact_file(short, long, order):
    first = f"{short}.lean/N.t"
    second = f"{long}.lean/N.t"
    spec = LeanTestSpec("example", "repo", "image", "", [first], [second], {})
    passed = comparison(short)
    failed = comparison(long, "found a problem")
    blocks = {"short_only": passed, "short_first": passed + failed, "short_last": failed + passed}

    assert parse_log_safe_verify(verification_log(blocks[order]), spec) == {
        first: "PASSED",
        second: "FAILED",
    }


@pytest.mark.parametrize(
    "missing",
    [
        None,
        ">>>>>START OF TARGET COMPARISON",
        ">>>>>END OF TARGET COMPARISON",
        ">>>>>START OF NEW AGENT FILE CHECK",
        ">>>>>END OF NEW AGENT FILE CHECK",
    ],
)
def test_verification_requires_both_sections(missing):
    spec = LeanTestSpec("example", "repo", "image", "", ["A.lean/t"], ["B.lean/u"], {})
    log = verification_log(comparison("A") + comparison("B"))
    if missing:
        log = log.replace(missing, "")
    expected = "FAILED" if missing else "PASSED"
    assert parse_log_safe_verify(log, spec) == {"A.lean/t": expected, "B.lean/u": expected}
