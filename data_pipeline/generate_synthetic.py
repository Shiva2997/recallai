"""Generate a synthetic learning-trace dataset with the exact column schema of the
Duolingo Half-Life Regression dataset (settles.acl16.learning_traces.13m.csv).

Why: the real 13M-row file must be downloaded manually
(https://github.com/duolingo/halflife-regression). Every downstream script works
on either file, so the team can develop and test before the real data is in place.

Usage:
    python -m data_pipeline.generate_synthetic --users 800 --items 300 --out data/raw/synthetic_traces.csv
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from .memory_model import recall_probability, true_half_life

DAY = 86400


def generate(n_users=800, n_items=300, events_per_user=(40, 160), seed=7,
             start_ts=1_362_000_000):
    rng = np.random.default_rng(seed)
    item_diff = rng.normal(0, 0.5, n_items)
    ability = rng.normal(0, 0.7, n_users)          # personal forgetting-rate effect
    rows = []
    for u in range(n_users):
        n_events = rng.integers(*events_per_user)
        # each learner studies a subset of items
        items = rng.choice(n_items, size=min(n_items, rng.integers(8, 40)), replace=False)
        state = {}  # item -> [seen, correct, last_ts]
        # 12% of learners join late in the period -> genuine cold-start learners in the test split
        late = rng.random() < 0.12
        ts = start_ts + int(rng.uniform(75, 85) * DAY if late else rng.uniform(0, 30) * DAY)
        if late:
            n_events = rng.integers(10, 30)
        for _ in range(n_events):
            ts += int(rng.exponential(0.35 * DAY)) + 60
            it = int(rng.choice(items))
            if it not in state:
                # first exposure is a lesson, not a test: record it and move on
                state[it] = [1, 1, ts]
                continue
            seen, correct, last = state[it]
            delta = ts - last
            h = true_half_life(correct, seen - correct, item_diff[it], ability[u])
            p = float(recall_probability(delta / DAY, h))
            s_seen = int(rng.integers(1, 5))
            s_correct = int(rng.binomial(s_seen, p))
            hour = int((ts // 3600) % 24)
            rows.append({
                "p_recall": s_correct / s_seen,
                "timestamp": ts,
                "delta": delta,
                "user_id": f"u{u:05d}",
                "learning_language": "py",
                "ui_language": "en",
                "lexeme_id": f"i{it:04d}",
                "lexeme_string": f"concept_{it}",
                "history_seen": seen,
                "history_correct": correct,
                "session_seen": s_seen,
                "session_correct": s_correct,
                "_true_p": p,                       # kept for diagnostics only
                "_hour": hour,
            })
            state[it] = [seen + s_seen, correct + s_correct, ts]
    df = pd.DataFrame(rows)
    truth = {
        "item_difficulty": {f"i{i:04d}": float(d) for i, d in enumerate(item_diff)},
        "learner_ability": {f"u{u:05d}": float(a) for u, a in enumerate(ability)},
    }
    return df, truth


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--users", type=int, default=800)
    ap.add_argument("--items", type=int, default=300)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default="data/raw/synthetic_traces.csv")
    a = ap.parse_args()
    df, truth = generate(a.users, a.items, seed=a.seed)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.drop(columns=["_hour"]).to_csv(out, index=False)
    pd.Series(truth["learner_ability"]).to_csv(out.with_suffix(".abilities.csv"), header=["ability"])
    print(f"wrote {len(df):,} events for {df.user_id.nunique()} learners -> {out}")


if __name__ == "__main__":
    main()
