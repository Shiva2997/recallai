"""SM-2 (SuperMemo 2, Wozniak 1990) baseline scheduler. Owner: Member 5."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class SM2State:
    repetitions: int = 0
    interval: float = 0.0     # days
    easiness: float = 2.5


def quality_from_answer(correct: bool, response_time_s: float | None = None) -> int:
    """Map a quiz answer to SM-2's 0-5 quality grade (fast & correct = 5)."""
    if not correct:
        return 2
    if response_time_s is None:
        return 4
    return 5 if response_time_s < 8 else 4 if response_time_s < 20 else 3


def sm2_update(state: SM2State, quality: int) -> SM2State:
    q = max(0, min(5, quality))
    ef = max(1.3, state.easiness + 0.1 - (5 - q) * (0.08 + (5 - q) * 0.02))
    if q < 3:
        return SM2State(repetitions=0, interval=1.0, easiness=ef)
    reps = state.repetitions + 1
    interval = 1.0 if reps == 1 else 6.0 if reps == 2 else round(state.interval * ef, 2)
    return SM2State(repetitions=reps, interval=interval, easiness=ef)
