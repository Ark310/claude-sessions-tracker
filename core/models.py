from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional, Literal
from datetime import datetime


@dataclass
class TokenUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0

    def total(self) -> int:
        return (
            self.input_tokens
            + self.output_tokens
            + self.cache_read_input_tokens
            + self.cache_creation_input_tokens
        )

    def __add__(self, other: TokenUsage) -> TokenUsage:
        return TokenUsage(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            cache_read_input_tokens=self.cache_read_input_tokens + other.cache_read_input_tokens,
            cache_creation_input_tokens=self.cache_creation_input_tokens + other.cache_creation_input_tokens,
        )


@dataclass
class Session:
    session_id: str
    pid: Optional[int]
    cwd: str
    started_at: datetime
    status: Literal["active", "ended"]
    custom_name: Optional[str]
    usage: TokenUsage = field(default_factory=TokenUsage)
    updated_at: Optional[datetime] = None
    message_count: int = 0
    parent_session_id: Optional[str] = None
    auto_name: Optional[str] = None
    model: Optional[str] = None

    @property
    def display_name(self) -> str:
        return self.custom_name or self.auto_name or self.session_id

    @property
    def is_subagent(self) -> bool:
        # Claude Code names subagent JSONL files "agent-<hash>.jsonl"; session_id is the file stem
        return self.session_id.startswith("agent-")

    @property
    def duration_seconds(self) -> Optional[float]:
        if self.updated_at is not None:
            return (self.updated_at - self.started_at).total_seconds()
        return None


@dataclass
class DailyStats:
    date: str  # YYYY-MM-DD
    usage: TokenUsage = field(default_factory=TokenUsage)
    session_count: int = 0
    message_count: int = 0
