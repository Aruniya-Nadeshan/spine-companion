from types import SimpleNamespace

from src.rag.web_payload import to_payload


def hit(title, heading, text):
    return {"text": text, "metadata": {"doc_title": title, "heading": heading, "source_id": "s"}}


def answer(citations, retrieved, rtype="answer", text="Yes [2]."):
    return SimpleNamespace(response_type=rtype, text=text, citations=citations, retrieved=retrieved)


def test_each_cited_source_carries_its_title_exact_passage_attribution_and_link():
    retrieved = [hit("Doc one", "H1", "first passage"), hit("Doc two", "H2", "second passage")]
    cites = [{"n": 2, "source_id": "sosort", "heading": "H2", "attribution": "Negrini et al. CC BY 4.0", "url": "https://x.org/a"}]
    payload = to_payload(answer(cites, retrieved))
    assert payload == {"response_type": "answer", "answer": "Yes [2].", "citations": [
        {"n": 2, "title": "Doc two", "heading": "H2", "source_id": "sosort", "excerpt": "second passage",
         "attribution": "Negrini et al. CC BY 4.0", "url": "https://x.org/a"}]}


def test_answers_without_citations_have_an_empty_list_and_keep_their_type():
    payload = to_payload(answer([], [hit("D", "H", "t")], rtype="urgent", text="Call now."))
    assert payload["citations"] == [] and payload["response_type"] == "urgent" and payload["answer"] == "Call now."


def test_a_citation_number_outside_the_retrieved_list_is_dropped_not_guessed():
    cites = [{"n": 9, "source_id": "x", "heading": "h"}, {"n": 0, "source_id": "x", "heading": "h"}]
    assert to_payload(answer(cites, [hit("D", "H", "t")]))["citations"] == []
