# RecallAI — Personalized Learning & Adaptive Spaced Repetition

An AI-powered learning platform that learns **how fast each student forgets** and
decides **what to revise and when**.

| Core question | Component | Where |
|---|---|---|
| *What will the student forget?* | Personalised Half-Life Regression (hierarchical, with uncertainty) | `ml_model/` |
| *What should they revise, and when?* | Recall-threshold adaptive scheduler (+ SM-2 baseline, simulator) | `scheduler/` |

```
React (frontend/) ──► FastAPI (backend/) ──► PostgreSQL / SQLite
                           │
                           ├── ml_model/online.py    personalised recall prediction
                           └── scheduler/adaptive.py  priorities + next-review dates
data_pipeline/ ──► trains ml_model/ ──► ml_model/artifacts/model.json (loaded by the API)
```

---

## Quick start (local, ~5 minutes)

Prerequisites: Python 3.11+, Node 18+.

```bash
# 1. Python deps (from the repo root)
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. Train the model (synthetic data; see "Using the real Duolingo dataset" below)
python -m data_pipeline.generate_synthetic
python -m data_pipeline.preprocess
python -m data_pipeline.evaluate          # writes ml_model/artifacts/model.json + reports/

# 3. Backend  ->  http://localhost:8000/docs  (interactive API docs)
python -m backend.app.seed --demo         # question bank + demo learner with 3 weeks of history
uvicorn backend.app.main:app --reload

# 4. Frontend (new terminal)  ->  http://localhost:5173
cd frontend && npm install && npm run dev
```

Log in with **demo@recallai.dev / demo1234**, or register a new account (a new account is a
genuine cold-start user: it starts on the population prior).

### With Docker (PostgreSQL)
```bash
docker compose up --build       # frontend http://localhost:3000 , API http://localhost:8000/docs
```

### Tests
```bash
pytest                          # 12 tests: pipeline, models, scheduler, full API flow
cd frontend && npm test         # frontend unit tests
```

### Research experiments
```bash
python -m data_pipeline.eda                 # EDA figures -> reports/figures/
python -m data_pipeline.evaluate            # model comparison -> reports/model_comparison.json
python -m scheduler.simulator               # scheduling simulation (~2-3 min)
```

---

## Results so far (synthetic data — re-run on Duolingo data for the report)

**Recall prediction** (chronological test split, 5,437 events; 739 from cold-start learners):

| Model | MAE ↓ | AUC ↑ | Log-loss ↓ | Brier ↓ |
|---|---|---|---|---|
| Mean baseline | 0.395 | 0.500 | 0.686 | 0.185 |
| Generic forgetting curve | 0.264 | 0.838 | 0.535 | 0.117 |
| Logistic regression | 0.211 | 0.909 | 0.446 | 0.083 |
| Half-Life Regression | 0.202 | 0.904 | 0.460 | 0.087 |
| **Personalised HLR (hierarchical)** | **0.197** | **0.915** | **0.447** | **0.083** |

Estimated learner effects correlate **r = 0.88** with the true hidden forgetting rates.
For cold-start learners the personalised model equals population HLR, as designed.

**Scheduling simulation** (100 simulated learners × 60 items × 60 days, same daily budget):

| Policy | Reviews / learner | Mean recall (days 15-60) | Reviews per retained item ↓ |
|---|---|---|---|
| Fixed 1-3-7-14-30 | 745 | 0.688 | 41.8 |
| SM-2 | 774 | 0.674 | 37.2 |
| Adaptive (population) | 840 | 0.799 | 32.2 |
| Adaptive (personalised) | 950 | 0.843 | 25.0 |
| **Adaptive (personalised + uncertainty)** | 983 | **0.855** | **24.0** |

At a target of P = 0.6, the adaptive scheduler uses **fewer reviews than SM-2 (715 vs 774) and
still gets higher recall (0.73 vs 0.67)**. See `reports/figures/scheduling_comparison.png`.

> These numbers come from synthetic data whose memory model is in the same family as HLR,
> so the results are optimistic. Offline simulation cannot prove gains in real human memory.
> That claim needs a controlled user study.

---

## Using the real Duolingo dataset

1. Download `settles.acl16.learning_traces.13m.csv.gz` from
   <https://github.com/duolingo/halflife-regression> into `data/raw/`.
2. `python -m data_pipeline.preprocess --input data/raw/settles.acl16.learning_traces.13m.csv.gz --sample-users 20000`
3. `python -m data_pipeline.evaluate`, then restart the API so it loads the new `model.json`.

Start with a user sample (the full 12.9M rows works, but it's slow on a laptop). The schema is
identical to the synthetic file, so no code changes are needed.

---

## How the model works

**Half-Life Regression** (Settles & Meeder, 2016):

$$P(\text{recall}) = 2^{-t/h}, \qquad \log_2 h = \theta \cdot x + b_u$$

with features $x$ = [bias, √(1+correct), √(1+wrong), item difficulty] and a **learner effect**
$b_u \sim \mathcal N(0,\tau^2)$. It is fitted as a hierarchical model (MAP + empirical-Bayes $\tau$).

- **Cold start:** a new learner has $b_u = 0$, which is the population curve.
- **Online personalisation:** each quiz re-estimates $b_u$ from that learner's answers (`ml_model/online.py`).
- **Uncertainty:** a Laplace approximation gives the posterior sd of $b_u$. The scheduler plans
  on a pessimistic half-life $2^{\log_2 h - sd}$, so uncertain learners are reviewed sooner.

**Scheduler:** next review when predicted recall reaches the target:
$t_{next} = -h \log_2(P_{target})$. Concepts are ranked by priority, capped at the daily
limit, and failed concepts enter a 1-hour relearning step.

---

## Repository layout and owners

```
frontend/        Member 1  React + Recharts: login, dashboard, subjects, quiz, revision, analytics, profile
backend/         Member 2  FastAPI, SQLAlchemy (8 tables), JWT auth, seed data, Docker
data_pipeline/   Member 3  synthetic generator, cleaning, features, chrono split, EDA, evaluation
ml_model/        Member 4  baselines, HLR, personalised hierarchical HLR, online predictor
scheduler/       Member 5  SM-2, adaptive threshold scheduler, offline simulator
tests/           all       pytest suite
docs/            all       team guide, API reference, screenshots
reports/         generated results and figures
```

See **docs/TEAM_GUIDE.md** for each member's files, what is done, what to extend, and what to demo in the viva.
