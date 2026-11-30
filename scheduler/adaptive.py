"""Adaptive, recall-threshold scheduler. Owner: Member 5.

Given a predicted half-life h, the next review is when predicted recall falls to
the target:    t_next = -h * log2(P_target)

Uncertainty-aware variant: schedule on a pessimistic half-life
h_low = 2^(log2 h - k * sd), so uncertain (e.g. brand-new) learners are reviewed
sooner and the interval widens as the model becomes confident.
"""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass
class ConceptState:
    concept_id: int
    name: str
    recall_now: float          # predicted P(recall) right now
    half_life: float           # days
    log2_sd: float = 0.0       # uncertainty of log2 half-life
    days_since_review: float = 0.0


def next_interval(half_life: float, p_target: float = 0.8, log2_sd: float = 0.0,
                  k: float = 1.0, min_days: float = 10 / 1440, max_days: float = 180) -> float:
    h = 2 ** (math.log2(half_life) - k * log2_sd)
    return max(min_days, min(max_days, -h * math.log2(p_target)))


RELEARN_DELAY_DAYS = 1 / 24   # failed concepts come back after 1 hour (Anki-style relearning step)


def relearn_due(last_session_accuracy: float, elapsed_days: float) -> bool:
    """A concept failed in its latest session must be relearned soon, whatever the curve says."""
    return last_session_accuracy < 0.5 and elapsed_days >= RELEARN_DELAY_DAYS


def priority(c: ConceptState, p_target: float = 0.8) -> float:
    """0..1+: how urgently a concept needs revision (bigger = sooner)."""
    gap = max(0.0, p_target - c.recall_now) / p_target
    overdue_days = max(0.0, c.days_since_review - next_interval(c.half_life, p_target, c.log2_sd))
    return round(gap + min(0.3, 0.05 * overdue_days), 4)


def status(recall_now: float, p_target: float = 0.8) -> str:
    if recall_now < 0.6:
        return "high"        # High priority - revise now
    if recall_now < p_target:
        return "due"         # Review due
    return "ok"              # Revision not required yet


def plan_today(concepts: list[ConceptState], p_target=0.8, daily_limit=10):
    """Rank concepts and return today's revision list (respects study budget)."""
    ranked = sorted(concepts, key=lambda c: priority(c, p_target), reverse=True)
    due = [c for c in ranked if c.recall_now < p_target]
    return due[:daily_limit], due[daily_limit:]
