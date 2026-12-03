import { percent } from "./constants.js";

// Horizontal bar chart made of divs; each bar's width is relative to the largest value.
export function BarList({ items, total }) {
  const max = Math.max(...items.map(([, n]) => n), 1);
  return (
    <div>
      {items.map(([label, n]) => (
        <div key={label} className="bar-row" title={`${label}: ${n.toLocaleString()} tickets (${percent(n / total)})`}>
          <span className="bar-label">{label}</span>
          <div className="bar"><div style={{ width: `${(n / max) * 100}%` }} /></div>
          <span className="bar-value">{n.toLocaleString()}</span>
        </div>
      ))}
    </div>
  );
}
