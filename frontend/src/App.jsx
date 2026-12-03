// App frame: header with tabs and the selected page (no router needed for five pages).
import { useState } from "react";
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

      {/* key remounts the page on every tab switch, so its data is reloaded. */}
      <main><Page key={tab} /></main>
    </div>
  );
}
