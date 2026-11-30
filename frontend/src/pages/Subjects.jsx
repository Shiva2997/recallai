import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import api, { errorMessage } from "../api/client";
import { RecallBar, StatusBadge } from "../components/Common";
import { useAuth } from "../App";
import { pct } from "../utils";

export default function Subjects() {
  const { user } = useAuth();
  const nav = useNavigate();
  const [subjects, setSubjects] = useState([]);
  const [memory, setMemory] = useState({});
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([api.get("/subjects"), api.get("/predictions")])
      .then(([s, p]) => {
        setSubjects(s.data);
        setMemory(Object.fromEntries(p.data.map((m) => [m.topic_id, m])));
      })
      .catch((e) => setError(errorMessage(e)));
  }, []);

  if (error) return <div className="card error">{error}</div>;

  return (
    <div className="stack">
      <header className="page-head">
        <div><h1>Subjects</h1><p className="muted">Pick a topic to study or take a full-subject diagnostic quiz.</p></div>
      </header>
      {subjects.map((s) => (
        <section key={s.id} className="card">
          <div className="row between">
            <div><h2>{s.name}</h2><p className="muted">{s.description}</p></div>
            <button className="btn" onClick={() => nav(`/quiz?subject_id=${s.id}&title=${encodeURIComponent(s.name + " diagnostic")}`)}>
              Diagnostic quiz
            </button>
          </div>
          <div className="topic-grid">
            {s.topics.map((t) => {
              const m = memory[t.id];
              return (
                <button key={t.id} className="topic" onClick={() => nav(`/quiz?topic_id=${t.id}&title=${encodeURIComponent(t.name)}`)}>
                  <div className="row between"><strong>{t.name}</strong><StatusBadge status={m?.status || "new"} /></div>
                  {m?.recall_now != null ? (
                    <>
                      <RecallBar value={m.recall_now} target={user.p_target} />
                      <small className="muted">{pct(m.recall_now)} recall · {m.correct}✓ {m.wrong}✗</small>
                    </>
                  ) : <small className="muted">{t.questions} questions</small>}
                </button>
              );
            })}
          </div>
        </section>
      ))}
    </div>
  );
}
