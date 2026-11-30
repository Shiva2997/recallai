import { STATUS, pct } from "../utils";

export function StatCard({ label, value, hint }) {
  return (
    <div className="card stat">
      <span className="muted">{label}</span>
      <strong>{value}</strong>
      {hint && <small className="muted">{hint}</small>}
    </div>
  );
}

export function StatusBadge({ status }) {
  const s = STATUS[status] || STATUS.new;
  return <span className={`badge ${s.cls}`}>{s.label}</span>;
}

export function RecallBar({ value, target = 0.8 }) {
  const v = value ?? 0;
  const cls = v < 0.6 ? "high" : v < target ? "due" : "ok";
  return (
    <div className="recallbar" title={`Predicted recall ${pct(value)}`}>
      <div className={`fill ${cls}`} style={{ width: `${Math.round(v * 100)}%` }} />
      <div className="target" style={{ left: `${target * 100}%` }} />
    </div>
  );
}

export function Empty({ children }) {
  return <div className="card empty muted">{children}</div>;
}
