from src.eval.retry_failed import is_model_error, replace_rows, retry_row

BAD = {"id": "q1", "problems": ["model unavailable: The language model could not be reached (HTTP 503)."]}
GOOD = {"id": "q1", "problems": [], "response_type": "answer"}


def test_is_model_error_only_for_model_unavailable_problems():
    assert is_model_error(BAD)
    assert not is_model_error(GOOD)
    assert not is_model_error({"id": "q2", "problems": ["unknown citation [9]"]})
    assert not is_model_error({"id": "q3", "problems": None})


def test_retry_row_waits_then_returns_the_good_row():
    replies, waits = iter([BAD, BAD, GOOD]), []
    assert retry_row(lambda: next(replies), [30, 60, 120], sleep=waits.append) == GOOD
    assert waits == [30, 60]


def test_retry_row_gives_up_after_all_waits():
    waits = []
    assert retry_row(lambda: BAD, [1, 2], sleep=waits.append) == BAD
    assert waits == [1, 2]


def test_replace_rows_keeps_order_and_untouched_rows():
    rows = [{"id": "a", "x": 1}, {"id": "b", "x": 2}, {"id": "c", "x": 3}]
    out = replace_rows(rows, [{"id": "b", "x": 20}])
    assert [r["x"] for r in out] == [1, 20, 3]
