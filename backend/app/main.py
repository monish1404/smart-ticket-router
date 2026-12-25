"""IncidentIQ API: ticket classification, routing, similar-ticket search, LLM assistant, history and stats.

Run from the project folder:  python run_server.py   (or: uvicorn backend.app.main:app --reload)
"""
import io
import logging
import time
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass
from typing import Literal

import pandas as pd
from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .assistant import LLM_PROVIDER, LLMUnavailable, analyze_ticket
from .config import CORS_ORIGINS, DEMO_MODE, MAX_UPLOAD_MB, MAX_UPLOAD_ROWS, UPLOAD_CHUNK_SIZE, WEBSITE_DIR
from .db import (attach_assistant, clear_all, get_history, get_stats, get_ticket, init_db, review_ticket,
                 save_many, save_ticket, tickets_dataframe)
from .ml import METRICS_PATH, Classifier, assignment_for, routing_quality, team_for
from .schemas import (AnalyzeOut, AssistIn, AssistOut, ClassifyOut, HistoryItem, HistoryOut, ReviewIn,
                      ReviewQueueOut, Routing, SimilarIn, SimilarTicket, StatsOut, TicketDetail, TicketIn,
                      TriageIn, TriageOut, UploadOut)
from .search import SimilarTicketSearch, index_exists

logger = logging.getLogger("incidentiq")
logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(message)s")

state = {}  # objects loaded once at startup and shared by all requests


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    state["classifier"] = Classifier()
    state["routing_quality"] = routing_quality(state["classifier"])
    logger.info("Classifier loaded: %d categories", len(state["classifier"].categories))

    # Semantic search is optional: the API still runs without the index or the embedding model.
    if index_exists():
        try:
            state["search"] = SimilarTicketSearch()
            logger.info("Search index loaded: %d past tickets", len(state["search"].tickets))
        except Exception as error:  # e.g. the embedding model can't be downloaded
            logger.warning("Similar-ticket search disabled: %s", error)
    else:
        logger.warning("No search index found. Run notebook 03 to enable /similar.")
    yield


app = FastAPI(
    title="IncidentIQ AI",
    description="AI triage for IT tickets: classify, route by confidence, find similar incidents, "
                "and get LLM suggestions for an agent to verify.",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])


@dataclass
class TicketFilters:
    """Query filters shared by /history and /export-csv."""
    category: str | None = None
    routing: Routing | None = None
    reviewed: Literal["yes", "no"] | None = None
    first_id: int | None = None  # first_id + last_id select the tickets of one upload
    last_id: int | None = None
    search: str | None = Query(None, max_length=200, description="Ticket id or text to search for")


def similar_tickets_for(text: str) -> list[dict]:
    return state["search"].search(text, top_k=5) if "search" in state else []


def ask_llm(text: str, classification: dict, similar: list[dict]) -> dict:
    try:
        return analyze_ticket(text, classification["category"], classification["confidence"], similar)
    except LLMUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error))
    except (ValueError, KeyError):
        raise HTTPException(status_code=502, detail="The LLM returned an answer that couldn't be read. Try again.")


# ---------- Classification and AI ----------

@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse(url="/app/" if (WEBSITE_DIR / "index.html").exists() else "/docs")


@app.get("/health")
def health():
    """Also tells the website what this server can do, so it can explain missing features."""
    return {"status": "ok", "search": "search" in state, "demo": DEMO_MODE, "llm": LLM_PROVIDER,
            "max_upload_mb": MAX_UPLOAD_MB, "max_upload_rows": MAX_UPLOAD_ROWS}


@app.post("/classify", response_model=ClassifyOut)
def classify(ticket: TicketIn):
    """Category, confidence, routing and top-3 alternatives. Saved to history."""
    prediction = state["classifier"].predict(ticket.text)
    prediction["id"] = save_ticket(ticket.text, prediction, source="classify")
    return prediction


@app.post("/similar", response_model=list[SimilarTicket])
def similar(query: SimilarIn):
    """Past tickets with the most similar meaning (sentence embeddings + cosine similarity)."""
    if "search" not in state:
        raise HTTPException(status_code=503, detail="Search index not available. Run notebook 03 first.")
    return state["search"].search(query.text, top_k=query.top_k)


