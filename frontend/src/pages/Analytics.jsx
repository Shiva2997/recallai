import { useEffect, useState } from "react";
import {
  Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import api, { errorMessage } from "../api/client";
import { useAuth } from "../App";
import { Empty, StatCard } from "../components/Common";
import { halfLifeText, pct } from "../utils";

export default function Analytics() {
  const { user } = useAuth();
  const [a, setA] = useState(null);
  const [topic, setTopic] = useState(null);
  const [curve, setCurve] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.get("/analytics").then((r) => {
      setA(r.data);
      if (r.data.memory.length) setTopic(r.data.memory[0].topic_id);
    }).catch((e) => setError(errorMessage(e)));
  }, []);

  useEffect(() => {
    if (topic) api.get(`/predictions/curve/${topic}`).then((r) => setCurve(r.data)).catch((e) => setError(errorMessage(e)));
  }, [topic]);

  if (error) return <div className="card error">{error}</div>;
  if (!a) return <p className="muted">Loading…</p>;
  if (!a.total_answers) return <Empty>Take a quiz first — analytics appear once you have answered some questions.</Empty>;

  const lp = a.learner_profile;
  const speed = lp.forgetting_speed_vs_average;
  const recallData = [...a.memory].sort((x, y) => x.recall_now - y.recall_now)
    .map((m) => ({ name: m.topic_name, recall: Math.round(m.recall_now * 100) }));
  const topicAcc = a.topics.map((t) => ({ name: t.topic_name, accuracy: Math.round(t.accuracy * 100) }));

  return (
    <div className="stack">
      <header className="page-head"><div><h1>Performance analytics</h1><p className="muted">How your personalised memory model sees you.</p></div></header>

      <div className="grid4">
        <StatCard label="Overall accuracy" value={pct(a.accuracy)} hint={`${a.total_answers} answers`} />
        <StatCard label="Your forgetting speed" value={`${speed.toFixed(2)}×`} hint={speed > 1 ? "faster than average learner" : "slower than average learner"} />
        <StatCard label="Model confidence" value={lp.bias_sd != null ? `±${lp.bias_sd.toFixed(2)}` : "—"} hint={`from ${lp.n_reviews} repeat reviews (log₂ half-life sd)`} />
        <StatCard label="Predicted retention" value={pct(a.predicted_retention)} />
      </div>

      <div className="card">
        <div className="row between">
          <h3>Personalised forgetting curve</h3>
          <select value={topic ?? ""} onChange={(e) => setTopic(Number(e.target.value))}>
            {a.memory.map((m) => <option key={m.topic_id} value={m.topic_id}>{m.topic_name}</option>)}
          </select>
        </div>
        {curve && (
          <>
            <p className="muted small">
              Your half-life for <strong>{curve.topic_name}</strong>: {halfLifeText(curve.half_life_personal)} (average learner with the same history: {halfLifeText(curve.half_life_population)}).
            </p>
            <ResponsiveContainer width="100%" height={280}>
              <LineChart data={curve.points.map((p) => ({ ...p, personal: p.personal * 100, population: p.population * 100 }))}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                <XAxis dataKey="day" type="number" unit="d" fontSize={12} domain={[0, "dataMax"]} />
                <YAxis domain={[0, 100]} unit="%" fontSize={12} />
                <Tooltip formatter={(v) => `${v.toFixed(0)}%`} labelFormatter={(d) => `Day ${d}`} />
                <Legend />
                <ReferenceLine y={user.p_target * 100} stroke="#d97706" strokeDasharray="4 4" label={{ value: "target", fontSize: 11, fill: "#d97706" }} />
                <Line type="monotone" dataKey="personal" name="You" stroke="#4f46e5" strokeWidth={2.5} dot={false} />
                <Line type="monotone" dataKey="population" name="Average learner" stroke="#9ca3af" strokeDasharray="5 4" dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </>
        )}
      </div>

      <div className="grid2">
        <div className="card">
          <h3>Recall probability by concept (now)</h3>
          <ResponsiveContainer width="100%" height={Math.max(200, recallData.length * 28)}>
            <BarChart data={recallData} layout="vertical" margin={{ left: 40 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
              <XAxis type="number" domain={[0, 100]} unit="%" fontSize={12} />
              <YAxis type="category" dataKey="name" width={140} fontSize={12} />
              <Tooltip formatter={(v) => `${v}%`} />
              <ReferenceLine x={user.p_target * 100} stroke="#d97706" strokeDasharray="4 4" />
              <Bar dataKey="recall" fill="#4f46e5" radius={[0, 4, 4, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <div className="card">
          <h3>Accuracy by topic</h3>
          <ResponsiveContainer width="100%" height={Math.max(200, topicAcc.length * 28)}>
            <BarChart data={topicAcc} layout="vertical" margin={{ left: 40 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
              <XAxis type="number" domain={[0, 100]} unit="%" fontSize={12} />
              <YAxis type="category" dataKey="name" width={140} fontSize={12} />
              <Tooltip formatter={(v) => `${v}%`} />
              <Bar dataKey="accuracy" fill="#0d9488" radius={[0, 4, 4, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="card">
        <h3>Study activity</h3>
        <ResponsiveContainer width="100%" height={220}>
          <BarChart data={a.daily.map((d) => ({ ...d, day: d.date.slice(5) }))}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
            <XAxis dataKey="day" fontSize={12} />
            <YAxis fontSize={12} allowDecimals={false} />
            <Tooltip />
            <Bar dataKey="answers" name="Questions answered" fill="#6366f1" radius={[4, 4, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
