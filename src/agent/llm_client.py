"""LLM client abstraction for the decision agent.

The agent depends on a tiny interface: complete(system, user) returns
{text, model, input_tokens, output_tokens, latency_ms}. The production
implementation calls the Anthropic Messages API with the standard
library only. The API key comes from the ANTHROPIC_API_KEY environment
variable and is never stored in the repo. Tests use StubClient, so the
whole agent path is testable without a key or network.
"""

import json
import os
import time
import urllib.request

DEFAULT_MODEL = "claude-sonnet-4-5"
API_URL = "https://api.anthropic.com/v1/messages"


class AnthropicClient:
    """Minimal Anthropic Messages API client, stdlib only."""

    def __init__(self, api_key=None, model=None):
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        if not self.api_key:
            raise RuntimeError(
                "ANTHROPIC_API_KEY is not set. Export it before running "
                "the agent eval, it is never read from the repo.")
        self.model = model or os.environ.get("ANTHROPIC_MODEL",
                                             DEFAULT_MODEL)

    def complete(self, system, user):
        payload = json.dumps({
            "model": self.model,
            "max_tokens": 1024,
            "temperature": 0,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }).encode("utf-8")
        request = urllib.request.Request(
            API_URL, data=payload, method="POST",
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            })
        start = time.monotonic()
        with urllib.request.urlopen(request, timeout=60) as response:
            body = json.loads(response.read().decode("utf-8"))
        latency_ms = int((time.monotonic() - start) * 1000)
        text = "".join(block.get("text", "")
                       for block in body.get("content", [])
                       if block.get("type") == "text")
        usage = body.get("usage", {})
        return {
            "text": text,
            "model": body.get("model", self.model),
            "input_tokens": usage.get("input_tokens"),
            "output_tokens": usage.get("output_tokens"),
            "latency_ms": latency_ms,
        }


class StubClient:
    """Deterministic client for tests.

    `responder` is either a fixed string or a callable(system, user)
    returning the response text.
    """

    def __init__(self, responder):
        self.responder = responder
        self.calls = []

    def complete(self, system, user):
        self.calls.append((system, user))
        if callable(self.responder):
            text = self.responder(system, user)
        else:
            text = self.responder
        return {
            "text": text,
            "model": "stub",
            "input_tokens": 0,
            "output_tokens": 0,
            "latency_ms": 0,
        }
