export const pct = (p) => (p == null ? "—" : `${Math.round(p * 100)}%`);

export const STATUS = {
  high: { label: "High priority", cls: "high" },
  due: { label: "Review due", cls: "due" },
  relearn: { label: "Relearn (missed last time)", cls: "high" },
  ok: { label: "Not required yet", cls: "ok" },
  new: { label: "Not started", cls: "new" },
};

export function relativeTime(iso, now = new Date()) {
  if (!iso) return "—";
  const t = new Date(iso.endsWith("Z") ? iso : iso + "Z");
  const h = (t - now) / 36e5;
  const abs = Math.abs(h);
  const txt = abs < 1 ? `${Math.max(1, Math.round(abs * 60))} min` : abs < 48 ? `${Math.round(abs)} h` : `${Math.round(abs / 24)} days`;
  return h >= 0 ? `in ${txt}` : `${txt} ago`;
}

export const halfLifeText = (h) =>
  h == null ? "—" : h < 1 ? `${Math.round(h * 24)} h` : `${h.toFixed(1)} days`;
