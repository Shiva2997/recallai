import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import api, { errorMessage } from "../api/client";
import { StatusBadge } from "./Common";
import { halfLifeText, pct, relativeTime } from "../utils";

/** Runs a list of questions one at a time, tracking response time per question,
 *  then submits everything to POST /reviews and shows the updated memory model. */
export default function QuizRunner({ questions, title }) {
  const [i, setI] = useState(0);
  const [answers, setAnswers] = useState([]);
  const [selected, setSelected] = useState(null);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const started = useRef(performance.now());

  useEffect(() => {
    started.current = performance.now();
  }, [i]);

  const q = questions[i];

  const next = async () => {
    const a = [...answers, { question_id: q.id, selected_index: selected,
      response_time_ms: Math.round(performance.now() - started.current) }];
    setAnswers(a);
    setSelected(null);
    if (i + 1 < questions.length) return setI(i + 1);
    setBusy(true);
    try {
      const r = await api.post("/reviews", { answers: a });
      setResult(r.data);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  if (error) return <div className="card error">{error}</div>;

  if (result) {
    const byId = Object.fromEntries(questions.map((x) => [x.id, x]));
    return (
      <div className="stack">
        <div className="card score">
          <h2>{result.score} / {result.total} correct</h2>
          <p className="muted">Your answers have updated your personal forgetting curve.</p>
        </div>
        <div className="card">
          <h3>Updated memory estimates</h3>
          <table>
            <thead><tr><th>Concept</th><th>Half-life</th><th>Next review</th><th>Status</th></tr></thead>
            <tbody>
              {result.updated_topics.map((t) => (
                <tr key={t.topic_id}>
                  <td>{t.topic_name}</td>
                  <td>{halfLifeText(t.half_life_days)}</td>
                  <td>{relativeTime(t.next_review_at)}</td>
                  <td><StatusBadge status={t.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="card">
          <h3>Review your answers</h3>
          {result.results.map((r) => (
            <div key={r.question_id} className={`review ${r.correct ? "right" : "wrong"}`}>
              <p><strong>{r.correct ? "✓" : "✗"}</strong> {byId[r.question_id]?.prompt}</p>
              {!r.correct && <p>Correct answer: <code>{byId[r.question_id]?.options[r.answer_index]}</code></p>}
              <p className="muted">{r.explanation}</p>
            </div>
          ))}
        </div>
        <div className="row">
          <Link className="btn" to="/">Back to dashboard</Link>
          <Link className="btn ghost" to="/analytics">See analytics</Link>
        </div>
      </div>
    );
  }

  return (
    <div className="card quiz">
      <div className="quiz-head">
        <span className="muted">{title}</span>
        <span className="muted">Question {i + 1} of {questions.length} · {q.topic_name}</span>
      </div>
      <div className="progress"><div style={{ width: `${(i / questions.length) * 100}%` }} /></div>
      <h2 className="prompt">{q.prompt}</h2>
      <div className="options">
        {q.options.map((o, idx) => (
          <button key={idx} className={`option ${selected === idx ? "selected" : ""}`} onClick={() => setSelected(idx)}>
            <span className="key">{String.fromCharCode(65 + idx)}</span> <code>{o}</code>
          </button>
        ))}
      </div>
      <div className="row end">
        <button className="btn" disabled={selected === null || busy} onClick={next}>
          {i + 1 === questions.length ? (busy ? "Submitting…" : "Submit") : "Next"}
        </button>
      </div>
    </div>
  );
}

export { pct };
