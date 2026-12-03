"""AI assistant: asks a local LLM (Ollama) to analyze one ticket using RAG.

1. Retrieve: similar past tickets come from semantic search (search.py).
2. Augment:  they are added to the prompt as context.
3. Generate: the LLM returns a summary, symptoms, causes, steps, impact and urgency.

The LLM only judges impact and urgency. The priority comes from a fixed matrix,
so the same inputs always give the same, explainable priority.
"""
import json
import os

import requests

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434") + "/api/chat"
LLM_MODEL = os.getenv("LLM_MODEL", "llama3.2:3b")
IMPACTS = ["single_user", "team", "organization"]
URGENCIES = ["low", "medium", "high"]

# ITIL-style priority matrix: priority = impact x urgency.
PRIORITY_MATRIX = {
    #                  urgency: low       medium     high
    "organization": {"low": "Medium", "medium": "High",   "high": "Critical"},
    "team":         {"low": "Low",    "medium": "Medium", "high": "High"},
    "single_user":  {"low": "Low",    "medium": "Low",    "high": "Medium"},
}

SYSTEM_PROMPT = """You are an experienced IT help desk assistant. You help a human support agent handle a ticket.

You will get the new ticket, the category our classifier predicted, and similar past tickets from our history.
Use the similar tickets as hints about how this company's issues usually look, but focus on the NEW ticket.
Past ticket texts were preprocessed (lowercase, common words removed), so they may read oddly.

Rules:
- Be concise and practical. Write for a support agent, not the end user.
- summary: at most 2 short sentences. Say WHAT is wrong, not what to do.
- symptoms: 1 to 4 items, each one DIFFERENT. Do not repeat the same symptom in other words.
- possible_causes: 2 to 4 items, most likely first.
- troubleshooting_steps: 3 to 5 steps a help desk agent could actually do, simplest and quickest first.
- If the ticket is too vague to diagnose, say so in the summary and make the first step "Ask the user ..."

Judge two things (the app turns them into a priority):
- impact: who is affected?
  single_user = one person; team = a group, department or office; organization = the whole company or a
  business-critical system for everyone. If the ticket doesn't say others are affected, choose single_user.
- urgency: how badly is work blocked right now?
  high = cannot work at all AND no workaround, or a deadline today;
  medium = a key function is broken but a workaround exists (e.g. webmail instead of the Outlook app, another PC);
  low = a request, a question, an order, or a minor annoyance.
- impact_urgency_reason: one sentence explaining your impact and urgency choice."""

# Ollama structured output: the reply must match this JSON schema.
ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "symptoms": {"type": "array", "items": {"type": "string"}},
        "possible_causes": {"type": "array", "items": {"type": "string"}},
        "troubleshooting_steps": {"type": "array", "items": {"type": "string"}},
        "impact": {"type": "string", "enum": IMPACTS},
        "urgency": {"type": "string", "enum": URGENCIES},
        "impact_urgency_reason": {"type": "string"},
    },
    "required": ["summary", "symptoms", "possible_causes", "troubleshooting_steps",
                 "impact", "urgency", "impact_urgency_reason"],
}


class OllamaUnavailable(Exception):
    """Ollama is not running, timed out, or the model is not installed."""


def build_user_message(ticket_text: str, category: str, confidence: float, similar: list[dict]) -> str:
    lines = [
        f"NEW TICKET:\n{ticket_text}",
        "",
        f"PREDICTED CATEGORY: {category} (confidence {confidence:.0%})",
        "",
        "SIMILAR PAST TICKETS:",
    ]
    for i, t in enumerate(similar, start=1):
        lines.append(f"{i}. [{t['category']}] {t['text'][:300]}")
    return "\n".join(lines)


def analyze_ticket(ticket_text: str, category: str, confidence: float, similar: list[dict]) -> dict:
    try:
        response = requests.post(
            OLLAMA_URL,
            json={
                "model": LLM_MODEL,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": build_user_message(ticket_text, category, confidence, similar)},
                ],
                "format": ANSWER_SCHEMA,
                "options": {"temperature": 0.2, "num_predict": 350},  # short, mostly consistent answers
                "stream": False,
                "keep_alive": "30m",  # keep the model loaded between requests (Ollama's default is 5 min)
            },
            timeout=180,
        )
    except requests.exceptions.RequestException as error:
        raise OllamaUnavailable("Can't reach Ollama. Is the Ollama app running?") from error
    if response.status_code == 404:
        raise OllamaUnavailable(f"Ollama doesn't have the model '{LLM_MODEL}'. Run: ollama pull {LLM_MODEL}")
    if not response.ok:
        raise OllamaUnavailable(f"Ollama returned an error (HTTP {response.status_code}).")

    answer = json.loads(response.json()["message"]["content"])
    answer["priority"] = PRIORITY_MATRIX[answer["impact"]][answer["urgency"]]
    answer["priority_reason"] = answer.pop("impact_urgency_reason")
    return answer
