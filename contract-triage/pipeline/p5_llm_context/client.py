"""Ollama client with a content-addressed cache.

The transport is injectable (tests use fakes; nothing in the test suite talks
to a network). Responses are cached by hash(model + prompt) under cache/, so
a completed --llm run replays byte-identically on a machine without the model
- the cache is a reproducibility mechanism, not a fallback that hides
failures: with no cache entry AND no reachable Ollama, the run fails loudly.
"""
from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable

OLLAMA_URL = "http://localhost:11434/api/chat"


class OllamaError(Exception):
    """Raised when the local model is needed but not reachable."""


def _http_transport(payload: dict) -> str:
    request = urllib.request.Request(
        OLLAMA_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=600) as response:
            body = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, OSError) as exc:
        raise OllamaError(
            f"Ollama is not reachable at {OLLAMA_URL} and no cached response exists "
            f"for this prompt. Start Ollama and `ollama pull {payload['model']}`, "
            "or run without --llm."
        ) from exc
    return body["message"]["content"]


class OllamaClient:
    def __init__(
        self,
        model: str,
        cache_dir: Path,
        transport: Callable[[dict], str] | None = None,
    ):
        if not model:
            raise ValueError("model name is required")
        self.model = model
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._transport = transport or _http_transport

    def _cache_path(self, prompt: str) -> Path:
        digest = hashlib.sha256(f"{self.model}\x00{prompt}".encode("utf-8")).hexdigest()
        return self.cache_dir / f"{digest}.json"

    def chat(self, prompt: str) -> str:
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt must be a non-empty string")
        cache_path = self._cache_path(prompt)
        if cache_path.exists():
            return json.loads(cache_path.read_text(encoding="utf-8"))["response"]

        response = self._transport(
            {
                "model": self.model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "options": {"temperature": 0},
            }
        )
        cache_path.write_text(
            json.dumps(
                {"model": self.model, "prompt": prompt, "response": response}, indent=2
            ),
            encoding="utf-8",
        )
        return response
