"""The judge client for models that think out loud (Gemma on the Gemini API).

Probe result for gemma-4-31b-it: it refuses a reasoning_effort setting (HTTP 400, "Thinking level is not supported"),
and it writes its thinking into the reply inside <thought>...</thought>, which uses up max_tokens before the answer.
So this client never sends a reasoning effort, allows plenty of tokens, and removes the thought block from the reply.
"""
import copy
import dataclasses
import os
import re

THOUGHT = re.compile(r"<thought>.*?</thought>", re.DOTALL)
FENCE = re.compile(r"```(?:json)?")


def strip_thought(reply):
    """The reply text without its <thought>...</thought> blocks and without markdown code fences.
    Anything that is not a string is returned unchanged."""
    if not isinstance(reply, str):
        return reply
    return FENCE.sub("", THOUGHT.sub("", reply)).strip()


def with_text(result, text):
    """A copy of a model result (the client returns an LLMResult object, not a string) with new text."""
    if isinstance(result, str):
        return text
    if dataclasses.is_dataclass(result):
        return dataclasses.replace(result, text=text)
    if hasattr(result, "_replace"):
        return result._replace(text=text)
    clone = copy.copy(result)
    clone.text = text
    return clone


class ThoughtStrippingJudge:
    """Wraps a model client: gives it room to think and hands back only the answer."""

    def __init__(self, client, min_tokens=3000):
        self.client, self.min_tokens, self.model = client, min_tokens, client.model

    def complete(self, system, user, max_tokens=800):
        budget = max(max_tokens, self.min_tokens)
        for attempt in (1, 2):
            result = self.client.complete(system, user, max_tokens=budget)
            text = strip_thought(result if isinstance(result, str) else result.text)
            # a thought that never closes means the reply was cut off while thinking: try once with twice the room
            if "<thought>" not in text or attempt == 2:
                return with_text(result, text)
            budget *= 2


def build_judge(env=None):
    """The judge model from JUDGE_MODEL, with no reasoning effort and thought blocks removed."""
    env = dict(os.environ if env is None else env)
    if not env.get("JUDGE_MODEL"):
        raise ValueError("JUDGE_MODEL is not set, so the answer model would judge its own answers. "
                         "Run . .\\scripts\\set_env.ps1 first.")
    from src.rag.llm import make_client_from_env
    env["LLM_MODEL"] = env["JUDGE_MODEL"]
    env["LLM_REASONING_EFFORT"] = ""
    client = make_client_from_env(env)
    client.reasoning_effort = None
    return ThoughtStrippingJudge(client)
