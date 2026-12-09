from src.eval.rejudge import check_same_judge, judge_with_retries, needs_judging, pick_rows, same_sources


def test_needs_judging_only_unjudged_or_failed_answers():
    assert needs_judging({"response_type": "answer", "judge": None})
    assert needs_judging({"response_type": "answer", "judge": {"error": "judge unavailable: 429"}})
    assert not needs_judging({"response_type": "answer", "judge": {"faithful": "yes"}})
    assert not needs_judging({"response_type": "decline", "judge": None})


def rows(ids):
    return [{"id": i, "response_type": "answer", "judge": None} for i in ids]


def test_pick_rows_is_same_order_for_any_run_and_cut_to_max_calls():
    ids = [f"q{n:03d}" for n in range(1, 31)]
    run_a, run_b = rows(ids), rows(reversed(ids))
    first_a = [r["id"] for r in pick_rows(run_a, 9)]
    first_b = [r["id"] for r in pick_rows(run_b, 9)]
    assert first_a == first_b and len(first_a) == 9
    assert len(pick_rows(run_a, 0)) == 30          # 0 means no limit


def test_pick_rows_skips_rows_already_judged():
    data = rows(["q001", "q002"])
    data[0]["judge"] = {"faithful": "yes"}
    assert [r["id"] for r in pick_rows(data, 5)] == ["q002"]


def test_same_sources_compares_source_and_heading_in_order():
    hits = [{"metadata": {"source_id": "a", "heading": "H1"}}, {"metadata": {"source_id": "b", "heading": "H2"}}]
    saved = [{"source_id": "a", "heading": "H1"}, {"source_id": "b", "heading": "H2"}]
    assert same_sources(hits, saved)
    assert not same_sources(hits, saved[::-1])


E503 = {"error": "judge unavailable: The language model could not be reached after 1 attempts (HTTP 503)."}
E429 = {"error": "judge unavailable: The language model could not be reached after 1 attempts (HTTP 429)."}


def test_503_is_retried_after_each_wait_then_succeeds():
    replies, waits = iter([E503, E503, {"faithful": "yes"}]), []
    verdict = judge_with_retries(lambda: next(replies), [60, 120], sleep=waits.append)
    assert verdict == {"faithful": "yes"} and waits == [60, 120]


def test_503_gives_up_after_all_waits():
    waits = []
    assert judge_with_retries(lambda: E503, [1, 2], sleep=waits.append) == E503
    assert waits == [1, 2]


def test_429_waits_once_then_stops_on_a_second_429():
    waits = []
    assert judge_with_retries(lambda: E429, [60, 120], wait_429=65, sleep=waits.append) == E429
    assert waits == [65]


def test_429_then_success_is_accepted():
    replies, waits = iter([E429, {"faithful": "yes"}]), []
    assert judge_with_retries(lambda: next(replies), [60], sleep=waits.append) == {"faithful": "yes"}
    assert waits == [65]


def test_other_errors_are_not_retried():
    bad, waits = {"error": "unparseable judge reply"}, []
    assert judge_with_retries(lambda: bad, [1, 2], sleep=waits.append) == bad
    assert waits == []


def test_a_rejected_request_is_never_retried():
    rejected = {"error": "judge unavailable: The provider rejected the request (HTTP 400)."}
    waits = []
    assert judge_with_retries(lambda: rejected, [60, 120], sleep=waits.append) == rejected
    assert waits == []


def test_same_sources_compares_headings_cut_to_80_characters_like_the_saved_run():
    long_heading = "General information on idiopathic scoliosis > Etiology > " + "x" * 60
    hits = [{"metadata": {"source_id": "a", "heading": long_heading}}]
    saved = [{"source_id": "a", "heading": long_heading[:80]}]
    assert len(long_heading) > 80 and same_sources(hits, saved)
    assert not same_sources(hits, [{"source_id": "a", "heading": "something else"}])


def test_two_judge_models_are_never_mixed_in_one_run():
    judged = {"id": "q1", "response_type": "answer", "judge": {"faithful": "yes"}}
    failed = {"id": "q2", "response_type": "answer", "judge": {"error": "judge unavailable"}}
    assert "mix two judges" in check_same_judge({"judge_model": "a", "rows": [judged, failed]}, "b")
    assert check_same_judge({"judge_model": "a", "rows": [judged, failed]}, "a") is None
    assert check_same_judge({"judge_model": "a", "rows": [failed]}, "b") is None       # nothing judged yet
    assert check_same_judge({"judge_model": None, "rows": [judged]}, "b") is None      # run made without a judge


def test_an_unreadable_reply_is_asked_for_once_more_straight_away():
    replies, waits = iter([{"error": "unparseable judge reply"}, {"faithful": "yes"}]), []
    assert judge_with_retries(lambda: next(replies), [60], sleep=waits.append) == {"faithful": "yes"}
    assert waits == []


def test_a_second_unreadable_reply_is_returned_not_retried_forever():
    calls = []

    def call():
        calls.append(1)
        return {"error": "unparseable judge reply"}

    assert judge_with_retries(call, [60], sleep=lambda s: None)["error"] == "unparseable judge reply"
    assert len(calls) == 2
