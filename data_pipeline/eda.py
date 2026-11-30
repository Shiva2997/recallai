"""Exploratory data analysis figures + summary. Owner: Member 3.

Usage:  python -m data_pipeline.eda
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from .preprocess import load_split  # noqa: E402

FIG = Path("reports/figures")


def main(data_dir="data/processed"):
    df = pd.concat([load_split(n, data_dir) for n in ("train", "valid", "test")])
    FIG.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 3, figsize=(14, 3.8))
    axes[0].hist(df.p_recall, bins=20, color="#4f46e5")
    axes[0].set(title="Session recall rate", xlabel="p_recall")
    bins = pd.cut(df.t_days, [0, .1, .5, 1, 2, 4, 7, 14, 30, 1e9])
    g = df.groupby(bins, observed=True).p_recall.mean()
    axes[1].plot(range(len(g)), g.values, marker="o", color="#0d9488")
    axes[1].set_xticks(range(len(g)), [str(i.right) if i.right < 1e8 else "30+" for i in g.index], rotation=45)
    axes[1].set(title="Empirical forgetting curve", xlabel="days since last review (≤)", ylabel="mean recall")
    per_user = df.groupby("user_id").p_recall.mean()
    axes[2].hist(per_user, bins=30, color="#d97706")
    axes[2].set(title="Learner-level mean recall", xlabel="mean p_recall")
    fig.tight_layout(); fig.savefig(FIG / "eda_overview.png", dpi=130); plt.close(fig)
    summary = {
        "rows": len(df), "learners": int(df.user_id.nunique()), "items": int(df.lexeme_id.nunique()),
        "mean_recall": float(df.p_recall.mean()),
        "median_gap_days": float(df.t_days.median()),
        "events_per_learner_median": float(df.groupby("user_id").size().median()),
        "between_learner_recall_sd": float(per_user.std()),
        "recall_by_hour": {int(k): round(float(v), 3) for k, v in df.groupby("hour").p_recall.mean().items()},
    }
    Path("reports/eda_summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps({k: v for k, v in summary.items() if k != "recall_by_hour"}, indent=2))


if __name__ == "__main__":
    main()
