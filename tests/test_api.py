"""Automated tests for the IncidentIQ API. Run from the IncidentIQ folder:

    .venv\\Scripts\\python.exe -m pytest

They need the trained model (models/classifier.joblib from notebook 01).
They do NOT need Ollama: wherever the LLM would be called, we replace it with a fake answer.
"""
import pytest

from backend.app import assistant, main
from backend.app.ml import routing_for

FAKE_LLM_ANSWER = {
    "summary": "Outlook can't send email after a password reset.",
    "symptoms": ["Sending fails"],
    "possible_causes": ["Outlook still uses the old password"],
    "troubleshooting_steps": ["Re-enter the new password in Outlook"],
    "impact": "single_user",
    "urgency": "medium",
    "impact_urgency_reason": "One user, and webmail works as a workaround.",
}


# ---------- Small pure functions (no server needed) ----------

@pytest.mark.parametrize("confidence, expected", [
    (0.95, "auto_route"), (0.90, "auto_route"),
    (0.75, "agent_confirm"), (0.60, "agent_confirm"),
    (0.59, "needs_human"), (0.10, "needs_human"),
])
def test_routing_thresholds(confidence, expected):
    assert routing_for(confidence) == expected


@pytest.mark.parametrize("impact, urgency, expected", [
    ("single_user", "medium", "Low"),
    ("single_user", "high", "Medium"),
    ("team", "high", "High"),
    ("organization", "high", "Critical"),
])
def test_priority_matrix(impact, urgency, expected):
    assert assistant.PRIORITY_MATRIX[impact][urgency] == expected


def test_assistant_computes_priority_from_impact_and_urgency(monkeypatch):
    """The LLM gives impact + urgency; our code must turn them into the priority."""
    import json

    class FakeResponse:
        status_code = 200
        ok = True

        def json(self):
            return {"message": {"content": json.dumps(FAKE_LLM_ANSWER)}}

    monkeypatch.setattr(assistant.requests, "post", lambda *args, **kwargs: FakeResponse())
    answer = assistant.analyze_ticket("Cannot send email", "Access", 0.8, [])
    assert answer["priority"] == "Low"
    assert answer["priority_reason"] == FAKE_LLM_ANSWER["impact_urgency_reason"]


def test_missing_ollama_model_gives_a_clear_error(monkeypatch):
    class NotFound:
        status_code = 404
        ok = False

    monkeypatch.setattr(assistant.requests, "post", lambda *args, **kwargs: NotFound())
    with pytest.raises(assistant.OllamaUnavailable, match="ollama pull"):
        assistant.analyze_ticket("Cannot send email", "Access", 0.8, [])


def test_groq_provider_sends_the_schema_and_reads_the_answer(monkeypatch):
    """The public demo uses Groq. Same prompt and JSON schema, OpenAI-style request and reply."""
    import json
    sent = {}

    class FakeResponse:
        status_code = 200
        ok = True

        def json(self):
            return {"choices": [{"message": {"content": json.dumps(FAKE_LLM_ANSWER)}}]}

    def fake_post(url, headers=None, json=None, timeout=None):
        sent.update(url=url, headers=headers, body=json)
        return FakeResponse()

    monkeypatch.setattr(assistant, "LLM_PROVIDER", "groq")
    monkeypatch.setattr(assistant, "GROQ_API_KEY", "test-key")
    monkeypatch.setattr(assistant.requests, "post", fake_post)
    answer = assistant.analyze_ticket("Cannot send email", "Access", 0.8, [])
    assert sent["url"] == assistant.GROQ_URL
    assert sent["headers"]["Authorization"] == "Bearer test-key"
    assert sent["body"]["response_format"]["json_schema"]["schema"] == assistant.ANSWER_SCHEMA
    assert "none available" in sent["body"]["messages"][1]["content"]  # no similar tickets in the demo
    assert answer["priority"] == "Low"


def test_groq_without_api_key_gives_a_clear_error(monkeypatch):
    monkeypatch.setattr(assistant, "LLM_PROVIDER", "groq")
    monkeypatch.setattr(assistant, "GROQ_API_KEY", "")
    with pytest.raises(assistant.LLMUnavailable, match="GROQ_API_KEY"):
        assistant.analyze_ticket("Cannot send email", "Access", 0.8, [])


def test_groq_rate_limit_gives_a_friendly_error(monkeypatch):
    class TooMany:
        status_code = 429
        ok = False

    monkeypatch.setattr(assistant, "LLM_PROVIDER", "groq")
    monkeypatch.setattr(assistant, "GROQ_API_KEY", "test-key")
    monkeypatch.setattr(assistant.requests, "post", lambda *args, **kwargs: TooMany())
    with pytest.raises(assistant.LLMUnavailable, match="demo limit"):
        assistant.analyze_ticket("Cannot send email", "Access", 0.8, [])


# ---------- API endpoints ----------

