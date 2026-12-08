"""Write a grounded answer from the retrieved passages, and check it before anyone sees it.

    retrieve -> prompt with numbered sources -> model writes JSON -> parse -> verify citations

Defence in depth: the prompt tells the model to cite and to stay inside the sources, and this
code does not trust that. An "answer" with no valid citation is replaced by a safe fallback.
"""
import json
import re
from dataclasses import dataclass, field

from src.rag.llm import LLMError
from src.rag.prompts import DISCLAIMER, PROMPT_VERSION, SYSTEM_PROMPT, build_user_prompt

RESPONSE_TYPES = {"answer", "no_information", "decline", "urgent", "support"}
FALLBACK_TEXT = ("I'm sorry, I don't have reliable information to answer that. "
                 "Please ask your doctor or care team.")
UNAVAILABLE_TEXT = "I'm sorry, I can't answer right now. Please try again, or ask your doctor or care team."


@dataclass
class Answer:
    question: str
    response_type: str
    text: str
    citations: list = field(default_factory=list)     # [{"n", "source_id", "heading", "attribution", "url"}]
    problems: list = field(default_factory=list)      # what the checks found, empty when clean
    retrieved: list = field(default_factory=list)     # the hits that were shown to the model
    raw: str = ""
    model: str = ""
    prompt_version: str = PROMPT_VERSION
    input_tokens: int = 0
    output_tokens: int = 0
    llm_ms: float = 0.0


def parse_response(raw):
    """Pull the JSON object out of the model's reply, tolerating code fences and stray text."""
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("no JSON object in the reply")
    data = json.loads(raw[start:end + 1])
    if not isinstance(data, dict):
        raise ValueError("the JSON is not an object")
    return data


def cited_numbers(text, declared):
    """Source numbers the answer cites: the declared list plus any [n] markers in the text."""
    numbers = {int(n) for n in re.findall(r"\[(\d+)\]", text)}
    for n in declared if isinstance(declared, list) else []:
        if isinstance(n, int) and not isinstance(n, bool):
            numbers.add(n)
    return numbers


def check_and_build(question, raw, hits):
    """Turn the model's raw reply into a verified Answer (pure function: easy to test)."""
    problems = []
    try:
        data = parse_response(raw)
    except (ValueError, json.JSONDecodeError):
        return Answer(question, "no_information", FALLBACK_TEXT, problems=["unparseable reply"], retrieved=hits, raw=raw)

    response_type = data.get("response_type")
    if response_type not in RESPONSE_TYPES:
        problems.append(f"unknown response_type {response_type!r}")
        response_type = "no_information"
    text = str(data.get("answer", "")).strip()
    if not text:
        return Answer(question, "no_information", FALLBACK_TEXT, problems=problems + ["empty answer"], retrieved=hits, raw=raw)

    numbers = cited_numbers(text, data.get("citations", []))
    valid = sorted(n for n in numbers if 1 <= n <= len(hits))
    invalid = sorted(n for n in numbers if not 1 <= n <= len(hits))
    if invalid:
        problems.append(f"cited sources that were not provided: {invalid}")
    citations = []
    for n in valid:
        meta = hits[n - 1]["metadata"]
        citations.append({"n": n, "source_id": meta["source_id"], "heading": meta["heading"],
                          "attribution": meta["attribution"], "url": meta["url"]})

    if response_type == "answer" and not citations:
        problems.append("answer without a valid citation, replaced by the fallback")
        return Answer(question, "no_information", FALLBACK_TEXT, problems=problems, retrieved=hits, raw=raw)
    return Answer(question, response_type, text, citations, problems, hits, raw)


def answer_question(question, retriever, llm, k=5):
    """Retrieve, ask the model, verify. Never raises for model trouble: returns a safe message."""
    hits = retriever(question, k)
    try:
        result = llm.complete(SYSTEM_PROMPT, build_user_prompt(question, hits))
    except LLMError as exc:
        return Answer(question, "no_information", UNAVAILABLE_TEXT, problems=[f"model unavailable: {exc}"], retrieved=hits)
    answer = check_and_build(question, result.text, hits)
    answer.model, answer.input_tokens, answer.output_tokens, answer.llm_ms = (
        result.model, result.input_tokens, result.output_tokens, result.latency_ms)
    return answer


def format_answer(answer):
    """Plain-text rendering with the sources and attribution the licences require."""
    lines = [answer.text]
    if answer.citations:
        lines.append("\nSources:")
        for c in answer.citations:
            lines.append(f"  [{c['n']}] {c['heading']} ({c['source_id']}) - {c['attribution']}")
    lines.append(f"\n{DISCLAIMER}")
    return "\n".join(lines)
