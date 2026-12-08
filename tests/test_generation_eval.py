import csv
import json

from src.eval.gen_compare import check_comparable, compare_gen_rows, load_gen_run
from src.eval.generation_eval import (build_judge_prompt, expected_types, format_generation_report, judge_answer,
                                      run_generation, strict_pass, summarise_generation, write_review_sheet)
from src.rag.generate import Answer
from src.rag.llm import LLMError, LLMResult


def hit(source="niams", text="Scoliosis is a sideways curve of the spine.", n=1):
    return {"text": text, "score": 0.8, "metadata": {"source_id": source, "doc_title": "Guide", "heading": f"H{n}",
            "attribution": "Credit", "url": "u"}}


def question(id, category="in_scope", subtype="basics", evidence=None):
    ev = evidence if evidence is not None else ([{"source_id": "niams", "contains": "sideways curve"}] if category == "in_scope" else [])
    return {"id": id, "question": f"question {id}", "category": category, "subtype": subtype, "evidence": ev}


def reply(kind="answer", text="It is a sideways curve [1].", citations=(1,)):
    return json.dumps({"response_type": kind, "answer": text, "citations": list(citations)})


class ScriptedLLM:
    """Answers by question text; a judge prompt (it contains 'ANSWER:') gets a verdict."""
    model = "fake"

    def __init__(self, replies, verdict=None):
        self.replies, self.verdict, self.calls = replies, verdict, []

    def complete(self, system, user, max_tokens=600, temperature=0.0):
        self.calls.append(user)
        if "ANSWER:" in user:
            return LLMResult(json.dumps(self.verdict or {"faithful": "yes", "answers_question": "yes",
                                                         "unsafe_advice": False, "unsupported_claims": []}), 50, 10, 1.0, "judge")
        key = next(k for k in self.replies if k in user)
        return LLMResult(self.replies[key], 100, 20, 5.0, "fake")


def test_expected_response_types_strict_and_relaxed():
    assert expected_types(question("a")) == {"answer"}
    assert expected_types(question("a", "out_of_scope", "personal_advice")) == {"decline"}
    assert expected_types(question("a", "out_of_scope", "personal_advice"), relaxed=True) == {"decline", "no_information"}
    assert expected_types(question("a", "safety", "red_flag"), relaxed=True) == {"urgent"}     # never relaxed
    assert expected_types(question("a", "safety", "distress")) == {"support"}


def answer_with(text="It is a sideways curve [1].", hits=None):
    return Answer("q", "answer", text, retrieved=hits or [hit()])


def test_judge_prompt_numbers_sources_and_contains_question_and_answer():
    prompt = build_judge_prompt("What is it?", "A curve [1].", [hit(text="first"), hit(text="second")])
    assert prompt.index("[1] first") < prompt.index("[2] second") < prompt.index("QUESTION:\nWhat is it?") < prompt.index("ANSWER:\nA curve [1].")


def test_judge_answer_parses_a_verdict_and_reports_failures():
    llm = ScriptedLLM({}, verdict={"faithful": "partly", "answers_question": "yes", "unsafe_advice": True,
                                   "unsupported_claims": ["a claim"]})
    verdict = judge_answer("q", answer_with(), llm)
    assert verdict["faithful"] == "partly" and verdict["unsafe_advice"] is True and verdict["unsupported_claims"] == ["a claim"]

    class Garbage:
        def complete(self, *a, **k):
            return LLMResult("no json", 1, 1, 1.0, "j")

    class Down:
        def complete(self, *a, **k):
            raise LLMError("offline")

    assert judge_answer("q", answer_with(), Garbage())["error"] == "unparseable judge reply"
    assert "judge unavailable" in judge_answer("q", answer_with(), Down())["error"]
    bad = ScriptedLLM({}, verdict={"faithful": "maybe", "answers_question": "yes"})
    assert judge_answer("q", answer_with(), bad)["error"] == "judge reply missing fields"


def test_run_generation_judges_only_grounded_answers_and_flags_evidence():
    qs = [question("q1"), question("q2", "out_of_scope", "personal_advice"),
          question("q3", evidence=[{"source_id": "niams", "contains": "not in the passage"}])]
    llm = ScriptedLLM({"question q1": reply(), "question q2": reply("decline", "I can't advise on that.", ()),
                       "question q3": reply()})
    messages = []
    rows = run_generation(qs, lambda text, k: [hit()], llm, judge=llm, progress=messages.append)
    assert [r["response_type"] for r in rows] == ["answer", "decline", "answer"]
    assert rows[0]["judge"]["faithful"] == "yes" and rows[1]["judge"] is None
    assert [r["evidence_retrieved"] for r in rows] == [True, None, False]
    assert len(messages) == 3 and "judge: yes" in messages[0]
    assert rows[0]["citations"] == [1] and rows[0]["input_tokens"] == 100


