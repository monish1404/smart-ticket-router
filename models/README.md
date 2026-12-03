# models/

Trained models are not committed to Git (they are large and derived from the dataset).
Recreate them by running the notebooks in order after downloading the dataset (see `data/README.md`):

| File | Created by | Used by |
|---|---|---|
| `classifier.joblib` | notebook 01 | the backend (TF-IDF + Logistic Regression pipeline) |
| `svm_classifier.joblib` | notebook 01 | comparison only |
| `model_comparison.csv` | notebook 01 | `/model-info` and the README metrics (committed) |
| `llm_predictions.csv`, `llm_fewshot_predictions.csv`, `ml_vs_llm_comparison.csv` | notebook 02 | comparison only (`ml_vs_llm_comparison.csv` is committed) |
| `ticket_embeddings.npy`, `search_tickets.csv` | notebook 03 | similar-ticket search |