def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_classify(client):
    result = client.post("/classify", json={"text": "My laptop screen keeps flickering"}).json()
    categories = client.get("/model-info").json()["categories"]
    assert result["category"] in categories
    assert 0 <= result["confidence"] <= 1
    assert result["routing"] == routing_for(result["confidence"])
    assert len(result["top_predictions"]) == 3
    assert isinstance(result["id"], int)          # it was saved to history


def test_classify_rejects_empty_text(client):
    assert client.post("/classify", json={"text": ""}).status_code == 422


def test_assist_saves_answer_to_history(client, monkeypatch):
    monkeypatch.setattr(main, "analyze_ticket", lambda *args: {**FAKE_LLM_ANSWER, "priority": "Low",
                                                              "priority_reason": "test"})
    ticket_id = client.post("/classify", json={"text": "Cannot send email from Outlook"}).json()["id"]
    response = client.post("/assist", json={"text": "Cannot send email from Outlook", "ticket_id": ticket_id})
    assert response.status_code == 200
    saved = client.get(f"/history/{ticket_id}").json()
    assert saved["source"] == "analyze"
    assert saved["assistant"]["priority"] == "Low"


def test_assist_when_ollama_is_down(client, monkeypatch):
    def fail(*args):
        raise assistant.OllamaUnavailable("connection refused")

    monkeypatch.setattr(main, "analyze_ticket", fail)
    response = client.post("/assist", json={"text": "Printer is jammed"})
    assert response.status_code == 503


def test_upload_csv_then_history_stats_and_export(client):
    before = client.get("/stats").json()["total_tickets"]
    csv = ("id,Ticket Body,priority\n"
           "1,printer on floor 3 is jammed again,low\n"
           "2,please give me access to the finance shared drive,high\n"
           "3,,low\n")
    response = client.post("/upload-csv", files={"file": ("tickets.csv", csv, "text/csv")})
    assert response.status_code == 200
    summary = response.json()
    assert summary["text_column"] == "Ticket Body"     # found by auto-detect
    assert summary["rows"] == 2 and summary["skipped_empty"] == 1

    stats = client.get("/stats").json()
    assert stats["total_tickets"] == before + 2
    assert stats["by_source"]["csv"] >= 2

    history = client.get("/history", params={"limit": 2}).json()
    assert [t["source"] for t in history["tickets"]] == ["csv", "csv"]

    export = client.get("/export-csv")
    assert export.headers["content-type"].startswith("text/csv")
    assert export.text.splitlines()[0].startswith("id,created_at,text,category")


def test_upload_rejects_wrong_column(client):
    csv = "a,b\nhello there,world\n"
    response = client.post("/upload-csv", params={"text_column": "missing"},
                           files={"file": ("t.csv", csv, "text/csv")})
    assert response.status_code == 400


def test_upload_rejects_files_over_the_size_limit(client, monkeypatch):
    monkeypatch.setattr(main, "MAX_UPLOAD_MB", 0)
    response = client.post("/upload-csv", files={"file": ("t.csv", "text\nprinter jammed\n", "text/csv")})
    assert response.status_code == 413


def test_upload_large_file_in_chunks(client):
    """More rows than one chunk (10,000) must still all be saved, with consecutive ids."""
    rows = ["printer jammed on floor %d" % i for i in range(12_500)]
    csv = "text\n" + "\n".join(rows) + "\n"
    summary = client.post("/upload-csv", files={"file": ("big.csv", csv, "text/csv")}).json()
    assert summary["rows"] == 12_500
    assert summary["last_id"] - summary["first_id"] == 12_499



def test_review_queue_and_human_choice(client):
    """A ticket waits in the review queue until a human picks its category, then it leaves the queue."""
    ticket = client.post("/classify", json={"text": "hello i have a question"}).json()
    queue = client.get("/review-queue", params={"routing": ticket["routing"], "limit": 50}).json()
    waiting = {t["id"]: t for t in queue["tickets"]}
    assert ticket["id"] in waiting
    assert len(waiting[ticket["id"]]["top_predictions"]) == 3

    stats_before = client.get("/stats").json()
    response = client.post(f"/history/{ticket['id']}/review", json={"category": "Access"})
    assert response.status_code == 200
    assert response.json()["reviewed_category"] == "Access"

    queue = client.get("/review-queue", params={"routing": ticket["routing"], "limit": 50}).json()
    assert ticket["id"] not in {t["id"] for t in queue["tickets"]}
    stats_after = client.get("/stats").json()
    assert stats_after["reviewed"] == stats_before["reviewed"] + 1
    # The reviewed ticket moves from its old level to "done by a human" on the dashboard.
    assert stats_after["by_status"][ticket["routing"]] == stats_before["by_status"][ticket["routing"]] - 1
    assert stats_after["by_status"]["done_by_human"] == stats_before["by_status"]["done_by_human"] + 1


def test_review_rejects_unknown_category_and_ticket(client):
    ticket_id = client.post("/classify", json={"text": "printer is jammed"}).json()["id"]
    assert client.post(f"/history/{ticket_id}/review", json={"category": "Pizza"}).status_code == 400
    assert client.post("/history/999999999/review", json={"category": "Access"}).status_code == 404


