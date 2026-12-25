import { useState } from "react";
import { reviewTicket } from "./api.js";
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

// A person picks the category of a ticket: the model's top guesses as buttons, all other categories in a dropdown.
// Used on the Analyze result, the Review list and the History detail, so the choice looks the same everywhere.
export function CategoryChoice({ predictions, categories, onChoose, busy = false }) {
  const top = predictions.map((p) => p.category);
  const others = categories.filter((c) => !top.includes(c));
  return (
    <div className="choices">
      {predictions.map((p, i) => (
        <button key={p.category} className={i === 0 ? "guess" : ""} disabled={busy} onClick={() => onChoose(p.category)}>
          {p.category}<small>{percent(p.probability, 0)}</small>
        </button>
      ))}
      <select value="" disabled={busy} onChange={(e) => e.target.value && onChoose(e.target.value)}>
        <option value="">Other category...</option>
        {others.map((c) => <option key={c} value={c}>{c}</option>)}
      </select>
    </div>
  );
}

// Shown once a person has picked the category.
export function HumanDone({ chosen, modelSaid }) {
  const agreed = chosen === modelSaid;
  return (
    <p className="human-done">
      ✓ Done by a human: <b>{chosen}</b>{" "}
      <span className="muted">{agreed ? "(agreed with the model)" : `(corrected from ${modelSaid})`}</span>
    </p>
  );
}

// The review step for one ticket: the choice buttons until a person picks, then the "done" line.
// onReviewed(category) lets the page update its own list.
export function ReviewBox({ ticket, categories, onReviewed }) {
  const [chosen, setChosen] = useState(ticket.reviewed_category || null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  // "Agent should confirm" tickets are usually right (85.5% on the test set), so they get a one-click Yes.
  // "Needs a human" tickets are close to a coin flip, so the person sees all the choices.
  const [changing, setChanging] = useState(false);
  const quickConfirm = ticket.routing === "agent_confirm" && !changing;

  async function choose(category) {
    setBusy(true);
    setError("");
    try {
      await reviewTicket(ticket.id, category);
      setChosen(category);
      onReviewed?.(category);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  if (chosen) return <HumanDone chosen={chosen} modelSaid={ticket.category} />;
  if (quickConfirm) {
    return (
      <div className="review-box">
        <div className="choices">
          <button className="confirm-yes" disabled={busy} onClick={() => choose(ticket.category)}>
            ✓ Yes, {ticket.category} is right
          </button>
          <button className="link" disabled={busy} onClick={() => setChanging(true)}>Change category</button>
        </div>
        {error && <p className="error">{error}</p>}
      </div>
    );
  }
  return (
    <div className="review-box">
      <p className="review-ask">Pick the right category:</p>
      <CategoryChoice predictions={ticket.top_predictions} categories={categories} onChoose={choose} busy={busy} />
      {error && <p className="error">{error}</p>}
    </div>
  );
}
