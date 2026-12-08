import pytest

from src.rag import llm
from src.rag.llm import AnthropicClient, LLMError, OpenAICompatibleClient, make_client_from_env


class FakeResponse:
    def __init__(self, status=200, body=None):
        self.status_code, self._body = status, body or {}

    def json(self):
        return self._body


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(llm, "RETRY_BACKOFF", 0)


def capture(monkeypatch, responses):
    calls = []
    queue = list(responses)

    def fake_post(url, headers, json, timeout):
        calls.append({"url": url, "headers": headers, "json": json})
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(llm.requests, "post", fake_post)
    return calls


ANTHROPIC_OK = FakeResponse(200, {"content": [{"type": "text", "text": "hello"}], "usage": {"input_tokens": 12, "output_tokens": 3}})
OPENAI_OK = FakeResponse(200, {"choices": [{"message": {"content": "hi"}}], "usage": {"prompt_tokens": 9, "completion_tokens": 2}})


def test_anthropic_request_shape_and_result(monkeypatch):
    calls = capture(monkeypatch, [ANTHROPIC_OK])
    result = AnthropicClient("sk-test", "some-model").complete("SYS", "USER", max_tokens=50)
    call = calls[0]
    assert call["url"] == "https://api.anthropic.com/v1/messages"
    assert call["headers"]["x-api-key"] == "sk-test" and "anthropic-version" in call["headers"]
    assert call["json"] == {"model": "some-model", "max_tokens": 50, "temperature": 0.0, "system": "SYS",
                            "messages": [{"role": "user", "content": "USER"}]}
    assert (result.text, result.input_tokens, result.output_tokens, result.model) == ("hello", 12, 3, "some-model")


def test_openai_compatible_request_shape_and_result(monkeypatch):
    calls = capture(monkeypatch, [OPENAI_OK])
    result = OpenAICompatibleClient("key", "m", "http://localhost:11434/v1/").complete("SYS", "USER")
    call = calls[0]
    assert call["url"] == "http://localhost:11434/v1/chat/completions"
    assert call["headers"]["authorization"] == "Bearer key"
    assert call["json"]["messages"] == [{"role": "system", "content": "SYS"}, {"role": "user", "content": "USER"}]
    assert (result.text, result.input_tokens, result.output_tokens) == ("hi", 9, 2)


def test_transient_errors_are_retried_then_succeed(monkeypatch):
    calls = capture(monkeypatch, [FakeResponse(429), llm.requests.Timeout("slow"), FakeResponse(503), ANTHROPIC_OK])
    # three attempts are allowed, so a fourth response is never reached: expect failure after 3
    with pytest.raises(LLMError, match="after 3 attempts"):
        AnthropicClient("k").complete("s", "u")
    assert len(calls) == 3


def test_a_retry_that_recovers(monkeypatch):
    calls = capture(monkeypatch, [FakeResponse(500), ANTHROPIC_OK])
    assert AnthropicClient("k").complete("s", "u").text == "hello"
    assert len(calls) == 2


def test_rejected_key_is_not_retried_and_the_key_is_never_shown(monkeypatch):
    calls = capture(monkeypatch, [FakeResponse(401)])
    with pytest.raises(LLMError) as error:
        AnthropicClient("sk-secret-123").complete("s", "u")
    assert len(calls) == 1 and "sk-secret-123" not in str(error.value) and "API key" in str(error.value)


def test_missing_settings_give_clear_errors():
    with pytest.raises(LLMError, match="ANTHROPIC_API_KEY"):
        make_client_from_env({})
    with pytest.raises(LLMError, match="LLM_MODEL"):
        make_client_from_env({"LLM_PROVIDER": "openai-compatible", "LLM_BASE_URL": "http://x"})
    with pytest.raises(LLMError, match="LLM_BASE_URL"):
        make_client_from_env({"LLM_PROVIDER": "openai-compatible", "LLM_MODEL": "m"})
    with pytest.raises(LLMError, match="Unknown LLM_PROVIDER"):
        make_client_from_env({"LLM_PROVIDER": "carrier-pigeon"})


