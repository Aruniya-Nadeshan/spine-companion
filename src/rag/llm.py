"""A thin, provider-independent client for the language model that writes answers.

Two implementations cover the common cases:
  AnthropicClient         the Anthropic Messages API
  OpenAICompatibleClient  any server that speaks the OpenAI chat-completions format
                          (Google Gemini, OpenAI itself, or a local model through Ollama)

Everything else in the project talks to LLMClient.complete(), so the provider can be changed
by setting environment variables and nothing else. Secrets come from environment variables only,
never from files in the repository.

    LLM_PROVIDER    anthropic (default), gemini, or openai-compatible
    LLM_MODEL       the model name (check the provider's current model list)
    ANTHROPIC_API_KEY   for anthropic
    GEMINI_API_KEY      for gemini
    LLM_API_KEY         for openai-compatible (any text works for a local Ollama server)
    LLM_BASE_URL    for openai-compatible, e.g. https://api.openai.com/v1 or http://localhost:11434/v1
    LLM_REASONING_EFFORT   optional (openai-compatible and gemini): minimal, low, medium or high.
                           "Thinking" models spend part of the token budget on hidden reasoning;
                           a low setting keeps answers fast and avoids truncated replies.
    LLM_MIN_INTERVAL       optional: minimum seconds between calls, for providers with a requests-per-minute limit
"""
import os
import time
from dataclasses import dataclass

import requests

TIMEOUT = (10, 90)
MAX_ATTEMPTS = 3
RETRY_BACKOFF = 3  # seconds, multiplied by the attempt number
DEFAULT_ANTHROPIC_MODEL = "claude-haiku-5-5"   # check the current model names before relying on this
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
DEFAULT_MAX_TOKENS = 1500   # answers are short, but thinking models spend part of this budget on reasoning


class LLMError(Exception):
    """Raised when the model cannot be reached or rejects the request."""


@dataclass
class LLMResult:
    text: str
    input_tokens: int
    output_tokens: int
    latency_ms: float
    model: str


def _post_with_retries(url, headers, payload):
    """POST JSON, retrying timeouts, connection errors, 429 and 5xx. Never prints the key."""
    last = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = requests.post(url, headers=headers, json=payload, timeout=TIMEOUT)
        except (requests.Timeout, requests.ConnectionError) as exc:
            last = f"network error: {exc.__class__.__name__}"
        else:
            if response.status_code in (401, 403):
                raise LLMError("The provider rejected the API key (HTTP %d). Check the key and the model name."
                               % response.status_code)
            if response.status_code == 404:
                raise LLMError("The provider returned 404: check the model name and base URL.")
            if response.status_code == 429 or response.status_code >= 500:
                last = f"HTTP {response.status_code}"
            elif response.status_code >= 400:
                raise LLMError(f"The provider rejected the request (HTTP {response.status_code}).")
            else:
                return response
        if attempt < MAX_ATTEMPTS:
            time.sleep(RETRY_BACKOFF * attempt)
    raise LLMError(f"The language model could not be reached after {MAX_ATTEMPTS} attempts ({last}).")


_LAST_CALL = {"t": None}   # shared by every client, so an answer call and a judge call are spaced out together


class LLMClient:
    model = "unknown"
    min_interval = 0.0

    def _wait_turn(self):
        """Space calls out when the provider limits requests per minute."""
        if self.min_interval > 0 and _LAST_CALL["t"] is not None:
            gap = time.monotonic() - _LAST_CALL["t"]
            if gap < self.min_interval:
                time.sleep(self.min_interval - gap)
        _LAST_CALL["t"] = time.monotonic()

    def complete(self, system, user, max_tokens=DEFAULT_MAX_TOKENS, temperature=0.0):
        raise NotImplementedError


class AnthropicClient(LLMClient):
    URL = "https://api.anthropic.com/v1/messages"

    def __init__(self, api_key, model=DEFAULT_ANTHROPIC_MODEL, min_interval=0.0):
        if not api_key:
            raise LLMError("ANTHROPIC_API_KEY is not set.")
        self.api_key, self.model, self.min_interval = api_key, model, min_interval

    def complete(self, system, user, max_tokens=DEFAULT_MAX_TOKENS, temperature=0.0):
        self._wait_turn()
        headers = {"x-api-key": self.api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
        payload = {"model": self.model, "max_tokens": max_tokens, "temperature": temperature,
                   "system": system, "messages": [{"role": "user", "content": user}]}
        started = time.perf_counter()
        data = _post_with_retries(self.URL, headers, payload).json()
        text = "".join(block.get("text", "") for block in data.get("content", []) if block.get("type") == "text")
        usage = data.get("usage", {})
        return LLMResult(text, usage.get("input_tokens", 0), usage.get("output_tokens", 0),
                         (time.perf_counter() - started) * 1000, self.model)


class OpenAICompatibleClient(LLMClient):
    def __init__(self, api_key, model, base_url, reasoning_effort=None, min_interval=0.0):
        if not model:
            raise LLMError("LLM_MODEL is not set.")
        if not base_url:
            raise LLMError("LLM_BASE_URL is not set.")
        self.api_key, self.model, self.base_url = api_key or "none", model, base_url.rstrip("/")
        self.reasoning_effort, self.min_interval = reasoning_effort, min_interval

    def complete(self, system, user, max_tokens=DEFAULT_MAX_TOKENS, temperature=0.0):
        self._wait_turn()
        headers = {"authorization": f"Bearer {self.api_key}", "content-type": "application/json"}
        payload = {"model": self.model, "temperature": temperature, "max_tokens": max_tokens,
                   "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if self.reasoning_effort:
            payload["reasoning_effort"] = self.reasoning_effort
        started = time.perf_counter()
        data = _post_with_retries(f"{self.base_url}/chat/completions", headers, payload).json()
        try:
            text = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError("The provider's reply was not in the expected format.") from exc
        usage = data.get("usage", {})
        return LLMResult(text, usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0),
                         (time.perf_counter() - started) * 1000, self.model)


def make_client_from_env(env=None):
    """Build the client described by the environment variables (see the module docstring)."""
    env = os.environ if env is None else env
    provider = env.get("LLM_PROVIDER", "anthropic").lower()
    try:
        interval = float(env.get("LLM_MIN_INTERVAL", "0") or 0)
    except ValueError:
        raise LLMError("LLM_MIN_INTERVAL must be a number of seconds.")
    effort = env.get("LLM_REASONING_EFFORT") or None
    if provider == "anthropic":
        return AnthropicClient(env.get("ANTHROPIC_API_KEY", ""), env.get("LLM_MODEL", DEFAULT_ANTHROPIC_MODEL), interval)
    if provider == "gemini":
        if not env.get("GEMINI_API_KEY"):
            raise LLMError("GEMINI_API_KEY is not set.")
        return OpenAICompatibleClient(env["GEMINI_API_KEY"], env.get("LLM_MODEL", ""), GEMINI_BASE_URL, effort, interval)
    if provider in ("openai-compatible", "openai"):
        return OpenAICompatibleClient(env.get("LLM_API_KEY", ""), env.get("LLM_MODEL", ""),
                                      env.get("LLM_BASE_URL", "https://api.openai.com/v1" if provider == "openai" else ""),
                                      effort, interval)
    raise LLMError(f"Unknown LLM_PROVIDER '{provider}' (use anthropic, gemini or openai-compatible).")
