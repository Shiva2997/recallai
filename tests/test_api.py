import os
from datetime import timedelta

import pytest

os.environ["DATABASE_URL"] = "sqlite:///./test_recallai.db"

from fastapi.testclient import TestClient  # noqa: E402

from backend.app.database import SessionLocal, engine  # noqa: E402
from backend.app.main import app  # noqa: E402
from backend.app.models import Question, ReviewEvent  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c
    engine.dispose()
    if os.path.exists("test_recallai.db"):
        os.remove("test_recallai.db")


@pytest.fixture(scope="module")
def auth(client):
    r = client.post("/auth/register", json={"name": "Asha", "email": "asha@example.com", "password": "secret123"})
    assert r.status_code == 201
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_auth_flow(client, auth):
    assert client.post("/auth/register", json={"name": "x", "email": "asha@example.com",
                                               "password": "secret123"}).status_code == 409
    assert client.post("/auth/login", json={"email": "asha@example.com", "password": "nope"}).status_code == 401
    assert client.post("/auth/login", json={"email": "ASHA@example.com", "password": "secret123"}).status_code == 200
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer junk"}).status_code == 401
    assert client.get("/auth/me", headers=auth).json()["email"] == "asha@example.com"


def test_subjects_and_quiz_hide_answers(client, auth):
    subs = client.get("/subjects").json()
    assert {s["name"] for s in subs} == {"Python Programming", "Data Structures & Algorithms"}
    qs = client.get("/quiz/questions", params={"topic_id": 1, "limit": 3}, headers=auth).json()
    assert len(qs) == 3 and all("answer_index" not in q for q in qs)
    assert client.get("/quiz/questions", headers=auth).status_code == 400


def test_review_cycle_updates_memory(client, auth):
    with SessionLocal() as db:
        qs = db.query(Question).filter(Question.topic_id == 1).all()
    answers = [{"question_id": q.id, "selected_index": q.answer_index, "response_time_ms": 4000} for q in qs]
    r = client.post("/reviews", json={"answers": answers}, headers=auth)
    assert r.status_code == 200
    body = r.json()
    assert body["score"] == body["total"] == len(qs)
    t = body["updated_topics"][0]
    assert t["topic_id"] == 1 and t["half_life_days"] > 0 and t["status"] == "ok"

    # age the history by 20 days -> the concept should now be due
    with SessionLocal() as db:
        for ev in db.query(ReviewEvent).all():
            ev.created_at -= timedelta(days=20)
        db.commit()
    plan = client.get("/revision/today", headers=auth).json()
    assert [x["topic_id"] for x in plan["today"]] == [1]
    assert plan["today"][0]["recall_now"] < 0.8
    rq = client.get("/quiz/revision", headers=auth).json()
    assert rq and all(q["topic_id"] == 1 for q in rq)


def test_failed_concept_enters_relearning(client, auth):
    with SessionLocal() as db:
        q = db.query(Question).filter(Question.topic_id == 2).first()
    wrong = (q.answer_index + 1) % len(q.options)
    client.post("/reviews", json={"answers": [{"question_id": q.id, "selected_index": wrong,
                                               "response_time_ms": 9000}]}, headers=auth)
    with SessionLocal() as db:
        for ev in db.query(ReviewEvent).filter(ReviewEvent.topic_id == 2).all():
            ev.created_at -= timedelta(hours=2)
        db.commit()
    preds = {p["topic_id"]: p for p in client.get("/predictions", headers=auth).json()}
    assert preds[2]["status"] in ("high", "due", "relearn")


def test_validation_and_analytics(client, auth):
    assert client.post("/reviews", json={"answers": []}, headers=auth).status_code == 422
    assert client.post("/reviews", json={"answers": [{"question_id": 99999, "selected_index": 0,
                                                      "response_time_ms": 1}]}, headers=auth).status_code == 404
    a = client.get("/analytics", headers=auth).json()
    assert a["total_answers"] >= 5 and 0 <= a["accuracy"] <= 1 and a["topics_studied"] == 2
    c = client.get("/predictions/curve/1", headers=auth).json()
    assert c["points"][0]["personal"] == 1.0 and len(c["points"]) == 29
    r = client.put("/users/me/preferences", json={"p_target": 0.9, "daily_limit": 5}, headers=auth)
    assert r.json()["p_target"] == 0.9
    assert client.put("/users/me/preferences", json={"p_target": 1.5}, headers=auth).status_code == 422
