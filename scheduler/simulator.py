"""Offline learning simulation: compare scheduling policies on simulated learners.
Owner: Member 5.

Each simulated learner has a hidden forgetting rate (data_pipeline.memory_model).
Every policy sees exactly the same learners, items and random outcomes, gets the
same daily review budget, and learns only from the quiz answers it observes.

Policies
  - Fixed 1-3-7-14-30          conventional fixed schedule
  - SM-2                        classic SuperMemo-2 baseline
  - Adaptive (population)       recall-threshold scheduler, no personalisation
  - Adaptive (personalised)     + online learner effect from OnlinePredictor
  - Adaptive (personalised+UQ)  + uncertainty-aware (pessimistic) intervals

Usage:  python -m scheduler.simulator --learners 150 --days 60
NOTE: an offline simulation cannot prove real gains in human memory - that
requires a controlled user study (see docs).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from data_pipeline.memory_model import recall_probability, true_half_life
from ml_model.online import OnlinePredictor, Review

from .adaptive import next_interval
from .sm2 import SM2State, sm2_update

FIXED = [1, 3, 7, 14, 30, 60]


class Item:
    __slots__ = ("idx", "difficulty", "est_difficulty", "correct", "wrong", "last", "sm2", "step")

    def __init__(self, idx, difficulty, est_difficulty, day):
        self.idx, self.difficulty, self.est_difficulty = idx, difficulty, est_difficulty
        self.correct, self.wrong, self.last = 1, 0, day
        self.sm2, self.step = SM2State(), 0


class Policy:
    name = "policy"

    def __init__(self, predictor=None, p_target=0.8, personalised=False, k=0.0):
        self.pred, self.p_target, self.personalised, self.k = predictor, p_target, personalised, k
        self.history: list[Review] = []
        self.bias, self.sd = 0.0, (predictor.tau if predictor else 0.0)

    # returns list of (priority, item)
    def due(self, items, day):
        raise NotImplementedError

    def observe(self, item, day, correct):
        if self.pred is not None:
            self.history.append(Review(day - item.last, item.correct, item.wrong,
                                       item.est_difficulty, int(correct)))


class FixedPolicy(Policy):
    name = "Fixed 1-3-7-14-30"

    def due(self, items, day):
        return [(day - it.last - FIXED[min(it.step, len(FIXED) - 1)], it) for it in items
                if day - it.last >= FIXED[min(it.step, len(FIXED) - 1)]]

    def observe(self, item, day, correct):
        item.step = item.step + 1 if correct else 0


class SM2Policy(Policy):
    name = "SM-2"

    def due(self, items, day):
        out = []
        for it in items:
            interval = it.sm2.interval or 1.0
            if day - it.last >= interval:
                out.append(((day - it.last) / interval, it))
        return out

    def observe(self, item, day, correct):
        item.sm2 = sm2_update(item.sm2, 4 if correct else 2)


class AdaptivePolicy(Policy):
    def __init__(self, predictor, p_target=0.8, personalised=True, k=0.0, label=None):
        super().__init__(predictor, p_target, personalised, k)
        self.name = label or f"Adaptive P={p_target}"

    def due(self, items, day):
        out = []
        b = self.bias if self.personalised else 0.0
        sd = self.sd if self.k else 0.0
        for it in items:
            h = self.pred.half_life(it.correct, it.wrong, it.est_difficulty, b)
            if day - it.last >= next_interval(h, self.p_target, sd, self.k, min_days=1):
                p = 2 ** (-(day - it.last) / h)
                out.append((self.p_target - p, it))
        return out

    def end_of_day(self, day):
        if self.personalised and self.history and day % 2 == 0:
            self.bias, self.sd = self.pred.fit_user(self.history[-600:])


def simulate(policy_factory, learners=150, days=60, new_per_day=4, intro_days=15,
             daily_limit=25, seed=11):
    rng_world = np.random.default_rng(seed)
    abilities = rng_world.normal(0, 0.7, learners)
    totals = {"reviews": 0, "recall_curve": np.zeros(days), "final_recall": [], "retained": 0,
              "items": 0}
    for li, ability in enumerate(abilities):
        rng = np.random.default_rng(seed * 1000 + li)          # common random numbers
        policy = policy_factory()
        items: list[Item] = []
        n_items = new_per_day * intro_days
        diffs = rng.normal(0, 0.5, n_items)
        est = diffs + rng.normal(0, 0.3, n_items)                # model's noisy difficulty estimate
        uniforms = rng.random(10_000)
        u_ptr = 0
        for day in range(days):
            due = sorted(policy.due(items, day), key=lambda x: x[0], reverse=True)[:daily_limit]
            for _, it in due:
                h = true_half_life(it.correct, it.wrong, it.difficulty, ability)
                p = float(recall_probability(day - it.last, h))
                correct = uniforms[u_ptr % len(uniforms)] < p
                u_ptr += 1
                policy.observe(it, day, correct)
                it.correct += int(correct)
                it.wrong += int(not correct)
                it.last = day
                totals["reviews"] += 1
            if day < intro_days:
                for j in range(new_per_day):
                    k = day * new_per_day + j
                    items.append(Item(k, diffs[k], est[k], day))
            if hasattr(policy, "end_of_day"):
                policy.end_of_day(day)
            if items:
                rec = [recall_probability(day + 0.5 - it.last,
                                          true_half_life(it.correct, it.wrong, it.difficulty, ability))
                       for it in items]
                totals["recall_curve"][day] += np.mean(rec) / learners
        final = [float(recall_probability(days - it.last,
                                          true_half_life(it.correct, it.wrong, it.difficulty, ability)))
                 for it in items]
        totals["final_recall"].extend(final)
        totals["retained"] += sum(p >= 0.8 for p in final)
        totals["items"] += len(items)
    return {
        "reviews_per_learner": totals["reviews"] / learners,
        "mean_recall_over_time": float(totals["recall_curve"][intro_days:].mean()),
        "final_mean_recall": float(np.mean(totals["final_recall"])),
        "retained_fraction": totals["retained"] / totals["items"],
        "reviews_per_retained_item": totals["reviews"] / max(totals["retained"], 1),
        "recall_curve": [round(float(x), 4) for x in totals["recall_curve"]],
    }


def run(learners=100, days=60, out="reports/scheduling_comparison.json"):
    pred = OnlinePredictor()
    policies = {
        "Fixed 1-3-7-14-30": lambda: FixedPolicy(),
        "SM-2": lambda: SM2Policy(),
        "Adaptive (population)": lambda: AdaptivePolicy(pred, 0.8, personalised=False),
        "Adaptive (personalised)": lambda: AdaptivePolicy(pred, 0.8, personalised=True),
        "Adaptive (personalised + uncertainty)": lambda: AdaptivePolicy(pred, 0.8, True, k=1.0),
    }
    results = {name: simulate(f, learners, days) for name, f in policies.items()}
    sweep = {}
    for pt in (0.6, 0.7, 0.8, 0.85, 0.9):
        r = simulate(lambda pt=pt: AdaptivePolicy(pred, pt, True), learners, days)
        sweep[str(pt)] = {k: v for k, v in r.items() if k != "recall_curve"}
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps({"policies": results, "target_sweep": sweep,
                                     "settings": {"learners": learners, "days": days}}, indent=2))
    _plot(results, sweep)
    return results, sweep


def _plot(results, sweep):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    colors = {"Fixed 1-3-7-14-30": "#9ca3af", "SM-2": "#d97706", "Adaptive (population)": "#0d9488",
              "Adaptive (personalised)": "#4f46e5", "Adaptive (personalised + uncertainty)": "#9333ea"}
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.2))
    for name, r in results.items():
        axes[0].plot(r["recall_curve"], label=name, color=colors.get(name))
    axes[0].set(xlabel="Day", ylabel="Mean true recall of studied items",
                title="Simulated retention over time")
    axes[0].legend(fontsize=7)
    xs = [v["reviews_per_learner"] for v in sweep.values()]
    ys = [v["mean_recall_over_time"] for v in sweep.values()]
    axes[1].plot(xs, ys, "-o", color=colors["Adaptive (personalised)"], label="Adaptive (personalised), P_target sweep")
    for k, x, y in zip(sweep, xs, ys):
        axes[1].annotate(k, (x, y), fontsize=7, xytext=(3, 3), textcoords="offset points")
    for name in ("SM-2", "Fixed 1-3-7-14-30"):
        r = results[name]
        axes[1].scatter(r["reviews_per_learner"], r["mean_recall_over_time"], s=60, label=name, zorder=3, color=colors[name])
    axes[1].set(xlabel="Reviews per learner (workload)", ylabel="Mean recall (days 15-60)",
                title="Workload vs retention trade-off")
    axes[1].legend(fontsize=7)
    fig.tight_layout()
    Path("reports/figures").mkdir(parents=True, exist_ok=True)
    fig.savefig("reports/figures/scheduling_comparison.png", dpi=130)
    plt.close(fig)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--learners", type=int, default=100)
    ap.add_argument("--days", type=int, default=60)
    ap.add_argument("--plot-only", action="store_true", help="re-draw figures from the saved JSON")
    a = ap.parse_args()
    if a.plot_only:
        saved = json.loads(Path("reports/scheduling_comparison.json").read_text())
        _plot(saved["policies"], saved["target_sweep"])
        raise SystemExit
    res, sw = run(a.learners, a.days)
    for n, r in res.items():
        print(f"{n:40s} reviews={r['reviews_per_learner']:7.1f}  recall={r['mean_recall_over_time']:.3f}  "
              f"final={r['final_mean_recall']:.3f}  reviews/retained={r['reviews_per_retained_item']:.2f}")
    print("target sweep:")
    for k, r in sw.items():
        print(f"  P={k}: reviews={r['reviews_per_learner']:.1f} recall={r['mean_recall_over_time']:.3f}")
