"""Glue between the database, Member 4's predictor and Member 5's scheduler.

A learner's answers for one topic within one quiz submission form a "session"
(the same unit as a Duolingo learning trace). For every topic we rebuild
history_correct / history_wrong / last review time from review_events, fit the
learner's personal offset, then predict recall and the next review date.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ml_model.online import OnlinePredictor, Review
from scheduler.adaptive import RELEARN_DELAY_DAYS, ConceptState, next_interval, priority, relearn_due, status

from .models import LearnerMemory, Prediction, ReviewEvent, RevisionSchedule, Topic, User, now

PREDICTOR = OnlinePredictor()
DAY = 86400.0


def _sessions(db: Session, user_id: int):
    """topic_id -> list of (time, n_correct, n_total) in chronological order."""
    rows = db.execute(select(ReviewEvent).where(ReviewEvent.user_id == user_id)
                      .order_by(ReviewEvent.created_at)).scalars()
    grouped: dict[tuple[int, str], list[ReviewEvent]] = defaultdict(list)
    for ev in rows:
        grouped[(ev.topic_id, ev.session_id)].append(ev)
    by_topic: dict[int, list] = defaultdict(list)
    for (tid, _), evs in grouped.items():
        by_topic[tid].append((min(e.created_at for e in evs), sum(e.correct for e in evs), len(evs)))
    for v in by_topic.values():
        v.sort(key=lambda s: s[0])
    return by_topic


def refresh_memory(db: Session, user: User, at: datetime | None = None) -> list[dict]:
    """Recompute memory state. Concurrent requests for the same learner can race on
    the unique rows; the loser rolls back and recomputes (the result is identical)."""
    for attempt in range(3):
        try:
            return _refresh(db, user, at or now())
        except IntegrityError:
            db.rollback()
            if attempt == 2:
                raise


def _refresh(db: Session, user: User, at: datetime) -> list[dict]:
    topics = {t.id: t for t in db.execute(select(Topic)).scalars()}
    sessions = _sessions(db, user.id)

    # 1) fit the learner's personal forgetting-rate offset from all repeat sessions
    reviews, state = [], {}
    for tid, sess in sessions.items():
        c = w = 0
        last = None
        for ts, nc, n in sess:
            if last is not None:
                reviews.append(Review((ts - last).total_seconds() / DAY, c, w,
                                      topics[tid].difficulty, nc / n))
            c, w, last, last_acc = c + nc, w + (n - nc), ts, nc / n
        state[tid] = (c, w, last, last_acc)
    bias, sd = PREDICTOR.fit_user(reviews)
    mem = db.get(LearnerMemory, user.id) or LearnerMemory(user_id=user.id)
    mem.bias, mem.bias_sd, mem.n_reviews, mem.updated_at = bias, sd, len(reviews), at
    db.merge(mem)

    # 2) per-topic prediction + schedule
    db.execute(delete(Prediction).where(Prediction.user_id == user.id))
    db.execute(delete(RevisionSchedule).where(RevisionSchedule.user_id == user.id))
    out = []
    for tid, topic in topics.items():
        base = {"topic_id": tid, "topic_name": topic.name, "subject_id": topic.subject_id}
        if tid not in state:
            out.append({**base, "status": "new", "recall_now": None, "recall_low": None,
                        "half_life_days": None, "next_review_at": None, "priority": 0.0,
                        "correct": 0, "wrong": 0, "last_review_at": None})
            continue
        c, w, last, last_acc = state[tid]
        h = PREDICTOR.half_life(c, w, topic.difficulty, bias)
        elapsed = max((at - last).total_seconds() / DAY, 0.0)
        p = 2 ** (-elapsed / h)
        p_low = 2 ** (-elapsed / (h * 2 ** (-sd)))
        interval = next_interval(h, user.p_target, sd, k=1.0)
        # status/priority use the same pessimistic (uncertainty-adjusted) recall as the
        # review date, so "due" and next_review_at always agree
        cs = ConceptState(tid, topic.name, p_low, h, 0.0, elapsed)
        st, pr = status(p_low, user.p_target), priority(cs, user.p_target)
        nxt = last + timedelta(days=interval)
        if last_acc < 0.5:                       # failed last time -> relearning step
            nxt = min(nxt, last + timedelta(days=RELEARN_DELAY_DAYS))
            if relearn_due(last_acc, elapsed):
                st, pr = ("relearn" if st == "ok" else st), max(pr, 0.5)
        db.add(Prediction(user_id=user.id, topic_id=tid, recall=p, half_life_days=h, computed_at=at))
        db.add(RevisionSchedule(user_id=user.id, topic_id=tid, next_review_at=nxt, priority=pr, status=st))
        out.append({**base, "status": st, "recall_now": round(p, 4), "recall_low": round(p_low, 4),
                    "half_life_days": round(h, 3), "next_review_at": nxt, "priority": pr,
                    "correct": c, "wrong": w, "last_review_at": last})
    db.commit()
    return out


def forgetting_curve(user: User, db: Session, topic_id: int, days: int = 14, at=None):
    mem = db.get(LearnerMemory, user.id)
    bias = mem.bias if mem else 0.0
    topic = db.get(Topic, topic_id)
    s = _sessions(db, user.id).get(topic_id, [])
    c = sum(x[1] for x in s)
    w = sum(x[2] - x[1] for x in s)
    h_personal = PREDICTOR.half_life(c, w, topic.difficulty, bias)
    h_population = PREDICTOR.half_life(c, w, topic.difficulty, 0.0)
    pts = [{"day": d / 2, "personal": round(2 ** (-(d / 2) / h_personal), 4),
            "population": round(2 ** (-(d / 2) / h_population), 4)} for d in range(days * 2 + 1)]
    return {"topic_id": topic_id, "topic_name": topic.name, "half_life_personal": h_personal,
            "half_life_population": h_population, "learner_bias": bias, "points": pts}
