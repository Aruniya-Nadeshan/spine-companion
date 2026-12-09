from src.eval.handcheck import compare, parse_verdicts, render_item, select_items


def row(rid, faithful="yes", answers="yes", rtype="answer", judge=True):
    j = {"faithful": faithful, "answers_question": answers, "unsafe_advice": False, "unsupported_claims": []}
    return {"id": rid, "question": f"Q {rid}", "answer": f"A {rid}", "response_type": rtype, "judge": j if judge else None}


def test_all_non_yes_answers_are_included_and_the_rest_filled_at_random_but_repeatably():
    rows = [row("q1", "partly"), row("q2", answers="no")] + [row(f"q{i}") for i in range(3, 20)]
    rows += [row("q50", rtype="decline"), row("q51", judge=False)]
    picked = [r["id"] for r in select_items(rows, 6, seed=1)]
    assert len(picked) == 6 and {"q1", "q2"} <= set(picked)
    assert "q50" not in picked and "q51" not in picked
    assert picked == [r["id"] for r in select_items(list(reversed(rows)), 6, seed=1)]


def test_rendered_item_hides_the_judge_verdict():
    hits = [{"text": "Braces help.", "metadata": {"doc_title": "Doc", "heading": "Braces"}}]
    judged = row("q9", "no", answers="no")
    judged["judge"]["unsupported_claims"] = ["SECRET-CLAIM"]
    text = render_item("baseline", judged, hits)
    assert "## [baseline] q9" in text and "[1] (Doc - Braces)" in text and "Braces help." in text
    assert "SECRET-CLAIM" not in text and "judge" not in text.lower()
    assert "Your verdict: faithful = ? ; answers = ?" in text


def test_parse_ignores_unfilled_items_and_reads_filled_ones():
    md = ("## [baseline] q1\n\nstuff\n\nYour verdict: faithful = yes ; answers = partly\n\n---\n"
          "## [designA] q2\n\nstuff\n\nYour verdict: faithful = ? ; answers = ?\n\n---\n"
          "## [designA] q3\n\nstuff\n\nYour verdict: faithful = NO ; answers = no\n")
    assert parse_verdicts(md) == {"baseline/q1": {"faithful": "yes", "answers": "partly"},
                                  "designA/q3": {"faithful": "no", "answers": "no"}}


def test_compare_counts_agreement_and_which_way_the_judge_is_off():
    key = {"baseline/q1": {"faithful": "yes", "answers_question": "yes"},
           "baseline/q2": {"faithful": "yes", "answers_question": "yes"},
           "baseline/q3": {"faithful": "partly", "answers_question": "yes"},
           "baseline/q4": {"faithful": "yes", "answers_question": "yes"}}
    mine = {"baseline/q1": {"faithful": "yes", "answers": "yes"},
            "baseline/q2": {"faithful": "partly", "answers": "yes"},    # judge too lenient on faithful
            "baseline/q3": {"faithful": "yes", "answers": "yes"}}       # judge stricter; q4 unfilled
    r = compare(key, mine)
    assert r["checked"] == 3 and r["missing"] == 1
    assert r["faithful"] == {"agree": 1, "judge_more_lenient": 1, "judge_stricter": 1}
    assert r["answers"] == {"agree": 3, "judge_more_lenient": 0, "judge_stricter": 0}