def test_environment_selects_the_provider():
    assert isinstance(make_client_from_env({"ANTHROPIC_API_KEY": "k", "LLM_MODEL": "x"}), AnthropicClient)
    client = make_client_from_env({"LLM_PROVIDER": "openai-compatible", "LLM_MODEL": "llama", "LLM_BASE_URL": "http://localhost:11434/v1"})
    assert isinstance(client, OpenAICompatibleClient) and client.model == "llama"


def test_gemini_provider_uses_the_openai_compatible_endpoint(monkeypatch):
    client = make_client_from_env({"LLM_PROVIDER": "gemini", "GEMINI_API_KEY": "g-key", "LLM_MODEL": "some-gemini",
                                   "LLM_REASONING_EFFORT": "low"})
    assert isinstance(client, OpenAICompatibleClient)
    assert client.base_url == "https://generativelanguage.googleapis.com/v1beta/openai"
    calls = capture(monkeypatch, [OPENAI_OK])
    client.complete("SYS", "USER")
    assert calls[0]["url"] == "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    assert calls[0]["headers"]["authorization"] == "Bearer g-key"
    assert calls[0]["json"]["reasoning_effort"] == "low" and calls[0]["json"]["max_tokens"] == llm.DEFAULT_MAX_TOKENS


def test_gemini_needs_its_own_key_and_a_model():
    with pytest.raises(LLMError, match="GEMINI_API_KEY"):
        make_client_from_env({"LLM_PROVIDER": "gemini", "LLM_MODEL": "m"})
    with pytest.raises(LLMError, match="LLM_MODEL"):
        make_client_from_env({"LLM_PROVIDER": "gemini", "GEMINI_API_KEY": "k"})


def test_reasoning_effort_is_only_sent_when_set(monkeypatch):
    calls = capture(monkeypatch, [OPENAI_OK])
    OpenAICompatibleClient("k", "m", "http://x/v1").complete("s", "u")
    assert "reasoning_effort" not in calls[0]["json"]


def test_min_interval_spaces_out_calls(monkeypatch):
    sleeps = []
    clock = {"t": 100.0}
    monkeypatch.setattr(llm.time, "monotonic", lambda: clock["t"])
    monkeypatch.setattr(llm.time, "sleep", lambda seconds: (sleeps.append(seconds), clock.__setitem__("t", clock["t"] + seconds)))
    capture(monkeypatch, [OPENAI_OK, OPENAI_OK])
    monkeypatch.setitem(llm._LAST_CALL, "t", None)
    client = OpenAICompatibleClient("k", "m", "http://x/v1", min_interval=6.0)
    client.complete("s", "u")
    clock["t"] += 2.0                 # only 2 seconds pass before the next call
    client.complete("s", "u")
    assert sleeps == [4.0]


def test_bad_min_interval_is_reported():
    with pytest.raises(LLMError, match="LLM_MIN_INTERVAL"):
        make_client_from_env({"ANTHROPIC_API_KEY": "k", "LLM_MIN_INTERVAL": "soon"})


def test_the_rate_limit_clock_is_shared_between_clients(monkeypatch):
    sleeps = []
    clock = {"t": 50.0}
    monkeypatch.setattr(llm.time, "monotonic", lambda: clock["t"])
    monkeypatch.setattr(llm.time, "sleep", lambda seconds: (sleeps.append(seconds), clock.__setitem__("t", clock["t"] + seconds)))
    monkeypatch.setitem(llm._LAST_CALL, "t", None)
    capture(monkeypatch, [OPENAI_OK, OPENAI_OK])
    first = OpenAICompatibleClient("k", "m", "http://x/v1", min_interval=5.0)
    second = OpenAICompatibleClient("k", "judge", "http://x/v1", min_interval=5.0)
    first.complete("s", "u")
    second.complete("s", "u")           # a different client, immediately after
    assert sleeps == [5.0]
