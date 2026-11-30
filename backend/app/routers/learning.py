"""Subjects, quizzes, review logging, predictions, revision plan and analytics."""
import random
import uuid
from collections import defaultdict
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..memory_service import forgetting_curve, refresh_memory
from ..models import LearnerMemory, Question, ReviewEvent, Subject, Topic, User, now
from ..schemas import AnswerResult, QuestionOut, ReviewIn, ReviewOut, TopicMemory
from ..security import current_user

router = APIRouter()
DUE = ("high", "due", "relearn")


def _q_out(q: Question) -> QuestionOut:
    return QuestionOut(id=q.id, topic_id=q.topic_id, topic_name=q.topic.name,
                       prompt=q.prompt, options=q.options)


@router.get("/subjects", tags=["content"])
def subjects(db: Session = Depends(get_db)):
    return [{"id": s.id, "name": s.name, "description": s.description,
             "topics": [{"id": t.id, "name": t.name, "difficulty": t.difficulty,
                         "questions": len(t.questions)} for t in s.topics]}
            for s in db.execute(select(Subject)).scalars()]


@router.get("/quiz/questions", response_model=list[QuestionOut], tags=["quiz"])
def quiz_questions(topic_id: int | None = None, subject_id: int | None = None,
                   limit: int = Query(10, ge=1, le=50), db: Session = Depends(get_db),
                   _: User = Depends(current_user)):
    stmt = select(Question).join(Topic)
    if topic_id:
        stmt = stmt.where(Question.topic_id == topic_id)
    elif subject_id:
        stmt = stmt.where(Topic.subject_id == subject_id)
    else:
        raise HTTPException(400, "Provide topic_id or subject_id")
    qs = list(db.execute(stmt).scalars())
    if not qs:
        raise HTTPException(404, "No questions found")
    random.shuffle(qs)
    return [_q_out(q) for q in qs[:limit]]


@router.get("/quiz/revision", response_model=list[QuestionOut], tags=["quiz"])
def revision_quiz(per_topic: int = Query(2, ge=1, le=5), user: User = Depends(current_user),
                  db: Session = Depends(get_db)):
    """Personalised revision quiz built from today's highest-priority concepts."""
    plan = [t for t in refresh_memory(db, user) if t["status"] in DUE]
    plan.sort(key=lambda t: t["priority"], reverse=True)
    out = []
    for t in plan[: user.daily_limit]:
        qs = list(db.execute(select(Question).where(Question.topic_id == t["topic_id"])).scalars())
        random.shuffle(qs)
        out += [_q_out(q) for q in qs[:per_topic]]
    return out


@router.post("/reviews", response_model=ReviewOut, tags=["reviews"])
def submit_reviews(body: ReviewIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    session_id = uuid.uuid4().hex
    results, ts = [], now()
    touched = set()
    for a in body.answers:
        q = db.get(Question, a.question_id)
        if q is None:
            raise HTTPException(404, f"Question {a.question_id} not found")
        if a.selected_index >= len(q.options):
            raise HTTPException(422, f"selected_index out of range for question {q.id}")
        ok = a.selected_index == q.answer_index
        db.add(ReviewEvent(user_id=user.id, topic_id=q.topic_id, question_id=q.id,
                           session_id=session_id, correct=ok,
                           response_time_ms=a.response_time_ms, created_at=ts))
        touched.add(q.topic_id)
        results.append(AnswerResult(question_id=q.id, correct=ok, answer_index=q.answer_index,
                                    explanation=q.explanation))
    db.commit()
    memory = refresh_memory(db, user)
    return ReviewOut(session_id=session_id, score=sum(r.correct for r in results), total=len(results),
                     results=results,
                     updated_topics=[TopicMemory(**m) for m in memory if m["topic_id"] in touched])


@router.get("/predictions", response_model=list[TopicMemory], tags=["predictions"])
def predictions(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [TopicMemory(**m) for m in refresh_memory(db, user)]


@router.get("/predictions/curve/{topic_id}", tags=["predictions"])
def curve(topic_id: int, days: int = Query(14, ge=1, le=60), user: User = Depends(current_user),
          db: Session = Depends(get_db)):
    if not db.get(Topic, topic_id):
        raise HTTPException(404, "Topic not found")
    return forgetting_curve(user, db, topic_id, days)


@router.get("/revision/today", tags=["revision"])
def revision_today(user: User = Depends(current_user), db: Session = Depends(get_db)):
    mem = [m for m in refresh_memory(db, user) if m["status"] != "new"]
    due = sorted([m for m in mem if m["status"] in DUE], key=lambda m: -m["priority"])
    upcoming = sorted([m for m in mem if m["status"] == "ok"], key=lambda m: m["next_review_at"])
    return {"p_target": user.p_target, "daily_limit": user.daily_limit,
            "today": due[: user.daily_limit], "overflow": due[user.daily_limit:],
            "upcoming": upcoming}


@router.get("/analytics", tags=["analytics"])
def analytics(user: User = Depends(current_user), db: Session = Depends(get_db)):
    evs = list(db.execute(select(ReviewEvent).where(ReviewEvent.user_id == user.id)
                          .order_by(ReviewEvent.created_at)).scalars())
    mem = refresh_memory(db, user)
    studied = [m for m in mem if m["status"] != "new"]
    by_day = defaultdict(lambda: [0, 0, 0])
    by_topic = defaultdict(lambda: [0, 0])
    for e in evs:
        d = by_day[e.created_at.date().isoformat()]
        d[0] += e.correct; d[1] += 1; d[2] += e.response_time_ms
        by_topic[e.topic_id][0] += e.correct; by_topic[e.topic_id][1] += 1
    days = sorted(by_day)
    streak, d = 0, now().date()
    day_set = set(days)
    if d.isoformat() not in day_set:
        d -= timedelta(days=1)
    while d.isoformat() in day_set:
        streak += 1
        d -= timedelta(days=1)
    names = {m["topic_id"]: m["topic_name"] for m in mem}
    lm = db.get(LearnerMemory, user.id)
    return {
        "total_answers": len(evs),
        "accuracy": round(sum(e.correct for e in evs) / len(evs), 4) if evs else None,
        "streak_days": streak,
        "topics_studied": len(studied),
        "topics_total": len(mem),
        "mastered": sum(1 for m in studied if (m["half_life_days"] or 0) >= 7 and m["status"] == "ok"),
        "due_count": sum(1 for m in studied if m["status"] in DUE),
        "predicted_retention": round(sum(m["recall_now"] for m in studied) / len(studied), 4) if studied else None,
        "learner_profile": {"bias": lm.bias if lm else 0.0, "bias_sd": lm.bias_sd if lm else None,
                            "n_reviews": lm.n_reviews if lm else 0,
                            "forgetting_speed_vs_average": round(2 ** (-(lm.bias if lm else 0.0)), 3)},
        "daily": [{"date": k, "accuracy": round(by_day[k][0] / by_day[k][1], 4), "answers": by_day[k][1],
                   "avg_response_s": round(by_day[k][2] / by_day[k][1] / 1000, 2)} for k in days[-30:]],
        "topics": sorted([{"topic_id": t, "topic_name": names.get(t, str(t)), "accuracy": round(c / n, 4),
                           "answers": n} for t, (c, n) in by_topic.items()], key=lambda x: x["accuracy"]),
        "memory": studied,
    }
