"""The trained classifier, confidence-based routing, and team assignment."""
import json
import re

import joblib
import pandas as pd

from .config import DATA_DIR, MODELS_DIR

MODEL_PATH = MODELS_DIR / "classifier.joblib"
METRICS_PATH = MODELS_DIR / "model_comparison.csv"
TEST_SET_PATH = DATA_DIR / "test_set.csv"  # the 20% held out in notebook 01
# Saved result of routing_quality(), for servers without the test set (the public demo).
ROUTING_QUALITY_PATH = MODELS_DIR / "routing_quality.json"

AUTO_ROUTE_AT = 0.90  # >= 90%: route automatically
CONFIRM_AT = 0.60     # 60-90%: an agent confirms; < 60%: a human decides
ROUTING_LEVELS = ["auto_route", "agent_confirm", "needs_human"]

# Support team per category. In a real deployment this mapping comes from the help desk configuration.
TEAM_FOR_CATEGORY = {
    "Hardware": "Desktop Support",
    "Access": "Identity & Access",
    "Administrative rights": "Identity & Access",
    "Storage": "Storage & Backup",
    "Purchase": "Procurement",
    "HR Support": "HR Service Desk",
    "Internal Project": "Project Office",
    "Miscellaneous": "Service Desk",
}
TRIAGE_QUEUE = "Service Desk triage"


def clean_text(text: str) -> str:
    """Same cleaning as notebook 01: training and prediction must match."""
    text = re.sub(r"[^a-z0-9]+", " ", str(text).lower())
    return re.sub(r"\s+", " ", text).strip()


def routing_for(confidence: float) -> str:
    if confidence >= AUTO_ROUTE_AT:
        return "auto_route"
    if confidence >= CONFIRM_AT:
        return "agent_confirm"
    return "needs_human"


def team_for(category: str) -> str:
    return TEAM_FOR_CATEGORY.get(category, TRIAGE_QUEUE)


def assignment_for(category: str, routing: str) -> str:
    """Uncertain tickets go to the triage queue; the rest to the category's team."""
    return TRIAGE_QUEUE if routing == "needs_human" else team_for(category)


class Classifier:
    def __init__(self, model_path=MODEL_PATH):
        self.pipeline = joblib.load(model_path)  # TF-IDF + Logistic Regression pipeline
        self.categories = list(self.pipeline.classes_)

    def predict(self, text: str, top_k: int = 3) -> dict:
        probs = self.pipeline.predict_proba([clean_text(text)])[0]
        ranked = sorted(zip(self.categories, probs), key=lambda pair: pair[1], reverse=True)
        category, confidence = ranked[0]
        return {
            "category": category,
            "confidence": round(float(confidence), 4),
            "routing": routing_for(confidence),
            "top_predictions": [{"category": c, "probability": round(float(p), 4)} for c, p in ranked[:top_k]],
        }

    def predict_many(self, texts: list[str]) -> list[dict]:
        """Vectorized prediction for bulk upload: one predict_proba call for all texts."""
        probs = self.pipeline.predict_proba([clean_text(t) for t in texts])
        best = probs.argmax(axis=1)
        return [
            {"category": self.categories[b], "confidence": round(float(row[b]), 4), "routing": routing_for(row[b])}
            for row, b in zip(probs, best)
        ]


def routing_quality(classifier: Classifier) -> list[dict]:
    """Share of tickets and accuracy per routing level, measured on the held-out test set.

    share    = fraction of test tickets that land in the level (coverage)
    accuracy = fraction of those tickets whose predicted category is correct
    Without data/test_set.csv it returns the saved models/routing_quality.json, or [] if that is missing too.
    """
    if not TEST_SET_PATH.exists():
        return json.loads(ROUTING_QUALITY_PATH.read_text()) if ROUTING_QUALITY_PATH.exists() else []
    test = pd.read_csv(TEST_SET_PATH).dropna()
    predictions = pd.DataFrame(classifier.predict_many(test["clean_text"].tolist()))
    predictions["correct"] = predictions["category"].values == test["label"].values

    rows = []
    for level in ROUTING_LEVELS:
        in_level = predictions[predictions["routing"] == level]
        rows.append({
            "routing": level,
            "tickets": len(in_level),
            "share": round(len(in_level) / len(predictions), 4),
            "accuracy": round(float(in_level["correct"].mean()), 4) if len(in_level) else 0.0,
        })
    rows.append({"routing": "all", "tickets": len(predictions), "share": 1.0,
                 "accuracy": round(float(predictions["correct"].mean()), 4)})
    return rows
