"""Ground-truth memory model used to generate synthetic data and drive the
offline scheduling simulator.

It follows the same functional family as Half-Life Regression (Settles & Meeder,
2016) so that the synthetic data has a known "true" forgetting curve per
learner and item:

    h_true = 2 ** (BASE + A*sqrt(1+correct) - B*sqrt(1+wrong) - item_difficulty + learner_ability)
    P(recall at t days) = 2 ** (-t / h_true)

`learner_ability` is the individual forgetting-rate effect that the
personalised model has to recover. Owner: Member 3 (shared with Member 5).
"""
from __future__ import annotations

import numpy as np

BASE = 1.2           # log2 half-life (days) for a brand-new, average item
A_CORRECT = 0.9      # each successful recall strengthens memory
B_WRONG = 0.45       # each failure weakens it
MIN_H, MAX_H = 15 / (60 * 24), 274.0  # same clipping range used by Duolingo HLR (days)


def true_half_life(correct, wrong, item_difficulty, learner_ability):
    correct = np.asarray(correct, dtype=float)
    wrong = np.asarray(wrong, dtype=float)
    z = (BASE + A_CORRECT * np.sqrt(1 + correct) - B_WRONG * np.sqrt(1 + wrong)
         - item_difficulty + learner_ability)
    return np.clip(2.0 ** z, MIN_H, MAX_H)


def recall_probability(t_days, half_life):
    return 2.0 ** (-np.asarray(t_days, dtype=float) / np.asarray(half_life, dtype=float))
