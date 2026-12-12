import json
from types import SimpleNamespace

import pytest

from src.rag.demo_record import (RecordingError, apply_notes, build_items, is_unavailable, render_js,
                                 retry_until_available, write_recorded)


def fake(text="ok", problems=None, rtype="answer"):
    hits = [{"text": "passage", "metadata": {"doc_title": "T", "heading": "H", "source_id": "s"}}]
    cites = [{"n": 1, "source_id": "s", "heading": "H", "attribution": "A", "url": "https://x.org"}] if rtype == "answer" else []
    return SimpleNamespace(response_type=rtype, text=text, citations=cites, retrieved=hits, problems=problems or [])


def test_unavailable_answers_are_recognised():
    assert is_unavailable(fake(problems=["model unavailable: HTTP 503"]))
    assert not is_unavailable(fake(problems=["unparseable reply"]))


def test_it_waits_and_asks_again_while_the_model_is_down():
    replies, waits = iter([fake(problems=["model unavailable: x"]), fake("fine")]), []
    answer = retry_until_available(lambda: next(replies), [30, 60], sleep=waits.append)
    assert answer.text == "fine" and waits == [30]


def test_items_hold_the_payload_and_the_note_only_when_one_was_written():
    questions = [{"question": "Q1"}, {"question": "Q2", "note": "Known limitation."}]
    items = build_items(questions, lambda q: fake("A for " + q), waits=[], sleep=lambda s: None)
    assert [i["question"] for i in items] == ["Q1", "Q2"]
    assert items[0]["answer"] == "A for Q1" and items[0]["citations"][0]["excerpt"] == "passage"
    assert "note" not in items[0] and items[1]["note"] == "Known limitation."


def test_a_placeholder_answer_is_never_recorded():
    with pytest.raises(RecordingError):
        build_items([{"question": "Q"}], lambda q: fake(problems=["model unavailable: HTTP 503"]), waits=[1], sleep=lambda s: None)


def test_the_js_file_sets_the_global_the_page_reads_and_is_valid_json_inside():
    text = render_js({"meta": {"prompt_version": "v4"}, "items": [{"question": "Q? é"}]})
    assert text.startswith("window.SC_RECORDED = ") and text.rstrip().endswith(";")
    body = text[len("window.SC_RECORDED = "):].rstrip().rstrip(";")
    assert json.loads(body)["items"][0]["question"] == "Q? é"


def test_notes_can_be_changed_without_touching_the_recorded_answers(tmp_path):
    data = {"meta": {}, "items": [{"question": "A", "answer": "a1", "note": "old"}, {"question": "B", "answer": "b1"},
                                  {"question": "C", "answer": "c1", "note": "stays"}]}
    questions = [{"question": "A"}, {"question": "B", "note": "new"}, {"question": "C", "note": "stays"}]
    assert apply_notes(data, questions) == 2
    assert "note" not in data["items"][0] and data["items"][1]["note"] == "new" and data["items"][2]["note"] == "stays"
    assert [i["answer"] for i in data["items"]] == ["a1", "b1", "c1"]
    write_recorded(tmp_path, data)
    assert (tmp_path / "recorded.js").read_text(encoding="utf-8").startswith("window.SC_RECORDED = ")
    assert json.loads((tmp_path / "recorded.json").read_text(encoding="utf-8"))["items"][1]["note"] == "new"
