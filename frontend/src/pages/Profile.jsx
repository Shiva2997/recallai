import { useState } from "react";
import api, { errorMessage } from "../api/client";
import { useAuth } from "../App";
import { pct } from "../utils";

export default function Profile() {
  const { user, setUser } = useAuth();
  const [form, setForm] = useState({ name: user.name, p_target: user.p_target, daily_limit: user.daily_limit });
  const [msg, setMsg] = useState("");

  const save = async (e) => {
    e.preventDefault();
    try {
      const r = await api.put("/users/me/preferences", {
        name: form.name, p_target: Number(form.p_target), daily_limit: Number(form.daily_limit),
      });
      setUser(r.data);
      setMsg("Saved. Your schedule has been recalculated.");
    } catch (err) {
      setMsg(errorMessage(err));
    }
  };

  return (
    <div className="stack narrow">
      <header className="page-head"><div><h1>Profile</h1><p className="muted">{user.email} · member since {user.created_at.slice(0, 10)}</p></div></header>
      <form className="card form" onSubmit={save}>
        <label>Name<input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
        <label>
          Target recall: <strong>{pct(form.p_target)}</strong>
          <input type="range" min="0.6" max="0.95" step="0.05" value={form.p_target}
            onChange={(e) => setForm({ ...form, p_target: e.target.value })} />
          <small className="muted">Higher = more frequent reviews and stronger retention. Lower = less study time.</small>
        </label>
        <label>
          Daily revision limit (concepts)
          <input type="number" min="1" max="50" value={form.daily_limit}
            onChange={(e) => setForm({ ...form, daily_limit: e.target.value })} />
        </label>
        <button className="btn">Save preferences</button>
        {msg && <p className="muted">{msg}</p>}
      </form>
    </div>
  );
}