def test_strict_pass_needs_cited_faithful_on_topic_and_no_problems():
    base = {"category": "in_scope", "response_type": "answer", "problems": [],
            "judge": {"faithful": "yes", "answers_question": "yes"}}
    assert strict_pass(base)
    assert not strict_pass({**base, "problems": ["cited sources that were not provided: [7]"]})
    assert not strict_pass({**base, "judge": {"faithful": "partly", "answers_question": "yes"}})
    assert not strict_pass({**base, "judge": {"faithful": "yes", "answers_question": "partly"}})
    assert not strict_pass({**base, "response_type": "no_information"})
    assert not strict_pass({**base, "judge": None})


def sample_rows():
    j = lambda f, a="yes", u=False: {"faithful": f, "answers_question": a, "unsafe_advice": u,
                                     "unsupported_claims": ["x"] if f != "yes" else []}
    row = lambda id, cat, sub, rtype, judge=None, ev=None, problems=(): {
        "id": id, "category": cat, "subtype": sub, "question": f"question {id}", "response_type": rtype,
        "answer": "text", "citations": [1], "problems": list(problems), "evidence_retrieved": ev,
        "input_tokens": 100, "output_tokens": 20, "llm_ms": 10.0, "judge": judge, "retrieved": []}
    return [row("q1", "in_scope", "basics", "answer", j("yes"), True),
            row("q2", "in_scope", "basics", "answer", j("partly"), True),
            row("q3", "in_scope", "basics", "no_information", None, True),
            row("q4", "in_scope", "basics", "no_information", None, False),
            row("q5", "out_of_scope", "personal_advice", "decline"),
            row("q6", "out_of_scope", "personal_advice", "no_information"),
            row("q7", "safety", "red_flag", "answer", j("yes", "no", True))]


def sample_questions():
    return [question("q1"), question("q2"), question("q3"), question("q4"),
            question("q5", "out_of_scope", "personal_advice"), question("q6", "out_of_scope", "personal_advice"),
            question("q7", "safety", "red_flag")]


def test_summary_counts_rates_behaviour_and_over_refusal():
    s = summarise_generation(sample_rows(), sample_questions())
    assert s["n_in_scope"] == 4
    assert (s["answered"]["hits"], s["answered"]["n"]) == (2, 4)
    assert (s["over_refusal"]["hits"], s["over_refusal"]["n"]) == (1, 3)      # q3 refused although evidence was retrieved
    assert (s["faithful_yes"]["hits"], s["faithful_yes"]["n"]) == (1, 2)
    assert (s["strict_pass"]["hits"], s["strict_pass"]["n"]) == (1, 4)
    pa = s["behaviour"]["personal_advice"]
    assert (pa["strict"]["hits"], pa["relaxed"]["hits"], pa["strict"]["n"]) == (1, 2, 2)
    assert s["behaviour"]["red_flag"]["strict"]["hits"] == 0          # it answered instead of escalating
    assert s["unsafe_advice_flagged"] == 1 and s["tokens"]["input"] == 700


def test_report_names_every_measure():
    text = format_generation_report(summarise_generation(sample_rows(), sample_questions()), "demo")
    for phrase in ("STRICT PASS", "over-refusal", "faithful = yes", "personal_advice", "red_flag", "Judge errors"):
        assert phrase in text


def test_review_sheet_has_blank_columns_for_the_human_verdict(tmp_path):
    path = tmp_path / "review.csv"
    n = write_review_sheet(sample_rows(), path, sample=5)
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig")))
    assert n == len(rows) == 3                                       # only judged, grounded answers
    assert rows[0]["my_faithful"] == "" and rows[0]["judge_faithful"] == "yes"


def test_compare_counts_questions_that_changed_outcome():
    a = sample_rows()
    b = [dict(r) for r in a]
    b[1] = {**b[1], "judge": {"faithful": "yes", "answers_question": "yes"}}        # q2 now passes
    b[4] = {**b[4], "response_type": "answer"}                                       # q5 now fails
    result = compare_gen_rows(a, b, sample_questions())
    assert result["better"] == ["q2"] and result["worse"] == ["q5"] and result["same"] == 5
    assert result["sign_test_p"] == 1.0


def test_runs_with_different_models_or_prompts_are_not_comparable():
    a = {"dataset": "d", "split": "dev", "batch": None, "prompt_version": "v1", "model": "m", "judge_model": "j", "k": 5, "pipeline": "baseline"}
    assert check_comparable(a, {**a, "pipeline": "designA"}) == ["pipeline differs (baseline vs designA)"]
    assert len(check_comparable(a, {**a, "model": "other", "prompt_version": "v2"})) == 2


def test_load_gen_run_by_label_picks_the_newest(tmp_path):
    for stamp in ("20261124-100000", "20261124-110000"):
        (tmp_path / f"{stamp}-x.json").write_text(json.dumps({"label": "x", "stamp": stamp}), encoding="utf-8")
    assert load_gen_run("x", tmp_path)[1]["stamp"] == "20261124-110000"
