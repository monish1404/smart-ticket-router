// Analyze a ticket. "Classify" returns category and routing in milliseconds.
// "Analyze with AI" shows the category and similar tickets first, then the LLM answer (~10-15 s on a laptop CPU).
import { useEffect, useState } from "react";
import { askAssistant, classifyTicket, findSimilar, getModelInfo } from "../api.js";
import { ReviewBox } from "../components.jsx";
import { ROUTING_TEXT, percent } from "../constants.js";


const IMPACT_TEXT = { single_user: "one user", team: "a team", organization: "the whole company" };

// What happens next, in plain words, for each routing level.
const NEXT_STEP = {
  auto_route: (c) => `Sent straight to the ${c} team. No one needs to check it.`,
  agent_confirm: (c) => `Likely ${c}. The model is usually right at this level, so an agent just confirms it.`,
  needs_human: () => "That is too unsure to route, so a person picks the category below (or later on the Review page).",
};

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
  const [categories, setCategories] = useState([]);  // all categories, for the "Other category" list
  useEffect(() => { getModelInfo().then((info) => setCategories(info.categories)).catch(() => {}); }, []);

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
      <section className="hero">
        <h2>Triage an IT ticket in seconds</h2>
        <p>Type a ticket. The model picks the category and decides if it can be routed on its own. The AI writes a summary and suggests fixes.</p>
        <div className="hero-stats">
          <span><b>86.6%</b> accuracy on test tickets</span>
          <span><b>98.6%</b> right when routed automatically</span>
          <span><b>8</b> IT categories</span>
        </div>
      </section>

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
          <button className="primary" onClick={() => run("analyze")} disabled={tooShort || loading || thinking}>
            {loading === "analyze" || thinking ? "Analyzing..." : "Analyze with AI"}
          </button>
          <button onClick={() => run("classify")} disabled={tooShort || loading || thinking}>
            {loading === "classify" ? "Classifying..." : "Category only (instant)"}
          </button>
        </div>
        {error && <p className="error">{error}</p>}
      </section>

      {classification && <ClassificationCard key={classification.id} result={classification} categories={categories} />}
      {thinking && <ThinkingCard hosted={server.llm === "groq"} search={server.search !== false} />}
      {assistant && <AssistantCard answer={assistant} seconds={seconds} />}
      {similar.length > 0 && <SimilarCard tickets={similar} />}
    </div>
  );
}

function ClassificationCard({ result, categories }) {
  const [first, ...others] = result.top_predictions;
  return (
    <section className={`card result result-${result.routing}`}>
      <h2>Result <span className="muted">· ticket #{result.id}, saved to History</span></h2>
      <div className="headline">
        <span className="category">
          {result.routing === "needs_human" && <span className="muted">Best guess: </span>}{result.category}
        </span>
        <span className={`badge ${result.routing}`}>{ROUTING_TEXT[result.routing]}</span>
      </div>
      <p className="next-step">
        The model is <b>{percent(first.probability, 0)} sure</b>. {NEXT_STEP[result.routing](result.category)}
      </p>
      {result.routing === "auto_route" ? (
        <p className="muted small">
          Other possible categories: {others.map((p) => `${p.category} (${percent(p.probability, 0)})`).join(", ")}
        </p>
      ) : (
        <ReviewBox ticket={result} categories={categories} />
      )}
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
    <section className="card ai-card thinking">
      <h2><span className="ai-spark">✦</span> AI analysis</h2>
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
    <section className="card ai-card">
      <h2><span className="ai-spark">✦</span> AI analysis {seconds != null && <span className="muted">({seconds} s)</span>}</h2>
      <p className="summary">{answer.summary}</p>
      <p>
        <span className={`badge priority-${answer.priority.toLowerCase()}`}>{answer.priority} priority</span>{" "}
        {answer.impact && (
          <span className="muted">
            {answer.priority_reason} (affects {IMPACT_TEXT[answer.impact]}, urgency {answer.urgency})
          </span>
        )}
      </p>
      <h3>Suggested fixes, in order</h3>
      <ol className="fixes">{answer.troubleshooting_steps.map((s, i) => <li key={i}>{s}</li>)}</ol>
      <div className="columns">
        <List title="Possible causes" items={answer.possible_causes} />
        <List title="Symptoms" items={answer.symptoms} />
      </div>
      <p className="ai-note">Written by an AI model. The agent should check the steps before acting.</p>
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
