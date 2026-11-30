"""Evaluation framework: trains every model on the chronological train split and
compares them on the held-out test split. Owner: Member 3 (models from Member 4).

Metrics: MAE, AUC-ROC, log-loss, Brier score, calibration, plus the subset of
'cold-start' test learners who never appear in training.

Usage:
    python -m data_pipeline.evaluate
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from sklearn.metrics import roc_auc_score  # noqa: E402

from ml_model.models import ALL_MODELS, PersonalizedHLR  # noqa: E402

from .preprocess import load_split  # noqa: E402

FIG = Path("reports/figures")


def metrics(p_true, p_hat):
    p_hat = np.clip(p_hat, 1e-4, 1 - 1e-4)
    y = (p_true >= 0.5).astype(int)
    return {
        "MAE": float(np.mean(np.abs(p_true - p_hat))),
        "AUC": float(roc_auc_score(y, p_hat)) if 0 < y.sum() < len(y) else float("nan"),
        "LogLoss": float(-np.mean(p_true * np.log(p_hat) + (1 - p_true) * np.log(1 - p_hat))),
        "Brier": float(np.mean((p_true - p_hat) ** 2)),
    }


def calibration(p_true, p_hat, bins=10):
    edges = np.linspace(0, 1, bins + 1)
    idx = np.clip(np.digitize(p_hat, edges) - 1, 0, bins - 1)
    return [(float(p_hat[idx == b].mean()), float(p_true[idx == b].mean()), int((idx == b).sum()))
            for b in range(bins) if (idx == b).any()]


def run(data_dir="data/processed", artifact="ml_model/artifacts/model.json"):
    tr, va, te = (load_split(n, data_dir) for n in ("train", "valid", "test"))
    train = __import__("pandas").concat([tr, va])   # final models use train+valid
    seen = set(train.user_id)
    cold = ~te.user_id.isin(seen)
    results, preds = {}, {}
    for cls in ALL_MODELS:
        m = cls().fit(train)
        p = m.predict(te)
        preds[m.name] = p
        results[m.name] = {"all": metrics(te.p_recall.values, p)}
        if cold.sum() > 50:
            results[m.name]["cold_start"] = metrics(te.p_recall.values[cold], p[cold])
        if isinstance(m, PersonalizedHLR):
            m.to_json(artifact)
            best = m
    FIG.mkdir(parents=True, exist_ok=True)
    _plots(te, preds, best)
    out = {"test_rows": int(len(te)), "cold_start_rows": int(cold.sum()),
           "results": results, "personalized_tau": best.tau,
           "theta": [float(v) for v in best.theta]}
    out.update(_ability_recovery(best))
    Path("reports").mkdir(exist_ok=True)
    Path("reports/model_comparison.json").write_text(json.dumps(out, indent=2))
    return out


def _ability_recovery(model):
    """If the synthetic ground truth exists, check how well personal effects were recovered."""
    f = Path("data/raw/synthetic_traces.abilities.csv")
    if not f.exists():
        return {}
    import pandas as pd
    truth = pd.read_csv(f, index_col=0)["ability"]
    est = pd.Series(model.user_bias)
    common = truth.index.intersection(est.index)
    r = float(np.corrcoef(truth[common], est[common])[0, 1])
    return {"learner_effect_correlation_with_truth": r}


def _plots(te, preds, best):
    # calibration
    fig, ax = plt.subplots(figsize=(5.5, 5))
    ax.plot([0, 1], [0, 1], "k--", lw=1, label="perfect")
    for name, p in preds.items():
        if name.startswith("Mean"):
            continue
        c = calibration(te.p_recall.values, p)
        ax.plot([a for a, _, _ in c], [b for _, b, _ in c], marker="o", label=name)
    ax.set(xlabel="Predicted recall", ylabel="Observed recall", title="Calibration (test set)")
    ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(FIG / "calibration.png", dpi=130); plt.close(fig)

    # personalised forgetting curves for 3 learners
    fig, ax = plt.subplots(figsize=(6, 4))
    biases = sorted(best.user_bias.items(), key=lambda kv: kv[1])
    picks = [biases[int(len(biases) * q)] for q in (0.9, 0.5, 0.1)]
    t = np.linspace(0, 10, 200)
    x = np.array([1.0, np.sqrt(1 + 3), np.sqrt(1 + 1), 0.0])
    for (u, b), lab in zip(picks, ["Strong retention", "Average", "Fast forgetting"]):
        h = 2 ** np.clip(x @ best.theta + b, -6.5, 8.1)
        ax.plot(t, 2 ** (-t / h), label=f"{lab} ({u}, h={h:.1f}d)")
    ax.axhline(0.8, color="grey", ls=":", lw=1)
    ax.set(xlabel="Days since last review", ylabel="P(recall)", ylim=(0, 1.02),
           title="Learned personalised forgetting curves")
    ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(FIG / "forgetting_curves.png", dpi=130); plt.close(fig)


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
