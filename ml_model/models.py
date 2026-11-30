"""Recall-prediction models. Owner: Member 4.

All models expose  fit(df)  and  predict(df) -> P(recall)  so Member 3's
evaluation framework can compare them on identical splits.

1. MeanBaseline         - predicts the average recall rate (sanity floor)
2. FixedHalfLife        - one generic forgetting curve for everybody (Ebbinghaus-style)
3. LogisticRecall       - logistic regression on history features + log(time)
4. HalfLifeRegression   - Settles & Meeder (2016) HLR, population-level
5. PersonalizedHLR      - HLR + a learner-specific random effect on log2 half-life
                          with a Gaussian prior (hierarchical model, MAP / empirical
                          Bayes). New learners fall back to the population prior
                          (cold start); posterior standard deviations give
                          per-learner prediction uncertainty.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize, minimize_scalar
from sklearn.linear_model import LogisticRegression

LN2 = np.log(2)
MIN_H, MAX_H = 15 / (60 * 24), 274.0
Z_MIN, Z_MAX = np.log2(MIN_H), np.log2(MAX_H)
FEATURES = ["bias", "sqrt_correct", "sqrt_wrong", "item_difficulty"]


def _clip_p(p):
    return np.clip(p, 0.0001, 0.9999)


class MeanBaseline:
    name = "Mean baseline"

    def fit(self, df):
        self.p = float(df.p_recall.mean())
        return self

    def predict(self, df):
        return np.full(len(df), self.p)


class FixedHalfLife:
    """Generic forgetting curve P = 2^(-t/h) with one h for all learners/items."""
    name = "Generic forgetting curve"

    def fit(self, df):
        t, p = df.t_days.values, df.p_recall.values
        res = minimize_scalar(lambda lh: np.mean((2 ** (-t / 2 ** lh) - p) ** 2),
                              bounds=(Z_MIN, Z_MAX), method="bounded")
        self.h = float(2 ** res.x)
        return self

    def predict(self, df):
        return 2 ** (-df.t_days.values / self.h)


class LogisticRecall:
    name = "Logistic regression"
    cols = ["sqrt_correct", "sqrt_wrong", "item_difficulty", "log_t"]

    def _x(self, df):
        x = df[["sqrt_correct", "sqrt_wrong", "item_difficulty"]].copy()
        x["log_t"] = np.log1p(df.t_days.values)
        return x.values

    def fit(self, df):
        # soft labels: each row contributes p_recall as positive weight, 1-p as negative
        x = self._x(df)
        X = np.vstack([x, x])
        y = np.r_[np.ones(len(x)), np.zeros(len(x))]
        w = np.r_[df.p_recall.values, 1 - df.p_recall.values] + 1e-6
        self.clf = LogisticRegression(C=1.0, max_iter=500).fit(X, y, sample_weight=w)
        return self

    def predict(self, df):
        return self.clf.predict_proba(self._x(df))[:, 1]


@dataclass
class HalfLifeRegression:
    """Population HLR.  log2 h = theta . x ;  P = 2^(-t/h).

    Loss (per Settles & Meeder, in log space for the half-life term):
        (p - p_hat)^2 + alpha * (log2 h - log2 h_target)^2 + l2 * ||theta||^2
    """
    alpha: float = 0.01
    l2: float = 1e-4
    theta: np.ndarray | None = None
    name: str = "Half-Life Regression"

    def _z(self, X, extra=0.0):
        return np.clip(X @ self.theta + extra, Z_MIN, Z_MAX)

    def _loss_grad(self, X, t, p, zt, extra=0.0):
        z_raw = X @ self.theta + extra
        z = np.clip(z_raw, Z_MIN, Z_MAX)
        inside = (z_raw > Z_MIN) & (z_raw < Z_MAX)
        h = 2 ** z
        ph = 2 ** (-t / h)
        dp_dz = ph * LN2 ** 2 * t / h
        r = ph - p
        loss = np.mean(r ** 2 + self.alpha * (z - zt) ** 2)
        g_z = (2 * r * dp_dz + 2 * self.alpha * (z - zt)) * inside / len(p)
        return loss, g_z

    def fit(self, df):
        X = df[FEATURES].values
        t, p, zt = df.t_days.values, df.p_recall.values, np.log2(df.h_target.values)
        self.theta = np.zeros(X.shape[1])

        def f(th):
            self.theta = th
            loss, g_z = self._loss_grad(X, t, p, zt)
            return loss + self.l2 * th @ th, X.T @ g_z + 2 * self.l2 * th

        self.theta = minimize(f, self.theta, jac=True, method="L-BFGS-B").x
        return self

    def half_life(self, df):
        return 2 ** self._z(df[FEATURES].values)

    def predict(self, df):
        return 2 ** (-df.t_days.values / self.half_life(df))


@dataclass
class PersonalizedHLR(HalfLifeRegression):
    """HLR with learner random effects b_u ~ N(0, tau^2) on log2 half-life.

    log2 h_{u,i} = theta . x_{u,i} + b_u

    Fitting is MAP (penalised least squares); tau is re-estimated once from the
    fitted effects (empirical Bayes). Learners not seen in training get b_u = 0,
    i.e. the population prior -> this is the cold-start strategy.
    """
    tau: float = 0.5
    sigma_p: float = 0.25          # observation noise on recall (estimated after fit)
    user_bias: dict = field(default_factory=dict)
    user_sd: dict = field(default_factory=dict)
    name: str = "Personalized HLR (hierarchical)"

    def _fit_once(self, X, t, p, zt, uidx, n_users, n_rows):
        k = X.shape[1]
        # Gaussian NLL  sum r^2/(2 s^2) + b^2/(2 tau^2), rescaled to the mean loss
        lam_u = self.sigma_p ** 2 / (self.tau ** 2 * n_rows)

        def f(params):
            th, b = params[:k], params[k:]
            self.theta = th
            loss, g_z = self._loss_grad(X, t, p, zt, extra=b[uidx])
            g_b = np.bincount(uidx, weights=g_z, minlength=n_users)
            return (loss + self.l2 * th @ th + lam_u * b @ b,
                    np.r_[X.T @ g_z + 2 * self.l2 * th, g_b + 2 * lam_u * b])

        x0 = np.r_[self.theta if self.theta is not None else np.zeros(k), np.zeros(n_users)]
        sol = minimize(f, x0, jac=True, method="L-BFGS-B", options={"maxiter": 500}).x
        return sol[:k], sol[k:]

    def fit(self, df):
        X = df[FEATURES].values
        t, p, zt = df.t_days.values, df.p_recall.values, np.log2(df.h_target.values)
        users, uidx = np.unique(df.user_id.values, return_inverse=True)
        # warm start from population HLR
        super().fit(df)
        for _ in range(2):  # empirical-Bayes refinement of tau and sigma_p
            self.theta, b = self._fit_once(X, t, p, zt, uidx, len(users), len(df))
            resid = 2 ** (-t / 2 ** self._z(X, b[uidx])) - p
            self.sigma_p = float(max(resid.std(), 0.05))
            sd = self._posterior_sd(X, t, b, uidx, len(users))
            self.tau = float(np.sqrt(max(np.var(b) + np.mean(sd ** 2), 0.01)))
        self.theta, b = self._fit_once(X, t, p, zt, uidx, len(users), len(df))
        sd = self._posterior_sd(X, t, b, uidx, len(users))
        self.user_bias = dict(zip(users, b.astype(float)))
        self.user_sd = dict(zip(users, sd.astype(float)))
        return self

    def _posterior_sd(self, X, t, b, uidx, n_users):
        """Laplace / Gauss-Newton approximation of each learner's posterior sd."""
        z = self._z(X, b[uidx])
        h = 2 ** z
        dp_dz = 2 ** (-t / h) * LN2 ** 2 * t / h
        info = np.bincount(uidx, weights=dp_dz ** 2 / self.sigma_p ** 2, minlength=n_users)
        return 1 / np.sqrt(info + 1 / self.tau ** 2)

    # ----- prediction -------------------------------------------------------
    def _b(self, df):
        return df.user_id.map(self.user_bias).fillna(0.0).values

    def half_life(self, df):
        return 2 ** self._z(df[FEATURES].values, self._b(df))

    def predict(self, df):
        return 2 ** (-df.t_days.values / self.half_life(df))

    def predict_with_uncertainty(self, df, k=1.0):
        sd = df.user_id.map(self.user_sd).fillna(self.tau).values
        z = self._z(df[FEATURES].values, self._b(df))
        t = df.t_days.values
        p = 2 ** (-t / 2 ** z)
        p_low = 2 ** (-t / 2 ** (z - k * sd))
        return p, p_low, sd

    # ----- persistence for the backend --------------------------------------
    def to_json(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps({
            "model": "personalized_hlr", "features": FEATURES,
            "theta": [float(v) for v in self.theta], "tau": self.tau,
            "sigma_p": self.sigma_p, "n_train_learners": len(self.user_bias),
        }, indent=2))


ALL_MODELS = [MeanBaseline, FixedHalfLife, LogisticRecall, HalfLifeRegression, PersonalizedHLR]
