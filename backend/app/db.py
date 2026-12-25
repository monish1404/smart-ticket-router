"""Database access with SQLAlchemy.

The same code runs on SQLite (local file, the default) and PostgreSQL (Docker):
only DATABASE_URL changes.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from sqlalchemy import (DateTime, Float, Integer, String, Text, create_engine, delete, func, insert, inspect,
                        select, text)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from .config import DATABASE_URL

engine = create_engine(DATABASE_URL)


class Base(DeclarativeBase):
    pass


class TicketRecord(Base):
    __tablename__ = "tickets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    text: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(50))
    confidence: Mapped[float] = mapped_column(Float)
    routing: Mapped[str] = mapped_column(String(20))
    source: Mapped[str] = mapped_column(String(20))  # classify, analyze, csv or api
    assistant_json: Mapped[str | None] = mapped_column(Text, nullable=True)  # LLM answer, if analyzed
    reviewed_category: Mapped[str | None] = mapped_column(String(50), nullable=True)  # set by a human
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "created_at": self.created_at.isoformat(),
            "text": self.text,
            "category": self.category,
            "confidence": self.confidence,
            "routing": self.routing,
            "source": self.source,
            "assistant": json.loads(self.assistant_json) if self.assistant_json else None,
            "reviewed_category": self.reviewed_category,
        }


def init_db() -> None:
    """Create the table if needed. Safe to call on every start."""
    if engine.url.get_backend_name() == "sqlite" and engine.url.database:
        Path(engine.url.database).parent.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(engine)
    _add_missing_columns()


def _add_missing_columns() -> None:
    """Minimal migration: create_all() never alters an existing table, so databases created before the
    review feature get the new columns here. A larger project would use Alembic."""
    existing = {column["name"] for column in inspect(engine).get_columns("tickets")}
    new_columns = {"reviewed_category": "VARCHAR(50)", "reviewed_at": "TIMESTAMP WITH TIME ZONE"}
    with engine.begin() as connection:
        for name, sql_type in new_columns.items():
            if name not in existing:
                connection.execute(text(f"ALTER TABLE tickets ADD COLUMN {name} {sql_type}"))


def save_ticket(ticket_text: str, prediction: dict, source: str, assistant: dict | None = None) -> int:
    record = TicketRecord(
        created_at=datetime.now(timezone.utc),
        text=ticket_text,
        category=prediction["category"],
        confidence=prediction["confidence"],
        routing=prediction["routing"],
        source=source,
        assistant_json=json.dumps(assistant) if assistant else None,
    )
    with Session(engine) as session:
        session.add(record)
        session.commit()
        return record.id


def save_many(texts: list[str], predictions: list[dict], source: str = "csv") -> list[int]:
    """Bulk INSERT with plain dicts (much faster than one ORM object per row). Returns ids in input order."""
    now = datetime.now(timezone.utc)
    rows = [
        {"created_at": now, "text": t, "category": p["category"], "confidence": p["confidence"],
         "routing": p["routing"], "source": source, "assistant_json": None}
        for t, p in zip(texts, predictions)
    ]
    with Session(engine) as session:
        ids = session.scalars(insert(TicketRecord).returning(TicketRecord.id, sort_by_parameter_order=True), rows).all()
        session.commit()
        return list(ids)


def attach_assistant(ticket_id: int, assistant: dict) -> bool:
    with Session(engine) as session:
        record = session.get(TicketRecord, ticket_id)
        if record is None:
            return False
        record.assistant_json = json.dumps(assistant)
        record.source = "analyze"
        session.commit()
        return True


def review_ticket(ticket_id: int, category: str) -> bool:
    with Session(engine) as session:
        record = session.get(TicketRecord, ticket_id)
        if record is None:
            return False
        record.reviewed_category = category
        record.reviewed_at = datetime.now(timezone.utc)
        session.commit()
        return True


def _filtered(query, category=None, routing=None, reviewed=None, first_id=None, last_id=None, search=None):
    """Optional filters shared by the history list and the CSV export.

    reviewed: "yes" or "no". first_id/last_id: an id range, e.g. one CSV upload.
    search: a ticket id ("38168" or "#38168") or text to find anywhere in the ticket (case-insensitive).
    """
    if search and search.strip():
        search = search.strip().lstrip("#")
        if search.isdigit():
            query = query.where(TicketRecord.id == int(search))
        else:
            query = query.where(TicketRecord.text.icontains(search, autoescape=True))
    if category:
        query = query.where(TicketRecord.category == category)
    if routing:
        query = query.where(TicketRecord.routing == routing)
    if reviewed == "yes":
        query = query.where(TicketRecord.reviewed_category.is_not(None))
    elif reviewed == "no":
        query = query.where(TicketRecord.reviewed_category.is_(None))
    if first_id is not None:
        query = query.where(TicketRecord.id >= first_id)
    if last_id is not None:
        query = query.where(TicketRecord.id <= last_id)
    return query


def get_history(limit: int = 50, offset: int = 0, **filters) -> dict:
    query = _filtered(select(TicketRecord), **filters)
    with Session(engine) as session:
        total = session.scalar(select(func.count()).select_from(query.subquery()))
        rows = session.scalars(query.order_by(TicketRecord.id.desc()).limit(limit).offset(offset)).all()
        return {"total": total, "tickets": [row.to_dict() for row in rows]}


def get_ticket(ticket_id: int) -> dict | None:
    with Session(engine) as session:
        row = session.get(TicketRecord, ticket_id)
        return row.to_dict() if row else None


def get_stats() -> dict:
    """Dashboard numbers, counted by the database with GROUP BY."""
    def count_by(session, column):
        return {value: n for value, n in session.execute(select(column, func.count()).group_by(column))}

    day = func.date(TicketRecord.created_at)
    with Session(engine) as session:
        total = session.scalar(select(func.count(TicketRecord.id)))
        avg_confidence = session.scalar(select(func.avg(TicketRecord.confidence)))
        per_day = session.execute(select(day, func.count()).group_by(day).order_by(day)).all()
        awaiting_review = session.scalar(select(func.count()).where(
            TicketRecord.routing != "auto_route", TicketRecord.reviewed_category.is_(None)))
        reviewed = session.scalar(select(func.count()).where(TicketRecord.reviewed_category.is_not(None)))
        model_right = session.scalar(select(func.count()).where(TicketRecord.reviewed_category == TicketRecord.category))
        by_routing = count_by(session, TicketRecord.routing)
        # Where each ticket stands now: a reviewed ticket counts as "done by a human", not under its old level.
        open_by_routing = {value: n for value, n in session.execute(
            select(TicketRecord.routing, func.count())
            .where(TicketRecord.reviewed_category.is_(None)).group_by(TicketRecord.routing))}
        by_category = count_by(session, TicketRecord.category)
        by_source = count_by(session, TicketRecord.source)

    return {
        "total_tickets": total,
        "average_confidence": round(avg_confidence or 0, 4),
        "auto_route_rate": round(by_routing.get("auto_route", 0) / total, 4) if total else 0,
        "by_category": by_category,
        "by_routing": by_routing,
        "by_status": {**{r: open_by_routing.get(r, 0) for r in ("auto_route", "agent_confirm", "needs_human")},
                      "done_by_human": reviewed},
        "by_source": by_source,
        "per_day": [{"date": str(d), "tickets": n} for d, n in per_day],
        "awaiting_review": awaiting_review,
        "reviewed": reviewed,
        "review_agreement": round(model_right / reviewed, 4) if reviewed else 0,
    }


EXPORT_COLUMNS = ["id", "created_at", "text", "category", "confidence", "routing", "source", "reviewed_category"]


def tickets_dataframe(**filters) -> pd.DataFrame:
    query = _filtered(select(*(getattr(TicketRecord, c) for c in EXPORT_COLUMNS)), **filters)
    with Session(engine) as session:
        rows = session.execute(query.order_by(TicketRecord.id)).all()
    return pd.DataFrame(rows, columns=EXPORT_COLUMNS)


def clear_all() -> int:
    """Delete every saved ticket, review and AI answer. Returns the number of deleted rows."""
    with Session(engine) as session:
        deleted = session.execute(delete(TicketRecord)).rowcount
        session.commit()
        return deleted
