import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api, { errorMessage } from "../api/client";
import { useAuth } from "../App";
import { RecallBar, StatusBadge } from "../components/Common";
import QuizRunner from "../components/QuizRunner";
import { halfLifeText, pct, relativeTime } from "../utils";

export default function Revision() {
  const { user } = useAuth();
  const [plan, setPlan] = useState(null);
  const [questions, setQuestions] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.get("/revision/today").then((r) => setPlan(r.data)).catch((e) => setError(errorMessage(e)));
  }, []);

  const start = () =>
    api.get("/quiz/revision").then((r) => setQuestions(r.data)).catch((e) => setError(errorMessage(e)));

  if (error) return <div className="card error">{error}</div>;
  if (questions) return questions.length ? <QuizRunner questions={questions} title="Personalised revision" /> : <p>No revision needed.</p>;
  if (!plan) return <p className="muted">Loading…</p>;

  return (
    <div className="stack">
      <header className="page-head">
        <div>
          <h1>Revision planner</h1>
          <p className="muted">Concepts are scheduled when your predicted recall drops below {pct(plan.p_target)}. Daily limit: {plan.daily_limit}.</p>
        </div>
        {plan.today.length > 0 && <button className="btn" onClick={start}>Start today's session</button>}
      </header>

      <div className="card">
        <h3>Today ({plan.today.length})</h3>
        {plan.today.length === 0 ? <p className="muted">You're all caught up. <Link to="/subjects">Learn something new →</Link></p> : (
          <table>
            <thead><tr><th>Concept</th><th>Predicted recall</th><th>Half-life</th><th>Last reviewed</th><th>Priority</th></tr></thead>
            <tbody>
              {plan.today.map((t) => (
                <tr key={t.topic_id}>
                  <td><strong>{t.topic_name}</strong></td>
                  <td style={{ minWidth: 160 }}><RecallBar value={t.recall_now} target={user.p_target} /> {pct(t.recall_now)}</td>
                  <td>{halfLifeText(t.half_life_days)}</td>
                  <td>{relativeTime(t.last_review_at)}</td>
                  <td><StatusBadge status={t.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {plan.overflow.length > 0 && <p className="muted small">{plan.overflow.length} more concept(s) are due but over today's limit.</p>}
      </div>

      <div className="card">
        <h3>Upcoming</h3>
        {plan.upcoming.length === 0 ? <p className="muted">No upcoming reviews yet.</p> : (
          <table>
            <thead><tr><th>Concept</th><th>Recall now</th><th>Next review</th><th>Half-life</th></tr></thead>
            <tbody>
              {plan.upcoming.map((t) => (
                <tr key={t.topic_id}>
                  <td>{t.topic_name}</td>
                  <td>{pct(t.recall_now)}</td>
                  <td>{relativeTime(t.next_review_at)}</td>
                  <td>{halfLifeText(t.half_life_days)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
