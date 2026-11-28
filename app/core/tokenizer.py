"""Token estimation for AI agent skill context entries."""

from __future__ import annotations

import math


def estimate_text_tokens(text: str) -> int:
    """Estimate LLM tokens for mixed Latin/Arabic/Unicode text without heavy dependencies."""
    if not text:
        return 0
    ascii_chars = 0
    non_ascii_chars = 0
    for ch in text:
        if ord(ch) < 128:
            ascii_chars += 1
        else:
            non_ascii_chars += 1
    # Typical BPE ratios: ~3.7 chars/token for English/code, ~1.7 chars/token for Arabic/CJK
    est = (ascii_chars / 3.7) + (non_ascii_chars / 1.7)
    return max(1, int(math.ceil(est)))


def estimate_skill_prompt_tokens(name: str, skill_md_path: str, description: str) -> int:
    """Estimate the exact prompt footprint injected into the agent's skill catalog."""
    entry = f"- {name} ({skill_md_path}): {description}\n"
    return estimate_text_tokens(entry)
