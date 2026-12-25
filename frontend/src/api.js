// All backend calls. Pages call these functions instead of building URLs.

// VITE_API_URL overrides the backend address (Docker sets it). Otherwise:
// dev server (npm run dev, port 5173) -> API on port 8000; built site served by FastAPI -> same origin ("").
const API_URL = import.meta.env.VITE_API_URL ?? (import.meta.env.DEV ? "http://127.0.0.1:8000" : "");

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(API_URL + path, options);
  } catch {
    throw new Error("Can't reach the backend. Is run_server.py running?");
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = typeof data?.detail === "string" ? data.detail : `Error ${response.status}`;
    throw new Error(detail);
  }
  return data;
}

function postJson(path, body) {
  return request(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export const classifyTicket = (text) => postJson("/classify", { text });
export const findSimilar = (text, topK = 5) => postJson("/similar", { text, top_k: topK });
export const askAssistant = (text, ticketId) => postJson("/assist", { text, ticket_id: ticketId });

// CSV upload as multipart/form-data.
export function uploadCsv(file, textColumn) {
  const form = new FormData();
  form.append("file", file);
  const query = textColumn ? `?text_column=${encodeURIComponent(textColumn)}` : "";
  return request(`/upload-csv${query}`, { method: "POST", body: form });
}

// {category: "Access", reviewed: ""} -> "category=Access" (empty values are left out).
function filterParams(filters) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value !== "" && value !== null && value !== undefined) params.set(key, value);
  }
  return params;
}

// Download link for tickets as CSV, with the same filters as getHistory.
export function exportCsvUrl(filters = {}) {
  return `${API_URL}/export-csv?${filterParams(filters)}`;
}

// Filters: category, routing, reviewed, search, first_id, last_id.
export function getHistory({ limit = 20, offset = 0, ...filters } = {}) {
  return request(`/history?${filterParams({ limit, offset, ...filters })}`);
}

// Human review
export function getReviewQueue(routing = "needs_human", limit = 10) {
  return request(`/review-queue?${new URLSearchParams({ routing, limit })}`);
}
export const reviewTicket = (id, category) => postJson(`/history/${id}/review`, { category });

export const getTicket = (id) => request(`/history/${id}`);

export const clearAllData = () => request("/history", { method: "DELETE" });

// What this server can do: { search, demo, llm }. Used for the demo banner and notes.
export const getHealth = () => request("/health");

// Dashboard
export const getStats = () => request("/stats");
export const getModelInfo = () => request("/model-info");