def test_upload_results_can_be_listed_and_downloaded(client):
    """first_id + last_id give back exactly the tickets of one upload, in the list and in the CSV."""
    csv = "text\nprinter on floor 3 is jammed\nneed access to the finance drive\nlaptop battery is broken\n"
    summary = client.post("/upload-csv", files={"file": ("t.csv", csv, "text/csv")}).json()
    ids = {"first_id": summary["first_id"], "last_id": summary["last_id"]}

    listed = client.get("/history", params=ids).json()
    assert listed["total"] == 3
    assert {t["text"] for t in listed["tickets"]} == {"printer on floor 3 is jammed",
                                                       "need access to the finance drive", "laptop battery is broken"}

    lines = client.get("/export-csv", params=ids).text.strip().splitlines()
    assert len(lines) == 1 + 3   # header + one row per ticket


def test_history_reviewed_filter(client):
    ticket_id = client.post("/classify", json={"text": "my mouse stopped working"}).json()["id"]
    client.post(f"/history/{ticket_id}/review", json={"category": "Hardware"})
    reviewed = client.get("/history", params={"reviewed": "yes", "limit": 200}).json()["tickets"]
    assert ticket_id in {t["id"] for t in reviewed}
    assert all(t["reviewed_category"] for t in reviewed)
    not_reviewed = client.get("/history", params={"reviewed": "no", "limit": 200}).json()["tickets"]
    assert ticket_id not in {t["id"] for t in not_reviewed}


def test_model_info_has_accuracy_per_routing_level(client):
    """If data/test_set.csv exists, /model-info reports share + accuracy per routing level."""
    rows = client.get("/model-info").json()["routing_quality"]
    if not rows:
        pytest.skip("data/test_set.csv not found (run notebook 01)")
    by_level = {r["routing"]: r for r in rows}
    assert by_level["auto_route"]["accuracy"] > by_level["needs_human"]["accuracy"]   # confident = more accurate
    assert abs(sum(by_level[b]["share"] for b in ["auto_route", "agent_confirm", "needs_human"]) - 1) < 0.01


def test_invalid_filters_are_rejected(client):
    assert client.get("/history", params={"routing": "everything"}).status_code == 422
    assert client.get("/history", params={"reviewed": "maybe"}).status_code == 422
    assert client.get("/review-queue", params={"routing": "auto_route"}).status_code == 422


def test_search_treats_percent_sign_as_text(client):
    """'%' must not act as a wildcard that matches every ticket."""
    client.post("/classify", json={"text": "disk is 100% full on the shared drive"})
    found = client.get("/history", params={"search": "100%", "limit": 200}).json()["tickets"]
    assert found and all("100%" in t["text"] for t in found)


def test_history_search_by_id_and_words(client):
    ticket_id = client.post("/classify", json={"text": "VPN keeps disconnecting zebra42"}).json()["id"]
    by_id = client.get("/history", params={"search": str(ticket_id)}).json()
    assert [t["id"] for t in by_id["tickets"]] == [ticket_id]
    by_words = client.get("/history", params={"search": "ZEBRA42"}).json()   # any upper/lower case
    assert ticket_id in {t["id"] for t in by_words["tickets"]}


def test_ticket_detail_has_top3_and_team(client):
    ticket_id = client.post("/classify", json={"text": "my laptop screen is broken"}).json()["id"]
    detail = client.get(f"/history/{ticket_id}").json()
    assert len(detail["top_predictions"]) == 3
    assert detail["suggested_team"] and detail["assign_to"]


def test_triage_for_an_external_help_desk(client):
    """What a help desk like ServiceNow would send and get back."""
    answer = client.post("/triage", json={"external_id": "INC0010001", "subject": "Screen",
                                          "description": "My laptop screen keeps flickering"}).json()
    assert answer["external_id"] == "INC0010001"
    assert answer["needs_human"] == (answer["routing"] == "needs_human")
    if answer["routing"] == "needs_human":
        assert answer["assign_to"] == "Service Desk triage"
    else:
        assert answer["assign_to"] == answer["suggested_team"]
    assert client.get(f"/history/{answer['incidentiq_id']}").json()["source"] == "api"


def test_demo_mode_blocks_clearing_all_data(client, monkeypatch):
    """The public demo has no login, so one visitor must not be able to delete everyone's tickets."""
    monkeypatch.setattr(main, "DEMO_MODE", True)
    assert client.delete("/history").status_code == 403
    assert client.get("/health").json()["demo"] is True


def test_clear_all_data(client):
    """Runs LAST (it empties the test database)."""
    client.post("/classify", json={"text": "printer is jammed"})
    assert client.delete("/history").json()["deleted"] >= 1
    stats = client.get("/stats").json()
    assert stats["total_tickets"] == 0 and stats["awaiting_review"] == 0
    assert client.get("/history").json()["total"] == 0
