"""Online, per-learner recall predictor used by the live application.
Owner: Member 4 (consumed by Member 2's backend and Member 5's scheduler).

The trained population parameters (theta, tau, sigma_p) are loaded from
ml_model/artifacts/model.json.  For each learner we estimate their personal
offset b_u from the binary quiz outcomes they have produced so far, with the
population prior N(0, tau^2).  With no history b_u = 0 (cold start); the
estimate becomes more personal as more reviews arrive.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.optimize import minimize_scalar

LN2 = np.log(2)
Z_MIN, Z_MAX = np.log2(15 / 1440), np.log2(274.0)
ARTIFACT = Path(__file__).parent / "artifacts" / "model.json"

# Sensible defaults so the app works before anyone trains a model
DEFAULT = {"theta": [-1.0, 1.1, -0.45, -0.6], "tau": 0.7, "sigma_p": 0.3}


@dataclass
class Review:
    t_days: float          # time since previous review of this concept
    correct_before: int    # history before this review
    wrong_before: int
    difficulty: float
    correct: int           # outcome 0/1


class OnlinePredictor:
    def __init__(self, params: dict | None = None):
        if params is None:
            params = json.loads(ARTIFACT.read_text()) if ARTIFACT.exists() else DEFAULT
        self.theta = np.asarray(params["theta"], dtype=float)
        self.tau = float(params["tau"])
        self.sigma_p = float(params.get("sigma_p", 0.3))

    def log2_half_life(self, correct, wrong, difficulty, user_bias=0.0):
        x = np.array([1.0, np.sqrt(1 + correct), np.sqrt(1 + wrong), difficulty])
        return float(np.clip(x @ self.theta + user_bias, Z_MIN, Z_MAX))

    def half_life(self, correct, wrong, difficulty, user_bias=0.0):
        return 2 ** self.log2_half_life(correct, wrong, difficulty, user_bias)

    def recall(self, t_days, correct, wrong, difficulty, user_bias=0.0):
        return float(2 ** (-max(t_days, 0.0) / self.half_life(correct, wrong, difficulty, user_bias)))

    def fit_user(self, reviews: list[Review]) -> tuple[float, float]:
        """MAP estimate of the learner offset b_u and its posterior sd."""
        if not reviews:
            return 0.0, self.tau
        t = np.array([r.t_days for r in reviews])
        y = np.array([r.correct for r in reviews], dtype=float)
        base = np.array([self.log2_half_life(r.correct_before, r.wrong_before, r.difficulty)
                         for r in reviews])

        def nll(b):
            p = np.clip(2 ** (-t / 2 ** np.clip(base + b, Z_MIN, Z_MAX)), 1e-4, 1 - 1e-4)
            return -np.sum(y * np.log(p) + (1 - y) * np.log(1 - p)) + b * b / (2 * self.tau ** 2)

        b = float(minimize_scalar(nll, bounds=(-4, 4), method="bounded").x)
        # curvature (Laplace approximation) for the posterior sd
        eps = 1e-3
        curv = (nll(b + eps) - 2 * nll(b) + nll(b - eps)) / eps ** 2
        sd = float(1 / np.sqrt(max(curv, 1 / self.tau ** 2)))
        return b, sd
