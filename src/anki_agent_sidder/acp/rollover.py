"""Per-model context window budget estimation for automatic ACP session rollover."""

from __future__ import annotations

from dataclasses import dataclass


def estimate_tokens(text: str) -> int:
    """Fast heuristic token estimator for mixed CJK and Latin/code text."""
    if not text:
        return 0
    cjk_chars = 0
    other_chars = 0
    for ch in text:
        code = ord(ch)
        if (
            0x4E00 <= code <= 0x9FFF
            or 0x3400 <= code <= 0x4DBF
            or 0x3040 <= code <= 0x30FF
            or 0xAC00 <= code <= 0xD7AF
        ):
            cjk_chars += 1
        else:
            other_chars += 1
    return max(1, int(cjk_chars / 1.4 + other_chars / 4.0) + 1)


@dataclass(slots=True)
class SessionContextTracker:
    """Tracks estimated or agent-reported token usage against the active model's context window."""

    context_window_tokens: int
    threshold_ratio: float = 0.8
    model_id: str = ""
    estimated_used_tokens: int = 0
    reported_used_tokens: int | None = None

    @property
    def effective_used_tokens(self) -> int:
        if self.reported_used_tokens is not None:
            return max(self.reported_used_tokens, self.estimated_used_tokens)
        return self.estimated_used_tokens

    @property
    def usage_ratio(self) -> float:
        if self.context_window_tokens <= 0:
            return 1.0
        return self.effective_used_tokens / self.context_window_tokens

    def update_model(self, model_id: str, context_window_tokens: int) -> None:
        self.model_id = model_id
        if context_window_tokens > 0:
            self.context_window_tokens = context_window_tokens

    def record_reported_usage(self, total_tokens: int, *, context_window_tokens: int | None = None) -> None:
        if total_tokens >= 0:
            self.reported_used_tokens = total_tokens
        if context_window_tokens is not None and context_window_tokens > 0:
            self.context_window_tokens = context_window_tokens

    def record_turn(self, user_text: str, assistant_text: str) -> None:
        self.estimated_used_tokens += estimate_tokens(user_text) + estimate_tokens(assistant_text)

    def should_rollover(self, next_prompt_text: str = "") -> bool:
        projected = self.effective_used_tokens + estimate_tokens(next_prompt_text)
        limit = int(self.context_window_tokens * self.threshold_ratio)
        return projected >= limit

    def reset(self, *, model_id: str | None = None, context_window_tokens: int | None = None) -> None:
        if model_id is not None:
            self.model_id = model_id
        if context_window_tokens is not None and context_window_tokens > 0:
            self.context_window_tokens = context_window_tokens
        self.estimated_used_tokens = 0
        self.reported_used_tokens = None
