// History: saved tickets with search, filters, paging and a detail view per ticket.
// TicketBrowser is reused on the Upload page with firstId/lastId to show one upload.
import { useEffect, useState } from "react";
import { exportCsvUrl, getHistory, getModelInfo, getTicket } from "../api.js";
import { ROUTING_ORDER, ROUTING_SHORT, ROUTING_TEXT, confidenceClass, percent } from "../constants.js";
import { AssistantCard } from "./AnalyzePage.jsx";
import { ReviewBox } from "../components.jsx";

const PAGE_SIZE = 20;

// Where a ticket came from, in plain words.
const SOURCE_TEXT = { classify: "Category only", analyze: "AI analysis", csv: "CSV upload", api: "Help desk API" };

export default function HistoryPage() {
  return <div className="page"><TicketBrowser title="History" /></div>;
}

export function TicketBrowser({ title, firstId = null, lastId = null, initialReviewed = "" }) {
  const [categories, setCategories] = useState([]);
  const [category, setCategory] = useState("");
  const [routing, setRouting] = useState("");
  const [reviewed, setReviewed] = useState(initialReviewed);
  const [searchBox, setSearchBox] = useState("");   // what you are typing
  const [search, setSearch] = useState("");         // what we actually search for (after Enter / Search)
  const [page, setPage] = useState(0);
  const [data, setData] = useState({ total: 0, tickets: [] });
  const [openId, setOpenId] = useState(null);
  const [error, setError] = useState("");

  // One filters object for both the list and the Export CSV link, so they always match.
  const filters = { category, routing, reviewed, search, first_id: firstId, last_id: lastId };

  useEffect(() => {
    getModelInfo().then((info) => setCategories(info.categories)).catch(() => {});
  }, []);

  useEffect(() => {
    getHistory({ limit: PAGE_SIZE, offset: page * PAGE_SIZE, ...filters })
      .then((result) => { setData(result); setError(""); })
      .catch((e) => setError(e.message));
  }, [category, routing, reviewed, search, page, firstId, lastId]);

  const pages = Math.max(1, Math.ceil(data.total / PAGE_SIZE));
  // Changing a filter always goes back to page 1.
  const change = (setter) => (e) => { setter(e.target.value); setPage(0); };

  return (
    <section className="card">
      <div className="toolbar">
        <h2>{title} <span className="muted">({data.total.toLocaleString()} tickets)</span></h2>
        <div className="filters">
          <select value={category} onChange={change(setCategory)}>
            <option value="">All categories</option>
            {categories.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
          <select value={routing} onChange={change(setRouting)}>
            <option value="">All routing</option>
            {ROUTING_ORDER.map((r) => <option key={r} value={r}>{ROUTING_TEXT[r]}</option>)}
          </select>
          <select value={reviewed} onChange={change(setReviewed)}>
            <option value="">Reviewed or not</option>
            <option value="yes">Reviewed by a human</option>
            <option value="no">Not reviewed</option>
          </select>
          <a className="button" href={exportCsvUrl(filters)}>Export CSV</a>
        </div>
      </div>
      {/* A form, so Enter submits the search. */}
      <form className="search-row" onSubmit={(e) => { e.preventDefault(); setSearch(searchBox); setPage(0); }}>
        <input type="search" value={searchBox} onChange={(e) => setSearchBox(e.target.value)}
          placeholder="Search by ticket number (e.g. 38168) or words in the ticket (e.g. vpn)" />
        <button type="submit">Search</button>
        {search && <button type="button" onClick={() => { setSearch(""); setSearchBox(""); setPage(0); }}>Clear</button>}
      </form>
      {error && <p className="error">{error}</p>}
      <p className="muted small">Click a row to see the full ticket.</p>

      <div className="table-wrap">
        <table>
          <thead>
            <tr><th>#</th><th>Date</th><th>Ticket</th><th>Category</th><th>Confidence</th><th>Routing</th><th>From</th></tr>
          </thead>
          <tbody>
            {data.tickets.map((t) => (
              <TicketRow key={t.id} ticket={t} open={openId === t.id} categories={categories}
                onToggle={() => setOpenId(openId === t.id ? null : t.id)}
                onReviewed={(c) => setData((d) => ({ ...d, tickets: d.tickets.map((x) => x.id === t.id ? { ...x, reviewed_category: c } : x) }))} />
            ))}
          </tbody>
        </table>
      </div>
      {data.total === 0 && !error && <p className="muted">No tickets match these filters.</p>}

      <div className="pager">
        <button onClick={() => setPage(page - 1)} disabled={page === 0}>Previous</button>
        <span className="muted">Page {page + 1} of {pages}</span>
        <button onClick={() => setPage(page + 1)} disabled={page + 1 >= pages}>Next</button>
      </div>
    </section>
  );
}

function TicketRow({ ticket, open, onToggle, categories, onReviewed }) {
  return (
    <>
      {/* Left edge colored by routing level. */}
      <tr className={`row-${ticket.routing} clickable ${open ? "open" : ""}`} onClick={onToggle}>
        <td>{ticket.id}</td>
        <td className="nowrap muted">{new Date(ticket.created_at).toLocaleDateString()}</td>
        <td><div className="ticket-text">{ticket.text}</div></td>
        <td>
          {ticket.category}
          {ticket.reviewed_category && (
            <div className={ticket.reviewed_category === ticket.category ? "reviewed ok" : "reviewed changed"}>
              Human: {ticket.reviewed_category}
            </div>
          )}
        </td>
        <td><span className={`conf ${confidenceClass(ticket.confidence)}`}>{percent(ticket.confidence)}</span></td>
        <td>
          {ticket.reviewed_category
            ? <span className="badge human-badge" title="A person chose the category">Done by human</span>
            : <span className={`badge ${ticket.routing}`} title={ROUTING_TEXT[ticket.routing]}>{ROUTING_SHORT[ticket.routing]}</span>}
        </td>
        <td className="nowrap">{SOURCE_TEXT[ticket.source] || ticket.source}</td>
      </tr>
      {open && (
        <tr className="detail-row">
          <td colSpan={7}><TicketDetail id={ticket.id} categories={categories} onReviewed={onReviewed} /></td>
        </tr>
      )}
    </>
  );
}

// Full ticket, loaded from GET /history/{id} when a row is opened.
function TicketDetail({ id, categories, onReviewed }) {
  const [t, setT] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => { getTicket(id).then(setT).catch((e) => setError(e.message)); }, [id]);

  if (error) return <p className="error">{error}</p>;
  if (!t) return <p className="muted"><span className="spinner" />Loading ticket #{id}...</p>;

  return (
    <div className="detail">
      <div className="detail-grid">
        <div><span className="detail-label">Ticket</span>#{t.id}</div>
        <div><span className="detail-label">Saved</span>{new Date(t.created_at).toLocaleString()}</div>
        <div><span className="detail-label">Came from</span>{SOURCE_TEXT[t.source] || t.source}</div>
        <div><span className="detail-label">Routing</span>{ROUTING_TEXT[t.routing]}</div>
        <div><span className="detail-label">Assign to</span><b>{t.assign_to}</b></div>

      </div>

      <h3>Full text</h3>
      <p className="full-text">{t.text}</p>

      <h3>Category {t.reviewed_category ? "" : t.routing === "auto_route" ? "(routed automatically, change it if wrong)" : "(waiting for a person)"}</h3>
      <ReviewBox ticket={t} categories={categories} onReviewed={onReviewed} />

      {t.assistant
        ? <AssistantCard answer={t.assistant} seconds={null} />
        : <p className="muted">No AI analysis for this ticket (only tickets from "Analyze a ticket" have one).</p>}
    </div>
  );
}
