// Upload CSV: the backend classifies every row with the fast classifier (no LLM) and saves it to history.
import { useState } from "react";
import { exportCsvUrl, uploadCsv } from "../api.js";
import { ROUTING_ORDER, ROUTING_TEXT, percent } from "../constants.js";
import { BarList } from "../components.jsx";
import { TicketBrowser } from "./HistoryPage.jsx";

export default function UploadPage({ server = {} }) {
  const [file, setFile] = useState(null);
  const [textColumn, setTextColumn] = useState("");
  const [columns, setColumns] = useState([]);     // column names read from the file's first line
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [summary, setSummary] = useState(null);

  // Read only the header line to offer the columns in a dropdown.
  async function onPickFile(e) {
    const picked = e.target.files[0];
    setFile(picked || null);
    setSummary(null);
    setError("");
    setTextColumn("");
    setColumns([]);
    if (!picked) return;
    const firstLine = (await picked.slice(0, 64 * 1024).text()).split(/\r?\n/)[0];
    setColumns(firstLine.split(",").map((c) => c.trim().replace(/^"|"$/g, "")).filter(Boolean));
  }

  async function onUpload() {
    setLoading(true);
    setError("");
    try {
      setSummary(await uploadCsv(file, textColumn));
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="page">
      <section className="card">
        <h2>Upload many tickets</h2>
        <p className="muted">
          A CSV file with one ticket per row (up to {(server.max_upload_rows || 200000).toLocaleString()} rows
          and {server.max_upload_mb || 50} MB). Each row gets a category in a few seconds. The AI analysis is not run on uploads.
        </p>
        <div className="form-row">
          <label>
            CSV file
            <input type="file" accept=".csv,text/csv" onChange={onPickFile} />
          </label>
          <label>
            Column with the ticket text
            <select value={textColumn} onChange={(e) => setTextColumn(e.target.value)} disabled={!columns.length}>
              <option value="">Auto-detect</option>
              {columns.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </label>
        </div>
        <div className="actions">
          <button className="primary" onClick={onUpload} disabled={!file || loading}>
            {loading ? "Classifying..." : "Upload and classify"}
          </button>
        </div>
        {error && <p className="error">{error}</p>}
      </section>

      {summary && <UploadSummary summary={summary} />}
      {/* Every ticket of THIS upload, one per row, with its category. Same table as History. */}
      {summary && <TicketBrowser key={summary.first_id} title="Tickets in this upload"
                                 firstId={summary.first_id} lastId={summary.last_id} />}
    </div>
  );
}

function UploadSummary({ summary }) {
  const categories = Object.entries(summary.by_category).sort((a, b) => b[1] - a[1]);
  return (
    <section className="card">
      <h2>Done: {summary.rows.toLocaleString()} tickets in {summary.seconds} s</h2>
      <p className="muted">
        Ticket text read from the column "{summary.text_column}". Saved to History as tickets #{summary.first_id} to #{summary.last_id}.
        {summary.skipped_empty > 0 && ` Skipped ${summary.skipped_empty} empty rows.`}
      </p>
      <div className="actions">
          <a className="button primary-link" href={exportCsvUrl({ first_id: summary.first_id, last_id: summary.last_id })}>
          Download these results (CSV, one row per ticket)
        </a>
      </div>

      <h3>Routing</h3>
      <div className="tiles">
        {ROUTING_ORDER.map((r) => (
          <div key={r} className={`tile tile-${r}`}>
            <div className="tile-value">{(summary.by_routing[r] || 0).toLocaleString()}</div>
            <div className="tile-label">{ROUTING_TEXT[r]} · {percent((summary.by_routing[r] || 0) / summary.rows, 0)}</div>
          </div>
        ))}
      </div>

      <h3>Tickets per category</h3>
      <BarList items={categories} total={summary.rows} />
    </section>
  );
}
