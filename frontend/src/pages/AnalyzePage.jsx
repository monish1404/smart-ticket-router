// Analyze a ticket. "Classify" returns category and routing in milliseconds.
// "Analyze with AI" shows the category and similar tickets first, then the LLM answer (~10-15 s on a laptop CPU).
import { useEffect, useState } from "react";
import { askAssistant, classifyTicket, findSimilar } from "../api.js";
import { ROUTING_TEXT } from "../constants.js";


const IMPACT_TEXT = { single_user: "one user", team: "a team", organization: "whole company" };

const EXAMPLES = [
  "My laptop screen keeps flickering and goes black",
  "I can't sign in to my email, it says my account is locked",
  "Please order a new keyboard and mouse for the new joiner",
];

export default function AnalyzePage({ server = {} }) {
  const [text, setText] = useState("");
  const [loading, setLoading] = useState(null);   // null, "classify" or "analyze"
  const [thinking, setThinking] = useState(false); // true while waiting for the LLM
  const [error, setError] = useState("");
  const [classification, setClassification] = useState(null);
  const [similar, setSimilar] = useState([]);
  const [assistant, setAssistant] = useState(null);
  const [seconds, setSeconds] = useState(null);

  async function run(kind) {
    setLoading(kind);
    setError("");
    setAssistant(null);
    setSimilar([]);
    setSeconds(null);
    try {
      // Fast part first: both requests run in parallel.
      const [result, similarTickets] = await Promise.all([
        classifyTicket(text),
        kind === "analyze" ? findSimilar(text).catch(() => []) : [],
      ]);
      setClassification(result);
      setSimilar(similarTickets);
      setLoading(null);

      // Slow part: the LLM answer.
      if (kind === "analyze") {
        setThinking(true);
        const ai = await askAssistant(text, result.id);
        setAssistant(ai.assistant);
        setSeconds(ai.seconds);
      }
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(null);
      setThinking(false);
    }
  }

  const tooShort = text.trim().length < 3;

  return (
    <div className="page">
      <section className="card">
        <h2>New ticket</h2>
        <textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Describe the IT problem, e.g. 'My laptop won't turn on after the update'"
          rows={5}
        />
        <div className="examples">
          Try:{" "}
          {EXAMPLES.map((ex) => (
            <button key={ex} className="link" onClick={() => setText(ex)}>{ex}</button>
          ))}
        </div>
        <div className="actions">
          <button onClick={() => run("classify")} disabled={tooShort || loading || thinking}>
            {loading === "classify" ? "Classifying..." : "Classify"}
          </button>
          <button className="primary" onClick={() => run("analyze")} disabled={tooShort || loading || thinking}>
            {loading === "analyze" || thinking ? "Analyzing..." : "Analyze with AI"}
          </button>
        </div>
        {error && <p className="error">{error}</p>}
      </section>

      {classification && <ClassificationCard result={classification} />}
      {thinking && <ThinkingCard hosted={server.llm === "groq"} search={server.search !== false} />}
      {assistant && <AssistantCard answer={assistant} seconds={seconds} />}
      {similar.length > 0 && <SimilarCard tickets={similar} />}
    </div>
  );
}

function ClassificationCard({ result }) {
  return (
    <section className="card">
      <h2>Category</h2>
      <div className="headline">
        <span className="category">{result.category}</span>
        <span className={`badge ${result.routing}`}>{ROUTING_TEXT[result.routing]}</span>
      </div>
      <p className="muted">Saved to history as ticket #{result.id}</p>
      <h3>Top guesses <span className="muted">(model confidence, not measured accuracy)</span></h3>
      {result.top_predictions.map((p) => (
        <div key={p.category} className="bar-row">
          <span className="bar-label">{p.category}</span>
          <div className="bar"><div style={{ width: `${p.probability * 100}%` }} /></div>
          <span className="bar-value">{(p.probability * 100).toFixed(1)}%</span>
        </div>
      ))}
    </section>
  );
}

// Placeholder with an elapsed-time counter while the LLM works.
function ThinkingCard({ hosted, search }) {
  const [elapsed, setElapsed] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => setElapsed((s) => s + 1), 1000);
    return () => clearInterval(timer);
  }, []);
  return (
    <section className="card thinking">
      <h2>AI assistant</h2>
      <p><span className="spinner" /> The AI is reading the ticket{search && " and similar past tickets"}... {elapsed} s</p>
      <p className="muted">
        {hosted
          ? "Usually a few seconds with the hosted model."
          : "Usually 10-15 seconds on a laptop. The first request after a break can take longer while the model loads."}
      </p>
    </section>
  );
}

export function AssistantCard({ answer, seconds }) {
  return (
    <section className="card">
      <h2>AI assistant {seconds != null && <span className="muted">({seconds} s)</span>}</h2>
      <p className="ai-note">AI-generated suggestions from an LLM. Verify before acting.</p>
      <p>{answer.summary}</p>
      <p>
        <span className={`badge priority-${answer.priority.toLowerCase()}`}>Priority: {answer.priority}</span>{" "}
        {answer.impact && (
          <span className="muted">
            = impact <b>{IMPACT_TEXT[answer.impact]}</b> &times; urgency <b>{answer.urgency}</b>
          </span>
        )}
      </p>
      <p className="muted">Suggestion for the agent to confirm: {answer.priority_reason}</p>
      <div className="columns">
        <List title="Symptoms" items={answer.symptoms} />
        <List title="Possible causes" items={answer.possible_causes} />
      </div>
      <h3>Troubleshooting steps</h3>
      <ol>{answer.troubleshooting_steps.map((s, i) => <li key={i}>{s}</li>)}</ol>
    </section>
  );
}

function List({ title, items }) {
  return (
    <div>
      <h3>{title}</h3>
      <ul>{items.map((item, i) => <li key={i}>{item}</li>)}</ul>
    </div>
  );
}

function SimilarCard({ tickets }) {
  return (
    <section className="card">
      <h2>Similar past tickets</h2>
      <table>
        <thead>
          <tr><th>Similarity</th><th>Category</th><th>Ticket</th></tr>
        </thead>
        <tbody>
          {tickets.map((t, i) => (
            <tr key={i}>
              <td>{(t.similarity * 100).toFixed(0)}%</td>
              <td>{t.category}</td>
              <td>{t.text}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
