// App frame: header with tabs and the selected page (no router needed for five pages).
import { useEffect, useState } from "react";
import { getHealth } from "./api.js";
import AnalyzePage from "./pages/AnalyzePage.jsx";
import DashboardPage from "./pages/DashboardPage.jsx";
import HistoryPage from "./pages/HistoryPage.jsx";
import ReviewPage from "./pages/ReviewPage.jsx";
import UploadPage from "./pages/UploadPage.jsx";

const TABS = [
  { id: "analyze", label: "Analyze a ticket", page: AnalyzePage },
  { id: "upload", label: "Upload CSV", page: UploadPage },
  { id: "review", label: "Review", page: ReviewPage },
  { id: "history", label: "History", page: HistoryPage },
  { id: "dashboard", label: "Dashboard", page: DashboardPage },
];

export default function App() {
  const [tab, setTab] = useState("analyze");
  const Page = TABS.find((t) => t.id === tab).page;
  // What the server can do (demo mode, which LLM, search on/off). Pages use it to explain missing features.
  const [server, setServer] = useState({ demo: false, search: true, llm: "ollama" });
  useEffect(() => { getHealth().then(setServer).catch(() => {}); }, []);

  return (
    <div className="app">
      <header className="header">
        <h1>IncidentIQ <span>AI</span></h1>
        <nav>
          {TABS.map((t) => (
            <button key={t.id} className={t.id === tab ? "tab active" : "tab"} onClick={() => setTab(t.id)}>
              {t.label}
            </button>
          ))}
        </nav>
      </header>

      {server.demo && <DemoBanner />}

      {/* key remounts the page on every tab switch, so its data is reloaded. */}
      <main><Page key={tab} server={server} /></main>
    </div>
  );
}

function DemoBanner() {
  return (
    <div className="demo-banner">
      <b>Live demo.</b> The classifier, routing, CSV upload, review, history and dashboard run here as in the
      full app. The AI assistant uses a hosted model (Groq) instead of the local Ollama model, and similar-ticket
      search only runs in the local version. Tickets you enter are visible to other visitors and reset from time
      to time, so don't type personal data.{" "}
      <a href="https://github.com/monish1404/smart-ticket-router" target="_blank" rel="noreferrer">Source code on GitHub</a>
    </div>
  );
}
