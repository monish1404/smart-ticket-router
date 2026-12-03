"""Semantic search: find past tickets with a similar meaning to a new ticket.

The index (one embedding per past ticket) is built by notebooks/03_semantic_search.ipynb.
"""
import numpy as np
import pandas as pd

from .config import MODELS_DIR

EMBEDDINGS_PATH = MODELS_DIR / "ticket_embeddings.npy"
TICKETS_PATH = MODELS_DIR / "search_tickets.csv"
EMBEDDING_MODEL = "all-MiniLM-L6-v2"  # must match the model used in notebook 03


class SimilarTicketSearch:
    def __init__(self, encoder=None):
        self.embeddings = np.load(EMBEDDINGS_PATH)  # shape (n_tickets, 384), rows normalized to length 1
        self.tickets = pd.read_csv(TICKETS_PATH)
        if len(self.embeddings) != len(self.tickets):
            raise ValueError("Search index files don't match. Re-run notebook 03.")

        if encoder is None:
            from sentence_transformers import SentenceTransformer  # heavy import, only when needed
            encoder = SentenceTransformer(EMBEDDING_MODEL)
        self.encoder = encoder

    def search(self, text: str, top_k: int = 5) -> list[dict]:
        query = self.encoder.encode([text], normalize_embeddings=True)[0]
        scores = self.embeddings @ query  # cosine similarity, since all vectors have length 1
        best = np.argsort(-scores)[:top_k]
        return [
            {
                "text": self.tickets.iloc[i]["text"],
                "category": self.tickets.iloc[i]["category"],
                "similarity": round(float(scores[i]), 4),
            }
            for i in best
        ]


def index_exists() -> bool:
    return EMBEDDINGS_PATH.exists() and TICKETS_PATH.exists()
