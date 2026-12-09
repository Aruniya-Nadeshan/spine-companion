import dataclasses
from collections import namedtuple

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


@dataclasses.dataclass
class DataResult:
    text: str
    input_tokens: int = 0
    model: str = "m"


NamedResult = namedtuple("NamedResult", "text input_tokens model")


class ResultClient:
    model = "gemma-4-31b-it"

    def __init__(self, result):
        self.result = result

    def complete(self, system, user, max_tokens=0):
        return self.result


@pytest.mark.parametrize("result", [DataResult('<thought>x {"a": 1} y</thought>```json\n{"faithful": "yes"}\n```', 33),
                                    NamedResult('<thought>x {"a": 1} y</thought>```json\n{"faithful": "yes"}\n```', 33, "m")])
def test_the_client_returns_an_object_not_a_string_and_its_text_is_cleaned_with_fields_kept(result):
    cleaned = ThoughtStrippingJudge(ResultClient(result)).complete("s", "u")
    assert cleaned.text == '{"faithful": "yes"}'
    assert cleaned.input_tokens == 33 and cleaned.model == "m"
    assert type(cleaned) is type(result)


def test_code_fences_are_removed_from_plain_strings_too():
    assert strip_thought('```json\n{"a": 1}\n```') == '{"a": 1}'


class ScriptedClient:
    model = "gemma-4-31b-it"

    def __init__(self, replies):
        self.replies, self.budgets = list(replies), []

    def complete(self, system, user, max_tokens=0):
        self.budgets.append(max_tokens)
        return self.replies.pop(0)


def test_a_reply_cut_off_inside_the_thought_is_asked_again_once_with_twice_the_room():
    client = ScriptedClient([DataResult("<thought>thinking and thinking"),
                             DataResult('<thought>done</thought>{"faithful": "yes"}')])
    cleaned = ThoughtStrippingJudge(client).complete("s", "u")
    assert cleaned.text == '{"faithful": "yes"}' and client.budgets == [3000, 6000]


def test_it_gives_up_after_the_second_cut_off_and_never_asks_a_third_time():
    client = ScriptedClient([DataResult("<thought>a"), DataResult("<thought>b")])
    cleaned = ThoughtStrippingJudge(client).complete("s", "u")
    assert cleaned.text.startswith("<thought>") and client.budgets == [3000, 6000]


def test_a_normal_reply_costs_one_request():
    client = ScriptedClient([DataResult('{"faithful": "no"}')])
    assert ThoughtStrippingJudge(client).complete("s", "u").text == '{"faithful": "no"}'
    assert client.budgets == [3000]
