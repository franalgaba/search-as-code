from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class BenchmarkTask:
    id: str
    question: str
    answer: str | None = None
    aliases: list[str] = field(default_factory=list)
    choices: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class BenchmarkResult:
    id: str
    question: str
    prediction: str
    answer: str | None
    score: float
    evidence: str
    metadata: dict[str, Any] = field(default_factory=dict)