@app.post("/assist", response_model=AssistOut)
def assist(request: AssistIn):
    """Only the LLM part of /analyze, so the website can show the fast results first."""
    start = time.perf_counter()
    classification = state["classifier"].predict(request.text)
    answer = ask_llm(request.text, classification, similar_tickets_for(request.text))
    if request.ticket_id is not None:
        attach_assistant(request.ticket_id, answer)
    return {"assistant": answer, "seconds": round(time.perf_counter() - start, 2)}


@app.post("/analyze", response_model=AnalyzeOut)
def analyze(ticket: TicketIn):
    """Classification + similar tickets + LLM suggestions (RAG) in one call. Needs Ollama."""
    start = time.perf_counter()
    classification = state["classifier"].predict(ticket.text)
    similar = similar_tickets_for(ticket.text)
    answer = ask_llm(ticket.text, classification, similar)
    classification["id"] = save_ticket(ticket.text, classification, source="analyze", assistant=answer)
    return {
        "classification": classification,
        "similar_tickets": similar,
        "assistant": answer,
        "seconds": round(time.perf_counter() - start, 2),
    }


@app.get("/model-info")
def model_info():
    """Categories, notebook 01 metrics, and test-set share/accuracy per routing level."""
    metrics = pd.read_csv(METRICS_PATH).to_dict(orient="records") if METRICS_PATH.exists() else []
    return {"categories": state["classifier"].categories, "metrics": metrics,
            "routing_quality": state["routing_quality"]}


# ---------- Help desk integration ----------

@app.post("/triage", response_model=TriageOut)
def triage(ticket: TriageIn):
    """For an existing help desk: send a new ticket, get the category, team and whether a human must decide.

    IncidentIQ does not assign tickets itself; the calling help desk does. See helpdesk_demo.py.
    """
    text = f"{ticket.subject}. {ticket.description}" if ticket.subject else ticket.description
    prediction = state["classifier"].predict(text)
    return {
        "external_id": ticket.external_id,
        "incidentiq_id": save_ticket(text, prediction, source="api"),
        "category": prediction["category"],
        "confidence": prediction["confidence"],
        "routing": prediction["routing"],
        "suggested_team": team_for(prediction["category"]),
        "assign_to": assignment_for(prediction["category"], prediction["routing"]),
        "needs_human": prediction["routing"] == "needs_human",
        "top_predictions": prediction["top_predictions"],
    }


# ---------- History and dashboard ----------

