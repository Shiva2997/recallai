import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import api, { errorMessage } from "../api/client";
import { useAuth } from "../App";
import { Empty, RecallBar, StatCard, StatusBadge } from "../components/Common";
import { pct } from "../utils";

export default function Dashboard() {
  const { user } = useAuth();
  const [a, setA] = useState(null);
  const [plan, setPlan] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([api.get("/analytics"), api.get("/revision/today")])
      .then(([x, y]) => { setA(x.data); setPlan(y.data); })
      .catch((e) => setError(errorMessage(e)));
  }, []);

  if (error) return <div className="card error">{error}</div>;
  if (!a) return <p className="muted">Loading…</p>;

  const daily = a.daily.slice(-14).map((d) => ({ ...d, day: d.date.slice(5), accuracy: Math.round(d.accuracy * 100) }));

  return (
    <div className="stack">
      <header className="page-head">
        <div>
          <h1>Hi {user.name.split(" ")[0]}</h1>
          <p className="muted">Here's what your memory model predicts today.</p>
        </div>
        {plan?.today.length > 0 && <Link className="btn" to="/revision">Start revision ({plan.today.length})</Link>}
      </header>

      <div className="grid4">
        <StatCard label="Predicted retention" value={pct(a.predicted_retention)} hint="average over studied concepts" />
        <StatCard label="Reviews due" value={a.due_count} hint={`target recall ${pct(user.p_target)}`} />
        <StatCard label="Study streak" value={`${a.streak_days} days`} />
        <StatCard label="Mastered concepts" value={`${a.mastered} / ${a.topics_total}`} hint="half-life ≥ 7 days" />
      </div>

      <div className="grid2">
        <div className="card">
          <h3>Recommended revisions</h3>
          {plan?.today.length ? (
            <ul className="list">
              {plan.today.map((t) => (
                <li key={t.topic_id}>
                  <div className="grow">
                    <div className="row between"><strong>{t.topic_name}</strong><StatusBadge status={t.status} /></div>
                    <RecallBar value={t.recall_now} target={user.p_target} />
                    <small className="muted">{pct(t.recall_now)} predicted recall</small>
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">Nothing due right now. {a.topics_studied === 0 ? <Link to="/subjects">Take your first quiz →</Link> : "Great work!"}</p>
          )}
        </div>
        <div className="card">
          <h3>Learning progress</h3>
          {daily.length ? (
            <ResponsiveContainer width="100%" height={230}>
              <AreaChart data={daily}>
                <defs>
                  <linearGradient id="g" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#4f46e5" stopOpacity={0.35} />
                    <stop offset="100%" stopColor="#4f46e5" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                <XAxis dataKey="day" fontSize={12} />
                <YAxis domain={[0, 100]} unit="%" fontSize={12} />
                <Tooltip formatter={(v) => `${v}%`} />
                <Area type="monotone" dataKey="accuracy" name="Quiz accuracy" stroke="#4f46e5" fill="url(#g)" strokeWidth={2} />
              </AreaChart>
            </ResponsiveContainer>
          ) : <Empty>No quiz attempts yet.</Empty>}
        </div>
      </div>
    </div>
  );
}
