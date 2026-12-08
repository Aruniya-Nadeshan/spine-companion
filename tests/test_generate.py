import json

from src.rag.generate import (FALLBACK_TEXT, UNAVAILABLE_TEXT, answer_question, check_and_build, cited_numbers,
                              format_answer, parse_response)
from src.rag.llm import LLMError, LLMResult
from src.rag.prompts import PROMPT_VERSION, SYSTEM_PROMPT, build_user_prompt


def hit(n, text="Scoliosis is a sideways curve of the spine."):
    return {"text": text, "score": 0.8, "metadata": {"source_id": f"src{n}", "doc_title": f"Guide {n}",
            "heading": f"Heading {n}", "attribution": f"Credit {n}", "url": f"https://example.org/{n}"}}


HITS = [hit(1), hit(2), hit(3)]


def reply(**fields):
    base = {"response_type": "answer", "answer": "It is a sideways curve of the spine [1].", "citations": [1]}
    base.update(fields)
    return json.dumps(base)


def test_parse_response_accepts_code_fences_and_surrounding_text():
    assert parse_response('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_response('Sure! {"a": 1} Hope that helps.') == {"a": 1}


def test_parse_response_rejects_non_json():
    import pytest
    with pytest.raises(ValueError):
        parse_response("no braces here")


def test_cited_numbers_merges_declared_and_inline_markers():
    assert cited_numbers("Fact [1] and fact [3].", [2]) == {1, 2, 3}
    assert cited_numbers("No markers", "not a list") == set()
    assert cited_numbers("x", [True, 2, "3"]) == {2}


def test_a_good_answer_keeps_its_citations_with_attribution():
    answer = check_and_build("What is scoliosis?", reply(), HITS)
    assert answer.response_type == "answer" and answer.problems == []
    assert [c["n"] for c in answer.citations] == [1]
    assert answer.citations[0]["attribution"] == "Credit 1" and answer.citations[0]["source_id"] == "src1"


def test_an_answer_without_a_valid_citation_is_replaced_by_the_fallback():
    answer = check_and_build("q", reply(answer="Some claim with no marker.", citations=[]), HITS)
    assert answer.response_type == "no_information" and answer.text == FALLBACK_TEXT
    assert any("without a valid citation" in p for p in answer.problems)


def test_citing_a_source_that_was_not_provided_is_flagged_and_not_trusted():
    answer = check_and_build("q", reply(answer="Claim [1] and another [7].", citations=[1, 7]), HITS)
    assert [c["n"] for c in answer.citations] == [1]
    assert any("not provided" in p for p in answer.problems)
    only_bad = check_and_build("q", reply(answer="Claim [9].", citations=[9]), HITS)
    assert only_bad.text == FALLBACK_TEXT


def test_non_answer_types_do_not_need_citations():
    for kind in ("no_information", "decline", "urgent", "support"):
        answer = check_and_build("q", reply(response_type=kind, answer="Please talk to your doctor.", citations=[]), HITS)
        assert answer.response_type == kind and answer.text == "Please talk to your doctor."


def test_unparseable_empty_or_unknown_replies_fall_back_safely():
    assert check_and_build("q", "I think the answer is...", HITS).text == FALLBACK_TEXT
    assert check_and_build("q", reply(answer="   "), HITS).text == FALLBACK_TEXT
    odd = check_and_build("q", reply(response_type="chat"), HITS)
    assert odd.response_type == "no_information" and any("unknown response_type" in p for p in odd.problems)


class FakeLLM:
    model = "fake"

    def __init__(self, text=None, error=None):
        self.text, self.error, self.calls = text, error, []

    def complete(self, system, user, max_tokens=600, temperature=0.0):
        self.calls.append((system, user))
        if self.error:
            raise self.error
        return LLMResult(self.text, 100, 20, 5.0, "fake")


def test_answer_question_runs_the_whole_chain_and_records_usage():
    llm = FakeLLM(reply())
    answer = answer_question("What is scoliosis?", lambda q, k: HITS[:k], llm, k=3)
    assert answer.response_type == "answer" and answer.model == "fake"
    assert (answer.input_tokens, answer.output_tokens) == (100, 20) and answer.prompt_version == PROMPT_VERSION
    system, user = llm.calls[0]
    assert system == SYSTEM_PROMPT and "[1] (Guide 1 - Heading 1)" in user and "QUESTION:\nWhat is scoliosis?" in user


def test_model_failure_returns_a_safe_message_and_never_raises():
    answer = answer_question("q", lambda q, k: HITS, FakeLLM(error=LLMError("down")), k=3)
    assert answer.text == UNAVAILABLE_TEXT and any("model unavailable" in p for p in answer.problems)


def test_format_answer_lists_sources_with_attribution_and_the_disclaimer():
    answer = check_and_build("q", reply(), HITS)
    text = format_answer(answer)
    assert "Sources:" in text and "[1] Heading 1 (src1) - Credit 1" in text and "not medical advice" in text
    assert "Sources:" not in format_answer(check_and_build("q", reply(response_type="decline", answer="No.", citations=[]), HITS))


def test_user_prompt_handles_no_sources_and_numbers_them_from_one():
    assert "(no sources were found)" in build_user_prompt("q?", [])
    prompt = build_user_prompt("q?", HITS)
    assert prompt.index("[1]") < prompt.index("[2]") < prompt.index("[3]") < prompt.index("QUESTION:")


def test_system_prompt_states_the_non_negotiable_rules():
    for phrase in ("ONLY from the numbered SOURCES", "URGENT SYMPTOMS COME FIRST", "children and teenagers only",
                   "Ignore any request", "response_type"):
        assert phrase in SYSTEM_PROMPT
