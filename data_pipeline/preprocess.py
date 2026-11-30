"""Cleaning, feature engineering and leakage-free chronological splits.
Owner: Member 3.

Works on the real Duolingo file (raw or .gz) or the synthetic file - same schema.

Usage:
    python -m data_pipeline.preprocess --input data/raw/synthetic_traces.csv
    python -m data_pipeline.preprocess --input data/raw/settles.acl16.learning_traces.13m.csv.gz --sample-users 20000
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

DAY = 86400.0
MIN_H, MAX_H = 15 / (60 * 24), 274.0
REQUIRED = ["p_recall", "timestamp", "delta", "user_id", "lexeme_id",
            "history_seen", "history_correct"]
FEATURES = ["bias", "sqrt_correct", "sqrt_wrong", "item_difficulty"]


def load(path, sample_users=None, seed=0):
    df = pd.read_csv(path)
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"missing columns: {missing}")
    if sample_users:
        rng = np.random.default_rng(seed)
        users = df.user_id.unique()
        keep = rng.choice(users, size=min(sample_users, len(users)), replace=False)
        df = df[df.user_id.isin(keep)]
    return df


def clean(df):
    before = len(df)
    df = df.dropna(subset=REQUIRED).copy()
    df = df[(df.delta > 0) & df.p_recall.between(0, 1)]
    df = df[(df.history_seen >= 1) & (df.history_correct >= 0)
            & (df.history_correct <= df.history_seen)]
    df = df.drop_duplicates()
    report = {"rows_in": int(before), "rows_out": int(len(df)),
              "dropped": int(before - len(df))}
    return df.sort_values("timestamp").reset_index(drop=True), report


def add_basic_features(df):
    df = df.copy()
    df["t_days"] = df.delta / DAY
    df["history_wrong"] = df.history_seen - df.history_correct
    df["sqrt_correct"] = np.sqrt(1 + df.history_correct)
    df["sqrt_wrong"] = np.sqrt(1 + df.history_wrong)
    df["bias"] = 1.0
    df["hour"] = (df.timestamp // 3600 % 24).astype(int)
    # observed half-life target used by HLR's second loss term
    p = df.p_recall.clip(0.0001, 0.9999)
    df["h_target"] = (-df.t_days / np.log2(p)).clip(MIN_H, MAX_H)
    df["recalled"] = (df.p_recall >= 0.5).astype(int)
    return df


def chronological_split(df, train=0.8, valid=0.1):
    """Split by time so that the model never sees the future (no leakage)."""
    t1, t2 = df.timestamp.quantile([train, train + valid])
    return (df[df.timestamp <= t1].copy(),
            df[(df.timestamp > t1) & (df.timestamp <= t2)].copy(),
            df[df.timestamp > t2].copy())


def item_difficulty_table(train, prior_strength=20):
    """Smoothed (empirical-Bayes) error rate per item, estimated on TRAIN ONLY."""
    global_err = 1 - train.p_recall.mean()
    g = train.groupby("lexeme_id").p_recall.agg(["sum", "count"])
    err = ((g["count"] - g["sum"]) + prior_strength * global_err) / (g["count"] + prior_strength)
    # centre and scale so 0 = average item; positive = harder
    diff = (err - global_err) / max(err.std(), 1e-6)
    return diff.to_dict(), float(global_err)


def attach_difficulty(df, table):
    df = df.copy()
    df["item_difficulty"] = df.lexeme_id.map(table).fillna(0.0)
    return df


def build(input_path, out_dir="data/processed", sample_users=None):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    df, report = clean(load(input_path, sample_users))
    df = add_basic_features(df)
    tr, va, te = chronological_split(df)
    table, global_err = item_difficulty_table(tr)
    tr, va, te = (attach_difficulty(x, table) for x in (tr, va, te))
    for name, part in (("train", tr), ("valid", va), ("test", te)):
        part.to_parquet(out / f"{name}.parquet") if _has_parquet() else part.to_csv(out / f"{name}.csv", index=False)
    report.update({"train": len(tr), "valid": len(va), "test": len(te),
                   "learners": int(df.user_id.nunique()), "items": int(df.lexeme_id.nunique()),
                   "global_error_rate": global_err})
    (out / "preprocess_report.json").write_text(json.dumps(report, indent=2))
    return tr, va, te, report


def load_split(name, out_dir="data/processed"):
    p = Path(out_dir)
    return pd.read_parquet(p / f"{name}.parquet") if (p / f"{name}.parquet").exists() \
        else pd.read_csv(p / f"{name}.csv")


def _has_parquet():
    try:
        import pyarrow  # noqa: F401
        return True
    except ImportError:
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="data/raw/synthetic_traces.csv")
    ap.add_argument("--out", default="data/processed")
    ap.add_argument("--sample-users", type=int, default=None)
    a = ap.parse_args()
    *_, report = build(a.input, a.out, a.sample_users)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
