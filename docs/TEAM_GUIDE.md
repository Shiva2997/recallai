# Team guide — who owns what

Every module already works end to end. Each member's job is now to **understand, own, extend
and evaluate** their module, and write their report chapter. Work on a personal branch
(`member1-frontend`, …) and merge through pull requests. CI (`.github/workflows/ci.yml`) runs the
tests on every PR.

---

## Member 1 — Frontend & visualisation (`frontend/`)

**Already built:** the Login/Register, Dashboard, Subjects, Quiz (with per-question response-time
tracking), Revision planner, Analytics (personalised vs average forgetting curve, recall per
concept, accuracy per topic, study activity) and Profile (target recall slider, daily limit) pages.

| File | Purpose |
|---|---|
| `src/App.jsx` | routes + auth context |
| `src/api/client.js` | Axios instance, JWT header, 401 handling |
| `src/components/QuizRunner.jsx` | shared quiz engine (timing, submit, results) |
| `src/pages/*.jsx` | the 7 pages |

**Extend next:** flashcard mode, dark mode, a streak calendar heatmap, onboarding for new users,
component tests with React Testing Library, an optional move to Tailwind CSS, and code-splitting
Recharts (the build warns about the bundle size).
**Viva demo:** register a new user → diagnostic quiz → show how the revision plan and curve change.

## Member 2 — Backend, database & deployment (`backend/`, Docker, CI)

**Already built:** 8 tables (`users, subjects, topics, questions, review_events, learner_memory,
predictions, revision_schedule`), JWT auth with PBKDF2 password hashing, validation, and these endpoints:

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/auth/register`, `/auth/login` | returns JWT + user |
| GET | `/auth/me` | current user |
| PUT | `/users/me/preferences` | target recall, daily limit, name |
| GET | `/subjects` | subjects + topics |
| GET | `/quiz/questions?topic_id=` / `?subject_id=` | questions (answers hidden) |
| GET | `/quiz/revision` | personalised revision quiz |
| POST | `/reviews` | log answers, re-fit learner, return updated memory |
| GET | `/predictions` | recall / half-life / status for every topic |
| GET | `/predictions/curve/{topic_id}` | personal vs population forgetting curve |
| GET | `/revision/today` | today's plan, overflow, upcoming |
| GET | `/analytics` | accuracy, streak, retention, learner profile, daily stats |

The core logic is in `memory_service.py`: it rebuilds sessions from `review_events`, calls Member 4's
predictor, and calls Member 5's scheduler.

**Extend next:** Alembic migrations, rate limiting, refresh tokens, an admin endpoint to add
questions, caching `refresh_memory`, deploying to Render/Railway, and Postman collection exports.
**Viva demo:** Swagger UI at `/docs`, docker-compose with PostgreSQL, CI passing.

## Member 3 — Data engineering & evaluation (`data_pipeline/`)

**Already built:** a synthetic generator with the exact Duolingo schema and known ground truth,
cleaning, features, a **chronological** split, item difficulty learned on the train split only
(no leakage), EDA figures, and an evaluation framework (MAE, AUC, log-loss, Brier, calibration,
cold-start subset).

**Extend next (your main work):**
1. Download the real Duolingo data and re-run everything on a 20k-user sample, then on the full data.
2. Add features: time of day, study streak, lexeme/part-of-speech and session context.
3. Test statistical significance (bootstrap confidence intervals on the metric differences).
4. Try a fallback dataset (MaiMemo / EdNet) for a generalisation study.
5. Track runs with MLflow (`requirements-research.txt`).
6. Document dataset limitations: language learning ≠ programming, and Duolingo gives recall *rates*, not binary answers.

## Member 4 — ML & personalised forgetting curve (`ml_model/`)

**Already built:** 5 models behind one `fit/predict` interface. The personalised HLR is a
hierarchical model (learner random effect, MAP + empirical-Bayes τ). It handles cold start with
the population prior and gives Laplace posterior uncertainty. There is also an online per-learner
fitter used by the live app, and a JSON export loaded by the API.

**Extend next (your main work):**
1. A full Bayesian version in **PyMC** (NUTS), compared with the MAP version; check ArviZ diagnostics.
2. Item-level random effects as well as learner effects.
3. Calibration analysis (reliability diagrams per learner group).
4. A learning curve: how many reviews before personalisation beats the population model?
5. Optional: an FSRS-style stability/difficulty model as an extra baseline.

## Member 5 — Adaptive scheduling & optimisation (`scheduler/`)

**Already built:** SM-2, a recall-threshold scheduler, uncertainty-aware intervals, a priority
score, a daily budget planner, a relearning step, and an offline simulator comparing 5 policies
plus a target-recall sweep.

**Extend next (your main work):**
1. A fixed-workload comparison: tune each policy to the same number of reviews, then compare recall.
2. Add a spacing effect to the simulator's true memory model (h grows more when reviewed at lower recall), and re-check conclusions.
3. Study-time optimisation: choose which items to review under a minutes-per-day budget (knapsack).
4. Optional: a Gymnasium environment + Stable-Baselines3 agent, or a contextual bandit for choosing P_target.
5. A sensitivity analysis over learner ability spread and model mis-specification.

---

## Shared responsibilities

- Each member writes their own report chapter (method → implementation → results → limitations).
- Keep tests green; add tests for anything new.
- Weekly integration on `main`, with demo-able progress at weeks 4, 8, 12 and 16.

## Honest limitations to state in the report

- The current results are on **synthetic** data. Real-data results are required before final claims.
- The primary dataset is language learning, while the demo content is programming.
- Simulated gains ≠ real learning gains (that needs a controlled study).
- Personalised spaced repetition is an established research area (HLR, FSRS). The contribution is
  the combination: hierarchical personalisation, cold-start priors, uncertainty-aware scheduling,
  and a full evaluation.
