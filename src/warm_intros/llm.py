"""LLM adapters. The mock is the default; the Anthropic adapter is optional.

Referral discovery asks a model to read a thread and list who was referred. The model's
answer is never trusted as-is: `referrals.validate()` checks every name, address and
quote against the mail itself.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, Optional, Protocol


class LLM(Protocol):
    """Minimal text-completion interface."""

    def complete(self, system: str, user: str, context_id: str = "") -> str: ...


class MockLLM:
    """Returns canned answers from `llm_responses.json`, keyed by thread id.

    The fixtures include the kinds of mistakes a real model makes (an assistant labelled
    as an opportunity, a paraphrased quote, an invented address) so validation has
    something to catch.
    """

    def __init__(self, responses: Dict[str, Any]) -> None:
        self._responses = responses

    @classmethod
    def from_file(cls, path: Path) -> MockLLM:
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))

    def complete(self, system: str, user: str, context_id: str = "") -> str:
        return json.dumps(self._responses.get(context_id, {"referrals": []}))


class AnthropicLLM:
    """Real adapter. Reads ANTHROPIC_API_KEY (and optional ANTHROPIC_MODEL) from the env."""

    def __init__(self, model: Optional[str] = None) -> None:
        import anthropic  # optional dependency

        self._client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
        self._model = model or os.environ.get("ANTHROPIC_MODEL") or "claude-sonnet-4-5"

    def complete(self, system: str, user: str, context_id: str = "") -> str:
        msg = self._client.messages.create(
            model=self._model,
            max_tokens=1500,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        return "".join(getattr(b, "text", "") for b in msg.content)


def default_llm(mock_path: Path) -> LLM:
    """The Anthropic adapter when a key is set, else the mock."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        try:
            return AnthropicLLM()
        except ImportError:
            pass
    return MockLLM.from_file(mock_path)


def last_json_object(text: str) -> Dict[str, Any]:
    """The last complete JSON object in a reply, or {}.

    A model sometimes answers, reconsiders in prose, and answers again; the last object is
    the one it stands behind. Candidates are confirmed by decoding, not by brace-matching.
    """
    decoder = json.JSONDecoder()
    found: Dict[str, Any] = {}
    i = 0
    while True:
        m = re.compile(r"\{").search(text or "", i)
        if not m:
            return found
        try:
            obj, end = decoder.raw_decode(text, m.start())
        except ValueError:
            i = m.start() + 1
            continue
        if isinstance(obj, dict):
            found = obj
        i = end
