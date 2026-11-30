import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import api, { errorMessage } from "../api/client";
import QuizRunner from "../components/QuizRunner";

export default function Quiz() {
  const [params] = useSearchParams();
  const [questions, setQuestions] = useState(null);
  const [error, setError] = useState("");
  const topic = params.get("topic_id");
  const subject = params.get("subject_id");

  useEffect(() => {
    const q = topic ? { topic_id: topic, limit: 4 } : { subject_id: subject, limit: 10 };
    api.get("/quiz/questions", { params: q }).then((r) => setQuestions(r.data)).catch((e) => setError(errorMessage(e)));
  }, [topic, subject]);

  if (error) return <div className="card error">{error}</div>;
  if (!questions) return <p className="muted">Loading questions…</p>;
  return <QuizRunner questions={questions} title={params.get("title") || "Quiz"} />;
}
