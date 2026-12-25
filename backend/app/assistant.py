"""AI assistant: asks an LLM to analyze one ticket using RAG.

Two places the LLM can run, chosen with LLM_PROVIDER:
  ollama (default)  a local model on your own computer: free, and ticket text never leaves the machine
  groq              a hosted model through Groq's API: used by the public Vercel demo, which can't run Ollama
Both get the same prompt and must return the same JSON; only the HTTP call differs.

1. Retrieve: similar past tickets come from semantic search (search.py).
2. Augment:  they are added to the prompt as context.
3. Generate: the LLM returns a summary, symptoms, causes, steps, impact and urgency.

The LLM only judges impact and urgency. The priority comes from a fixed matrix,
so the same inputs always give the same, explainable priority.
"""
import json
import os

import requests

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "groq" if os.getenv("VERCEL") else "ollama")  # "ollama" or "groq"
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434") + "/api/chat"
LLM_MODEL = os.getenv("LLM_MODEL", "llama3.2:3b")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")  # supports strict JSON-schema output
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")  # secret: set it in the environment, never in code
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

# Structured output: the reply must match this JSON schema (Ollama "format", Groq "json_schema").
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
    "additionalProperties": False,
}


class LLMUnavailable(Exception):
    """The LLM can't answer: Ollama not running, model missing, no API key, or a rate limit."""


OllamaUnavailable = LLMUnavailable  # older name, kept so existing code and tests keep working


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
    if not similar:
        lines.append("(none available: answer from the new ticket alone)")
    return "\n".join(lines)


def ask_ollama(messages: list[dict]) -> str:
    try:
        response = requests.post(
            OLLAMA_URL,
            json={
                "model": LLM_MODEL,
                "messages": messages,
                "format": ANSWER_SCHEMA,
                "options": {"temperature": 0.2, "num_predict": 350},  # short, mostly consistent answers
                "stream": False,
                "keep_alive": "30m",  # keep the model loaded between requests (Ollama's default is 5 min)
            },
            timeout=180,
        )
    except requests.exceptions.RequestException as error:
        raise LLMUnavailable("Can't reach Ollama. Is the Ollama app running?") from error
    if response.status_code == 404:
        raise LLMUnavailable(f"Ollama doesn't have the model '{LLM_MODEL}'. Run: ollama pull {LLM_MODEL}")
    if not response.ok:
        raise LLMUnavailable(f"Ollama returned an error (HTTP {response.status_code}).")
    return response.json()["message"]["content"]


def ask_groq(messages: list[dict]) -> str:
    if not GROQ_API_KEY:
        raise LLMUnavailable("The AI assistant isn't set up here: GROQ_API_KEY is missing.")
    try:
        response = requests.post(
            GROQ_URL,
            headers={"Authorization": f"Bearer {GROQ_API_KEY}"},
            json={
                "model": GROQ_MODEL,
                "messages": messages,
                "response_format": {"type": "json_schema",
                                    "json_schema": {"name": "ticket_analysis", "strict": True,
                                                    "schema": ANSWER_SCHEMA}},
                "temperature": 0.2,
                "max_completion_tokens": 2000,  # room for the model's reasoning plus the short answer
            },
            timeout=60,
        )
    except requests.exceptions.RequestException as error:
        raise LLMUnavailable("Can't reach the AI service right now. Try again in a minute.") from error
    if response.status_code == 429:
        raise LLMUnavailable("The free AI demo limit was reached. Please try again later.")
    if response.status_code in (401, 403):
        raise LLMUnavailable("The AI service rejected the API key.")
    if not response.ok:
        raise LLMUnavailable(f"The AI service returned an error (HTTP {response.status_code}).")
    return response.json()["choices"][0]["message"]["content"]


def analyze_ticket(ticket_text: str, category: str, confidence: float, similar: list[dict]) -> dict:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_message(ticket_text, category, confidence, similar)},
    ]
    content = ask_groq(messages) if LLM_PROVIDER == "groq" else ask_ollama(messages)

    answer = json.loads(content)
    answer["priority"] = PRIORITY_MATRIX[answer["impact"]][answer["urgency"]]
    answer["priority_reason"] = answer.pop("impact_urgency_reason")
    return answer
