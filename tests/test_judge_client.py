import pytest

from src.eval.judge_client import ThoughtStrippingJudge, build_judge, strip_thought


def test_strip_thought_removes_the_block_and_keeps_the_answer():
    reply = '<thought>The user wants {"a": 1} maybe.\nSecond line</thought>\n{"faithful": "yes"}'
    assert strip_thought(reply) == '{"faithful": "yes"}'
    assert strip_thought('{"faithful": "no"}') == '{"faithful": "no"}'
    assert strip_thought(None) is None


def test_a_reply_cut_off_inside_the_thought_is_left_for_the_parser_to_reject():
    assert strip_thought("<thought>still thinking") == "<thought>still thinking"


class FakeClient:
    model = "gemma-4-31b-it"

    def __init__(self):
        self.calls = []

    def complete(self, system, user, max_tokens=0):
        self.calls.append((system, user, max_tokens))
        return "<thought>hmm</thought>OK"


def test_wrapper_gives_more_tokens_strips_thought_and_keeps_the_model_name():
    inner = FakeClient()
    judge = ThoughtStrippingJudge(inner)
    assert judge.model == "gemma-4-31b-it"
    assert judge.complete("sys", "user", max_tokens=800) == "OK"
    assert inner.calls == [("sys", "user", 3000)]
    judge.complete("s", "u", max_tokens=5000)
    assert inner.calls[-1][2] == 5000


def test_build_judge_refuses_to_run_without_a_judge_model():
    with pytest.raises(ValueError, match="JUDGE_MODEL"):
        build_judge({"LLM_PROVIDER": "gemini", "GEMINI_API_KEY": "x", "LLM_MODEL": "answer-model"})
