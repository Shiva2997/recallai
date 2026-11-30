"""Seed subjects/topics/questions, and optionally a demo learner with 3 weeks of history.

    python -m backend.app.seed --demo        # creates demo@recallai.dev / demo1234
"""
import argparse
import json
import random
import uuid
from datetime import timedelta
from pathlib import Path

from sqlalchemy import select

from data_pipeline.memory_model import recall_probability, true_half_life

from .database import Base, SessionLocal, engine
from .models import Question, ReviewEvent, Subject, Topic, User, now
from .security import hash_password

CONTENT = Path(__file__).with_name("seed_content.json")


def seed_content(db):
    if db.scalar(select(Subject).limit(1)):
        return False
    data = json.loads(CONTENT.read_text())
    for s in data["subjects"]:
        subj = Subject(name=s["name"], description=s["description"])
        db.add(subj)
        for i, t in enumerate(s["topics"]):
            topic = Topic(subject=subj, name=t["name"], difficulty=t["difficulty"], position=i)
            db.add(topic)
            for q in t["questions"]:
                db.add(Question(topic=topic, prompt=q["q"], options=q["o"], answer_index=q["a"],
                                explanation=q["e"]))
    db.commit()
    return True


def seed_demo_user(db, email="demo@recallai.dev", password="demo1234", ability=-0.3, days=21, seed=3):
    """A learner who forgets a little faster than average, simulated with the ground-truth model."""
    if db.scalar(select(User).where(User.email == email)):
        return None
    rng = random.Random(seed)
    user = User(name="Demo Student", email=email, password_hash=hash_password(password))
    db.add(user)
    db.flush()
    subj = db.scalar(select(Subject).where(Subject.name == "Python Programming"))
    start = now() - timedelta(days=days)
    state = {}
    for day in range(days):
        for topic in subj.topics:
            if topic.position > day // 2 + 2:        # topics are introduced gradually
                continue
            c, w, last = state.get(topic.id, (0, 0, None))
            if last is not None:
                h = float(true_half_life(c, w, topic.difficulty, ability))
                p = float(recall_probability((day - last), h))
                if p > 0.75 or rng.random() < 0.35:   # imperfect study habits
                    continue
            else:
                p = 0.75
            ts = start + timedelta(days=day, hours=rng.randint(8, 21), minutes=rng.randint(0, 59))
            sid = uuid.uuid4().hex
            for q in rng.sample(topic.questions, k=min(2, len(topic.questions))):
                ok = rng.random() < p
                c, w = c + ok, w + (not ok)
                db.add(ReviewEvent(user_id=user.id, topic_id=topic.id, question_id=q.id, session_id=sid,
                                   correct=ok, response_time_ms=rng.randint(3000, 25000), created_at=ts))
            state[topic.id] = (c, w, day)
    db.commit()
    return user


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args()
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        print("content seeded" if seed_content(db) else "content already present")
        if a.demo:
            u = seed_demo_user(db)
            print("demo user: demo@recallai.dev / demo1234" if u else "demo user already exists")
