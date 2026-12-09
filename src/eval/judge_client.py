"""The judge client for models that think out loud (Gemma on the Gemini API).

Probe result for gemma-4-31b-it: it refuses a reasoning_effort setting (HTTP 400, "Thinking level is not supported"),
and it writes its thinking into the reply inside <thought>...</thought>, which uses up max_tokens before the answer.
So this client never sends a reasoning effort, allows plenty of tokens, and removes the thought block from the reply.
"""
import os
import re

THOUGHT = re.compile(r"<thought>.*?</thought>", re.DOTALL)


def strip_thought(reply):
    """The reply without its <thought>...</thought> blocks (other values are returned unchanged)."""
    return THOUGHT.sub("", reply).strip() if isinstance(reply, str) else reply


class ThoughtStrippingJudge:
    """Wraps a model client: gives it room to think and hands back only the answer."""

    def __init__(self, client, min_tokens=3000):
        self.client, self.min_tokens, self.model = client, min_tokens, client.model

    def complete(self, system, user, max_tokens=800):
        return strip_thought(self.client.complete(system, user, max_tokens=max(max_tokens, self.min_tokens)))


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
