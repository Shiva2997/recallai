import math

import numpy as np
import pytest

from data_pipeline.generate_synthetic import generate
from data_pipeline.preprocess import (add_basic_features, attach_difficulty, chronological_split, clean,
                                      item_difficulty_table)
from ml_model.models import FixedHalfLife, HalfLifeRegression, PersonalizedHLR
from ml_model.online import OnlinePredictor, Review
from scheduler.adaptive import ConceptState, next_interval, plan_today, priority, relearn_due, status
from scheduler.sm2 import SM2State, quality_from_answer, sm2_update


@pytest.fixture(scope="module")
def splits():
    df, truth = generate(n_users=150, n_items=60, seed=1)
    df, _ = clean(df)
    df = add_basic_features(df)
    tr, va, te = chronological_split(df)
    table, _ = item_difficulty_table(tr)
    return [attach_difficulty(x, table) for x in (tr, va, te)] + [truth]


def test_split_is_chronological(splits):
    tr, va, te, _ = splits
    assert tr.timestamp.max() <= va.timestamp.min()
    assert va.timestamp.max() <= te.timestamp.min()


def test_hlr_beats_generic_curve(splits):
    tr, _, te, _ = splits
    mae = lambda m: np.mean(np.abs(m.fit(tr).predict(te) - te.p_recall.values))  # noqa: E731
    assert mae(HalfLifeRegression()) < mae(FixedHalfLife())


def test_personalized_recovers_learner_effects(splits):
    tr, _, _, truth = splits
    m = PersonalizedHLR().fit(tr)
    users = list(m.user_bias)
    est = np.array([m.user_bias[u] for u in users])
    true = np.array([truth["learner_ability"][u] for u in users])
    assert np.corrcoef(est, true)[0, 1] > 0.6
    # cold-start learner falls back to population prior with prior-level uncertainty
    new = tr.head(3).assign(user_id="brand_new")
    p, p_low, sd = m.predict_with_uncertainty(new)
    assert np.all(sd == pytest.approx(m.tau)) and np.all(p_low <= p)


def test_online_fit_detects_fast_forgetter():
    pred = OnlinePredictor({"theta": [1.0, 1.0, -0.4, -0.5], "tau": 0.8})
    assert pred.fit_user([]) == (0.0, 0.8)
    fails = [Review(0.5, 2, 0, 0.0, 0) for _ in range(15)]
    wins = [Review(6.0, 2, 0, 0.0, 1) for _ in range(15)]
    b_fail, sd_fail = pred.fit_user(fails)
    b_win, _ = pred.fit_user(wins)
    assert b_fail < 0 < b_win
    assert sd_fail < 0.8      # more data -> less uncertainty than the prior


def test_sm2_sequence():
    s = SM2State()
    intervals = []
    for _ in range(3):
        s = sm2_update(s, 5)
        intervals.append(s.interval)
    assert intervals[:2] == [1.0, 6.0] and intervals[2] > 6
    assert sm2_update(s, 1).interval == 1.0
    assert quality_from_answer(False) == 2 and quality_from_answer(True, 3) == 5


def test_threshold_interval_formula():
    assert next_interval(10, 0.5) == pytest.approx(10)
    assert next_interval(10, 0.8) == pytest.approx(-10 * math.log2(0.8))
    # uncertainty shortens the interval
    assert next_interval(10, 0.8, log2_sd=0.5) < next_interval(10, 0.8)


def test_priority_status_and_plan():
    a = ConceptState(1, "Recursion", 0.35, 2.0, 0, 5)
    b = ConceptState(2, "Loops", 0.88, 9.0, 0, 1)
    c = ConceptState(3, "Arrays", 0.71, 4.0, 0, 2)
    assert status(0.35) == "high" and status(0.71) == "due" and status(0.9) == "ok"
    assert priority(a) > priority(c) > priority(b) == 0
    today, overflow = plan_today([b, c, a], daily_limit=1)
    assert [x.name for x in today] == ["Recursion"] and [x.name for x in overflow] == ["Arrays"]
    assert relearn_due(0.0, 0.1) and not relearn_due(0.0, 0.01) and not relearn_due(1.0, 5)
