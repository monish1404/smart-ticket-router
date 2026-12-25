// Review: uncertain tickets wait here until a person picks the category.
// The choice is saved on the ticket and can later be used as labeled data for retraining.
import { useEffect, useState } from "react";
import { getModelInfo, getReviewQueue, reviewTicket } from "../api.js";
import { ROUTING_TEXT, percent } from "../constants.js";

const BATCH = 10;   // tickets shown at a time

export default function ReviewPage() {
  const [routing, setRouting] = useState("needs_human");
  const [queue, setQueue] = useState({ total: 0, tickets: [] });
  const [categories, setCategories] = useState([]);
  const [done, setDone] = useState([]);              // tickets reviewed in this visit, newest first
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    getModelInfo().then((info) => setCategories(info.categories)).catch(() => {});
  }, []);

  function load() {
    setLoading(true);
    getReviewQueue(routing, BATCH)
      .then((result) => { setQueue(result); setError(""); })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }

  // Reload the queue when the routing filter changes.
  useEffect(load, [routing]);

  async function choose(ticket, category) {
    try {
      await reviewTicket(ticket.id, category);
      setDone((list) => [{ ...ticket, reviewed_category: category }, ...list]);
      // Remove the ticket from the list on screen. When the list is empty, fetch the next batch.
      const remaining = queue.tickets.filter((t) => t.id !== ticket.id);
      setQueue({ total: queue.total - 1, tickets: remaining });
      if (remaining.length === 0) load();
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <div className="page">
      {/* Reviewed tickets leave the queue but stay in History with the chosen category. */}
      {done.length > 0 && (
        <section className="card">
          <h2>Just reviewed <span className="muted">({done.length}, latest 5 shown)</span></h2>
          <p className="muted">
            Saved. They leave the review list because they don't need a human anymore. You can always find them
            in <strong>History</strong> with the filter <strong>"Reviewed by a human"</strong>.
          </p>
          <div className="table-wrap">
            <table>
              <thead><tr><th>#</th><th>Ticket</th><th>Model said</th><th>You chose</th></tr></thead>
              <tbody>
                {done.slice(0, 5).map((t) => (   // the last 5; the rest are in History
                  <tr key={t.id}>
                    <td>{t.id}</td>
                    <td>{t.text.length > 100 ? t.text.slice(0, 100) + "..." : t.text}</td>
                    <td>{t.category} <span className="muted">({percent(t.confidence, 0)})</span></td>
                    <td className={t.reviewed_category === t.category ? "reviewed ok" : "reviewed changed"}>
                      {t.reviewed_category}{t.reviewed_category === t.category ? " (agreed)" : " (corrected)"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
      <section className="card">
        <div className="toolbar">
          <h2>Review <span className="muted">({queue.total.toLocaleString()} waiting)</span></h2>
          <select value={routing} onChange={(e) => setRouting(e.target.value)}>
            <option value="needs_human">{ROUTING_TEXT.needs_human} (below 60%)</option>
            <option value="agent_confirm">{ROUTING_TEXT.agent_confirm} (60-90%)</option>
          </select>
        </div>
        <p className="muted">
          The model wasn't sure about these tickets. Click the right category. The outlined button is the model's guess.
          {done.length > 0 && <span className="done-note"> You reviewed {done.length} so far.</span>}
        </p>
        {error && <p className="error">{error}</p>}
        {loading && queue.tickets.length === 0 && <p className="muted"><span className="spinner" />Loading...</p>}
        {!loading && queue.total === 0 && !error && <p className="muted">Nothing to review here. 🎉</p>}

        {queue.tickets.map((t) => (
          <ReviewItem key={t.id} ticket={t} categories={categories} onChoose={(c) => choose(t, c)} />
        ))}
      </section>

    </div>
  );
}

function ReviewItem({ ticket, categories, onChoose }) {
  const top = ticket.top_predictions.map((p) => p.category);
  const others = categories.filter((c) => !top.includes(c));

  return (
    <div className="review-item">
      <p className="review-text">
        <strong>#{ticket.id}</strong> {ticket.text.length > 300 ? ticket.text.slice(0, 300) + "..." : ticket.text}
      </p>
      <div className="choices">
        {ticket.top_predictions.map((p, i) => (
          <button key={p.category} className={i === 0 ? "guess" : ""} onClick={() => onChoose(p.category)}>
            {p.category}<small>{percent(p.probability, 0)}</small>
          </button>
        ))}
        <select value="" onChange={(e) => e.target.value && onChoose(e.target.value)}>
          <option value="">Other...</option>
          {others.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
      </div>
    </div>
  );
}
