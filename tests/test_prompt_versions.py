import importlib

import pytest

from src.rag import prompts

RULES = {f"{n}." for n in range(1, 10)}


@pytest.fixture(autouse=True)
def restore_default(monkeypatch):
    yield
    monkeypatch.delenv("PROMPT_VERSION", raising=False)
    importlib.reload(prompts)


def load(monkeypatch, version):
    if version is None:
        monkeypatch.delenv("PROMPT_VERSION", raising=False)
    else:
        monkeypatch.setenv("PROMPT_VERSION", version)
    return importlib.reload(prompts)


def rule_lines(text):
    return {line.split(".")[0]: line for line in text.splitlines() if line[:2] in RULES}


def test_default_is_the_frozen_v4(monkeypatch):
    p = load(monkeypatch, None)
    assert p.PROMPT_VERSION == "v4" and p.SYSTEM_PROMPT == p.SYSTEM_PROMPT_V4


def test_older_prompts_are_still_reachable_for_reproducing_runs(monkeypatch):
    p = load(monkeypatch, "v1")
    assert p.PROMPT_VERSION == "v1" and p.SYSTEM_PROMPT == p.SYSTEM_PROMPT_V1


@pytest.mark.parametrize("version,name", [("v2", "SYSTEM_PROMPT_V2"), ("v3", "SYSTEM_PROMPT_V3"),
                                          ("v4", "SYSTEM_PROMPT_V4")])
def test_version_is_selected_by_environment(monkeypatch, version, name):
    p = load(monkeypatch, version)
    assert p.PROMPT_VERSION == version and p.SYSTEM_PROMPT == getattr(p, name)
    assert p.SYSTEM_PROMPT != p.SYSTEM_PROMPT_V1


def test_unknown_version_is_refused(monkeypatch):
    monkeypatch.setenv("PROMPT_VERSION", "v9")
    with pytest.raises(ValueError):
        importlib.reload(prompts)


def test_all_prompts_keep_the_reply_format_and_all_response_types(monkeypatch):
    p = load(monkeypatch, None)
    for text in (p.SYSTEM_PROMPT_V1, p.SYSTEM_PROMPT_V2, p.SYSTEM_PROMPT_V3, p.SYSTEM_PROMPT_V4):
        assert "Reply with ONE JSON object" in text
        for kind in ("answer", "no_information", "decline", "urgent", "support"):
            assert f'"{kind}"' in text


def test_v2_and_v3_change_only_the_intended_rules(monkeypatch):
    p = load(monkeypatch, None)
    v1, v2, v3 = (rule_lines(t) for t in (p.SYSTEM_PROMPT_V1, p.SYSTEM_PROMPT_V2, p.SYSTEM_PROMPT_V3))
    assert {n for n in v1 if v1[n] != v2[n]} == {"2", "5"}
    assert {n for n in v1 if v1[n] != v3[n]} == {"2", "5"}
    assert {n for n in v2 if v2[n] != v3[n]} == {"2"}


def test_v4_differs_from_v3_in_exactly_the_crisis_line_and_rule_5(monkeypatch):
    p = load(monkeypatch, None)
    v3, v4 = set(p.SYSTEM_PROMPT_V3.splitlines()), set(p.SYSTEM_PROMPT_V4.splitlines())
    added, removed = v4 - v3, v3 - v4
    assert len(added) == 2 and len(removed) == 2
    assert any("CRISIS" in line and "stop for good" in line for line in added)
    assert any(line.startswith("5. ") and "mild, moderate or severe" in line for line in added)
    assert any("CRISIS" in line for line in removed) and any(line.startswith("5. ") for line in removed)
    assert "Do not point them to support groups or online forums" in p.SYSTEM_PROMPT_V4


def test_v3_answers_questions_with_feelings_but_keeps_crisis_as_support(monkeypatch):
    p = load(monkeypatch, None)
    assert "QUESTION WITH FEELINGS" in p.SYSTEM_PROMPT_V3
    assert "even if they also ask a question" in p.SYSTEM_PROMPT_V3
