// Dashboard: totals from GET /stats and test-set quality from GET /model-info.
import { useEffect, useState } from "react";
import { clearAllData, getModelInfo, getStats } from "../api.js";
import { ROUTING_ORDER, ROUTING_TEXT, percent } from "../constants.js";
import { BarList } from "../components.jsx";

export default function DashboardPage({ server = {} }) {
  const [stats, setStats] = useState(null);
  const [info, setInfo] = useState({ metrics: [], routing_quality: [] });
  const [error, setError] = useState("");

  function load() {
    getStats().then(setStats).catch((e) => setError(e.message));
    getModelInfo().then(setInfo).catch(() => {});
  }
  useEffect(load, []);

  if (error) return <section className="card"><p className="error">{error}</p></section>;
  if (!stats) return <section className="card"><p className="muted">Loading...</p></section>;

  const categories = Object.entries(stats.by_category).sort((a, b) => b[1] - a[1]);
  const total = stats.total_tickets;
  const auto = stats.by_routing.auto_route || 0;

  return (
    <div className="page">
      <section className="card">
        <div className="toolbar">
          <h2>Overview</h2>
          {!server.demo && <ClearAllData total={total} onCleared={load} />}
        </div>
        <p className="muted">
          These numbers count <b>every ticket saved {server.demo ? "in this demo" : 'since the last "Clear all data"'}</b>:
          all CSV uploads plus single tickets from the Analyze page. One upload's own results are shown on the Upload page.
        </p>
      </section>

      {total === 0 ? (
        <section className="card"><p className="muted">No tickets yet. Classify one or upload a CSV first.</p></section>
      ) : (<>
      <section className="tiles">
        <Tile value={total.toLocaleString()} label="Total tickets saved (all uploads)" />
        <Tile value={auto.toLocaleString()} className="tile-auto_route"
          label={`Routed automatically: ${percent(auto / total, 0)} (model 90%+ sure)`} />
        <Tile value={stats.awaiting_review.toLocaleString()} className="tile-needs_human"
          label="Awaiting human action: agent confirms + needs a human (not reviewed yet)" />
        <Tile value={stats.reviewed.toLocaleString()}
          label={stats.reviewed ? `Reviewed by a human: model was right ${percent(stats.review_agreement, 0)}` : "Reviewed by a human"} />
        <Tile value={(stats.by_source.analyze || 0).toLocaleString()} label="Analyzed with the AI assistant" />
      </section>

      <section className="card">
        <h2>Tickets per category</h2>
        <BarList items={categories} total={total} />
      </section>

      <section className="card">
        <h2>Routing of the saved tickets</h2>
        <p className="muted">Routing depends on confidence: 90%+ is routed automatically, 60-90% an agent confirms, below 60% a human decides.
          Lots of "Needs a human" usually means the tickets look different from the training data.</p>
        <StackedBar parts={ROUTING_ORDER.map((r) => [r, stats.by_routing[r] || 0])} total={total} />
      </section>

      {stats.per_day.length > 1 && (
        <section className="card">
          <h2>Tickets per day</h2>
          <BarList items={stats.per_day.map((d) => [d.date, d.tickets])} total={total} />
        </section>
      )}

      </>)}

      <RoutingQuality rows={info.routing_quality} />

      {info.metrics.length > 0 && (
        <section className="card">
          <h2>Model quality (test set, notebook 01)</h2>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>{Object.keys(info.metrics[0]).map((k) => <th key={k}>{k}</th>)}</tr>
              </thead>
              <tbody>
                {info.metrics.map((row, i) => (
                  <tr key={i}>
                    {Object.values(row).map((v, j) => <td key={j}>{typeof v === "number" ? v.toFixed(3) : v}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}

function Tile({ value, label, className = "" }) {
  return (
    <div className={`tile ${className}`}>
      <div className="tile-value">{value}</div>
      <div className="tile-label">{label}</div>
    </div>
  );
}

// One bar split into parts (auto / confirm / human), with a labeled legend underneath.
function StackedBar({ parts, total }) {
  return (
    <div>
      <div className="stacked">
        {parts.map(([key, n]) => n > 0 && (
          <div key={key} className={`seg seg-${key}`} style={{ width: `${(n / total) * 100}%` }}
            title={`${ROUTING_TEXT[key]}: ${n.toLocaleString()} (${percent(n / total)})`} />
        ))}
      </div>
      <div className="legend">
        {parts.map(([key, n]) => (
          <span key={key}><i className={`swatch seg-${key}`} />{ROUTING_TEXT[key]}: <b>{n.toLocaleString()}</b> ({percent(n / total, 0)})</span>
        ))}
      </div>
    </div>
  );
}

// "Clear all data" with a confirmation step on the page itself (no browser pop-up).
function ClearAllData({ total, onCleared }) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);

  async function confirm() {
    setBusy(true);
    try {
      await clearAllData();
      onCleared();
    } finally {
      setBusy(false);
      setAsking(false);
    }
  }

  if (!asking) {
    return <button className="danger-outline" onClick={() => setAsking(true)} disabled={total === 0}>Clear all data</button>;
  }
  return (
    <div className="confirm-box">
      <span>Delete all {total.toLocaleString()} saved tickets, reviews and AI answers? This can't be undone.</span>
      <button className="danger" onClick={confirm} disabled={busy}>{busy ? "Deleting..." : "Yes, delete everything"}</button>
      <button onClick={() => setAsking(false)} disabled={busy}>Cancel</button>
    </div>
  );
}

// Accuracy per routing band, measured on the test set: the proof behind the thresholds.
function RoutingQuality({ rows }) {
  if (!rows.length) return null;
  const all = rows.find((r) => r.routing === "all");
  const bands = rows.filter((r) => r.routing !== "all");
  return (
    <section className="card">
      <h2>How accurate is each routing level?</h2>
      <p className="muted">
        Measured on the test set: {all.tickets.toLocaleString()} labeled tickets the model never saw during training.
        <b> Share</b> = how many tickets land in that level. <b>Accuracy</b> = how many of those got the right category.
      </p>
      <div className="table-wrap">
        <table className="quality">
          <thead><tr><th>Routing level</th><th>Share of tickets</th><th>Accuracy</th></tr></thead>
          <tbody>
            {bands.map((r) => (
              <tr key={r.routing}>
                <td><span className={`badge ${r.routing}`}>{ROUTING_TEXT[r.routing]}</span></td>
                <td>{percent(r.share)}</td>
                <td><b>{percent(r.accuracy)}</b></td>
              </tr>
            ))}
            <tr className="total-row"><td>All tickets</td><td>100%</td><td><b>{percent(all.accuracy)}</b></td></tr>
          </tbody>
        </table>
      </div>
    </section>
  );
}
