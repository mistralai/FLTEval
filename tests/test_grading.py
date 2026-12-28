import pytest

from flteval.harness.constants import END_TEST_OUTPUT, START_TEST_OUTPUT
from flteval.harness.grading import get_logs_eval
from flteval.harness.lean import LeanTestSpec


@pytest.mark.parametrize(
    ("start", "end", "found"),
    [
        (START_TEST_OUTPUT, END_TEST_OUTPUT, True),
        (START_TEST_OUTPUT, "", False),
        ("", END_TEST_OUTPUT, False),
        (END_TEST_OUTPUT, START_TEST_OUTPUT, False),
    ],
)
def test_logs_eval_requires_complete_output(tmp_path, start, end, found):
    spec = LeanTestSpec("example", "repo", "image", "", ["FLT.lean/t"], [], {})
    path = tmp_path / "test.log"
    path.write_text(f"""{start}
>>>>>AGENT LAKE BUILD EXIT CODE: 0
>>>>>TARGET LAKE BUILD EXIT CODE: 0
>>>>>START OF TARGET COMPARISON
------------------
Replaying ../target/.lake/build/lib/lean/./FLT.olean
------------------
Replaying ../agent/.lake/build/lib/lean/./FLT.olean
Finished with no errors.
>>>>>END OF TARGET COMPARISON
>>>>>START OF NEW AGENT FILE CHECK
>>>>>END OF NEW AGENT FILE CHECK
{end}
""")
    expected = {"FLT.lean/t": "PASSED"} if found else {}
    assert get_logs_eval(spec, path) == (expected, found)
