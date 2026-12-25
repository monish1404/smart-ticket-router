"""Pydantic request and response models. FastAPI uses them for validation and the /docs page."""
from typing import Literal

from pydantic import BaseModel, Field

Routing = Literal["auto_route", "agent_confirm", "needs_human"]


class TicketIn(BaseModel):
    text: str = Field(..., min_length=3, max_length=20_000, examples=["My laptop screen keeps flickering"])


class Prediction(BaseModel):
    category: str
    probability: float


class ClassifyOut(BaseModel):
    id: int | None = None  # history id
    category: str
    confidence: float      # the model's probability for its top category, not a measured accuracy
    routing: Routing
    top_predictions: list[Prediction]


class SimilarIn(BaseModel):
    text: str = Field(..., min_length=3, max_length=20_000, examples=["I can't sign in to my account"])
    top_k: int = Field(5, ge=1, le=20)


class SimilarTicket(BaseModel):
    text: str
    category: str
    similarity: float  # cosine similarity: 1.0 = same meaning, ~0 = unrelated


class AssistantAnswer(BaseModel):
    """LLM-generated suggestions for an agent to verify. Not verified facts."""
    summary: str
    symptoms: list[str]
    possible_causes: list[str]
    troubleshooting_steps: list[str]
    priority: str          # Low / Medium / High / Critical, from PRIORITY_MATRIX[impact][urgency]
    priority_reason: str
    impact: str | None = None   # None for rows saved before impact/urgency existed
    urgency: str | None = None


class AssistIn(BaseModel):
    text: str = Field(..., min_length=3, max_length=20_000)
    ticket_id: int | None = None  # if given, the answer is also saved on that history row


class AssistOut(BaseModel):
    assistant: AssistantAnswer
    seconds: float


class AnalyzeOut(BaseModel):
    classification: ClassifyOut
    similar_tickets: list[SimilarTicket]
    assistant: AssistantAnswer
    seconds: float


class UploadOut(BaseModel):
    rows: int
    skipped_empty: int
    text_column: str
    first_id: int
    last_id: int
    by_category: dict[str, int]
    by_routing: dict[str, int]
    seconds: float


class DayCount(BaseModel):
    date: str
    tickets: int


class StatsOut(BaseModel):
    total_tickets: int
    average_confidence: float
    auto_route_rate: float
    by_category: dict[str, int]
    by_routing: dict[str, int]
    by_status: dict[str, int]  # now: auto_route / agent_confirm / needs_human still open, plus done_by_human
    by_source: dict[str, int]
    per_day: list[DayCount]
    awaiting_review: int     # not auto-routed and not reviewed yet
    reviewed: int
    review_agreement: float  # share of reviewed tickets where the human kept the model's category


class HistoryItem(BaseModel):
    id: int
    created_at: str
    text: str
    category: str
    confidence: float
    routing: Routing
    source: str
    assistant: AssistantAnswer | None
    reviewed_category: str | None = None


class HistoryOut(BaseModel):
    total: int
    tickets: list[HistoryItem]


class TicketDetail(HistoryItem):
    top_predictions: list[Prediction]
    suggested_team: str
    assign_to: str


class ReviewItem(HistoryItem):
    top_predictions: list[Prediction]


class ReviewQueueOut(BaseModel):
    total: int
    tickets: list[ReviewItem]


class ReviewIn(BaseModel):
    category: str = Field(..., examples=["Access"])


class TriageIn(BaseModel):
    """What a help desk sends for a new ticket."""
    external_id: str = Field(..., min_length=1, max_length=100, examples=["INC0012345"])
    subject: str = Field("", max_length=500, examples=["Laptop screen flickering"])
    description: str = Field(..., min_length=3, max_length=20_000,
                             examples=["My laptop screen keeps flickering and goes black."])


class TriageOut(BaseModel):
    external_id: str
    incidentiq_id: int
    category: str
    confidence: float
    routing: Routing
    suggested_team: str
    assign_to: str    # the team, or the triage queue when a human must decide
    needs_human: bool
    top_predictions: list[Prediction]