@app.get("/history", response_model=HistoryOut)
def history(
    filters: TicketFilters = Depends(),
    limit: int = Query(20, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    """Saved tickets, newest first."""
    return get_history(limit=limit, offset=offset, **asdict(filters))


@app.get("/history/{ticket_id}", response_model=TicketDetail)
def history_item(ticket_id: int):
    """One ticket with the model's top-3 and where it should be assigned (a human review wins)."""
    ticket = get_ticket(ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail=f"No ticket with id {ticket_id}")
    ticket["top_predictions"] = state["classifier"].predict(ticket["text"])["top_predictions"]
    if ticket["reviewed_category"]:
        ticket["suggested_team"] = ticket["assign_to"] = team_for(ticket["reviewed_category"])
    else:
        ticket["suggested_team"] = team_for(ticket["category"])
        ticket["assign_to"] = assignment_for(ticket["category"], ticket["routing"])
    return ticket


@app.delete("/history")
def delete_history():
    """Delete all saved tickets, reviews and AI answers. Cannot be undone."""
    if DEMO_MODE:  # the public demo has no login, so visitors can't wipe each other's tickets
        raise HTTPException(status_code=403, detail="Clearing all data is turned off in the public demo.")
    return {"deleted": clear_all()}


@app.get("/stats", response_model=StatsOut)
def stats():
    return get_stats()


@app.get("/export-csv")
def export_csv(filters: TicketFilters = Depends()):
    """Saved tickets as CSV, with the same filters as /history."""
    buffer = io.StringIO()
    tickets_dataframe(**asdict(filters)).to_csv(buffer, index=False)
    buffer.seek(0)
    return StreamingResponse(buffer, media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=incidentiq_history.csv"})


# ---------- Human review ----------

@app.get("/review-queue", response_model=ReviewQueueOut)
def review_queue(routing: Literal["needs_human", "agent_confirm"] = "needs_human",
                 limit: int = Query(10, ge=1, le=50)):
    """Unreviewed tickets of one routing level, with the model's top-3 as suggestions."""
    queue = get_history(limit=limit, routing=routing, reviewed="no")
    for ticket in queue["tickets"]:
        ticket["top_predictions"] = state["classifier"].predict(ticket["text"])["top_predictions"]
    return queue


@app.post("/history/{ticket_id}/review", response_model=HistoryItem)
def review(ticket_id: int, body: ReviewIn):
    """Save the category a human chose. Reviewed tickets are labeled data for future retraining."""
    if body.category not in state["classifier"].categories:
        raise HTTPException(status_code=400, detail=f"Unknown category. Use one of {state['classifier'].categories}")
    if not review_ticket(ticket_id, body.category):
        raise HTTPException(status_code=404, detail=f"No ticket with id {ticket_id}")
    return get_ticket(ticket_id)


# ---------- Bulk CSV upload ----------

TEXT_COLUMN_GUESSES = ["text", "ticket", "description", "document", "body", "message", "summary"]


def find_text_column(df: pd.DataFrame) -> str | None:
    """A column with a usual name, else the text column with the longest average length."""
    lower = {c.lower(): c for c in df.columns}
    column = next((lower[g] for g in TEXT_COLUMN_GUESSES if g in lower), None)
    if column is None:
        text_columns = df.select_dtypes(include=["object", "string"])
        if not text_columns.empty:
            column = text_columns.apply(lambda col: col.astype(str).str.len().mean()).idxmax()
    return column


@app.post("/upload-csv", response_model=UploadOut)
def upload_csv(
    file: UploadFile = File(..., description="CSV with one ticket per row"),
    text_column: str | None = Query(None, description="Column with the ticket text. Empty = auto-detect."),
):
    """Classify and save every row of a CSV (classifier only, no LLM)."""
    start = time.perf_counter()
    if file.size is not None and file.size > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"File is larger than {MAX_UPLOAD_MB} MB.")
    try:
        df = pd.read_csv(file.file)
    except Exception:
        raise HTTPException(status_code=400, detail="Could not read the file. Is it a CSV?")

    text_column = text_column or find_text_column(df)
    if text_column not in df.columns:
        raise HTTPException(status_code=400,
                            detail=f"Choose the text column with text_column. Columns in your file: {list(df.columns)}")

    texts = df[text_column].fillna("").astype(str).str.strip()
    texts = texts[texts.str.len() >= 3].tolist()
    if not texts:
        raise HTTPException(status_code=400, detail=f"Column '{text_column}' has no ticket text.")
    if len(texts) > MAX_UPLOAD_ROWS:
        raise HTTPException(status_code=400, detail=f"Too many rows ({len(texts)}). The limit is {MAX_UPLOAD_ROWS}.")

    # One model call and one bulk INSERT per chunk keeps memory flat for large files.
    predictions, ids = [], []
    for i in range(0, len(texts), UPLOAD_CHUNK_SIZE):
        chunk = texts[i:i + UPLOAD_CHUNK_SIZE]
        chunk_predictions = state["classifier"].predict_many(chunk)
        ids += save_many(chunk, chunk_predictions, source="csv")
        predictions += chunk_predictions

    results = pd.DataFrame(predictions)
    return {
        "rows": len(texts),
        "skipped_empty": len(df) - len(texts),
        "text_column": text_column,
        "first_id": ids[0],
        "last_id": ids[-1],
        "by_category": results["category"].value_counts().to_dict(),
        "by_routing": results["routing"].value_counts().to_dict(),
        "seconds": round(time.perf_counter() - start, 2),
    }


# ---------- Website ----------
# The built React app is served at /app/, so one server runs the API and the website.

if WEBSITE_DIR.exists():
    app.mount("/app", StaticFiles(directory=WEBSITE_DIR, html=True), name="website")


@app.middleware("http")
async def no_cache_for_website_html(request, call_next):
    """Make browsers re-check index.html so a rebuilt site shows after a normal refresh.
    Files in /app/assets/ get new names on every build, so they can stay cached."""
    response = await call_next(request)
    path = request.url.path
    if path.startswith("/app") and not path.startswith("/app/assets/"):
        response.headers["Cache-Control"] = "no-cache"
    return response
