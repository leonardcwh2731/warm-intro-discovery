"""Anthropic Claude adapter for the `LLM` interface (referral extraction uses Claude Sonnet).

Reads ANTHROPIC_API_KEY and optional ANTHROPIC_MODEL from the environment. Billing model:
per token.
"""

from __future__ import annotations

import os
from typing import Optional

DEFAULT_MODEL = "claude-sonnet-4-6"


class AnthropicLLM:
    """Real `LLM` adapter. Requires the optional `anthropic` package."""

    def __init__(self, model: Optional[str] = None) -> None:
        import anthropic  # optional dependency

        self._client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
        self._model = model or os.environ.get("ANTHROPIC_MODEL") or DEFAULT_MODEL

    def complete(self, system: str, user: str, context_id: str = "") -> str:
        msg = self._client.messages.create(
            model=self._model,
            max_tokens=1500,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        return "".join(getattr(b, "text", "") for b in msg.content)
